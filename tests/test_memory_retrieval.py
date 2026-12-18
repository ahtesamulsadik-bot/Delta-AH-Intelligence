import json
import sys
import unittest
from dataclasses import fields
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.memory import MemoryAccess, MemoryQuery, contains_secret, retrieve

OWNER = MemoryAccess.owner("owner_delta")


def rec(mid, content, **changes):
    record = {
        "memory_id": mid, "owner_id": "owner_delta",
        "category": "long_term_personal", "content": content,
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
        "source": "owner_approved", "version": 1,
        "status": "active", "sensitivity": "private",
    }
    record.update(changes)
    return record


def ids(results):
    return [r.record["memory_id"] for r in results]


class RetrievalTests(unittest.TestCase):
    def test_ranks_relevance_then_reliability_then_recency_then_id(self):
        records = [
            rec("d", "likes green tea"),
            rec("c", "likes green tea"),
            rec("b", "likes green tea", updated_at="2026-02-01T00:00:00Z"),
            rec("a", "likes green tea", source="owner_explicit"),
            rec("e", "likes tea"),
            rec("f", "unrelated"),
        ]
        query = MemoryQuery("green tea", limit=10)
        expected = ["a", "b", "c", "d", "e"]
        self.assertEqual(ids(retrieve(records, query, OWNER)), expected)
        self.assertEqual(ids(retrieve(records[::-1], query, OWNER)), expected)

    def test_filters(self):
        records = [
            rec("ok", "tea"),
            rec("deleted", "tea", status="deleted"),
            rec("archived", "tea", status="archived"),
            rec("sensitive", "tea", sensitivity="sensitive"),
            rec("unknown", "tea", sensitivity="whatever"),
            rec("other", "tea", owner_id="someone_else"),
            rec("knowledge", "tea", category="knowledge"),
        ]
        query = MemoryQuery("tea", categories={"long_term_personal"})
        self.assertEqual(ids(retrieve(records, query, OWNER)), ["ok"])

    def test_agent_grant_limits_query(self):
        agent = MemoryAccess("owner_delta", "agent1",
                             read_categories={"knowledge"})
        records = [
            rec("p", "tea", sensitivity="normal"),
            rec("k", "tea", category="knowledge", sensitivity="normal"),
            rec("kp", "tea", category="knowledge"),
        ]
        query = MemoryQuery("tea", max_sensitivity="sensitive")
        self.assertEqual(ids(retrieve(records, query, agent)), ["k"])

    def test_bangla_words_stay_whole(self):
        records = [rec("bn", "আমার প্রিয় রং নীল")]
        self.assertEqual(ids(retrieve(records, MemoryQuery("প্রিয় রং"), OWNER)), ["bn"])
        self.assertEqual(retrieve(records, MemoryQuery("পর"), OWNER), [])

    def test_override_and_provenance_and_copy(self):
        source = {"type": "document", "reference": "doc-1"}
        records = [rec("t", {"topic": "Drink", "text": "tea"}, source=source)]
        self.assertEqual(retrieve(records, MemoryQuery(
            "tea", overridden_topics={"drink"}), OWNER), [])
        result = retrieve(records, MemoryQuery("tea"), OWNER)[0]
        self.assertEqual(result.record["source"], source)
        result.record["source"]["reference"] = "changed"
        self.assertEqual(source["reference"], "doc-1")

    def test_invalid_query(self):
        for bad in ({"limit": 0}, {"limit": True}, {"statuses": {"deleted"}},
                    {"categories": {"x"}}, {"max_sensitivity": "x"}):
            with self.assertRaises(ValueError):
                MemoryQuery(**bad)

    def test_query_schema_matches_code(self):
        path = ROOT / "schemas/memory/memory-query.schema.json"
        schema = json.loads(path.read_text())
        self.assertEqual(set(schema["properties"]),
                         {f.name for f in fields(MemoryQuery)})


class SecretDetectionTests(unittest.TestCase):
    def test_detects(self):
        for value in (
            "my password is hunter2", "amar password holo abc123",
            "আমার পাসওয়ার্ড হলো abc123", "OTP: 445566",
            {"api_key": "x"}, {"nested": [{"password": "x"}]},
            "ghp_" + "a" * 30, "postgres://u:p4ss@host/db",
            {"source": {"ref": "sk-" + "a" * 24}},
        ):
            self.assertTrue(contains_secret(value), type(value))

    def test_allows_ordinary_text(self):
        for value in ("I use a password manager", "spinning class is fun",
                      {"fact": "likes tea"}, "https://example.com/a"):
            self.assertFalse(contains_secret(value), value)


if __name__ == "__main__":
    unittest.main()
