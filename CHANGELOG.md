# Changelog

## 2026-12-17

### Batch 4 — Android & PC Interfaces
- Implementation accepted by owner; physical/device acceptance remains part of the later integration test window.

### Batch 5 — Voice & Personality
- Implemented voice input/output integration, language routing and command-driven personality modes.
- Last full Python test result reported by owner: 86 passed.
- Physical-device and real model-inference acceptance remain pending.

### Batch 6 — Tools, Permissions & Coding Workspace
- Started the Master Plan scope: tool registry, task planner, permission policy, explicit confirmations, audit log, confined coding workspace and restricted test runner.
- Added the Batch 6 scope, security invariants and verification contract.

### Batch 6 implementation checkpoint
- Added allowlisted tools, permission policy, exact one-use confirmations, audit logging, project-confined workspace operations and a restricted test runner.
- Integrated authenticated tool/task endpoints into the application API.
- Added automated HTTP integration coverage; GitHub Actions reports 126 tests passed, including concurrent task idempotency/current-state replay, bounded task retention and HTTP 429 capacity handling, registered capability enforcement, malformed API input rejection, proposal-audit failure cleanup, confirmation/permission expiry, session revocation, audit-before-execution and bounded runner behavior.
- Workspace execution is not claimed to be an OS-level sandbox; untrusted code execution remains out of scope.
- Hardened the restricted test runner to drain output continuously into a fixed-size memory buffer instead of spooling unbounded output to disk.
- Capped pending one-use confirmation tickets (512 by default) and prune expired tickets before issuing new ones.
- Latest GitHub Actions verification: 127 tests passed (run `50219605476`).

## 2026-12-18 — Batch 6 Windows verification

- Added cross-platform private file protection: POSIX owner-only modes and Windows owner SID + LocalSystem ACLs with inherited permissions removed and verified.
- Fixed Windows compatibility in the test suite and ensured runner output handles are closed.
- Windows Server 2025 / Python 3.12 GitHub Actions: 127 tests passed (push run `50234908795`; pull-request run `50234914910`; one POSIX FIFO test skipped).
- Untrusted code execution remains disabled; the restricted runner is not represented as an OS sandbox.
- Implementation is complete; owner end-to-end acceptance remains pending. No Kaggle run, deployment or release was performed.
