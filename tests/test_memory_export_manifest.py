import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from validate_memory_export_manifest import SCHEMA_PATH, validate_manifest


def valid_manifest():
    return {
        "format": "delta-memory-export",
        "format_version": "1.0.0",
        "schema_version": "1.0.0",
        "export_id": "export_test_001",
        "exported_at": "2026-12-16T10:00:00Z",
        "owner_id": "owner_delta",
        "record_count": 12,
        "records_path": "data/memory-records.json",
        "records_sha256": "a" * 64,
        "encryption": {
            "encrypted": True,
            "algorithm": "implementation-defined"
        }
    }


class MemoryExportManifestTests(unittest.TestCase):

    def test_schema_is_valid_json(self):
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        self.assertEqual(schema["$schema"],
                         "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(set(schema["required"]), set(valid_manifest()))

    def test_valid_manifest(self):
        self.assertEqual(validate_manifest(valid_manifest()), [])

    def test_missing_field(self):
        data = valid_manifest()
        del data["owner_id"]
        self.assertTrue(validate_manifest(data))

    def test_wrong_format(self):
        data = valid_manifest()
        data["format"] = "other-format"
        self.assertTrue(validate_manifest(data))

    def test_invalid_timestamp(self):
        data = valid_manifest()
        data["exported_at"] = "invalid"
        self.assertTrue(validate_manifest(data))

    def test_negative_record_count(self):
        data = valid_manifest()
        data["record_count"] = -1
        self.assertTrue(validate_manifest(data))

    def test_boolean_record_count_rejected(self):
        data = valid_manifest()
        data["record_count"] = True
        self.assertTrue(validate_manifest(data))

    def test_invalid_checksum(self):
        data = valid_manifest()
        data["records_sha256"] = "not-a-checksum"
        self.assertTrue(validate_manifest(data))

    def test_unencrypted_export_rejected(self):
        data = valid_manifest()
        data["encryption"]["encrypted"] = False
        self.assertTrue(validate_manifest(data))

    def test_missing_algorithm_rejected(self):
        data = valid_manifest()
        data["encryption"]["algorithm"] = ""
        self.assertTrue(validate_manifest(data))

    def test_path_traversal_rejected(self):
        data = valid_manifest()
        data["records_path"] = "../private.json"
        self.assertTrue(validate_manifest(data))

    def test_extra_field_rejected(self):
        data = valid_manifest()
        data["password"] = "not-allowed"
        self.assertTrue(validate_manifest(data))

    def test_non_object_rejected(self):
        self.assertTrue(validate_manifest(["invalid"]))


if __name__ == "__main__":
    unittest.main()
