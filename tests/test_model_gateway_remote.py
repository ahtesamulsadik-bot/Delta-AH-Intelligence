import unittest
from types import SimpleNamespace

from core.model_gateway.remote import configure_remote_gateway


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
        self.assertEqual(self.runtime.gateway._adapter.bearer_token, "x" * 48)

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

    def test_rejects_credentials_in_endpoint(self):
        with self.assertRaises(ValueError):
            configure_remote_gateway(
                self.runtime, endpoint="https://user:secret@gateway.example.test",
                model="delta-qwen", token="x" * 48,
            )
        self.assertFalse(self.runtime.model_gateway_configured)


if __name__ == "__main__":
    unittest.main()
