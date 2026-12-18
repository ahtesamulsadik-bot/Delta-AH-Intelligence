import unittest

from core.backup.full_profile import (
    BackupError, build_profile_backup, open_profile_backup,
)


OWNER = "owner_delta"
PASSWORD = "different backup password 2026"


def profile():
    return {
        "memory": [{"owner_id": OWNER, "memory_id": "m1", "content": "private memory"}],
        "documents": [{"source_id": "d1", "title": "private doc", "text": "document secret"}],
        "agents": [{"owner_id": OWNER, "agent_id": "a1", "instructions": "private agent"}],
        "tasks": [{"owner_id": OWNER, "task_id": "t1", "title": "task"}],
        "proposals": [{"owner_id": OWNER, "proposal_id": "p1", "summary": "proposal"}],
        "vault": [{"name": "github", "username": "owner", "secret": "vault-secret"}],
        "chat": {"conversation_id": "c1", "messages": [{"conversation_id": "c1", "role": "user", "content": "hello"}]},
    }


class FullProfileBackupTests(unittest.TestCase):
    def setUp(self):
        self.package, self.manifest = build_profile_backup(
            OWNER, profile(), PASSWORD, "2026-12-18T12:00:00Z"
        )

    def test_all_sections_round_trip_and_are_encrypted(self):
        opened = open_profile_backup(self.package, PASSWORD, OWNER)
        self.assertEqual(opened["profile"], profile())
        for secret in (b"private memory", b"document secret", b"private agent", b"vault-secret"):
            self.assertNotIn(secret, self.package)
        self.assertEqual(opened["manifest"]["counts"]["documents"], 1)

    def test_wrong_password_and_wrong_owner_fail_closed(self):
        with self.assertRaises(BackupError):
            open_profile_backup(self.package, "incorrect backup password 2026", OWNER)
        with self.assertRaises(BackupError):
            open_profile_backup(self.package, PASSWORD, "other_owner")

    def test_tampering_and_truncation_fail_closed(self):
        damaged = bytearray(self.package)
        damaged[-1] ^= 1
        with self.assertRaises(BackupError):
            open_profile_backup(bytes(damaged), PASSWORD, OWNER)
        with self.assertRaises(BackupError):
            open_profile_backup(self.package[:40], PASSWORD, OWNER)

    def test_owner_mismatch_inside_section_is_rejected(self):
        invalid = profile()
        invalid["agents"][0]["owner_id"] = "other_owner"
        with self.assertRaises(BackupError):
            build_profile_backup(OWNER, invalid, PASSWORD, "2026-12-18T12:00:00Z")


if __name__ == "__main__":
    unittest.main()
