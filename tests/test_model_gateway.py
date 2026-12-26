import asyncio
import json
import os
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from core.model_gateway import (
    ContextLengthExceededError,
    GatewayConfig,
    LlamaCppAdapter,
    ModelGateway,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    RequestContext,
)
from core.model_gateway.llama_cpp_adapter import MAX_RESPONSE_BYTES
from core.model_gateway.server import create_server

os.environ["no_proxy"] = "127.0.0.1"
MESSAGES = [{"role": "user", "content": "hi"}]
CHAT = {
    "model": "m",
    "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
}


class FakeRuntime:
    """Loopback stand-in for llama-server."""

    def __init__(self):
        self.routes = {
            "/health": (200, {"status": "ok"}),
            "/v1/models": (200, {"data": [{"id": "/kaggle/models/m"}]}),
            "/props": (200, {"default_generation_settings": {"n_ctx": 100},
                             "chat_template": "x"}),
            "/apply-template": (200, {"prompt": "hi"}),
            "/tokenize": (200, {"tokens": [1] * 10}),
            "/v1/chat/completions": (200, CHAT),
        }
        self.calls = []
        self.authorization_headers = []
        self.delay = 0
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                if self.command == "POST":
                    self.rfile.read(int(self.headers["Content-Length"]))
                fake.calls.append(self.path)
                fake.authorization_headers.append(self.headers.get("Authorization"))
                if self.path == "/v1/chat/completions":
                    time.sleep(fake.delay)
                status, body = fake.routes.get(self.path, (404, {}))
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_POST = do_GET

        class Server(ThreadingHTTPServer):
            def handle_error(self, request, address):
                pass  # Expected when a timeout test disconnects.

        self.server = Server(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeRuntime()
        self.addCleanup(self.fake.close)

    def gateway(self, **kwargs):
        self.config = GatewayConfig(default_model="m", **kwargs)
        return ModelGateway(LlamaCppAdapter(self.fake.url), self.config)

    def generate(self, gateway, **options):
        context = RequestContext("r", "c", "o", options)
        return asyncio.run(gateway.generate(context, MESSAGES))

    def test_success_and_missing_usage(self):
        self.assertEqual(self.generate(self.gateway()).content, "ok")

    def test_remote_runtime_requires_https_and_rejects_url_credentials(self):
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            LlamaCppAdapter("http://model.example:8081")
        with self.assertRaisesRegex(ValueError, "without credentials"):
            LlamaCppAdapter("https://user:secret@model.example:8081")
        with self.assertRaises(ValueError):
            LlamaCppAdapter("file:///tmp/model")
        self.assertEqual(
            LlamaCppAdapter("https://model.example:8081").base_url,
            "https://model.example:8081",
        )

    def test_private_ipv4_lan_http_requires_and_accepts_bearer_token(self):
        adapter = LlamaCppAdapter("http://192.168.0.101:8080", bearer_token="p" * 48)
        self.assertEqual(adapter.base_url, "http://192.168.0.101:8080")
        self.assertEqual(adapter.bearer_token, "p" * 48)
        with self.assertRaisesRegex(ValueError, "bearer token"):
            LlamaCppAdapter("http://192.168.0.101:8080")

    def test_remote_gateway_bearer_token_is_sent(self):
        adapter = LlamaCppAdapter(self.fake.url, bearer_token="t" * 48)
        result = asyncio.run(adapter.generate({
            "model": "m", "messages": MESSAGES, "generation_options": {},
            "max_output_tokens": 16, "timeout_seconds": 10,
        }))
        self.assertEqual(result["content"], "ok")
        self.assertTrue(self.fake.authorization_headers)
        self.assertTrue(all(value == "Bearer " + "t" * 48
                            for value in self.fake.authorization_headers))
        with self.assertRaises(ValueError):
            LlamaCppAdapter(self.fake.url, bearer_token="short")

    def test_runtime_timeout_must_be_positive_and_finite(self):
        for timeout in (0, -1, float("inf"), float("nan"), True):
            with self.subTest(timeout=timeout):
                with self.assertRaises(ValueError):
                    LlamaCppAdapter("http://127.0.0.1:8081", timeout=timeout)

    def test_oversized_runtime_response_is_rejected_before_json_parsing(self):
        self.fake.routes["/props"] = (200, {"payload": "x" * MAX_RESPONSE_BYTES})
        with self.assertRaisesRegex(ProviderResponseError, "size limit"):
            asyncio.run(self.gateway().capabilities())

    def test_context_limit_drops_oldest_complete_turns(self):
        class SmallContextAdapter:
            def __init__(self):
                self.received = None

            async def capabilities(self):
                return {"context_length": 10}

            async def count_tokens(self, messages):
                return sum(len(item["content"]) for item in messages)

            async def generate(self, request):
                self.received = request["messages"]
                return {"content": "ok", "model": "m"}

            async def health(self):
                return {"status": "ready"}

        adapter = SmallContextAdapter()
        gateway = ModelGateway(adapter, GatewayConfig(default_model="m", max_output_tokens=2))
        messages = [
            {"role": "system", "content": "s"},
            {"role": "user", "content": "old"},
            {"role": "assistant", "content": "ans"},
            {"role": "user", "content": "new"},
        ]
        context = RequestContext("r", "c", "o", {"max_tokens": 2})
        result = asyncio.run(gateway.generate(context, messages))
        self.assertEqual(result.content, "ok")
        self.assertEqual(
            [(item["role"], item["content"]) for item in adapter.received],
            [("system", "s"), ("user", "new")],
        )

    def test_input_limit_blocks_generation(self):
        with self.assertRaises(ContextLengthExceededError):
            self.generate(self.gateway(max_input_tokens=5))
        self.assertNotIn("/v1/chat/completions", self.fake.calls)

    def test_context_limit_includes_output(self):
        with self.assertRaises(ContextLengthExceededError):
            self.generate(self.gateway(), max_tokens=91)

    def test_uncountable_input_fails_closed(self):
        del self.fake.routes["/tokenize"]
        with self.assertRaises(ProviderResponseError):
            self.generate(self.gateway(max_input_tokens=50))

    def test_timeout_sends_only_one_generation(self):
        self.fake.delay = 0.6
        with self.assertRaises(ProviderTimeoutError):
            self.generate(self.gateway(request_timeout_seconds=0.3, max_retries=3))
        self.assertEqual(self.fake.calls.count("/v1/chat/completions"), 1)

    def test_unavailable_is_not_blindly_retried(self):
        self.fake.routes["/v1/chat/completions"] = (503, {})
        with self.assertRaises(ProviderUnavailableError):
            self.generate(self.gateway(max_retries=3))
        self.assertEqual(self.fake.calls.count("/v1/chat/completions"), 1)

    def test_context_error_and_null_content(self):
        self.fake.routes["/v1/chat/completions"] = (
            400, {"error": {"type": "exceed_context_size_error"}})
        with self.assertRaises(ContextLengthExceededError):
            self.generate(self.gateway())
        self.fake.routes["/v1/chat/completions"] = (
            200, {"choices": [{"message": {"content": None}}]})
        with self.assertRaises(ProviderResponseError):
            self.generate(self.gateway())

    def test_readiness_states(self):
        gateway = self.gateway()
        status = lambda: asyncio.run(gateway.readiness())["status"]
        self.assertEqual(status(), "ready")
        self.fake.routes["/v1/models"] = (200, {"data": [{"id": "other"}]})
        self.assertEqual(status(), "error")
        self.fake.routes["/health"] = (503, {"error": {"message": "Loading model"}})
        self.assertEqual(status(), "loading")
        down = ModelGateway(LlamaCppAdapter("http://127.0.0.1:1"), self.config)
        self.assertEqual(asyncio.run(down.readiness())["status"], "unavailable")

    def test_unsupported_discovery_and_unknown_capabilities(self):
        del self.fake.routes["/v1/models"]
        del self.fake.routes["/props"]
        gateway = self.gateway()
        self.assertFalse(asyncio.run(gateway.models())["supported"])
        self.assertIsNone(asyncio.run(gateway.capabilities())["context_length"])

    def serve(self, **kwargs):
        gateway = self.gateway(**kwargs)
        server = create_server(gateway, self.config, "t", "o", port=0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.base = f"http://127.0.0.1:{server.server_port}"

    def call(self, path, body=None, token="t"):
        request = Request(
            self.base + path,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {token}"},
        )
        try:
            with urlopen(request, timeout=10) as response:
                return response.status, json.load(response)
        except HTTPError as exc:
            return exc.code, json.load(exc)

    def test_api(self):
        self.serve()
        self.assertEqual(self.call("/health/ready")[0], 200)
        self.assertEqual(self.call("/v1/models")[1]["data"][0]["id"], "m")
        body = {"model": "m", "messages": MESSAGES, "max_tokens": 5}
        status, result = self.call("/v1/chat/completions", body)
        self.assertEqual((status, result["usage"]), (200, None))
        for changed, code in (
            ({"stream": True}, "invalid_request"),
            ({"temperature": 3}, "invalid_request"),
            ({"messages": [{"role": "tool", "content": "not allowed"}]}, "invalid_request"),
            ({"messages": [{"role": "developer", "content": "not allowed"}]}, "invalid_request"),
            ({"extra": 1}, "invalid_request"),
            ({"model": "x"}, "model_not_found"),
        ):
            error = self.call("/v1/chat/completions", {**body, **changed})[1]
            self.assertEqual(error["error"]["code"], code)
        self.assertEqual(self.call("/v1/models", token="bad")[0], 401)

    def test_telemetry_endpoint_is_authenticated_and_reports_unknown_quota(self):
        self.serve()
        status, data = self.call("/v1/telemetry")
        self.assertEqual(status, 200)
        self.assertEqual(data["kaggle_quota"]["status"], "unknown")
        self.assertIsNone(data["kaggle_quota"]["remaining"])
        self.assertIsNone(data["kaggle_session"]["uptime_seconds"])
        self.assertEqual(self.call("/v1/telemetry", token="bad")[0], 401)

    def test_api_timeout_returns_promptly(self):
        self.fake.delay = 3
        self.serve(request_timeout_seconds=0.3)
        started = time.monotonic()
        status, _ = self.call(
            "/v1/chat/completions", {"model": "m", "messages": MESSAGES,
                                     "max_tokens": 5})
        self.assertEqual(status, 504)
        self.assertLess(time.monotonic() - started, 2)


if __name__ == "__main__":
    unittest.main()
