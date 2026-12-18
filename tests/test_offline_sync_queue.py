import tempfile
import unittest
from pathlib import Path

from core.memory.auth import OwnerAuthenticator
from core.sync.queue import OfflineChangeQueue, SyncQueueError


class OfflineChangeQueueTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        auth = OwnerAuthenticator("owner_delta", self.root / "owner.auth")
        auth.initialize("correct horse battery staple 2026")
        self.session = auth.authenticate("correct horse battery staple 2026")
        self.path = self.root / "offline-queue.enc"
        self.queue = OfflineChangeQueue(
            self.path, owner_id="owner_delta", sealer=self.session.sealer("sync")
        )

    def tearDown(self):
        self.session.revoke()
        self.temp.cleanup()

    def test_queue_is_encrypted_and_recovers_after_restart(self):
        change = self.queue.enqueue(
            entity_type="memory", entity_id="mem_1", operation="upsert",
            base_version=2, payload={"fact": "private offline update"},
        )
        self.assertNotIn(b"private offline update", self.path.read_bytes())
        reopened = OfflineChangeQueue(
            self.path, owner_id="owner_delta", sealer=self.session.sealer("sync")
        )
        self.assertEqual(reopened.list_changes()[0]["change_id"], change["change_id"])

    def test_new_entity_with_no_remote_version_is_ready(self):
        change = self.queue.enqueue(
            entity_type="memory", entity_id="mem_new", operation="upsert",
            base_version=0, payload={"fact": "new"},
        )
        result = self.queue.reconcile(change["change_id"], remote_version=None)
        self.assertEqual(result["state"], "ready")

    def test_matching_remote_version_is_ready_then_acknowledged(self):
        change = self.queue.enqueue(
            entity_type="document", entity_id="doc_1", operation="upsert",
            base_version=3, payload={"text": "delta"},
        )
        ready = self.queue.reconcile(change["change_id"], remote_version=3)
        self.assertEqual(ready["state"], "ready")
        done = self.queue.acknowledge(change["change_id"], new_version=4)
        self.assertEqual(done["state"], "synced")

    def test_version_divergence_requires_owner_resolution(self):
        change = self.queue.enqueue(
            entity_type="memory", entity_id="mem_2", operation="upsert",
            base_version=1, payload={"fact": "local"},
        )
        conflict = self.queue.reconcile(change["change_id"], remote_version=2)
        self.assertEqual(conflict["state"], "conflict")
        with self.assertRaises(SyncQueueError):
            self.queue.resolve_conflict(
                change["change_id"], choice="keep_local", owner_approved=False
            )
        resolved = self.queue.resolve_conflict(
            change["change_id"], choice="keep_local", owner_approved=True
        )
        self.assertEqual(resolved["state"], "pending")
        self.assertEqual(resolved["base_version"], 2)

    def test_owner_can_keep_remote_and_discard_local_change(self):
        change = self.queue.enqueue(
            entity_type="agent", entity_id="agent_1", operation="upsert",
            base_version=1, payload={"instructions": "local"},
        )
        self.queue.reconcile(change["change_id"], remote_version=2)
        resolved = self.queue.resolve_conflict(
            change["change_id"], choice="keep_remote", owner_approved=True
        )
        self.assertEqual(resolved["state"], "discarded")
        self.assertEqual(self.queue.list_changes(), [])

    def test_remote_identical_change_is_idempotently_synced(self):
        change = self.queue.enqueue(
            entity_type="memory", entity_id="mem_3", operation="upsert",
            base_version=1, payload={"fact": "same"},
        )
        result = self.queue.reconcile(
            change["change_id"], remote_version=2, remote_payload={"fact": "same"}
        )
        self.assertEqual(result["state"], "synced")

    def test_persistence_failure_does_not_mutate_queue_state(self):
        change = self.queue.enqueue(
            entity_type="memory", entity_id="mem_5", operation="upsert",
            base_version=1, payload={"fact": "local"},
        )
        before = self.queue.list_changes(include_resolved=True)
        original = self.queue._persist
        self.queue._persist = lambda _value: (_ for _ in ()).throw(RuntimeError("disk full"))
        with self.assertRaises(RuntimeError):
            self.queue.reconcile(change["change_id"], remote_version=1)
        self.queue._persist = original
        self.assertEqual(self.queue.list_changes(include_resolved=True), before)

    def test_queue_rejects_non_finite_timestamps_and_empty_change_ids(self):
        change = self.queue.enqueue(
            entity_type="memory", entity_id="mem_validation", operation="upsert",
            base_version=0, payload={"fact": "safe"},
        )
        stored = self.queue.list_changes(include_resolved=True)
        stored[0]["created_at"] = float("nan")
        with self.assertRaises(SyncQueueError):
            self.queue._validate(stored)
        stored[0]["created_at"] = 1.0
        stored[0]["change_id"] = ""
        with self.assertRaises(SyncQueueError):
            self.queue._validate(stored)

    def test_tampering_fails_closed(self):
        self.queue.enqueue(
            entity_type="memory", entity_id="mem_4", operation="upsert",
            base_version=0, payload={"fact": "private"},
        )
        raw = bytearray(self.path.read_bytes())
        raw[-1] ^= 1
        self.path.write_bytes(raw)
        with self.assertRaises(RuntimeError):
            OfflineChangeQueue(self.path, owner_id="owner_delta",
                               sealer=self.session.sealer("sync"))


if __name__ == "__main__":
    unittest.main()
