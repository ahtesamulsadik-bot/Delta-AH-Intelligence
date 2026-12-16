"""Provider-neutral orchestration for Delta model requests."""

import asyncio
import math
from typing import Any, Mapping

from .config import GatewayConfig
from .provider import (
    ProviderAdapter,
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
        if not messages:
            raise ValueError("At least one message is required.")

        allowed_roles = {"system", "user", "assistant"}
        for index, message in enumerate(messages):
            if not isinstance(message, Mapping):
                raise TypeError(f"Message {index} must be a mapping.")
            if message.get("role") not in allowed_roles:
                raise ValueError(f"Message {index} has an unsupported role.")
            if not isinstance(message.get("content"), str):
                raise ValueError(f"Message {index} content must be a string.")

        options = dict(context.generation_options)
        unsupported = set(options) - {"temperature"}
        if unsupported:
            raise ValueError(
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
                raise ValueError("temperature must be a finite non-negative number.")

        request = {
            "request_id": context.request_id,
            "conversation_id": context.conversation_id,
            "owner_id": context.owner_id,
            "model": self._config.default_model,
            "messages": messages,
            "generation_options": options,
            "max_output_tokens": self._config.max_output_tokens,
        }

        result = None
        last_error = None

        for attempt in range(self._config.max_retries + 1):
            try:
                result = await asyncio.wait_for(
                    self._adapter.generate(request),
                    timeout=self._config.request_timeout_seconds,
                )
                break
            except asyncio.TimeoutError as exc:
                last_error = ProviderTimeoutError(
                    "Model request exceeded configured timeout."
                )
                last_error.__cause__ = exc
            except (ProviderTimeoutError, ProviderUnavailableError) as exc:
                last_error = exc

        if result is None:
            raise last_error

        if not isinstance(result, Mapping):
            raise TypeError("Provider must return a mapping.")

        content = result.get("content")
        if not isinstance(content, str):
            raise ValueError("Provider response content must be a string.")

        return GatewayResponse(
            request_id=context.request_id,
            conversation_id=context.conversation_id,
            model=str(result.get("model", self._config.default_model)),
            content=content,
            finish_reason=str(result.get("finish_reason", "unknown")),
            usage=result.get("usage", {}),
            metadata=result.get("metadata", {}),
        )

    async def health(self):
        """Return the configured provider health status."""
        return await self._adapter.health()
