"""llama.cpp server adapter for Delta Model Gateway."""

import asyncio
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .provider import (
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)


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

        return await asyncio.to_thread(
            self._post,
            "/v1/chat/completions",
            payload,
        )

    async def health(self):
        return await asyncio.to_thread(self._get, "/health")

    def _post(self, path, payload):
        data = json.dumps(payload).encode("utf-8")
        request = Request(
            self.base_url + path,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        return self._send(request)

    def _get(self, path):
        request = Request(self.base_url + path, method="GET")
        return self._send(request)

    def _send(self, request):
        try:
            with urlopen(request, timeout=self.timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
        except TimeoutError as exc:
            raise ProviderTimeoutError("llama.cpp request timed out") from exc
        except HTTPError as exc:
            raise ProviderResponseError(
                f"llama.cpp returned HTTP {exc.code}"
            ) from exc
        except (URLError, OSError) as exc:
            raise ProviderUnavailableError(
                "llama.cpp server is unavailable"
            ) from exc
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ProviderResponseError(
                "Invalid JSON response from llama.cpp"
            ) from exc

        if request.method == "GET":
            return result

        try:
            choice = result["choices"][0]
            message = choice["message"]
            return {
                "model": result.get("model", "unknown"),
                "content": message["content"],
                "finish_reason": choice.get("finish_reason", "unknown"),
                "usage": result.get("usage", {}),
                "metadata": {
                    "provider": "llama.cpp",
                    "response_id": result.get("id"),
                },
            }
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderResponseError(
                "Unexpected llama.cpp chat response structure"
            ) from exc
