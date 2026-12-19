import asyncio
import json
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from core.model_gateway.remote import (
    RemoteDeltaGatewayAdapter, _RejectRedirects, _open_without_redirects,
    configure_remote_gateway,
)


class RemoteGatewayConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.runtime = SimpleNamespace(gateway=None, model_gateway_configured=False)

    def test_valid_https_configuration_installs_authenticated_adapter(self):
        result = configure_remote_gateway(
            self.runtime, endpoint="https://gateway.example.test",
            model="delta-qwen", token="x" * 48,
        )
        self.assertEqual(result, {"configured": True, "model": "delta-qwen"})
        self.assertTrue(self.runtime.model_gateway_configured)
        self.assertEqual(self.runtime.gateway._config.default_model, "delta-qwen")
        self.assertEqual(self.runtime.gateway._adapter.token, "x" * 48)

    def test_rejects_http_and_invalid_credentials_without_mutating_runtime(self):
        for endpoint, token in (("http://gateway.example.test", "x" * 48),
                                ("https://gateway.example.test", "short")):
            with self.subTest(endpoint=endpoint):
                with self.assertRaises(ValueError):
                    configure_remote_gateway(
                        self.runtime, endpoint=endpoint, model="delta-qwen", token=token
                    )
                self.assertIsNone(self.runtime.gateway)
                self.assertFalse(self.runtime.model_gateway_configured)

    def test_remote_adapter_uses_delta_gateway_contract_and_scopes_auth_header(self):
        token = "z" * 48
        requests = []

        def fake_urlopen(request, timeout):
            requests.append(request)
            path = request.full_url.rsplit("/", 1)[-1]
            if path == "ready":
                body = {"status": "ready"}
            elif path == "models":
                body = {"data": [{"id": "delta-qwen", "context_length": 8192}]}
            else:
                body = {"id": "r1", "model": "delta-qwen", "choices": [
                    {"message": {"role": "assistant", "content": "hello"}, "finish_reason": "stop"}
                ], "usage": None}
            response = MagicMock()
            response.status = 200
            response.__enter__.return_value = response
            response.read.return_value = json.dumps(body).encode("utf-8")
            return response

        adapter = RemoteDeltaGatewayAdapter(
            "https://gateway.example.test", token, "delta-qwen"
        )
        with patch("core.model_gateway.remote._open_without_redirects", side_effect=fake_urlopen):
            self.assertEqual(asyncio.run(adapter.health())["status"], "ready")
            self.assertEqual(asyncio.run(adapter.list_models())[0]["id"], "delta-qwen")
            result = asyncio.run(adapter.generate({
                "model": "delta-qwen", "messages": [{"role": "user", "content": "hi"}],
                "generation_options": {"temperature": 0.2},
                "max_output_tokens": 20, "timeout_seconds": 30,
            }))
        self.assertEqual(result["content"], "hello")
        self.assertEqual([r.full_url.rsplit("/", 1)[-1] for r in requests],
                         ["ready", "models", "completions"])
        self.assertIsNone(requests[0].get_header("Authorization"))
        self.assertTrue(all(r.get_header("Authorization") == "Bearer " + token
                            for r in requests[1:]))

    def test_redirect_handler_rejects_redirect_targets(self):
        from urllib.request import Request

        handler = _RejectRedirects()
        request = Request("https://gateway.example.test/v1/models")
        self.assertIsNone(handler.redirect_request(
            request, None, 302, "Found", {"Location": "https://other.example.test/"},
            "https://other.example.test/"
        ))

    def test_open_without_redirects_does_not_forward_bearer_token(self):
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from threading import Thread
        from urllib.error import HTTPError

        target_hits = []

        class TargetHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                target_hits.append(self.headers.get("Authorization"))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"data": []}')

            def log_message(self, *args):
                pass

        target = HTTPServer(("127.0.0.1", 0), TargetHandler)

        class RedirectHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(302)
                self.send_header(
                    "Location", f"http://127.0.0.1:{target.server_port}/capture"
                )
                self.end_headers()

            def log_message(self, *args):
                pass

        redirect = HTTPServer(("127.0.0.1", 0), RedirectHandler)
        target_thread = Thread(target=target.serve_forever, daemon=True)
        redirect_thread = Thread(target=redirect.serve_forever, daemon=True)
        target_thread.start()
        redirect_thread.start()
        try:
            from urllib.request import Request
            request = Request(
                f"http://127.0.0.1:{redirect.server_port}/v1/models",
                headers={"Authorization": "Bearer " + "s" * 48},
            )
            with self.assertRaises(HTTPError) as caught:
                with _open_without_redirects(request, timeout=3):
                    pass
            self.assertEqual(caught.exception.code, 302)
            self.assertEqual(target_hits, [])
        finally:
            redirect.shutdown()
            target.shutdown()
            redirect.server_close()
            target.server_close()

    def test_rejects_credentials_in_endpoint(self):
        with self.assertRaises(ValueError):
            configure_remote_gateway(
                self.runtime, endpoint="https://user:secret@gateway.example.test",
                model="delta-qwen", token="x" * 48,
            )
        self.assertFalse(self.runtime.model_gateway_configured)


if __name__ == "__main__":
    unittest.main()
