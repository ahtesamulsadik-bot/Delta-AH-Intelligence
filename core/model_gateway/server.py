"""Minimal standard-library HTTP API for the Delta Model Gateway.

Binds to loopback only. Remote access needs a TLS-terminating proxy or tunnel.
"""

import asyncio
import hmac
import json
import math
import os
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .config import GatewayConfig
from .errors import (
    InvalidRequestError,
    ModelNotFoundError,
    error_body,
    normalize_error,
)
from .gateway import ModelGateway
from .llama_cpp_adapter import LlamaCppAdapter
from .provider import ProviderUnavailableError
from .telemetry import collect_runtime_telemetry
from .request_context import RequestContext

MAX_BODY_BYTES = 2_000_000
DEFAULT_MAX_TOKENS = 512


def parse_chat_request(body, config):
    """Validate against chat-request.schema.json without extra dependencies."""
    if not isinstance(body, dict):
        raise InvalidRequestError("Request body must be a JSON object.")
    extra = set(body) - {"model", "messages", "max_tokens", "temperature", "stream"}
    if extra:
        raise InvalidRequestError("Request contains unsupported fields.")

    model = body.get("model")
    if not isinstance(model, str) or not 1 <= len(model) <= 128:
        raise InvalidRequestError("model must be a string of 1-128 characters.")
    if model != config.default_model:
        raise ModelNotFoundError("The requested model is not available.")

    stream = body.get("stream", False)
    if stream is not False:
        raise InvalidRequestError("Streaming is not supported.")

    messages = body.get("messages")
    if not isinstance(messages, list) or not messages:
        raise InvalidRequestError("messages must be a non-empty array.")
    for message in messages:
        if (
            not isinstance(message, dict)
            or set(message) != {"role", "content"}
            or not isinstance(message["content"], str)
            or len(message["content"]) > 100_000
        ):
            raise InvalidRequestError(
                "Each message needs only role and content (max 100000 characters)."
            )
        if message["role"] not in {"system", "user", "assistant"}:
            raise InvalidRequestError(
                "Message role must be system, user, or assistant."
            )

    default = min(DEFAULT_MAX_TOKENS, config.max_output_tokens or DEFAULT_MAX_TOKENS)
    max_tokens = body.get("max_tokens", default)
    if type(max_tokens) is not int or not 1 <= max_tokens <= 8192:
        raise InvalidRequestError("max_tokens must be an integer from 1 to 8192.")

    temperature = body.get("temperature", 0.7)
    if (
        type(temperature) not in (int, float)
        or not math.isfinite(temperature)
        or not 0 <= temperature <= 2
    ):
        raise InvalidRequestError("temperature must be a number from 0 to 2.")

    return messages, {"temperature": temperature, "max_tokens": max_tokens}


def chat_response(result):
    keys = ("prompt_tokens", "completion_tokens", "total_tokens")
    usage = result.usage
    complete = all(type(usage.get(key)) is int for key in keys)
    reason = result.finish_reason
    return {
        "id": result.metadata.get("response_id") or f"chatcmpl-{result.request_id}",
        "object": "chat.completion",
        "model": result.model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": result.content},
                "finish_reason": reason if reason in ("stop", "length") else None,
            }
        ],
        # null when the runtime did not report it; counts are never invented.
        "usage": {key: usage[key] for key in keys} if complete else None,
    }


def create_server(gateway, config, token, owner_id, port=8080):
    if not token or not token.strip():
        raise ValueError("An API token is required.")

    # One long-lived loop: asyncio.run() would wait for timed-out worker
    # threads before returning, which would delay the timeout response.
    loop = asyncio.new_event_loop()
    threading.Thread(target=loop.run_forever, daemon=True).start()

    def run(coroutine):
        return asyncio.run_coroutine_threadsafe(coroutine, loop).result()

    class Handler(BaseHTTPRequestHandler):
        timeout = 30  # Limits slow or stalled clients.

        def log_message(self, *args):
            pass  # Do not log request lines or content.

        def _reply(self, status, body):
            data = json.dumps(body).encode("utf-8")
            try:
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            except OSError:
                pass  # Client disconnected; generation is not cancelled.

        def _authorized(self):
            given = self.headers.get("Authorization", "").encode("utf-8")
            return hmac.compare_digest(given, f"Bearer {token}".encode("utf-8"))

        def _handle(self, action):
            request_id = str(uuid.uuid4())
            try:
                if self.path.startswith("/v1/") and not self._authorized():
                    self._reply(401, error_body(
                        "unauthorized", "Authentication is required.", request_id
                    ))
                    return
                status, body = action(request_id)
            except Exception as exc:
                status, body = normalize_error(exc, request_id)
            self._reply(status, body)

        def do_GET(self):
            self._handle(self._get)

        def do_POST(self):
            self._handle(self._post)

        def _not_found(self, request_id):
            return 404, error_body("invalid_request", "Unknown endpoint.", request_id)

        def _get(self, request_id):
            if self.path == "/health/live":
                return 200, {"status": "live"}
            if self.path == "/health/ready":
                state = run(gateway.readiness())
                return (200 if state["status"] == "ready" else 503), state
            if self.path == "/v1/telemetry":
                return 200, collect_runtime_telemetry()
            if self.path == "/v1/models":
                if run(gateway.readiness())["status"] != "ready":
                    raise ProviderUnavailableError()
                models = run(gateway.models())
                caps = run(gateway.capabilities())
                return 200, {
                    "object": "list",
                    "discovery_supported": models["supported"],
                    "data": [
                        {
                            "id": item["id"],
                            "status": "available",
                            # null means unknown.
                            "capabilities": ["chat"] if caps["chat"] else None,
                            "context_length": caps["context_length"],
                        }
                        for item in models["data"]
                        if item["id"] == config.default_model
                    ],
                }
            return self._not_found(request_id)

        def _post(self, request_id):
            if self.path != "/v1/chat/completions":
                return self._not_found(request_id)
            try:
                length = int(self.headers.get("Content-Length", ""))
                if not 0 < length <= MAX_BODY_BYTES:
                    raise ValueError
                body = json.loads(self.rfile.read(length).decode("utf-8"))
            except (ValueError, RecursionError):
                raise InvalidRequestError("Invalid or oversized JSON body.") from None
            messages, options = parse_chat_request(body, config)
            context = RequestContext(request_id, str(uuid.uuid4()), owner_id, options)
            return 200, chat_response(run(gateway.generate(context, messages)))

    class Server(ThreadingHTTPServer):
        daemon_threads = True

        def server_close(self):
            super().server_close()
            loop.call_soon_threadsafe(loop.stop)

    return Server(("127.0.0.1", port), Handler)


def main():
    def limit(name):
        value = os.environ.get(name)
        return int(value) if value else None

    config = GatewayConfig(
        default_model=os.environ.get("DELTA_MODEL", "qwen3-30b-a3b-q4_k_m"),
        request_timeout_seconds=float(os.environ.get("DELTA_TIMEOUT", "120")),
        max_input_tokens=limit("DELTA_MAX_INPUT_TOKENS"),
        max_output_tokens=limit("DELTA_MAX_OUTPUT_TOKENS"),
    )
    adapter = LlamaCppAdapter(
        os.environ.get("DELTA_LLAMA_URL", "http://127.0.0.1:8081"),
        timeout=config.request_timeout_seconds,
    )
    create_server(
        ModelGateway(adapter, config),
        config,
        token=os.environ.get("DELTA_GATEWAY_TOKEN", ""),
        owner_id="owner",
        port=int(os.environ.get("DELTA_PORT", "8080")),
    ).serve_forever()


if __name__ == "__main__":
    main()
