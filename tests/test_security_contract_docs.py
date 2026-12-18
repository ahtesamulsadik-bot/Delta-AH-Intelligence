"""Guard the security documentation against overstating execution isolation."""

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class SecurityContractDocumentationTests(unittest.TestCase):
    def test_threat_model_does_not_claim_an_os_sandbox(self):
        document = (ROOT / "docs/security/THREAT_MODEL.md").read_text(encoding="utf-8")
        self.assertIn("Untrusted code execution is disabled", document)
        self.assertIn("not an OS sandbox", document)
        self.assertNotIn("- Sandboxed code execution.", document)

    def test_threat_model_records_live_sync_as_not_implemented(self):
        document = (ROOT / "docs/security/THREAT_MODEL.md").read_text(encoding="utf-8")
        self.assertIn("live cross-device transport is not implemented", document)

    def test_completion_plan_distinguishes_package_rollback_from_app_rollback(self):
        document = (ROOT / "docs/release/CODING_COMPLETION_PLAN.md").read_text(encoding="utf-8")
        self.assertIn("not process/service management or Android APK rollback", document)
        self.assertIn("Windows process stop/restart", document)


if __name__ == "__main__":
    unittest.main()
