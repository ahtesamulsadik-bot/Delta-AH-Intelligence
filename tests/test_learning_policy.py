import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.learning import assess_candidate, training_eligibility


class LearningPolicyTests(unittest.TestCase):
    def candidate(self, **overrides):
        value = {
            "category": "conversation",
            "content": "The owner prefers concise Bangla explanations.",
            "confidence": 0.97,
            "evidence": "User explicitly requested concise Bangla explanations.",
        }
        value.update(overrides)
        return value

    def test_high_confidence_low_risk_conversation_memory_is_auto_store_candidate(self):
        result = assess_candidate(self.candidate())
        self.assertEqual(result.action, "auto_store")
        self.assertEqual(result.sensitivity, "private")

    def test_long_term_identity_requires_owner_review(self):
        result = assess_candidate(self.candidate(category="long_term_personal"))
        self.assertEqual(result.action, "owner_review")

    def test_knowledge_requires_source_review(self):
        result = assess_candidate(self.candidate(category="knowledge"))
        self.assertEqual(result.action, "owner_review")

    def test_low_confidence_requires_review(self):
        result = assess_candidate(self.candidate(confidence=0.89))
        self.assertEqual(result.action, "owner_review")

    def test_missing_evidence_requires_review(self):
        result = assess_candidate(self.candidate(evidence=""))
        self.assertEqual(result.action, "owner_review")

    def test_credentials_are_rejected(self):
        result = assess_candidate(self.candidate(content="password is not-a-real-secret"))
        self.assertEqual(result.action, "reject")
        self.assertEqual(result.reason, "possible_credential_detected")

    def test_oversized_and_malformed_candidates_are_rejected(self):
        self.assertEqual(assess_candidate(None).action, "reject")
        self.assertEqual(assess_candidate(self.candidate(content="x" * 9000)).action, "reject")

    def test_training_requires_explicit_owner_approval_and_passed_evaluation(self):
        base = {"owner_training_approved": True, "evaluation_status": "passed",
                "contains_sensitive_data": False, "input": "hello", "target": "hi"}
        self.assertEqual(training_eligibility(base), (True, "approved_and_evaluated"))
        self.assertFalse(training_eligibility({**base, "owner_training_approved": False})[0])
        self.assertFalse(training_eligibility({**base, "evaluation_status": "pending"})[0])
        self.assertFalse(training_eligibility({**base, "contains_sensitive_data": True})[0])


if __name__ == "__main__":
    unittest.main()
