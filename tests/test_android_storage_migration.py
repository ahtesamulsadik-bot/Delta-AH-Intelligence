import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from delta_android_bootstrap import _migrate_legacy_data


class AndroidStorageMigrationTests(unittest.TestCase):
    def test_copies_and_verifies_legacy_files_without_deleting_sources(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "internal" / "delta-data"
            target = root / "sd" / "delta-data"
            (source / "workspace" / "data").mkdir(parents=True)
            (source / "owner.credential").write_bytes(b"owner-hash")
            (source / "workspace" / "data" / "document-library.enc").write_bytes(b"encrypted-index")

            _migrate_legacy_data(str(source), target)

            self.assertEqual((target / "owner.credential").read_bytes(), b"owner-hash")
            self.assertEqual(
                (target / "workspace" / "data" / "document-library.enc").read_bytes(),
                b"encrypted-index",
            )
            self.assertEqual((source / "owner.credential").read_bytes(), b"owner-hash")
            self.assertTrue((source / "workspace" / "data" / "document-library.enc").exists())

    def test_plaintext_workspace_is_preserved_but_not_copied(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "internal"
            target = root / "sd"
            (source / "workspace").mkdir(parents=True)
            (source / "workspace" / "private.txt").write_text("sensitive document")
            (source / "owner.credential").write_bytes(b"owner-hash")
            _migrate_legacy_data(str(source), target)
            self.assertTrue((source / "workspace" / "private.txt").exists())
            self.assertFalse((target / "workspace" / "private.txt").exists())
            self.assertTrue((target / "owner.credential").exists())

    def test_repeat_migration_is_idempotent_for_identical_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "internal"
            target = root / "sd"
            source.mkdir()
            target.mkdir()
            (source / "memory.enc").write_bytes(b"same-encrypted-data")
            (target / "memory.enc").write_bytes(b"same-encrypted-data")
            _migrate_legacy_data(str(source), target)
            self.assertEqual((source / "memory.enc").read_bytes(), (target / "memory.enc").read_bytes())

    def test_conflicting_target_fails_without_overwriting_either_copy(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "internal"
            target = root / "sd"
            source.mkdir()
            target.mkdir()
            (source / "memory.enc").write_bytes(b"source-data")
            (target / "memory.enc").write_bytes(b"different-data")
            with self.assertRaisesRegex(RuntimeError, "conflicts"):
                _migrate_legacy_data(str(source), target)
            self.assertEqual((source / "memory.enc").read_bytes(), b"source-data")
            self.assertEqual((target / "memory.enc").read_bytes(), b"different-data")

    def test_free_space_preflight_stops_before_copying(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "internal"
            target = root / "sd"
            source.mkdir()
            (source / "memory.enc").write_bytes(b"encrypted-state")
            with patch("delta_android_bootstrap.shutil.disk_usage", return_value=SimpleNamespace(free=1024)):
                with self.assertRaisesRegex(RuntimeError, "enough verified free space"):
                    _migrate_legacy_data(str(source), target)
            self.assertFalse((target / "memory.enc").exists())
            self.assertEqual((source / "memory.enc").read_bytes(), b"encrypted-state")

    def test_model_artifacts_are_not_auto_migrated(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "internal"
            target = root / "sd"
            source.mkdir()
            (source / "model.gguf").write_bytes(b"model")
            with self.assertRaisesRegex(RuntimeError, "capacity verification"):
                _migrate_legacy_data(str(source), target)
            self.assertFalse(target.exists())

    def test_symlinks_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "internal"
            target = root / "sd"
            source.mkdir()
            (source / "actual.txt").write_text("safe")
            try:
                (source / "linked.txt").symlink_to(source / "actual.txt")
            except (OSError, NotImplementedError):
                self.skipTest("Symlinks are unavailable on this platform.")
            with self.assertRaisesRegex(RuntimeError, "symbolic link"):
                _migrate_legacy_data(str(source), target)


if __name__ == "__main__":
    unittest.main()