import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.file_security import private_path_is_secure

from core.memory import (
    AESGCMSealer, EncryptedFileMemoryStore, MemoryAccess, MemoryPermissionError,
    MemoryQuery, MemoryService, MemoryStore, OwnerAuthenticationError, OwnerAuthenticator,
    export_memory, preview_import, apply_import,
)


class SecurityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.auth = OwnerAuthenticator("owner_delta", self.root / "owner.auth")
        self.auth.initialize("correct horse battery staple 2026")
        self.session = self.auth.authenticate("correct horse battery staple 2026")

    def tearDown(self):
        self.session.revoke()
        self.temp.cleanup()

    def test_wrong_password_rejected(self):
        with self.assertRaises(OwnerAuthenticationError):
            self.auth.authenticate("incorrect password 2026")

    def test_authentication_required_by_default(self):
        service = MemoryService(EncryptedFileMemoryStore(
            "owner_delta", self.root / "memory.enc", self.session.sealer()
        ))
        with self.assertRaises(MemoryPermissionError):
            service.search(MemoryAccess.owner("owner_delta"), MemoryQuery())
        self.assertEqual(service.search(self.session.owner_access(), MemoryQuery()), [])

    def test_expired_or_revoked_session_rejected(self):
        access = self.session.owner_access()
        self.session.revoke()
        service = MemoryService(EncryptedFileMemoryStore(
            "owner_delta", self.root / "memory.enc", self.auth.authenticate(
                "correct horse battery staple 2026").sealer()
        ))
        with self.assertRaises(MemoryPermissionError):
            service.search(access, MemoryQuery())

    def test_aes_gcm_detects_tampering_and_wrong_key(self):
        key = os.urandom(32)
        sealer = AESGCMSealer(key)
        sealed = sealer.seal(b"private memory")
        self.assertEqual(sealer.open(sealed), b"private memory")
        with self.assertRaises(ValueError):
            sealer.open(sealed[:-1] + bytes([sealed[-1] ^ 1]))
        with self.assertRaises(ValueError):
            AESGCMSealer(os.urandom(32)).open(sealed)

    def test_encrypted_store_persists_and_reloads(self):
        path = self.root / "memory.enc"
        store = EncryptedFileMemoryStore("owner_delta", path, self.session.sealer())
        service = MemoryService(store)
        service.capture(self.session.owner_access(), category="knowledge",
                        content="Bangla memory test", source="owner_explicit",
                        sensitivity="normal")
        raw = path.read_bytes()
        self.assertNotIn(b"Bangla memory test", raw)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        reopened = EncryptedFileMemoryStore("owner_delta", path, self.session.sealer())
        self.assertEqual(reopened.all()[0]["content"], "Bangla memory test")

    def test_wrong_key_or_owner_cannot_open_store(self):
        path = self.root / "memory.enc"
        EncryptedFileMemoryStore("owner_delta", path, self.session.sealer()).put_many([])
        other = self.auth.authenticate("correct horse battery staple 2026")
        wrong_key = AESGCMSealer(os.urandom(32))
        with self.assertRaises(RuntimeError):
            EncryptedFileMemoryStore("owner_delta", path, wrong_key)
        with self.assertRaises(RuntimeError):
            EncryptedFileMemoryStore("another_owner", path, other.sealer())


    def test_production_export_import_uses_authenticated_encryption(self):
        source = MemoryService(MemoryStore("owner_delta"))
        access = self.session.owner_access()
        source.capture(access, category="knowledge", content="encrypted export fact",
                       source="owner_explicit", sensitivity="normal")
        sealer = self.session.sealer()
        package = export_memory(source, access, sealer)
        self.assertNotIn(b"encrypted export fact", package)
        target = MemoryService(MemoryStore("owner_delta"))
        plan = preview_import(target, access, package, sealer)
        self.assertEqual(len(plan.new), 1)
        self.assertEqual(apply_import(target, access, plan, owner_approved=True), 1)
        self.assertEqual(target.store.all()[0]["content"], "encrypted export fact")

    def test_persistent_store_rejects_test_sealer(self):
        class Fake:
            algorithm = "test-only-xor"
            def seal(self, value): return value
            def open(self, value): return value
        with self.assertRaises(ValueError):
            EncryptedFileMemoryStore("owner_delta", self.root / "bad", Fake())


if __name__ == "__main__":
    unittest.main()
