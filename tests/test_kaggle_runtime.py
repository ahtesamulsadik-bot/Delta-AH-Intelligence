import hashlib
import json
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.kaggle_llama_build import DEFAULT_LLAMA_CPP_COMMIT, ensure_llama_server
from scripts.kaggle_runtime import (
    KaggleDeltaRuntime,
    _ensure_loopback_port_free,
    _positive_int,
    resolve_model,
    resolve_server,
    _parse_gpu_offload,
    _gpu_placement_report,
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

    def test_gpu_offload_log_and_dual_gpu_memory_delta_are_required(self):
        offload = _parse_gpu_offload(
            "llm_load_tensors: offloaded 61/61 layers to GPU"
        )
        self.assertEqual(offload, {"layers_offloaded": 61, "layers_total": 61})
        verified = _gpu_placement_report(
            offload, [(0, 100), (1, 120)], [(0, 9000), (1, 8500)]
        )
        self.assertEqual(verified["status"], "verified")
        self.assertEqual(verified["active_gpu_count"], 2)

        not_verified = _gpu_placement_report(
            None, [(0, 100), (1, 120)], [(0, 9000), (1, 120)]
        )
        self.assertEqual(not_verified["status"], "not_verified")
        self.assertEqual(not_verified["active_gpu_count"], 1)

    def test_kaggle_llama_builder_uses_owner_provided_executable(self):
        self.assertEqual(len(DEFAULT_LLAMA_CPP_COMMIT), 40)
        resolved, metadata = ensure_llama_server(binary=sys.executable)
        self.assertEqual(resolved, str(Path(sys.executable).resolve()))
        self.assertEqual(metadata["source"], "owner-provided")

    def test_kaggle_llama_builder_rejects_unpinned_revision(self):
        with self.assertRaises(ValueError):
            ensure_llama_server(commit="not-a-commit")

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
        self.assertIn("0d003f6662faee786ed5da3e31b29c978de5ae5d275c8794c606a7f3c01aa8f5", source)
        self.assertIn("/tmp/Delta/models", source)
        self.assertIn("SECRET_CLIENT.get_secret('DELTA_MODEL_SHA256')", source)
        self.assertIn("runtime.smoke_test()", source)
        self.assertIn("ensure_llama_server", source)
        self.assertIn("git clone", source)
        self.assertIn("Delta-AH-Intelligence.git", source)
        bootstrap = (ROOT / "scripts" / "kaggle_runtime.py").read_text(encoding="utf-8")
        self.assertIn('"--alias", self.model_name', bootstrap)
        self.assertIn("loopback_only", source)
        builder = (ROOT / "scripts" / "kaggle_llama_build.py").read_text(encoding="utf-8")
        self.assertIn("-DGGML_CUDA=ON", builder)
        self.assertIn("DEFAULT_LLAMA_CPP_COMMIT", builder)
        self.assertNotIn("inference_verified", source)


if __name__ == "__main__":
    unittest.main()
