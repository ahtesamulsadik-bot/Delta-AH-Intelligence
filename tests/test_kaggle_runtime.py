import hashlib
import json
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.kaggle_runtime import (
    KaggleDeltaRuntime,
    _ensure_loopback_port_free,
    _positive_int,
    resolve_model,
    resolve_server,
)


ROOT = Path(__file__).resolve().parents[1]


class KaggleRuntimeBootstrapTests(unittest.TestCase):
    def test_integer_limits_reject_bool_and_out_of_range(self):
        self.assertEqual(_positive_int("4096", "context_size", maximum=32768), 4096)
        for value in (True, 0, -1, 32769, "1.5"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    _positive_int(value, "context_size", maximum=32768)

    def test_model_requires_gguf_header_and_matching_checksum(self):
        with tempfile.TemporaryDirectory() as folder:
            valid = Path(folder) / "model.gguf"
            valid.write_bytes(b"GGUF" + bytes(8))
            digest = hashlib.sha256(valid.read_bytes()).hexdigest()
            self.assertEqual(resolve_model(str(valid), digest), (valid.resolve(), digest))
            with self.assertRaises(ValueError):
                resolve_model(str(valid), "0" * 64)
            with self.assertRaises(ValueError):
                resolve_model(str(valid), "bad-checksum")
            with self.assertRaises(ValueError):
                resolve_model(str(Path(folder)), digest)
            invalid = Path(folder) / "invalid.gguf"
            invalid.write_bytes(b"not a GGUF file")
            with self.assertRaises(ValueError):
                resolve_model(
                    str(invalid), hashlib.sha256(invalid.read_bytes()).hexdigest()
                )
            link = Path(folder) / "linked.gguf"
            try:
                link.symlink_to(valid)
            except (OSError, NotImplementedError):
                self.skipTest("Symlink creation is unavailable on this runner.")
            with self.assertRaises(ValueError):
                resolve_model(str(link), digest)

    def test_server_binary_path_and_missing_command(self):
        self.assertEqual(
            resolve_server(sys.executable), str(Path(sys.executable).resolve())
        )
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

    def test_token_is_required_and_never_part_of_model_name(self):
        with tempfile.TemporaryDirectory() as folder:
            model = Path(folder) / "model.gguf"
            model.write_bytes(b"GGUF" + bytes(8))
            digest = hashlib.sha256(model.read_bytes()).hexdigest()
            with self.assertRaises(ValueError):
                KaggleDeltaRuntime(
                    model_path=str(model), expected_model_sha256=digest,
                    gateway_token="short", llama_server_bin=sys.executable,
                )
            runtime = KaggleDeltaRuntime(
                model_path=str(model), expected_model_sha256=digest,
                gateway_token="x" * 48, llama_server_bin=sys.executable,
            )
            self.assertNotIn("x" * 48, runtime.model_name)
            self.assertEqual(runtime.model_name, "model.gguf")
            self.assertEqual(runtime.model_sha256, digest)

    def test_kaggle_notebook_is_valid_and_uses_secret_store(self):
        notebook = json.loads(
            (ROOT / "infrastructure" / "kaggle" / "delta_runtime.ipynb").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(notebook.get("nbformat"), 4)
        source = "\n".join(
            "".join(cell.get("source", [])) for cell in notebook.get("cells", [])
        )
        self.assertIn("UserSecretsClient", source)
        self.assertIn("DELTA_GATEWAY_TOKEN", source)
        self.assertIn("DELTA_MODEL_SHA256", source)
        self.assertIn("runtime.smoke_test()", source)
        bootstrap = (ROOT / "scripts" / "kaggle_runtime.py").read_text(encoding="utf-8")
        self.assertIn('"--alias", self.model_name', bootstrap)
        self.assertIn("loopback_only", source)
        self.assertNotIn("inference_verified", source)


if __name__ == "__main__":
    unittest.main()
