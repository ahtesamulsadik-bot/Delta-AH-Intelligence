import tempfile
import unittest
from pathlib import Path

from core.backup.api import BackupApi
from core.memory.auth import OwnerAuthenticator


OWNER_PASSWORD = "owner password for Delta 2026"
BACKUP_PASSWORD = "separate backup password 2026"


class _Store:
    owner_id = "owner_delta"

    def __init__(self):
        self.state = ([{"memory_id": "m1"}], {}, [])

    def snapshot_state(self):
        return self.state

    def restore_state(self, records, history, audit):
        self.state = (records, history, audit)


class _Service:
    def __init__(self):
        self.store = _Store()
        self.events = []

    def check_access(self, access):
        access.require_owner("backup")

    def audit(self, operation, count):
        self.events.append((operation, count))

    @staticmethod
    def now():
        return "2026-12-18T12:00:00Z"


class _Runtime:
    def __init__(self, root):
        self.authenticator = OwnerAuthenticator("owner_delta", root / "owner.auth")
        self.authenticator.initialize(OWNER_PASSWORD)
        self.session = self.authenticator.authenticate(OWNER_PASSWORD)
        self.memory_service = _Service()


def _profile():
    return {
        "memory": [{"owner_id": "owner_delta", "kind": "record",
                    "data": {"memory_id": "m1", "owner_id": "owner_delta"}}],
        "documents": [], "agents": [], "tasks": [], "proposals": [],
        "vault": [], "chat": {"messages": []},
    }


class FullProfileBackupApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.runtime = _Runtime(Path(self.temp.name))
        self.profile = _profile()
        self.restored = None
        self.api = BackupApi(
            self.runtime,
            profile_provider=lambda journal: {
                **self.profile,
                "chat": {"messages": [], "android_journal": journal},
            },
            profile_restorer=lambda value: setattr(self, "restored", value),
        )

    def tearDown(self):
        self.runtime.session.revoke()
        self.temp.cleanup()

    def test_create_preview_and_owner_approved_restore(self):
        status, created = self.api.handle(
            "/api/v1/profile-backup/create",
            {"backup_password": BACKUP_PASSWORD,
             "journal": {"schema": 1, "conversation_id": "c1", "messages": []}},
        )
        self.assertEqual(status, 200)
        self.assertIn("package", created)
        import base64
        encoded = base64.b64encode(base64.b64decode(created["package"])).decode("ascii")
        status, preview = self.api.handle(
            "/api/v1/profile-backup/preview",
            {"backup_password": BACKUP_PASSWORD, "package": encoded},
        )
        self.assertEqual(status, 200)
        self.assertEqual(preview["manifest"]["counts"]["documents"], 0)
        self.assertIsNotNone(preview["journal"])
        status, denied = self.api.handle(
            "/api/v1/profile-backup/restore",
            {"restore_token": preview["restore_token"], "owner_approved": False},
        )
        self.assertEqual(status, 400)
        self.assertIsNone(self.restored)
        status, restored = self.api.handle(
            "/api/v1/profile-backup/restore",
            {"restore_token": preview["restore_token"], "owner_approved": True},
        )
        self.assertEqual(status, 200)
        self.assertTrue(restored["restored"])
        self.assertIsNotNone(self.restored)

    def test_preview_is_bound_to_session_and_one_use(self):
        status, created = self.api.handle(
            "/api/v1/profile-backup/create", {"backup_password": BACKUP_PASSWORD}
        )
        self.assertEqual(status, 200)
        import base64
        status, preview = self.api.handle(
            "/api/v1/profile-backup/preview",
            {"backup_password": BACKUP_PASSWORD, "package": created["package"]},
        )
        self.assertEqual(status, 200)
        status, _ = self.api.handle(
            "/api/v1/profile-backup/restore",
            {"restore_token": preview["restore_token"], "owner_approved": True},
        )
        self.assertEqual(status, 200)
        status, _ = self.api.handle(
            "/api/v1/profile-backup/restore",
            {"restore_token": preview["restore_token"], "owner_approved": True},
        )
        self.assertEqual(status, 400)

    def test_backup_password_must_differ_from_owner_password(self):
        status, payload = self.api.handle(
            "/api/v1/profile-backup/create",
            {"backup_password": OWNER_PASSWORD},
        )
        self.assertEqual(status, 400)
        self.assertIn("differ", payload["error"])


if __name__ == "__main__":
    unittest.main()
