import tempfile
import unittest
from pathlib import Path

from core.memory import OwnerAuthenticator, OwnerAuthenticationError


class SessionBoundSealerTests(unittest.TestCase):
    def test_existing_sealer_stops_working_after_revoke(self):
        with tempfile.TemporaryDirectory() as directory:
            auth = OwnerAuthenticator("owner_delta", Path(directory) / "owner.auth")
            auth.initialize("correct horse battery staple 2026")
            session = auth.authenticate("correct horse battery staple 2026")
            sealer = session.sealer()
            encrypted = sealer.seal(b"private memory")
            self.assertEqual(sealer.open(encrypted), b"private memory")
            session.revoke()
            with self.assertRaises(OwnerAuthenticationError):
                sealer.seal(b"after logout")
            with self.assertRaises(OwnerAuthenticationError):
                sealer.open(encrypted)

    def test_session_key_is_not_public_attribute(self):
        with tempfile.TemporaryDirectory() as directory:
            auth = OwnerAuthenticator("owner_delta", Path(directory) / "owner.auth")
            auth.initialize("correct horse battery staple 2026")
            session = auth.authenticate("correct horse battery staple 2026")
            self.assertFalse(hasattr(session, "encryption_key"))
            session.revoke()


if __name__ == "__main__":
    unittest.main()
