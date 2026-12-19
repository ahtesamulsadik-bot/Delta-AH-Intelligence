import tempfile
import unittest
from pathlib import Path

from core.documents.encrypted_workspace import EncryptedDocumentWorkspace
from core.documents.workspace import DocumentWorkspaceError
from core.memory.crypto import AESGCMSealer


class EncryptedDocumentWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "workspace"
        self.root.mkdir()
        self.sealer = AESGCMSealer(b"\x31" * 32)

    def tearDown(self):
        self.temp.cleanup()

    def test_legacy_plaintext_is_encrypted_in_place_and_readable(self):
        legacy = self.root / "notes.txt"
        legacy.write_text("private Delta notes", encoding="utf-8")
        workspace = EncryptedDocumentWorkspace(self.root, sealer=self.sealer)
        stored = legacy.read_bytes()
        self.assertTrue(stored.startswith(b"DAG1"))
        self.assertNotIn(b"private Delta notes", stored)
        self.assertEqual(workspace.read_text("notes.txt"), "private Delta notes")

    def test_new_writes_and_updates_are_encrypted_at_rest(self):
        workspace = EncryptedDocumentWorkspace(self.root, sealer=self.sealer)
        workspace.write_text("report.md", "private report")
        target = self.root / "report.md"
        self.assertTrue(target.read_bytes().startswith(b"DAG1"))
        self.assertNotIn(b"private report", target.read_bytes())
        import hashlib
        digest = hashlib.sha256(b"private report").hexdigest()
        workspace.update_text("report.md", "updated report", expected_sha256=digest)
        self.assertEqual(workspace.read_text("report.md"), "updated report")
        self.assertNotIn(b"updated report", target.read_bytes())


    def test_duplicate_preview_compares_plaintext_after_encryption(self):
        workspace = EncryptedDocumentWorkspace(self.root, sealer=self.sealer)
        workspace.write_text("first/notes.txt", "same private content")
        workspace.write_text("second/notes.txt", "same private content")
        preview = workspace.duplicate_preview()
        self.assertTrue(preview["read_only"])
        self.assertEqual(len(preview["groups"]), 1)
        self.assertEqual(
            preview["groups"][0]["paths"],
            ["first/notes.txt", "second/notes.txt"],
        )
        self.assertEqual(preview["groups"][0]["size"], len("same private content"))

    def test_corrupt_ciphertext_fails_closed(self):
        workspace = EncryptedDocumentWorkspace(self.root, sealer=self.sealer)
        target = self.root / "bad.txt"
        target.write_bytes(b"DAG1" + b"broken ciphertext")
        with self.assertRaises(DocumentWorkspaceError):
            EncryptedDocumentWorkspace(self.root, sealer=self.sealer)

    def test_unauthenticated_workspace_is_not_read_as_plaintext(self):
        workspace = EncryptedDocumentWorkspace(self.root, sealer=self.sealer)
        target = self.root / "plain.txt"
        target.write_text("plain", encoding="utf-8")
        # Bypass the encrypted API to model an externally introduced plaintext file.
        with self.assertRaises(DocumentWorkspaceError):
            workspace.read_text("plain.txt")


if __name__ == "__main__":
    unittest.main()
