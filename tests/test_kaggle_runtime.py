import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.kaggle_runtime import (
    _positive_int, resolve_model, resolve_server, KaggleDeltaRuntime,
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
            valid.write_bytes(b"gguf")
            self.assertEqual(resolve_model(str(valid)), valid.resolve())
            with self.assertRaises(ValueError):
                resolve_model(str(Path(folder)))
            link = Path(folder) / "linked.gguf"
            try:
                link.symlink_to(valid)
            except (OSError, NotImplementedError):
                self.skipTest("Symlink creation is unavailable on this runner.")
            with self.assertRaises(ValueError):
                resolve_model(str(link))

    def test_server_binary_must_be_executable(self):
        with tempfile.TemporaryDirectory() as folder:
            binary = Path(folder) / "llama-server"
            binary.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            binary.chmod(0o700)
            self.assertEqual(resolve_server(str(binary)), str(binary.resolve()))
            binary.chmod(0o600)
            with patch("scripts.kaggle_runtime.shutil.which", return_value=None):
                with self.assertRaises(FileNotFoundError):
                    resolve_server(None)

    def test_token_is_required_and_never_part_of_command(self):
        with tempfile.TemporaryDirectory() as folder:
            model = Path(folder) / "model.gguf"
            model.write_bytes(b"gguf")
            binary = Path(folder) / "llama-server"
            binary.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            binary.chmod(0o700)
            with self.assertRaises(ValueError):
                KaggleDeltaRuntime(model_path=str(model), gateway_token="short",
                                   llama_server_bin=str(binary))
            runtime = KaggleDeltaRuntime(
                model_path=str(model), gateway_token="x" * 48,
                llama_server_bin=str(binary),
            )
            self.assertNotIn("x" * 48, runtime.model_name)
            self.assertEqual(runtime.model_name, "model.gguf")


if __name__ == "__main__":
    unittest.main()
