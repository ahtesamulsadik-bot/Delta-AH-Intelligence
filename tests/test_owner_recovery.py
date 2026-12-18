import json
import tempfile
import unittest
from pathlib import Path

from core.memory.auth import (
    OwnerAuthenticator, OwnerAuthenticationError, _derive,
)


PASSWORD = "owner password for Delta 2026"
NEW_PASSWORD = "rotated owner password 2026"


class OwnerRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "owner.auth"
        self.auth = OwnerAuthenticator("owner_delta", self.path)

    def tearDown(self):
        self.temp.cleanup()

    def test_recovery_code_unlocks_same_data_key_after_password_rotation(self):
        recovery = self.auth.initialize(PASSWORD)
        first = self.auth.authenticate(PASSWORD)
        encrypted = first.sealer().seal(b"existing encrypted profile data")
        first.revoke()

        self.assertIsNone(self.auth.change_password(PASSWORD, NEW_PASSWORD))
        second = self.auth.authenticate(NEW_PASSWORD)
        self.assertEqual(second.sealer().open(encrypted), b"existing encrypted profile data")
        second.revoke()

        self.auth.recover_password(recovery, "recovered owner password 2026")
        third = self.auth.authenticate("recovered owner password 2026")
        self.assertEqual(third.sealer().open(encrypted), b"existing encrypted profile data")
        third.revoke()

    def test_wrong_recovery_code_does_not_change_owner_password(self):
        self.auth.initialize(PASSWORD)
        with self.assertRaises(OwnerAuthenticationError):
            self.auth.recover_password("wrong recovery code that is long enough", NEW_PASSWORD)
        session = self.auth.authenticate(PASSWORD)
        session.revoke()

    def test_legacy_v1_credentials_can_rotate_without_reencrypting_data(self):
        salt = b"1" * 16
        verifier, old_key = _derive(PASSWORD, salt)
        self.path.write_text(json.dumps({
            "version": 1, "owner_id": "owner_delta", "kdf": "scrypt",
            "n": 1 << 15, "r": 8, "p": 1,
            "salt": salt.hex(), "verifier": verifier.hex(),
        }), encoding="utf-8")
        old = self.auth.authenticate(PASSWORD)
        encrypted = old.sealer().seal(b"legacy data")
        old.revoke()
        recovery = self.auth.change_password(PASSWORD, NEW_PASSWORD)
        self.assertIsInstance(recovery, str)
        new = self.auth.authenticate(NEW_PASSWORD)
        self.assertEqual(new.sealer().open(encrypted), b"legacy data")
        new.revoke()
        self.auth.recover_password(recovery, "recovered legacy password 2026")
        final = self.auth.authenticate("recovered legacy password 2026")
        self.assertEqual(final.sealer().open(encrypted), b"legacy data")
        final.revoke()


if __name__ == "__main__":
    unittest.main()
