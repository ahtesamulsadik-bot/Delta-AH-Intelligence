import hashlib
import tempfile
import unittest
from pathlib import Path

from core.backup.secondary import (
    SecondaryBackupError, create_secondary_backup, verify_secondary_backup,
)


class SecondaryBackupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.primary = self.root / "primary.delta"
        self.primary.write_bytes(b"already-encrypted-delta-package")
        self.digest = hashlib.sha256(self.primary.read_bytes()).hexdigest()
        self.secondary = self.root / "secondary" / "copy.delta"

    def tearDown(self):
        self.temp.cleanup()

    def test_secondary_copy_is_atomic_and_readback_verified(self):
        result = create_secondary_backup(
            self.primary, self.secondary, expected_sha256=self.digest
        )
        self.assertTrue(result["verified"])
        self.assertEqual(self.secondary.read_bytes(), self.primary.read_bytes())
        self.assertEqual(
            verify_secondary_backup(self.secondary, expected_sha256=self.digest)["sha256"],
            self.digest,
        )

    def test_existing_secondary_is_never_overwritten(self):
        self.secondary.parent.mkdir(parents=True)
        self.secondary.write_bytes(b"existing")
        with self.assertRaises(SecondaryBackupError):
            create_secondary_backup(self.primary, self.secondary)
        self.assertEqual(self.secondary.read_bytes(), b"existing")

    def test_source_checksum_mismatch_is_rejected(self):
        with self.assertRaises(SecondaryBackupError):
            create_secondary_backup(self.primary, self.secondary, expected_sha256="0" * 64)
        self.assertFalse(self.secondary.exists())

    def test_secondary_tampering_is_detected(self):
        create_secondary_backup(self.primary, self.secondary)
        self.secondary.write_bytes(b"tampered")
        with self.assertRaises(SecondaryBackupError):
            verify_secondary_backup(self.secondary, expected_sha256=self.digest)


if __name__ == "__main__":
    unittest.main()
