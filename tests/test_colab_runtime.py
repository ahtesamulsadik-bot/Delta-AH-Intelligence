"""Focused tests for the Colab-local inference bootstrap."""
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from scripts.colab_runtime import ColabDeltaRuntime, resolve_model, resolve_server


class ColabModelValidationTests(unittest.TestCase):
    def test_validates_gguf_header_and_checksum(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "model.gguf"
            data = b"GGUF" + b"test-model-data"
            path.write_bytes(data)
            resolved, digest = resolve_model(str(path), hashlib.sha256(data).hexdigest())
            self.assertEqual(resolved, path.resolve())
            self.assertEqual(digest, hashlib.sha256(data).hexdigest())

    def test_rejects_checksum_mismatch(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "model.gguf"
            path.write_bytes(b"GGUFtest")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                resolve_model(str(path), "0" * 64)

    def test_rejects_non_gguf_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "model.gguf"
            path.write_bytes(b"NOPEtest")
            with self.assertRaisesRegex(ValueError, "GGUF"):
                resolve_model(str(path), hashlib.sha256(b"NOPEtest").hexdigest())

    def test_rejects_symlink(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target = root / "target.gguf"
            link = root / "model.gguf"
            target.write_bytes(b"GGUFtest")
            try:
                link.symlink_to(target)
            except (OSError, NotImplementedError):
                self.skipTest("Symlinks are unavailable on this platform.")
            with self.assertRaises(ValueError):
                resolve_model(str(link), hashlib.sha256(b"GGUFtest").hexdigest())

    def test_resolves_executable_binary(self):
        with tempfile.TemporaryDirectory() as folder:
            binary = Path(folder) / "llama-server"
            binary.write_text("#!/bin/sh\\nexit 0\\n", encoding="utf-8")
            binary.chmod(0o755)
            self.assertEqual(resolve_server(str(binary)), str(binary.resolve()))


class ColabRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        root = Path(self.folder.name)
        self.model = root / "model.gguf"
        self.model_data = b"GGUF" + b"colab-test-model"
        self.model.write_bytes(self.model_data)
        self.binary = root / "llama-server"
        self.binary.write_text("#!/bin/sh\\nexit 0\\n", encoding="utf-8")
        self.binary.chmod(0o755)
        self.runtime = ColabDeltaRuntime(
            model_path=str(self.model),
            expected_model_sha256=hashlib.sha256(self.model_data).hexdigest(),
            gateway_token="t" * 48,
            llama_server_bin=str(self.binary),
            work_dir=root / "runtime",
        )

    def tearDown(self):
        self.runtime.stop()
        self.folder.cleanup()

    def test_requires_strong_gateway_token(self):
        with self.assertRaises(ValueError):
            ColabDeltaRuntime(
                model_path=str(self.model),
                expected_model_sha256=hashlib.sha256(self.model_data).hexdigest(),
                gateway_token="short",
                llama_server_bin=str(self.binary),
            )

    @patch("scripts.colab_runtime._ensure_loopback_port_free")
    @patch.object(ColabDeltaRuntime, "_wait_ready")
    @patch("scripts.colab_runtime.subprocess.Popen")
    def test_starts_only_loopback_processes(self, popen, wait_ready, port_check):
        processes = [MagicMock(), MagicMock()]
        for process in processes:
            process.poll.return_value = None
        popen.side_effect = processes
        wait_ready.return_value = {"status": "ready"}
        result = self.runtime.start()
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["network_scope"], "loopback_only")
        self.assertEqual(result["public_ingress"], "not_configured")
        commands = [call.args[0] for call in popen.call_args_list]
        self.assertIn("127.0.0.1", commands[0])
        self.assertEqual(len(commands), 2)
        self.assertEqual(port_check.call_count, 2)
        gateway_env = popen.call_args_list[1].kwargs["env"]
        self.assertEqual(gateway_env["DELTA_GATEWAY_TOKEN"], "t" * 48)

    @patch("scripts.colab_runtime._ensure_loopback_port_free")
    @patch.object(ColabDeltaRuntime, "_wait_ready", side_effect=TimeoutError("timeout"))
    @patch("scripts.colab_runtime.subprocess.Popen")
    def test_start_failure_stops_started_process(self, popen, wait_ready, port_check):
        process = MagicMock()
        process.poll.return_value = None
        popen.return_value = process
        with self.assertRaises(TimeoutError):
            self.runtime.start()
        process.terminate.assert_called_once()

    @patch("scripts.colab_runtime._request")
    def test_smoke_test_requires_expected_inference_marker(self, request):
        self.runtime.gateway_process = MagicMock()
        self.runtime.gateway_process.poll.return_value = None
        request.return_value = {"choices": [{"message": {"content": "DELTA_RUNTIME_READY"}}]}
        result = self.runtime.smoke_test()
        self.assertEqual(result["status"], "inference_verified")
        self.assertEqual(result["response_marker"], "DELTA_RUNTIME_READY")
        self.assertEqual(result["public_ingress"], "not_configured")

    @patch("scripts.colab_runtime._request")
    def test_smoke_test_rejects_unexpected_response(self, request):
        self.runtime.gateway_process = MagicMock()
        self.runtime.gateway_process.poll.return_value = None
        request.return_value = {"choices": [{"message": {"content": "different output"}}]}
        with self.assertRaises(RuntimeError):
            self.runtime.smoke_test()

    def test_stop_is_safe_when_never_started(self):
        self.runtime.stop()
        self.assertIsNone(self.runtime.gateway_process)
        self.assertIsNone(self.runtime.llama_process)


if __name__ == "__main__":
    unittest.main()
