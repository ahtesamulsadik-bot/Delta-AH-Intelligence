import hashlib
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts.colab_preflight import GIB, inspect_runtime, verify_model


class ColabPreflightTests(unittest.TestCase):
    def test_runtime_report_is_observational(self):
        with tempfile.TemporaryDirectory() as folder:
            usage = SimpleNamespace(total=100 * GIB, used=20 * GIB, free=80 * GIB)
            with patch("scripts.colab_preflight.shutil.disk_usage", return_value=usage), \
                 patch("scripts.colab_preflight._available_memory_bytes", return_value=8 * GIB), \
                 patch("scripts.colab_preflight._gpu_devices", return_value=[]):
                result = inspect_runtime(folder)
        self.assertEqual(result["disk_free_bytes"], 80 * GIB)
        self.assertEqual(result["memory_available_bytes"], 8 * GIB)
        self.assertFalse(result["gpu_available"])
        self.assertEqual(result["model_load_test"], "not_run")
        self.assertEqual(result["network_ingress"], "not_configured")

    def test_model_checksum_and_header_are_verified(self):
        with tempfile.TemporaryDirectory() as folder:
            model = Path(folder) / "qwen.gguf"
            payload = b"GGUF" + b"test-model-payload"
            model.write_bytes(payload)
            digest = hashlib.sha256(payload).hexdigest()
            usage = SimpleNamespace(total=100 * GIB, used=0, free=80 * GIB)
            with patch("scripts.colab_preflight.shutil.disk_usage", return_value=usage), \
                 patch("scripts.colab_preflight._available_memory_bytes", return_value=8 * GIB), \
                 patch("scripts.colab_preflight._gpu_devices", return_value=[]):
                result = verify_model(str(model), digest, destination=folder)
        self.assertEqual(result["status"], "model_file_verified")
        self.assertEqual(result["model_sha256"], digest)
        self.assertEqual(result["inference_status"], "not_tested")
        self.assertEqual(result["transfer_status"], "not_started")

    def test_rejects_checksum_mismatch_and_invalid_header(self):
        with tempfile.TemporaryDirectory() as folder:
            model = Path(folder) / "qwen.gguf"
            model.write_bytes(b"GGUF" + b"payload")
            with self.assertRaisesRegex(ValueError, "does not match"):
                verify_model(str(model), "0" * 64, destination=folder)
            model.write_bytes(b"not-gguf")
            digest = hashlib.sha256(model.read_bytes()).hexdigest()
            with self.assertRaisesRegex(ValueError, "GGUF header"):
                verify_model(str(model), digest, destination=folder)

    def test_rejects_symlinked_model(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target = root / "real.gguf"
            target.write_bytes(b"GGUF" + b"payload")
            link = root / "linked.gguf"
            try:
                link.symlink_to(target)
            except (OSError, NotImplementedError):
                self.skipTest("Symlinks unavailable.")
            digest = hashlib.sha256(target.read_bytes()).hexdigest()
            with self.assertRaisesRegex(ValueError, "non-symlink"):
                verify_model(str(link), digest, destination=folder)

    def test_reports_capacity_without_claiming_transfer(self):
        with tempfile.TemporaryDirectory() as folder:
            model = Path(folder) / "qwen.gguf"
            payload = b"GGUF" + b"payload"
            model.write_bytes(payload)
            digest = hashlib.sha256(payload).hexdigest()
            usage = SimpleNamespace(total=100, used=99, free=1)
            with patch("scripts.colab_preflight.shutil.disk_usage", return_value=usage), \
                 patch("scripts.colab_preflight._available_memory_bytes", return_value=None), \
                 patch("scripts.colab_preflight._gpu_devices", return_value=[]):
                result = verify_model(str(model), digest, destination=folder,
                                      reserve_bytes=2 * GIB)
        self.assertFalse(result["additional_copy_fits"])
        self.assertEqual(result["transfer_status"], "not_started")


if __name__ == "__main__":
    unittest.main()
