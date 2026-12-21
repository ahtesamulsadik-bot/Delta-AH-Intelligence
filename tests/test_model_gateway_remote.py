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


    def test_remote_gateway_credentials_are_encrypted_and_restored_after_login(self):
        import tempfile
        from pathlib import Path
        from core.model_gateway import GatewayConfig, ModelGateway
        from core.model_gateway.llama_cpp_adapter import LlamaCppAdapter
        from core.runtime import DeltaRuntime

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            default_gateway = ModelGateway(
                LlamaCppAdapter("http://127.0.0.1:8081"),
                GatewayConfig("qwen3-30b-a3b-q4_k_m"),
            )
            runtime = DeltaRuntime(
                gateway=default_gateway,
                owner_id="owner_gateway_vault",
                credential_path=root / "owner.auth",
                memory_path=root / "memory.enc",
                identity=SimpleNamespace(),
            )
            password = "gateway vault owner password 2026"
            runtime.initialize_owner(password)
            runtime.authenticate(password)
            configure_remote_gateway(
                runtime,
                endpoint="https://delta-gateway.example.test",
                model="delta-qwen3",
                token="v" * 48,
            )
            saved = runtime.vault.get("delta_model_gateway")
            self.assertEqual(saved["secret"], "v" * 48)
            self.assertEqual(saved["username"], "delta-qwen3")
            self.assertEqual(saved["notes"], "https://delta-gateway.example.test")

            runtime.logout()
            self.assertIs(runtime.gateway, default_gateway)
            self.assertFalse(runtime.model_gateway_configured)
            self.assertIsNone(runtime.vault)

            runtime.authenticate(password)
            self.assertTrue(runtime.model_gateway_configured)
            self.assertEqual(runtime.gateway._adapter.token, "v" * 48)
            self.assertEqual(runtime.gateway._config.default_model, "delta-qwen3")
            runtime.logout()

    def test_missing_saved_gateway_credential_keeps_remote_gateway_disabled(self):
        import tempfile
        from pathlib import Path
        from core.model_gateway import GatewayConfig, ModelGateway
        from core.model_gateway.llama_cpp_adapter import LlamaCppAdapter
        from core.runtime import DeltaRuntime

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            default_gateway = ModelGateway(
                LlamaCppAdapter("http://127.0.0.1:8081"),
                GatewayConfig("qwen3-30b-a3b-q4_k_m"),
            )
            runtime = DeltaRuntime(
                gateway=default_gateway,
                owner_id="owner_gateway_empty",
                credential_path=root / "owner.auth",
                memory_path=root / "memory.enc",
                identity=SimpleNamespace(),
            )
            password = "gateway vault owner password 2026"
            runtime.initialize_owner(password)
            runtime.authenticate(password)
            self.assertFalse(runtime.model_gateway_configured)
            self.assertIs(runtime.gateway, default_gateway)
            runtime.logout()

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

    def test_private_lan_llama_server_configuration_uses_bearer_auth(self):
        from core.model_gateway.llama_cpp_adapter import LlamaCppAdapter

        result = configure_remote_gateway(
            self.runtime, endpoint="http://192.168.0.101:8080",
            model="smollm2-360m-q2_k.gguf", token="l" * 48,
        )
        self.assertEqual(result["model"], "smollm2-360m-q2_k.gguf")
        self.assertIsInstance(self.runtime.gateway._adapter, LlamaCppAdapter)
        self.assertEqual(self.runtime.gateway._adapter.base_url, "http://192.168.0.101:8080")
        self.assertEqual(self.runtime.gateway._adapter.bearer_token, "l" * 48)

    def test_private_lan_configuration_auto_discovers_model_when_id_is_blank(self):
        from unittest.mock import AsyncMock
        with patch(
            "core.model_gateway.llama_cpp_adapter.LlamaCppAdapter.list_models",
            new=AsyncMock(return_value=[{"id": "smollm2-360m-q2_k.gguf"}]),
        ):
            result = configure_remote_gateway(
                self.runtime, endpoint="http://192.168.0.101:8080",
                model="", token="a" * 48,
            )
        self.assertEqual(result["model"], "smollm2-360m-q2_k.gguf")
        self.assertEqual(
            self.runtime.gateway._config.default_model,
            "smollm2-360m-q2_k.gguf",
        )

    def test_private_lan_http_requires_token_and_public_http_is_rejected(self):
        from core.model_gateway.llama_cpp_adapter import LlamaCppAdapter

        with self.assertRaisesRegex(ValueError, "bearer token"):
            LlamaCppAdapter("http://192.168.0.101:8080")
        for endpoint in ("http://model.example.test:8080", "http://8.8.8.8:8080"):
            with self.subTest(endpoint=endpoint):
                with self.assertRaisesRegex(ValueError, "private IPv4 LAN"):
                    LlamaCppAdapter(endpoint, bearer_token="l" * 48)

    def test_rejects_credentials_in_endpoint(self):
        with self.assertRaises(ValueError):
            configure_remote_gateway(
                self.runtime, endpoint="https://user:secret@gateway.example.test",
                model="delta-qwen", token="x" * 48,
            )
        self.assertFalse(self.runtime.model_gateway_configured)


if __name__ == "__main__":
    unittest.main()
