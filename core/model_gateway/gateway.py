"""Provider-neutral orchestration for Delta model requests."""

import asyncio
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

        request = {
            "request_id": context.request_id,
            "conversation_id": context.conversation_id,
            "owner_id": context.owner_id,
            "model": self._config.default_model,
            "messages": messages,
            "generation_options": dict(context.generation_options),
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
