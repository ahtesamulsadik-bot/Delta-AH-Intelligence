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
- Added automated HTTP integration coverage; Windows Server 2025 / Python 3.12 GitHub Actions passed 127 tests (push run `50234908795`; pull-request run `50234914910`), with one POSIX FIFO-only test skipped.
- Windows private memory/audit files use owner SID + LocalSystem ACLs with inherited permissions removed and verified.
- Workspace execution is not claimed to be an OS-level sandbox; untrusted code execution remains disabled.
- Implementation is complete; owner end-to-end acceptance remains pending. No Kaggle run, deployment or release was performed.

## 2026-12-18 — Batch 7 started

- Created working branch `batch-7-web-files-document-library` from the Batch 6 working branch to preserve its completed implementation while its owner acceptance gate remains pending.
- Locked Batch 7 scope to the Master Project Plan: web research adapter, source capture, file manager, duplicate detection preview, document ingestion/search and document generation.
- Added `docs/web/BATCH_7_SCOPE_AND_ACCEPTANCE.md` with security invariants, bounded formats, test gates, explicit exclusions and rollback.
- No Batch 7 implementation or test pass is claimed at this checkpoint.
- Kaggle is not being used for this batch start.
