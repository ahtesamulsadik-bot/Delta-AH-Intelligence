import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from validate_memory_record import SCHEMA_PATH, validate_record


def valid_record():
    return {
        "memory_id": "mem_test_001",
        "owner_id": "owner_delta",
        "category": "long_term_personal",
        "content": {"fact": "Example approved preference"},
        "created_at": "2026-12-16T10:00:00Z",
        "updated_at": "2026-12-16T10:00:00Z",
        "source": "owner_approved",
        "version": 1,
        "status": "active",
        "sensitivity": "private"
    }


class MemoryRecordTests(unittest.TestCase):

    def test_schema_file_is_valid_json(self):
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        self.assertEqual(schema["$schema"],
                         "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(set(schema["required"]), set(valid_record()))

    def test_valid_record(self):
        self.assertEqual(validate_record(valid_record()), [])

    def test_missing_required_field(self):
        record = valid_record()
        del record["owner_id"]
        self.assertTrue(validate_record(record))

    def test_invalid_category(self):
        record = valid_record()
        record["category"] = "unknown"
        self.assertTrue(validate_record(record))

    def test_invalid_status(self):
        record = valid_record()
        record["status"] = "permanent"
        self.assertTrue(validate_record(record))

    def test_invalid_version(self):
        record = valid_record()
        record["version"] = 0
        self.assertTrue(validate_record(record))

    def test_boolean_version_rejected(self):
        record = valid_record()
        record["version"] = True
        self.assertTrue(validate_record(record))

    def test_invalid_timestamp(self):
        record = valid_record()
        record["created_at"] = "not-a-date"
        self.assertTrue(validate_record(record))

    def test_empty_sensitivity_rejected(self):
        record = valid_record()
        record["sensitivity"] = ""
        self.assertTrue(validate_record(record))

    def test_unexpected_field_rejected(self):
        record = valid_record()
        record["password"] = "must-not-be-here"
        self.assertTrue(validate_record(record))

    def test_source_object_supported(self):
        record = valid_record()
        record["source"] = {"type": "document", "reference": "doc-001"}
        self.assertEqual(validate_record(record), [])

    def test_non_object_rejected(self):
        self.assertTrue(validate_record(["not", "a", "record"]))


if __name__ == "__main__":
    unittest.main()
