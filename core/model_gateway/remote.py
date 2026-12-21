"""Authenticated HTTPS client adapter for a remote Delta Model Gateway."""

import asyncio
import json
import math
import socket
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .config import GatewayConfig
from core.security.vault import CredentialVaultError


VAULT_CREDENTIAL_NAME = "delta_model_gateway"
from .gateway import ModelGateway
from .provider import (
    ContextLengthExceededError,
    ProviderAuthenticationError,
    ProviderRequestError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)

MAX_RESPONSE_BYTES = 4 * 1024 * 1024


class _RejectRedirects(HTTPRedirectHandler):
    """Reject redirects so bearer credentials cannot be forwarded to another origin."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _open_without_redirects(request, timeout):
    return build_opener(_RejectRedirects()).open(request, timeout=timeout)


class RemoteDeltaGatewayAdapter:
    """Client for the Delta Gateway HTTP contract (not the llama.cpp API)."""

    def __init__(self, base_url: str, token: str, model: str, timeout: float = 120.0):
        if not isinstance(base_url, str) or not base_url.strip():
            raise ValueError("A remote HTTPS gateway URL is required.")
        parsed = urlsplit(base_url.strip())
        try:
            parsed.port
        except ValueError as exc:
            raise ValueError("Invalid remote gateway URL.") from exc
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
                or parsed.password is not None or parsed.query or parsed.fragment):
            raise ValueError("Remote Delta Gateway URL must use HTTPS without embedded credentials, query, or fragment.")
        if not isinstance(token, str) or not 32 <= len(token) <= 512:
            raise ValueError("Gateway bearer token must contain 32-512 characters.")
        if not isinstance(model, str) or not 1 <= len(model) <= 128:
            raise ValueError("Model name must contain 1-128 characters.")
        if (isinstance(timeout, bool) or not isinstance(timeout, (int, float))
                or not math.isfinite(timeout) or timeout <= 0):
            raise ValueError("Gateway timeout must be a positive finite number.")
        self.base_url = base_url.strip().rstrip("/")
        self.token = token
        self.model = model
        self.timeout = float(timeout)

    async def generate(self, request):
        payload = {
            "model": self.model,
            "messages": request["messages"],
            "stream": False,
            "temperature": request.get("generation_options", {}).get("temperature", 0.7),
        }
        max_tokens = request.get("max_output_tokens")
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        timeout = min(self.timeout, request.get("timeout_seconds") or self.timeout)
        status, result = await asyncio.to_thread(
            self._send, "/v1/chat/completions", payload, timeout
        )
        if status != 200:
            self._raise_api_error(status, result)
        try:
            choice = result["choices"][0]
            content = choice["message"]["content"]
            if not isinstance(content, str):
                raise TypeError
            usage = result.get("usage")
            return {
                "model": result.get("model") or self.model,
                "content": content,
                "finish_reason": choice.get("finish_reason") or "unknown",
                "usage": usage if isinstance(usage, dict) else {},
                "metadata": {"provider": "delta_gateway", "response_id": result.get("id")},
            }
        except (KeyError, IndexError, TypeError, AttributeError) as exc:
            raise ProviderResponseError("Unexpected Delta Gateway chat response.") from exc

    async def health(self):
        try:
            status, result = await asyncio.to_thread(
                self._send, "/health/ready", None, min(self.timeout, 10.0)
            )
        except ProviderUnavailableError:
            return {"status": "unavailable"}
        if status == 200 and isinstance(result, dict) and result.get("status") == "ready":
            return {"status": "ready"}
        if status == 503 and isinstance(result, dict):
            state = result.get("status")
            if state in {"loading", "unavailable", "error"}:
                return {"status": state}
        if status in {401, 403}:
            return {"status": "error"}
        return {"status": "error"}

    async def list_models(self):
        status, result = await asyncio.to_thread(
            self._send, "/v1/models", None, min(self.timeout, 10.0)
        )
        if status != 200:
            self._raise_api_error(status, result)
        try:
            return [
                {"id": item["id"], "context_length": item.get("context_length")}
                for item in result["data"]
                if isinstance(item, dict) and isinstance(item.get("id"), str)
            ]
        except (KeyError, TypeError) as exc:
            raise ProviderResponseError("Unexpected Delta Gateway model list.") from exc

    async def capabilities(self):
        models = await self.list_models()
        selected = next((item for item in models if item["id"] == self.model), None)
        if selected is None:
            return None
        context = selected.get("context_length")
        return {
            "context_length": context if type(context) is int and context > 0 else None,
            "chat": True,
            "vision": None,
        }

    async def count_tokens(self, messages):
        # The public Delta Gateway contract deliberately does not expose raw prompts/tokenizer endpoints.
        return None

    def _send(self, path, payload, timeout):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if path.startswith("/v1/"):
            headers["Authorization"] = "Bearer " + self.token
        request = Request(self.base_url + path, data=data, headers=headers)
        try:
            with _open_without_redirects(request, timeout=timeout) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
                status = response.status
        except HTTPError as exc:
            raw = exc.read(MAX_RESPONSE_BYTES + 1)
            status = exc.code
        except URLError as exc:
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                raise ProviderTimeoutError("Remote Delta Gateway request timed out.") from exc
            raise ProviderUnavailableError(
                "Remote Delta Gateway is unavailable.",
                safe_to_retry=isinstance(exc.reason, (ConnectionRefusedError, socket.gaierror)),
            ) from exc
        except (TimeoutError, socket.timeout) as exc:
            raise ProviderTimeoutError("Remote Delta Gateway request timed out.") from exc
        except (HTTPException, OSError) as exc:
            raise ProviderUnavailableError("Remote Delta Gateway is unavailable.") from exc
        if len(raw) > MAX_RESPONSE_BYTES:
            raise ProviderResponseError("Remote Delta Gateway response exceeded the size limit.")
        try:
            body = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ProviderResponseError("Remote Delta Gateway returned invalid JSON.") from exc
        return status, body

    @staticmethod
    def _raise_api_error(status, body):
        error = body.get("error", {}) if isinstance(body, dict) else {}
        code = error.get("code") if isinstance(error, dict) else None
        if status == 401 or status == 403:
            raise ProviderAuthenticationError()
        if code == "context_length_exceeded":
            raise ContextLengthExceededError()
        if code == "request_timeout":
            raise ProviderTimeoutError()
        if status >= 500 or status == 429:
            raise ProviderUnavailableError()
        raise ProviderRequestError("Remote Delta Gateway rejected the request.")


def configure_remote_gateway(
    runtime, *, endpoint: str, model: str, token: str, persist: bool = True
):
    """Validate, vault-store when available, and install the remote gateway."""
    if not isinstance(endpoint, str) or not endpoint.strip():
        raise ValueError("A remote HTTPS gateway endpoint is required.")
    if not isinstance(model, str) or len(model.strip()) > 128:
        raise ValueError("Model name must contain at most 128 characters.")
    if not isinstance(token, str) or not 32 <= len(token) <= 512:
        raise ValueError("Gateway token must contain 32-512 characters.")
    endpoint = endpoint.strip()
    model = model.strip()
    config = GatewayConfig(default_model=model or "auto", request_timeout_seconds=120.0)
    parsed = urlsplit(endpoint)
    if parsed.scheme == "http":
        # Plain HTTP is supported only by LlamaCppAdapter's strict private-LAN
        # allowlist and always requires a bearer token for non-loopback hosts.
        from .llama_cpp_adapter import LlamaCppAdapter
        adapter = LlamaCppAdapter(
            endpoint, timeout=config.request_timeout_seconds, bearer_token=token
        )
        if config.default_model == "auto":
            models = asyncio.run(adapter.list_models()) or []
            if not models:
                raise ValueError("No model is currently available on the local llama.cpp server.")
            config = GatewayConfig(default_model=models[0]["id"], request_timeout_seconds=120.0)
    else:
        if config.default_model == "auto":
            raise ValueError("A model ID is required for an HTTPS Delta Gateway.")
        adapter = RemoteDeltaGatewayAdapter(
            endpoint, token, config.default_model, timeout=config.request_timeout_seconds
        )
    vault = getattr(runtime, "vault", None)
    if persist and vault is not None:
        # The endpoint and model identifier are encrypted alongside the token.
        # No credential is persisted to ordinary settings, logs or chat history.
        vault.put(
            VAULT_CREDENTIAL_NAME, token,
            username=config.default_model, notes=endpoint,
        )
    runtime.gateway = ModelGateway(adapter, config)
    runtime.model_gateway_configured = True
    return {"configured": True, "model": config.default_model}


def restore_remote_gateway(runtime) -> bool:
    """Restore a previously owner-configured remote gateway from the unlocked vault."""
    vault = getattr(runtime, "vault", None)
    runtime.model_gateway_configured = False
    if vault is None:
        return False
    try:
        item = vault.get(VAULT_CREDENTIAL_NAME)
    except CredentialVaultError:
        return False
    if not isinstance(item, dict):
        return False
    endpoint = item.get("notes")
    model = item.get("username")
    token = item.get("secret")
    try:
        configure_remote_gateway(
            runtime, endpoint=endpoint, model=model, token=token, persist=False
        )
    except (TypeError, ValueError):
        return False
    return True
