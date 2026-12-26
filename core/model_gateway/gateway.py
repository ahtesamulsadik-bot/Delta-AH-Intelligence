"""Provider-neutral orchestration for Delta model requests."""

import asyncio
import math
from typing import Any, Mapping

from .config import GatewayConfig
from .errors import InvalidRequestError
from .provider import (
    ContextLengthExceededError,
    ProviderAdapter,
    ProviderError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from .request_context import RequestContext
from .response import GatewayResponse


class ModelGateway:
    def __init__(
        self,
        adapter: ProviderAdapter,
        config: GatewayConfig,
    ):
        self._adapter = adapter
        self._config = config

    async def generate(
        self,
        context: RequestContext,
        messages: list[Mapping[str, Any]],
    ) -> GatewayResponse:
        if not isinstance(messages, list) or not messages:
            raise InvalidRequestError("At least one message is required.")

        allowed_roles = ("system", "user", "assistant")
        for index, message in enumerate(messages):
            if not isinstance(message, Mapping):
                raise InvalidRequestError(f"Message {index} must be a mapping.")
            if message.get("role") not in allowed_roles:
                raise InvalidRequestError(f"Message {index} has an unsupported role.")
            if not isinstance(message.get("content"), str):
                raise InvalidRequestError(f"Message {index} content must be a string.")

        options = dict(context.generation_options)
        unsupported = set(options) - {"temperature", "max_tokens"}
        if unsupported:
            raise InvalidRequestError(
                f"Unsupported generation options: {', '.join(sorted(unsupported))}"
            )

        if "temperature" in options:
            temperature = options["temperature"]
            if (
                isinstance(temperature, bool)
                or not isinstance(temperature, (int, float))
                or not math.isfinite(temperature)
                or temperature < 0
            ):
                raise InvalidRequestError(
                    "temperature must be a finite non-negative number."
                )

        limit = self._config.max_output_tokens
        max_tokens = options.pop("max_tokens", None)
        if max_tokens is None:
            max_tokens = limit
        elif type(max_tokens) is not int or max_tokens < 1:
            raise InvalidRequestError("max_tokens must be a positive integer.")
        elif limit is not None and max_tokens > limit:
            raise InvalidRequestError(f"max_tokens exceeds the limit of {limit}.")

        messages = await self._trim_history_to_context(messages, max_tokens)

        request = {
            "request_id": context.request_id,
            "conversation_id": context.conversation_id,
            "owner_id": context.owner_id,
            "model": self._config.default_model,
            "messages": messages,
            "generation_options": options,
            "max_output_tokens": max_tokens,
            "timeout_seconds": self._config.request_timeout_seconds,
        }

        try:
            result = await asyncio.wait_for(
                self._run(request),
                timeout=self._config.request_timeout_seconds,
            )
        except asyncio.TimeoutError as exc:
            # Never retried: the underlying HTTP call may still be running.
            raise ProviderTimeoutError(
                "Model request exceeded configured timeout."
            ) from exc

        if not isinstance(result, Mapping):
            raise ProviderResponseError("Provider must return a mapping.")

        content = result.get("content")
        if not isinstance(content, str):
            raise ProviderResponseError("Provider response content must be a string.")

        return GatewayResponse(
            request_id=context.request_id,
            conversation_id=context.conversation_id,
            model=str(result.get("model") or self._config.default_model),
            content=content,
            finish_reason=str(result.get("finish_reason") or "unknown"),
            usage=result.get("usage") or {},
            metadata=result.get("metadata") or {},
        )

    async def _run(self, request):
        await self._check_limits(request["messages"], request["max_output_tokens"])

        for attempt in range(self._config.max_retries + 1):
            try:
                return await self._adapter.generate(request)
            except ProviderError as exc:
                if not exc.safe_to_retry or attempt == self._config.max_retries:
                    raise

    async def _trim_history_to_context(self, messages, max_tokens):
        """Drop oldest complete chat turns when needed to fit the model context.

        The system instruction and current user message are never removed.
        Explicit max_input_tokens remains a hard limit in _check_limits().
        """
        capabilities = await self._capabilities()
        context_length = capabilities.get("context_length")
        counter = getattr(self._adapter, "count_tokens", None)
        if context_length is None or counter is None or len(messages) < 4:
            return messages

        fitted = [dict(message) for message in messages]
        while len(fitted) >= 4:
            token_count = await counter(fitted)
            if token_count + (max_tokens or 1) <= context_length:
                return fitted

            # messages[0] is the system instruction and messages[-1] is
            # the current user request. Remove the oldest complete exchange.
            history = fitted[1:-1]
            if len(history) < 2:
                break
            if history[0].get("role") == "user" and history[1].get("role") == "assistant":
                del fitted[1:3]
            else:
                # Recover safely from an incomplete restored history.
                del fitted[1]

        return fitted

    async def _check_limits(self, messages, max_tokens):
        """Reject oversized input. Messages are never truncated."""
        max_input = self._config.max_input_tokens
        context_length = (await self._capabilities()).get("context_length")
        if max_input is None and context_length is None:
            return  # No known limit; the runtime enforces its own.

        counter = getattr(self._adapter, "count_tokens", None)
        count = await counter(messages) if counter else None
        if count is None:
            if max_input is not None:
                # Fail closed rather than guess the token count.
                raise ProviderResponseError(
                    "Cannot verify max_input_tokens: token counting unavailable."
                )
            return

        if max_input is not None and count > max_input:
            raise ContextLengthExceededError()
        if context_length is not None and (
            count + (max_tokens or 1) > context_length
        ):
            raise ContextLengthExceededError()

    async def _capabilities(self):
        method = getattr(self._adapter, "capabilities", None)
        return (await method() if method else None) or {}

    async def health(self):
        """Return the configured provider health status."""
        return await self._adapter.health()

    async def models(self):
        """Return ``{"supported": bool, "data": [...]}`` from the runtime."""
        method = getattr(self._adapter, "list_models", None)
        found = await method() if method else None
        return {"supported": found is not None, "data": found or []}

    async def readiness(self):
        """ready | loading | unavailable | error."""
        status = (await self.health()).get("status", "error")
        if status != "ready":
            return {"status": status}
        try:
            models = await self.models()
        except ProviderUnavailableError:
            return {"status": "unavailable"}
        except ProviderError:
            return {"status": "error"}
        if models["supported"] and self._config.default_model not in [
            m["id"] for m in models["data"]
        ]:
            return {"status": "error", "reason": "configured_model_not_loaded"}
        return {"status": "ready"}

    async def capabilities(self):
        """Verified runtime facts; None means unknown."""
        runtime = await self._capabilities()
        return {
            "model": self._config.default_model,
            "context_length": runtime.get("context_length"),
            "chat": runtime.get("chat"),
            "vision": runtime.get("vision"),
            "max_input_tokens": self._config.max_input_tokens,
            "max_output_tokens": self._config.max_output_tokens,
            "streaming": False,
            "cancellation": False,
        }
