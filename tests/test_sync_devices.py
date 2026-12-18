import tempfile
import unittest
from pathlib import Path

from core.memory.auth import OwnerAuthenticator
from core.sync.devices import SyncDeviceError, SyncDeviceRegistry


class SyncDeviceRegistryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        auth = OwnerAuthenticator("owner_delta", self.root / "owner.auth")
        auth.initialize("correct horse battery staple 2026")
        self.session = auth.authenticate("correct horse battery staple 2026")
        self.path = self.root / "devices.enc"
        self.registry = SyncDeviceRegistry(
            self.path, owner_id="owner_delta", sealer=self.session.sealer("sync")
        )

    def tearDown(self):
        self.session.revoke()
        self.temp.cleanup()

    def test_registry_is_encrypted_and_device_identity_survives_restart(self):
        device_id = self.registry.local_device_id
        self.assertNotIn(device_id.encode(), self.path.read_bytes())
        reopened = SyncDeviceRegistry(
            self.path, owner_id="owner_delta", sealer=self.session.sealer("sync")
        )
        self.assertEqual(reopened.local_device_id, device_id)

    def test_pairing_pins_certificate_and_scopes(self):
        fingerprint = "a" * 64
        self.registry.register_paired_peer(
            device_id="device_peer_001", certificate_sha256=fingerprint,
            scopes=["memory", "documents"],
        )
        self.assertTrue(self.registry.is_authorized(
            device_id="device_peer_001", certificate_sha256=fingerprint,
            scope="memory",
        ))
        self.assertFalse(self.registry.is_authorized(
            device_id="device_peer_001", certificate_sha256="b" * 64,
            scope="memory",
        ))
        self.assertFalse(self.registry.is_authorized(
            device_id="device_peer_001", certificate_sha256=fingerprint,
            scope="agents",
        ))

    def test_duplicate_pairing_and_self_pairing_are_rejected(self):
        fingerprint = "c" * 64
        with self.assertRaises(SyncDeviceError):
            self.registry.register_paired_peer(
                device_id=self.registry.local_device_id,
                certificate_sha256=fingerprint, scopes=["memory"],
            )
        self.registry.register_paired_peer(
            device_id="device_peer_002", certificate_sha256=fingerprint,
            scopes=["memory"],
        )
        with self.assertRaises(SyncDeviceError):
            self.registry.register_paired_peer(
                device_id="device_peer_002", certificate_sha256=fingerprint,
                scopes=["memory"],
            )

    def test_revoked_peer_cannot_authorize_and_can_be_repaired(self):
        fingerprint = "d" * 64
        self.registry.register_paired_peer(
            device_id="device_peer_003", certificate_sha256=fingerprint,
            scopes=["memory"],
        )
        self.registry.revoke_peer("device_peer_003")
        self.assertFalse(self.registry.is_authorized(
            device_id="device_peer_003", certificate_sha256=fingerprint,
            scope="memory",
        ))
        self.registry.register_paired_peer(
            device_id="device_peer_003", certificate_sha256="e" * 64,
            scopes=["memory"],
        )
        self.assertTrue(self.registry.is_authorized(
            device_id="device_peer_003", certificate_sha256="e" * 64,
            scope="memory",
        ))

    def test_invalid_fingerprint_and_unapproved_scope_are_rejected(self):
        with self.assertRaises(SyncDeviceError):
            self.registry.register_paired_peer(
                device_id="device_peer_004", certificate_sha256="not-a-fingerprint",
                scopes=["memory"],
            )
        with self.assertRaises(SyncDeviceError):
            self.registry.register_paired_peer(
                device_id="device_peer_004", certificate_sha256="f" * 64,
                scopes=["memory", "vault"],
            )

    def test_persistence_failure_does_not_change_registry(self):
        before = self.registry.list_peers(include_revoked=True)
        original = self.registry._persist
        self.registry._persist = lambda _state: (_ for _ in ()).throw(RuntimeError("disk full"))
        with self.assertRaises(RuntimeError):
            self.registry.register_paired_peer(
                device_id="device_peer_005", certificate_sha256="1" * 64,
                scopes=["memory"],
            )
        self.registry._persist = original
        self.assertEqual(self.registry.list_peers(include_revoked=True), before)


if __name__ == "__main__":
    unittest.main()
