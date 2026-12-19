import asyncio, json, sys, unittest
from types import SimpleNamespace
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.learning.pipeline import _parse_candidates, extract_candidates, process_candidates, process_review_decision
from core.model_gateway.request_context import RequestContext


class FakeMemory:
    def __init__(self):
        self.items = []
        self.deleted = []
        self.next_id = 0

    def capture(self, access, **kwargs):
        self.next_id += 1
        record = {
            "memory_id": f"mem-{self.next_id}", "status": "active",
            "source": kwargs["source"], "category": kwargs["category"],
            "content": kwargs["content"], "sensitivity": kwargs["sensitivity"],
        }
        self.items.append(record)
        return record, []

    def get(self, access, memory_id):
        for item in self.items:
            if item["memory_id"] == memory_id and item["status"] == "active":
                return item
        raise LookupError("missing")

    def delete(self, access, memory_id):
        item = self.get(access, memory_id)
        item["status"] = "deleted"
        self.deleted.append(memory_id)

    @property
    def store(self):
        return self

    def all(self):
        return self.items


class LearningPipelineTests(unittest.TestCase):
    def test_parser_limits_and_rejects_invalid(self):
        data = {"candidates": [{"category": "conversation", "content": str(i)} for i in range(10)]}
        self.assertEqual(len(_parse_candidates(json.dumps(data))), 8)
        self.assertEqual(_parse_candidates("not json"), [])

    def test_extraction_requires_exact_evidence_from_user_message(self):
        class FakeGateway:
            async def generate(self, context, messages):
                return SimpleNamespace(content=json.dumps({"candidates": [
                    {"category": "conversation", "content": "Prefers Bangla.",
                     "confidence": 0.99, "evidence": "Please answer in Bangla."},
                    {"category": "conversation", "content": "Assistant invented preference.",
                     "confidence": 0.99, "evidence": "I will remember that you prefer Python."},
                ]}))
        context = RequestContext("request", "conversation", "owner")
        candidates = asyncio.run(extract_candidates(
            FakeGateway(), context, "Please answer in Bangla.", "I will remember that."
        ))
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["content"], "Prefers Bangla.")

    def test_safe_candidates_store_and_review_items_queue(self):
        memory = FakeMemory()
        candidates = [
            {"category": "conversation", "content": "Prefers Bangla.", "confidence": 0.99,
             "evidence": "Please answer in Bangla."},
            {"category": "long_term_personal", "content": "Identity detail", "confidence": 0.99,
             "evidence": "I am ..."},
            {"category": "conversation", "content": "token=abc123", "confidence": 0.99,
             "evidence": "token=abc123"},
        ]
        result = process_candidates(memory, object(), candidates, "conv-1")
        self.assertEqual(result, {"stored": 1, "review_required": 1, "rejected": 1})
        self.assertEqual(memory.items[0]["category"], "conversation")
        self.assertEqual(memory.items[1]["source"]["type"], "learning_review_queue")

    def test_one_capture_failure_does_not_block_later_candidate(self):
        class FlakyMemory(FakeMemory):
            def capture(self, access, **kwargs):
                if kwargs["content"] == "conflicts":
                    raise RuntimeError("conflict")
                return super().capture(access, **kwargs)
        memory = FlakyMemory()
        candidates = [
            {"category": "conversation", "content": "conflicts", "confidence": .99, "evidence": "x"},
            {"category": "conversation", "content": "kept", "confidence": .99, "evidence": "y"},
        ]
        self.assertEqual(
            process_candidates(memory, object(), candidates, "c"),
            {"stored": 1, "review_required": 0, "rejected": 1},
        )

    def test_review_approval_is_idempotent_when_retrying_after_capture(self):
        memory = FakeMemory()
        queued, _ = memory.capture(
            object(), category="knowledge",
            content={"proposed_category": "long_term_personal", "content": "Owner fact",
                     "confidence": .99, "evidence": "I explicitly said this."},
            source={"type": "learning_review_queue", "conversation_id": "c"},
            sensitivity="private",
        )
        # Simulate process termination after approved record capture but before queue deletion.
        memory.capture(
            object(), category="long_term_personal", content="Owner fact",
            source={"type": "owner_approved", "review_queue_id": queued["memory_id"]},
            sensitivity="private",
        )
        result = process_review_decision(memory, object(), queued["memory_id"], "approve")
        self.assertEqual(result, {"decision": "approve", "processed": True})
        self.assertEqual(
            sum(1 for item in memory.items if item["source"].get("review_queue_id") == queued["memory_id"]),
            1,
        )
        self.assertEqual(queued["status"], "deleted")

    def test_reject_deletes_queue_without_creating_memory(self):
        memory = FakeMemory()
        queued, _ = memory.capture(
            object(), category="knowledge", content={"proposed_category": "knowledge", "content": "x"},
            source={"type": "learning_review_queue"}, sensitivity="private",
        )
        before = len(memory.items)
        self.assertEqual(process_review_decision(memory, object(), queued["memory_id"], "reject"),
                         {"decision": "reject", "processed": True})
        self.assertEqual(len(memory.items), before)
        self.assertEqual(queued["status"], "deleted")


if __name__ == "__main__":
    unittest.main()
