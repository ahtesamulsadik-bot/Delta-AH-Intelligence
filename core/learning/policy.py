"""Privacy-first policy for learning extracted from Delta conversations.

This module evaluates structured candidates produced by Delta; it does not
pretend to understand raw chat or update model weights. Persistence is delegated
to the authenticated memory service, and training data needs owner approval.
"""
from __future__ import annotations

from dataclasses import dataclass
import json

from core.memory.privacy import contains_secret

ALLOWED_CATEGORIES = frozenset({"conversation", "long_term_personal", "knowledge"})
MAX_CONTENT_BYTES = 8_192
MAX_EVIDENCE_BYTES = 2_048
MIN_AUTO_CONFIDENCE = 0.90


@dataclass(frozen=True)
class LearningDecision:
    action: str  # auto_store | owner_review | reject
    reason: str
    category: str | None = None
    content: object | None = None
    sensitivity: str | None = None
    confidence: float | None = None

    def to_dict(self) -> dict:
        return {
            "action": self.action, "reason": self.reason,
            "category": self.category, "content": self.content,
            "sensitivity": self.sensitivity, "confidence": self.confidence,
        }


def _size(value) -> int:
    return len(json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8"))


def assess_candidate(candidate: object) -> LearningDecision:
    """Classify one model-extracted memory candidate without persisting it.

    Low-risk conversation facts/preferences may be auto-stored. Sensitive,
    ambiguous, long-term identity and externally sourced knowledge are held for
    owner review. Credentials, malformed and oversized candidates are rejected.
    """
    if not isinstance(candidate, dict):
        return LearningDecision("reject", "candidate_must_be_an_object")
    category = candidate.get("category")
    content = candidate.get("content")
    confidence = candidate.get("confidence")
    evidence = candidate.get("evidence", "")
    if category not in ALLOWED_CATEGORIES:
        return LearningDecision("reject", "unsupported_category")
    if not isinstance(content, (str, dict, list)) or not content:
        return LearningDecision("reject", "content_required")
    if isinstance(content, str) and not content.strip():
        return LearningDecision("reject", "content_required")
    try:
        if _size(content) > MAX_CONTENT_BYTES or _size(evidence) > MAX_EVIDENCE_BYTES:
            return LearningDecision("reject", "candidate_too_large")
    except (TypeError, ValueError):
        return LearningDecision("reject", "candidate_not_json_safe")
    if contains_secret(content) or contains_secret(evidence):
        return LearningDecision("reject", "possible_credential_detected")
    if (isinstance(confidence, bool) or not isinstance(confidence, (int, float))
            or not 0 <= confidence <= 1):
        return LearningDecision("reject", "invalid_confidence")
    if not isinstance(evidence, str) or not evidence.strip():
        return LearningDecision("owner_review", "missing_source_evidence",
                                category, content, "private", float(confidence))
    # Long-term personal identity/profile changes must never be inferred silently.
    if category == "long_term_personal":
        return LearningDecision("owner_review", "long_term_memory_requires_review",
                                category, content, "private", float(confidence))
    # Knowledge from documents/web must retain provenance and be reviewed first.
    if category == "knowledge":
        return LearningDecision("owner_review", "knowledge_requires_source_review",
                                category, content, "private", float(confidence))
    if confidence < MIN_AUTO_CONFIDENCE:
        return LearningDecision("owner_review", "confidence_below_auto_threshold",
                                category, content, "private", float(confidence))
    return LearningDecision("auto_store", "high_confidence_low_risk_conversation_memory",
                            category, content, "private", float(confidence))


def training_eligibility(example: object) -> tuple[bool, str]:
    """Training data is opt-in per example and never inferred from chat consent."""
    if not isinstance(example, dict):
        return False, "example_must_be_an_object"
    if example.get("owner_training_approved") is not True:
        return False, "owner_training_approval_required"
    if example.get("evaluation_status") != "passed":
        return False, "evaluation_must_pass"
    if example.get("contains_sensitive_data") is not False:
        return False, "sensitive_data_must_be_explicitly_absent"
    if contains_secret(example):
        return False, "possible_credential_detected"
    return True, "approved_and_evaluated"
