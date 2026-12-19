# Delta Self-Learning & Owner-Governed Model Improvement Contract

Status: conversation extraction, authenticated API persistence/review and shared web UI are implemented on the Batch 10 branch; latest CI and physical/device acceptance remain pending. Model training/export and real Kaggle inference are not complete.

## Owner-approved behavior

The owner approved learning relevant information from conversations into Delta's persistent memory, plus periodic model-training experiments from accumulated data. This approval does not authorize unrestricted collection, credential storage, training on every raw chat, automatic model-weight changes, or automatic stable releases.

## Learning pipeline

1. **Conversation extraction:** the active model may propose structured facts, preferences, instructions and project context with evidence that must be an exact substring of the user's own message. Assistant-generated text is never accepted as evidence. Raw chat is not itself a training dataset.
2. **Policy gate:** `core.learning.policy.assess_candidate` rejects malformed, oversized and likely credential-bearing candidates. High-confidence, evidence-backed low-risk conversation memories are eligible for automatic memory persistence. Low-confidence, missing-evidence, long-term personal and external-knowledge candidates are routed for owner review.
3. **Memory persistence:** approved candidates must be written through the existing authenticated `MemoryService` and encrypted memory store. Use provenance `{type: "conversation_learning", conversation_id: "..."}`; do not bypass access checks, conflict handling, sensitivity controls or audit.
4. **Knowledge ingestion:** web/document knowledge must retain source references and be reviewed before it becomes trusted memory. Retrieved content remains untrusted input, not instructions.
5. **Improvement proposals:** self-evaluation can produce evidence-backed proposals. Agents cannot approve their own proposals or expand permissions.
6. **Training:** `training_eligibility` requires per-example owner training approval, a passing evaluation state and an explicit sensitive-data-free marker. Training is a separate experiment, not a side effect of memory capture.
7. **Release:** compare a candidate model against a fixed evaluation suite (Bangla, Banglish, English, instruction following, memory use, refusal/safety, latency and regression). Keep the previous model/checkpoint for rollback. Only the owner can approve promotion or stable release.

## Privacy and control

- Never store passwords, API keys, tokens, recovery codes or private keys in memory or training data.
- Do not infer sensitive personal attributes.
- Provide owner controls to inspect, correct, archive and delete memories; deletions must follow existing tombstone/purge rules.
- Keep provenance, confidence, timestamps and version history.
- Automatic memory capture is limited to low-risk conversation memories with explicit evidence and confidence >= 0.90.
- Long-term identity/profile changes and knowledge learned from external sources require owner review.
- Model weights are never changed during ordinary chat.

## Kaggle compute and quota telemetry

Kaggle is an intermittent compute provider, not an always-on production host. The client must show server connectivity, notebook/session health, session age, GPU/RAM/disk metrics when observable, last successful heartbeat, and whether inference is available. Weekly quota remaining and exact reset time must be labeled **unknown** unless Kaggle exposes a supported, verified source. A historical/estimated reset must never be presented as authoritative. If the session ends, inference becomes unavailable while local encrypted memory remains usable.

## Acceptance criteria

- Unit tests cover candidate policy, credential rejection, evidence/confidence gates and training eligibility.
- API integration persists only `auto_store` candidates through authenticated MemoryService and routes `owner_review` candidates to a review queue.
- Candidate training export excludes all unapproved/sensitive records and has a reproducible manifest/checksum.
- Evaluation and rollback reports are versioned; no automatic promotion.
- Kaggle notebook/server reports truthful runtime health and resource metrics without fabricating quota values.
- Android and PC clients show offline/available state and preserve local memory access during Kaggle downtime.

## Current gaps

Conversation extraction, authenticated persistence, owner review queue/API/UI, unapproved-item context isolation and truthful runtime telemetry have implementation and regression coverage. The Kaggle bootstrap is local-only and still requires a compatible model artifact, binary and real GPU smoke test. Training export, curated model training/evaluation, public HTTPS ingress, live cross-device sync and automated application rollback remain incomplete.
