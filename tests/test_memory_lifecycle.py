import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.memory import (
    MemoryAccess, MemoryConflictError, MemoryImportError, MemoryNotFoundError,
    MemoryPermissionError, MemoryQuery, MemoryService, MemoryStore,
    MemoryValidationError, apply_import, export_memory, preview_import,
)

OWNER = MemoryAccess.owner("owner_delta")
AGENT = MemoryAccess("owner_delta", "agent1",
                     read_categories={"knowledge", "long_term_personal"},
                     write_categories={"knowledge", "long_term_personal"})


class FakeSealer:
    """TEST ONLY. Reversible XOR, NOT encryption."""
    algorithm = "test-only-not-encryption"

    def seal(self, data):
        return b"X" + bytes(b ^ 90 for b in data)

    def open(self, data):
        if data[:1] != b"X":
            raise ValueError("bad package")
        return bytes(b ^ 90 for b in data[1:])


def service():
    return MemoryService(MemoryStore("owner_delta"), require_authenticated=False)


def add(svc, content, access=OWNER, **kw):
    kw.setdefault("category", "long_term_personal")
    kw.setdefault("source", "owner_explicit")
    return svc.capture(access, content=content, **kw)


class LifecycleTests(unittest.TestCase):
    def test_capture_update_archive_keeps_history_and_provenance(self):
        svc = service()
        first, _ = add(svc, "tea", source={"type": "owner_explicit", "ref": "c1"})
        mid = first["memory_id"]
        second, _ = svc.update(OWNER, mid, expected_version=1,
                               content="coffee", source="owner_explicit")
        self.assertEqual(second["version"], 2)
        self.assertEqual(svc.history(OWNER, mid)[0]["source"]["ref"], "c1")
        svc.archive(OWNER, mid, expected_version=2)
        self.assertEqual(svc.search(OWNER, MemoryQuery("coffee")), [])
        self.assertEqual(svc.get(OWNER, mid)["source"], "owner_explicit")
        with self.assertRaises(MemoryConflictError):
            svc.archive(OWNER, mid, expected_version=1)

    def test_secrets_working_and_unknown_labels_rejected(self):
        svc = service()
        for kw in ({"content": "password is abc123"},
                   {"content": "x", "category": "working"},
                   {"content": "x", "sensitivity": "weird"}):
            content = kw.pop("content")
            with self.assertRaises(MemoryValidationError) as caught:
                add(svc, content, **kw)
            self.assertNotIn("abc123", str(caught.exception))
        self.assertEqual(svc.store.all(), [])

    def test_agent_limits(self):
        svc = service()
        with self.assertRaises(MemoryPermissionError):
            add(svc, "x", AGENT, source="agent", sensitivity="normal")
        with self.assertRaises(MemoryPermissionError):
            add(svc, "x", AGENT, category="knowledge", sensitivity="normal")
        record, _ = add(svc, "x", AGENT, category="knowledge", source="agent",
                        sensitivity="normal")
        mid = record["memory_id"]
        with self.assertRaises(MemoryPermissionError):
            svc.update(AGENT, mid, expected_version=1, content="y", source="agent")
        with self.assertRaises(MemoryPermissionError):
            svc.delete(AGENT, mid)
        with self.assertRaises(MemoryPermissionError):
            export_memory(svc, AGENT, FakeSealer())
        add(svc, "y", AGENT, source="agent", sensitivity="normal", approval=OWNER)

    def test_explicit_owner_instruction_supersedes(self):
        svc = service()
        old, _ = add(svc, {"topic": "drink", "v": "tea"})
        with self.assertRaises(MemoryConflictError):
            add(svc, {"topic": "drink", "v": "milk"}, source="owner_approved")
        _, superseded = add(svc, {"topic": "Drink", "v": "coffee"})
        self.assertEqual([r["memory_id"] for r in superseded], [old["memory_id"]])
        self.assertEqual(svc.get(OWNER, old["memory_id"])["status"], "archived")

    def test_delete_purges_content(self):
        svc = service()
        record, _ = add(svc, "tea")
        mid = record["memory_id"]
        svc.update(OWNER, mid, expected_version=1, content="coffee",
                   source="owner_explicit")
        svc.delete(OWNER, mid)
        self.assertIsNone(svc.store.get(mid)["content"])
        self.assertEqual(svc.history(OWNER, mid), [])
        with self.assertRaises(MemoryNotFoundError):
            svc.get(OWNER, mid)

    def test_other_owner_rejected(self):
        with self.assertRaises(MemoryPermissionError):
            service().search(MemoryAccess.owner("other"), MemoryQuery())


class TransferTests(unittest.TestCase):
    def setUp(self):
        self.source = service()
        self.record, _ = add(self.source, "আমি চা পছন্দ করি")
        self.mid = self.record["memory_id"]
        self.sealer = FakeSealer()
        self.blob = export_memory(self.source, OWNER, self.sealer)

    def plan(self, svc, blob=None):
        return preview_import(svc, OWNER, blob or self.blob, self.sealer)

    def test_roundtrip_preview_is_dry_run_and_needs_approval(self):
        target = service()
        plan = self.plan(target)
        self.assertEqual(plan.new, (self.mid,))
        self.assertEqual(target.store.all(), [])
        with self.assertRaises(MemoryImportError):
            apply_import(target, OWNER, plan, owner_approved=False)
        self.assertEqual(apply_import(target, OWNER, plan, owner_approved=True), 1)
        self.assertEqual(target.store.get(self.mid), self.record)
        self.assertEqual(self.plan(target).duplicates, (self.mid,))

    def test_deleted_memory_is_not_reintroduced(self):
        self.source.delete(OWNER, self.mid)
        plan = self.plan(self.source)
        self.assertEqual(plan.blocked, (self.mid,))
        apply_import(self.source, OWNER, plan, owner_approved=True)
        self.assertIsNone(self.source.store.get(self.mid)["content"])

    def test_conflict_stops_whole_import(self):
        add(self.source, "second")
        blob = export_memory(self.source, OWNER, self.sealer)
        target = service()
        target.store.put_many([{**self.record, "content": "different"}])
        plan = self.plan(target, blob)
        with self.assertRaises(MemoryImportError):
            apply_import(target, OWNER, plan, owner_approved=True)
        self.assertEqual(len(target.store.all()), 1)
        self.assertEqual(apply_import(target, OWNER, plan, owner_approved=True,
                                      skip_conflicts=True), 1)
        self.assertEqual(target.store.get(self.mid)["content"], "different")

    def test_import_reports_topic_contradiction(self):
        a = service()
        add(a, {"topic": "drink", "v": "tea"})
        b = service()
        add(b, {"topic": "drink", "v": "coffee"})
        plan = self.plan(b, export_memory(a, OWNER, self.sealer))
        self.assertEqual(len(plan.conflicts), 1)
        self.assertEqual(plan.new, ())

    def test_tampered_and_wrong_owner_rejected(self):
        plain = self.sealer.open(self.blob)
        for bad in (b"junk", self.sealer.seal(plain.replace(
                b'"record_count": 1', b'"record_count": 2'))):
            with self.assertRaises(MemoryImportError):
                self.plan(service(), bad)
        other = MemoryService(MemoryStore("other"), require_authenticated=False)
        with self.assertRaises(MemoryImportError):
            preview_import(other, MemoryAccess.owner("other"), self.blob, self.sealer)


if __name__ == "__main__":
    unittest.main()
