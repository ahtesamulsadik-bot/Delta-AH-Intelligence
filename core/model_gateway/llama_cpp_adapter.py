"""llama.cpp server adapter for Delta Model Gateway.

Cancellation is not supported: a blocking HTTP call running in a worker thread
cannot be stopped by cancelling the awaiting coroutine.
"""

import asyncio
import json
import socket
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .provider import (
    ContextLengthExceededError,
    ProviderError,
    ProviderRequestError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    ProviderUnsupportedError,
)

PROBE_TIMEOUT_SECONDS = 10.0
MAX_RESPONSE_BYTES = 4 * 1024 * 1024


class LlamaCppAdapter:
    def __init__(self, base_url: str, timeout: float = 120.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    async def generate(self, request):
        payload = {
            "model": request["model"],
            "messages": request["messages"],
            "stream": False,
            **request.get("generation_options", {}),
        }

        max_tokens = request.get("max_output_tokens")
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens

        timeout = min(self.timeout, request.get("timeout_seconds") or self.timeout)
        result = await asyncio.to_thread(
            self._send, "/v1/chat/completions", payload, timeout
        )

        try:
            choice = result["choices"][0]
            content = choice["message"]["content"]
            if not isinstance(content, str):
                raise TypeError("content is not text")
            return {
                "model": result.get("model") or request["model"],
                "content": content,
                "finish_reason": choice.get("finish_reason") or "unknown",
                "usage": result.get("usage") or {},
                "metadata": {
                    "provider": "llama.cpp",
                    "response_id": result.get("id"),
                },
            }
        except (KeyError, IndexError, TypeError, AttributeError) as exc:
            raise ProviderResponseError(
                "Unexpected llama.cpp chat response structure"
            ) from exc

    async def health(self):
        """Normalized status: ready, loading, unavailable or error."""
        try:
            result = await self._probe("/health")
        except ProviderUnavailableError as exc:
            cause = exc.__cause__
            loading = isinstance(cause, HTTPError) and cause.code == 503 and (
                "loading" in getattr(exc, "runtime_message", "").lower()
            )
            return {"status": "loading" if loading else "unavailable"}
        except ProviderError:
            return {"status": "error"}
        ok = isinstance(result, dict) and result.get("status") == "ok"
        return {"status": "ready" if ok else "error"}

    async def list_models(self):
        """Return normalized models, or None if discovery is unsupported."""
        try:
            result = await self._probe("/v1/models")
        except ProviderUnsupportedError:
            return None
        try:
            # Reduce file paths to names so local paths are never exposed.
            return [
                {"id": item["id"].replace("\\\\", "/").rsplit("/", 1)[-1]}
                for item in result["data"]
            ]
        except (KeyError, TypeError, AttributeError) as exc:
            raise ProviderResponseError("Unexpected llama.cpp model list") from exc

    async def capabilities(self):
        """Facts reported by /props; None where the runtime cannot say."""
        try:
            props = await self._probe("/props")
        except ProviderUnsupportedError:
            return None
        if not isinstance(props, dict):
            return None
        settings = props.get("default_generation_settings")
        n_ctx = settings.get("n_ctx") if isinstance(settings, dict) else None
        modalities = props.get("modalities")
        vision = modalities.get("vision") if isinstance(modalities, dict) else None
        return {
            "context_length": n_ctx if type(n_ctx) is int and n_ctx > 0 else None,
            "chat": True if props.get("chat_template") else None,
            "vision": vision if isinstance(vision, bool) else None,
        }

    async def count_tokens(self, messages):
        """Exact count via the runtime's template and tokenizer, else None."""
        try:
            templated = await self._probe("/apply-template", {"messages": messages})
            tokens = await self._probe(
                "/tokenize",
                {
                    "content": templated["prompt"],
                    "add_special": True,
                    "parse_special": True,
                },
            )
            return len(tokens["tokens"])
        except ProviderUnsupportedError:
            return None
        except (KeyError, TypeError) as exc:
            raise ProviderResponseError("Unexpected llama.cpp token count") from exc

    async def _probe(self, path, payload=None):
        timeout = min(self.timeout, PROBE_TIMEOUT_SECONDS)
        return await asyncio.to_thread(self._send, path, payload, timeout)

    def _send(self, path, payload, timeout):
        request = Request(
            self.base_url + path,
            data=None if payload is None else json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urlopen(request, timeout=timeout) as response:
                declared = response.headers.get("Content-Length")
                if declared is not None:
                    try:
                        if int(declared) > MAX_RESPONSE_BYTES:
                            raise ProviderResponseError(
                                "Model runtime response exceeded the configured size limit."
                            )
                    except ValueError as exc:
                        raise ProviderResponseError(
                            "Model runtime returned an invalid response length."
                        ) from exc
                raw = response.read(MAX_RESPONSE_BYTES + 1)
                if len(raw) > MAX_RESPONSE_BYTES:
                    raise ProviderResponseError(
                        "Model runtime response exceeded the configured size limit."
                    )
                return json.loads(raw.decode("utf-8"))
        except HTTPError as exc:
            raise self._http_error(exc) from exc
        except URLError as exc:
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                raise ProviderTimeoutError("llama.cpp request timed out") from exc
            # Refused or unresolved: the request never reached the runtime.
            raise ProviderUnavailableError(
                "llama.cpp server is unavailable",
                safe_to_retry=isinstance(
                    exc.reason, (ConnectionRefusedError, socket.gaierror)
                ),
            ) from exc
        except (TimeoutError, socket.timeout) as exc:
            raise ProviderTimeoutError("llama.cpp request timed out") from exc
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ProviderResponseError(
                "Invalid JSON response from llama.cpp"
            ) from exc
        except (OSError, HTTPException) as exc:
            raise ProviderUnavailableError("llama.cpp connection failed") from exc

    @staticmethod
    def _http_error(exc):
        try:
            detail = json.loads(exc.read(4096).decode("utf-8"))["error"]
            kind = str(detail.get("type", ""))
            message = str(detail.get("message", ""))
        except Exception:  # The error body is optional diagnostic data.
            kind = message = ""
        text = f"llama.cpp returned HTTP {exc.code}"
        if kind == "exceed_context_size_error":
            return ContextLengthExceededError(text)
        if exc.code == 503:
            error = ProviderUnavailableError(text)
            error.runtime_message = message  # Internal only, never sent to clients.
            return error
        if exc.code in (404, 501):
            return ProviderUnsupportedError(text)
        if exc.code in (400, 413, 422):
            return ProviderRequestError(text)
        return ProviderResponseError(text)
