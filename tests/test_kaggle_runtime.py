import os
import tempfile
import unittest
import socket
from pathlib import Path
from unittest.mock import patch

from scripts.kaggle_runtime import (
    _positive_int, resolve_model, resolve_server, KaggleDeltaRuntime, _ensure_loopback_port_free,
)


class KaggleRuntimeBootstrapTests(unittest.TestCase):
    def test_integer_limits_reject_bool_and_out_of_range(self):
        self.assertEqual(_positive_int("4096", "context_size", maximum=32768), 4096)
        for value in (True, 0, -1, 32769, "1.5"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    _positive_int(value, "context_size", maximum=32768)

    def test_model_must_be_regular_gguf(self):
        with tempfile.TemporaryDirectory() as folder:
            valid = Path(folder) / "model.gguf"
            valid.write_bytes(b"GGUF" + b"\\x00" * 8)
            self.assertEqual(resolve_model(str(valid)), valid.resolve())
            with self.assertRaises(ValueError):
                resolve_model(str(Path(folder)))
            invalid = Path(folder) / "invalid.gguf"
            invalid.write_bytes(b"not a GGUF file")
            with self.assertRaises(ValueError):
                resolve_model(str(invalid))
            link = Path(folder) / "linked.gguf"
            try:
                link.symlink_to(valid)
            except (OSError, NotImplementedError):
                self.skipTest("Symlink creation is unavailable on this runner.")
            with self.assertRaises(ValueError):
                resolve_model(str(link))

    def test_server_binary_path_and_missing_command(self):
        import sys
        self.assertEqual(resolve_server(sys.executable), str(Path(sys.executable).resolve()))
        with patch("scripts.kaggle_runtime.shutil.which", return_value=None):
            with self.assertRaises(FileNotFoundError):
                resolve_server(None)

    def test_loopback_port_preflight_rejects_existing_listener(self):
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        self.addCleanup(listener.close)
        with self.assertRaises(RuntimeError):
            _ensure_loopback_port_free(listener.getsockname()[1])

    def test_token_is_required_and_never_part_of_command(self):
        import sys
        with tempfile.TemporaryDirectory() as folder:
            model = Path(folder) / "model.gguf"
            model.write_bytes(b"GGUF" + b"\\x00" * 8)
            with self.assertRaises(ValueError):
                KaggleDeltaRuntime(model_path=str(model), gateway_token="short",
                                   llama_server_bin=sys.executable)
            runtime = KaggleDeltaRuntime(
                model_path=str(model), gateway_token="x" * 48,
                llama_server_bin=sys.executable,
            )
            self.assertNotIn("x" * 48, runtime.model_name)
            self.assertEqual(runtime.model_name, "model.gguf")

