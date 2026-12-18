import hashlib
import os
import tempfile
import unittest
from pathlib import Path

from core.documents import DocumentWorkspace, DocumentWorkspaceError


class DocumentWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.workspace = DocumentWorkspace(self.root / "workspace", max_file_bytes=4096)

    def tearDown(self):
        self.temp.cleanup()

    def test_workspace_root_symlink_is_rejected(self):
        real = self.root / "real-root"
        real.mkdir()
        link = self.root / "linked-root"
        try:
            link.symlink_to(real, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlinks unavailable")
        with self.assertRaises(DocumentWorkspaceError):
            DocumentWorkspace(link)

    def test_write_read_and_metadata(self):
        result = self.workspace.write_text("notes/hello.txt", "Delta")
        self.assertEqual(result["path"], "notes/hello.txt")
        self.assertEqual(result["size"], 5)
        self.assertEqual(result["sha256"], hashlib.sha256(b"Delta").hexdigest())
        self.assertEqual(self.workspace.read_text("notes/hello.txt"), "Delta")

    def test_update_requires_matching_confirmed_hash(self):
        self.workspace.write_text("notes/update.txt", "original")
        original_hash = hashlib.sha256(b"original").hexdigest()
        result = self.workspace.update_text(
            "notes/update.txt", "updated", expected_sha256=original_hash)
        self.assertTrue(result["updated"])
        self.assertEqual(self.workspace.read_text("notes/update.txt"), "updated")
        with self.assertRaises(DocumentWorkspaceError):
            self.workspace.update_text(
                "notes/update.txt", "stale overwrite", expected_sha256=original_hash)
        self.assertEqual(self.workspace.read_text("notes/update.txt"), "updated")

    def test_create_refuses_overwrite_without_explicit_flag(self):
        self.workspace.write_text("notes.txt", "first")
        with self.assertRaises(DocumentWorkspaceError):
            self.workspace.write_text("notes.txt", "second")
        self.assertEqual(self.workspace.read_text("notes.txt"), "first")
        self.workspace.write_text("notes.txt", "second", allow_overwrite=True)
        self.assertEqual(self.workspace.read_text("notes.txt"), "second")

    def test_path_validation_rejects_traversal_absolute_and_windows_drive(self):
        for path in ("../secret.txt", "a/../../secret", "/etc/passwd",
                     "C:/Windows/win.ini", r"..\\secret.txt",
                     "notes.txt:private-stream", ""):
            with self.subTest(path=path):
                with self.assertRaises(DocumentWorkspaceError):
                    self.workspace.read_text(path)

    def test_windows_reserved_device_names_are_rejected(self):
        if os.name != "nt":
            self.skipTest("Windows device names are platform-specific")
        for path in ("NUL", "NUL.txt", "CON.log", "COM1.data", "LPT9.txt",
                     "trailing-dot.", "trailing-space "):
            with self.subTest(path=path):
                with self.assertRaises(DocumentWorkspaceError):
                    self.workspace.read_text(path)

    def test_protected_paths_are_never_accessible_or_listed(self):
        for path in (".git/config", ".env", ".env.production", "data/private.db",
                     "credentials/key.txt", "node_modules/pkg/index.js"):
            with self.assertRaises(DocumentWorkspaceError):
                self.workspace.write_text(path, "blocked")
        (self.workspace.root / ".git").mkdir()
        (self.workspace.root / ".git" / "config").write_text("secret")
        self.assertEqual(self.workspace.list(), [])

    def test_symlink_escape_is_rejected(self):
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "secret.txt").write_text("secret")
        link = self.workspace.root / "escape"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable in this environment")
        with self.assertRaises(DocumentWorkspaceError):
            self.workspace.read_text("escape/secret.txt")
        self.assertEqual(self.workspace.list(), [])

    def test_non_regular_files_are_rejected(self):
        directory = self.workspace.root / "folder"
        directory.mkdir()
        with self.assertRaises(DocumentWorkspaceError):
            self.workspace.read_bytes("folder")

    def test_size_limits_apply_to_reads_and_writes(self):
        with self.assertRaises(DocumentWorkspaceError):
            self.workspace.write_text("large.txt", "x" * 4097)
        (self.workspace.root / "large.txt").write_bytes(b"x" * 4097)
        with self.assertRaises(DocumentWorkspaceError):
            self.workspace.read_bytes("large.txt")

    def test_list_is_sorted_and_bounded(self):
        self.workspace.write_text("z.txt", "z")
        self.workspace.write_text("a.txt", "a")
        self.assertEqual([item["path"] for item in self.workspace.list()],
                         ["a.txt", "z.txt"])
        tiny = DocumentWorkspace(self.root / "tiny", max_list_items=1)
        tiny.write_text("a.txt", "a")
        tiny.write_text("b.txt", "b")
        with self.assertRaises(DocumentWorkspaceError):
            tiny.list()

    def test_duplicate_preview_is_read_only_and_deterministic(self):
        self.workspace.write_text("z-copy.txt", "same bytes")
        self.workspace.write_text("a-original.txt", "same bytes")
        self.workspace.write_text("unique.txt", "different")
        before = {p.name: p.read_bytes() for p in self.workspace.root.iterdir() if p.is_file()}
        first = self.workspace.duplicate_preview()
        second = self.workspace.duplicate_preview()
        self.assertTrue(first["read_only"])
        self.assertEqual(first, second)
        self.assertEqual(len(first["groups"]), 1)
        group = first["groups"][0]
        self.assertEqual(group["paths"], ["a-original.txt", "z-copy.txt"])
        self.assertEqual(group["suggested_keep"], "a-original.txt")
        self.assertFalse(group["deletion_required"])
        after = {p.name: p.read_bytes() for p in self.workspace.root.iterdir() if p.is_file()}
        self.assertEqual(before, after)

    def test_move_organizes_file_without_overwriting(self):
        self.workspace.write_text("inbox/report.txt", "report content")
        result = self.workspace.move("inbox/report.txt", "archive/2026/report.txt")
        self.assertTrue(result["moved"])
        self.assertFalse((self.workspace.root / "inbox" / "report.txt").exists())
        self.assertEqual(self.workspace.read_text("archive/2026/report.txt"), "report content")
        self.workspace.write_text("inbox/other.txt", "other")
        with self.assertRaises(DocumentWorkspaceError):
            self.workspace.move("inbox/other.txt", "archive/2026/report.txt")
        self.assertEqual(self.workspace.read_text("inbox/other.txt"), "other")

    def test_duplicate_preview_skips_files_above_per_file_scan_budget(self):
        self.workspace.write_text("small-a.txt", "same")
        self.workspace.write_text("small-b.txt", "same")
        (self.workspace.root / "large.bin").write_bytes(b"x" * 4097)
        preview = self.workspace.duplicate_preview()
        self.assertEqual(len(preview["groups"]), 1)
        self.assertEqual(preview["files_scanned"], 2)

    def test_duplicate_scan_limit_is_enforced(self):
        self.workspace.write_text("a.txt", "a")
        self.workspace.write_text("b.txt", "b")
        with self.assertRaises(DocumentWorkspaceError):
            self.workspace.duplicate_preview(max_files=1)


if __name__ == "__main__":
    unittest.main()
