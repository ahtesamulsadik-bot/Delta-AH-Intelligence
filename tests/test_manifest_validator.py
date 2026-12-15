import json
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import validate_manifest


class ManifestValidatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = ROOT / "config" / "delta.identity.json"
        cls.data = json.loads(path.read_text())

    def test_current_manifest_passes(self):
        self.assertTrue(validate_manifest.validate(self.data))

    def test_wrong_system_count_fails(self):
        data = json.loads(json.dumps(self.data))
        data["systems"].pop()
        self.assertFalse(validate_manifest.validate(data))

    def test_wrong_batch_count_fails(self):
        data = json.loads(json.dumps(self.data))
        data["roadmap"].pop()
        self.assertFalse(validate_manifest.validate(data))

    def test_wrong_project_identity_fails(self):
        data = json.loads(json.dumps(self.data))
        data["project"]["name"] = "Other"
        self.assertFalse(validate_manifest.validate(data))


if __name__ == "__main__":
    unittest.main(verbosity=2)
