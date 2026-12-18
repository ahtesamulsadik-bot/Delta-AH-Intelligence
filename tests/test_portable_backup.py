import unittest

from core.backup.portable import BackupError, build_backup, open_backup


OWNER = "owner_delta"
PASSWORD = "backup password for Delta 2026"


def sample_record():
    return {
        "memory_id": "mem_portable_001",
        "owner_id": OWNER,
        "category": "long_term_personal",
        "content": "আমি চা পছন্দ করি",
        "created_at": "2026-12-18T10:00:00Z",
        "updated_at": "2026-12-18T10:00:00Z",
        "source": "owner_approved",
        "version": 1,
        "status": "active",
        "sensitivity": "private",
    }


class PortableBackupTests(unittest.TestCase):
    def setUp(self):
        self.package, self.summary = build_backup(
            OWNER, ([sample_record()], {}, []),
            {
                "schema": 1,
                "conversation_id": "conversation-1",
                "messages": [
                    {"role": "user", "text": "Please remember that I like tea."},
                    {"role": "user", "text": "password=DoNotStoreThis123"},
                ],
            },
            PASSWORD, "2026-12-18T10:30:00Z",
        )

    def test_backup_is_encrypted_and_journal_secrets_are_redacted(self):
        self.assertNotIn("আমি চা পছন্দ করি".encode("utf-8"), self.package)
        self.assertNotIn(b"DoNotStoreThis123", self.package)
        self.assertEqual(self.summary["records"], 1)
        self.assertEqual(self.summary["redacted_messages"], 1)
        opened = open_backup(self.package, PASSWORD, OWNER)
        self.assertEqual(opened.records[0]["content"], "আমি চা পছন্দ করি")
        self.assertEqual(opened.journal["messages"][1]["text"],
                         "[redacted: possible credential]")

    def test_wrong_password_is_rejected(self):
        with self.assertRaises(BackupError):
            open_backup(self.package, "incorrect backup password 2026", OWNER)

    def test_wrong_owner_is_rejected(self):
        with self.assertRaises(BackupError):
            open_backup(self.package, PASSWORD, "another_owner")

    def test_authenticated_ciphertext_tampering_is_rejected(self):
        damaged = bytearray(self.package)
        damaged[-1] ^= 1
        with self.assertRaises(BackupError):
            open_backup(bytes(damaged), PASSWORD, OWNER)

    def test_invalid_password_and_unsupported_package_are_rejected(self):
        with self.assertRaises(BackupError):
            build_backup(OWNER, ([sample_record()], {}, []), None, "short", "2026-12-18T10:30:00Z")
        with self.assertRaises(BackupError):
            open_backup(b"DAG1not-a-portable-backup", PASSWORD, OWNER)


if __name__ == "__main__":
    unittest.main()
