import json
import tempfile
import unittest
from pathlib import Path

from scripts.release_manifest import (
    MANIFEST_NAME,
    create_manifest,
    verify_manifest,
    write_manifest,
)


class ReleaseManifestTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "Delta"
        self.root.mkdir()
        (self.root / "Delta.exe").write_bytes(b"delta-test-binary")
        (self.root / "config.json").write_text('{"mode":"test"}', encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def test_manifest_is_deterministic_and_verifies_all_package_files(self):
        first = create_manifest(
            self.root, version="1.0.0", commit_sha="a" * 40
        )
        second = create_manifest(
            self.root, version="1.0.0", commit_sha="a" * 40
        )
        self.assertEqual(first, second)
        path = write_manifest(
            self.root, version="1.0.0", commit_sha="a" * 40
        )
        self.assertEqual(path.name, MANIFEST_NAME)
        result = verify_manifest(self.root)
        self.assertEqual(result["file_count"], 2)
        self.assertTrue(result["verified"])

    def test_manifest_detects_modified_package_file(self):
        write_manifest(self.root, version="1.0.0", commit_sha="b" * 40)
        (self.root / "Delta.exe").write_bytes(b"modified")
        with self.assertRaisesRegex(ValueError, "inventory|integrity"):
            verify_manifest(self.root)

    def test_manifest_detects_unlisted_file(self):
        write_manifest(self.root, version="1.0.0", commit_sha="c" * 40)
        (self.root / "extra.dll").write_bytes(b"unexpected")
        with self.assertRaisesRegex(ValueError, "inventory"):
            verify_manifest(self.root)

    def test_manifest_rejects_invalid_commit_and_release_state(self):
        with self.assertRaises(ValueError):
            create_manifest(self.root, version="1.0.0", commit_sha="not-a-commit")
        manifest = create_manifest(
            self.root, version="1.0.0", commit_sha="d" * 40
        )
        manifest["release_status"] = "released"
        with self.assertRaises(ValueError):
            verify_manifest(self.root, manifest)
        manifest["release_status"] = "not_released"
        manifest["commit_sha"] = "invalid"
        with self.assertRaisesRegex(ValueError, "metadata"):
            verify_manifest(self.root, manifest)

    def test_manifest_rejects_duplicate_and_traversal_paths(self):
        manifest = create_manifest(
            self.root, version="1.0.0", commit_sha="e" * 40
        )
        manifest["files"].append(dict(manifest["files"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            verify_manifest(self.root, manifest)
        manifest["files"].pop()
        manifest["files"][0]["path"] = "../outside"
        with self.assertRaisesRegex(ValueError, "unsafe"):
            verify_manifest(self.root, manifest)
        manifest["files"][0]["path"] = "nested/./file"
        with self.assertRaisesRegex(ValueError, "unsafe"):
            verify_manifest(self.root, manifest)


if __name__ == "__main__":
    unittest.main()
