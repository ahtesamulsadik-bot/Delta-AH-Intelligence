# Architecture Decision Records

## ADR-001: Provider-neutral Model Gateway
Status: Accepted
Reason: Model/runtime replacement must not require rebuilding clients.

## ADR-002: Android and PC as separate clients
Status: Accepted
Reason: Each platform requires its own compatible application/runtime.

## ADR-003: Separate memory and model weights
Status: Accepted
Reason: Personal learning and conversation history must survive model replacement.

## ADR-004: Encrypted portable storage
Status: Accepted
Reason: USB possession alone must not reveal personal data.

## ADR-005: Owner approval for stable releases
Status: Accepted
Reason: AI may propose and test improvements but cannot independently publish stable releases.

## ADR-006: Qwen3-30B-A3B
Status: Candidate only
Reason: User selected it; hardware and runtime feasibility remain unverified.

## ADR-007: Kaggle
Status: Experimental compute candidate
Reason: Free GPU access is temporary and quota-limited.
