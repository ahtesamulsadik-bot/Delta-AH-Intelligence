## 2026-12-19 — Architecture v1.3 and status reconciliation

- Added and merged the owner-approved `docs/DELTA_ARCHITECTURE_PLAN_V1.3.md` through PR #12 (squash commit `96ce38b58a76c28122d1397f5706f32d674c7d03`).
- Confirmed the retained ten-batch structure and coding-first workflow; comprehensive QA is deferred until all planned implementation is complete.
- Recorded Android-first scope, suspended PC/Windows expansion, cancelled live cross-device sync for first release, SD-card primary storage and exactly one encrypted USB backup.
- Reconciled current project authority and explicitly separated historical CI evidence from current-main verification.
- No application code, model inference, Android build, physical storage operation, signing, publication or release was performed in this documentation update.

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
- Implemented authenticated file list/read/create/hash-guarded update/move and bounded local upload; uploads use a 5 MiB cap, SHA-256 verification and one-use owner confirmation.
- Added read-only duplicate detection preview, PDF/DOCX/TXT/source-code ingestion, bounded in-memory search, TXT/Markdown/DOCX generation and SSRF-resistant public URL capture.
- Integrated document API routes and a Files & Library UI; writes, moves, uploads and generation are confirmation-gated. API overwrites and automatic deletion remain disabled.
- Added Windows regression coverage for workspace security, document parsing/generation, source capture, API permissions, upload integrity and task confirmations. Latest branch-head CI is pending.
- Known limitation: document search index and captured web sources are process-local; DuckDuckGo HTML search and direct URL capture; public search markup may change. OCR and PDF generation are excluded.
- Kaggle is not being used for Batch 7.


## 2026-12-18 — Batch 7 durable library

- Persisted ingested-document and captured-web-source records in a bounded SQLite index under the protected workspace data directory.
- Added owner-only filesystem permissions, startup integrity checks, transaction-backed writes and fail-closed handling for corrupt/unavailable storage.
- Added restart recovery tests for both library reconstruction and a full application-server restart, plus corrupt-database rejection.
- The index remains plaintext at rest until the Batch 9 encrypted portable container; owner end-to-end acceptance remains pending.


## 2026-12-18 — Batch 8 started

- Created `batch-8-agents-improvement-workflow` from the latest Batch 7 implementation head.
- Locked scope to dynamic specialist agents, shared versioned task state, permission inheritance, self-evaluation, owner-reviewed next-version proposals and deterministic evaluation.
- Prohibited agent privilege escalation, self-approval, arbitrary code execution and automatic model/code/release changes.


## 2026-12-18 — Batch 8 core prototype

- Added declarative specialist-agent registry with owner-authorized root creation, bounded delegation, parent permission/task-type ceilings and cascading disable.
- Added versioned shared task state, evidence-gated completion, self-evaluation separated from verified completion, evidence-backed improvement proposals and owner-only decisions.
- Added deterministic evaluation harness with task-completion, evidence and permission-compliance metrics.
- Added audit-before-mutation hooks; no dynamic code execution or direct tool invocation is included.
- Agent/task/proposal state is currently process-local; application API and Batch 6 tool adapter remain pending.


## 2026-12-18 — Batch 8 core CI checkpoint

- Windows Server 2025 / Python 3.12 GitHub Actions passed 201 tests (one POSIX FIFO-only test skipped); `node --check web/app.js` passed (run `50266113227`).
- Core registry, delegation ceilings, shared task transitions, self-evaluation, improvement proposal approval boundaries and evaluation harness have automated coverage.
- API integration, Batch 6 tool adapter, durable state and owner-reviewed improvement report remain open.


## 2026-12-18 — Batch 8 integration and persistence

- Added owner-authenticated agent API for registry management, permission grant/revoke, shared-task lifecycle, proposal submission/review and tool-task execution.
- Added owner-private transactional SQLite persistence for agent, task and improvement-proposal state, with restart recovery, integrity checks and fail-closed loading.
- Added Batch 6/7 permission bridge. Agent tools require both the inherited agent capability ceiling and an active owner grant in the existing tool policy.
- Routed agent workspace and document tool tasks through the existing ToolService. Write-capable tasks require the existing one-use owner confirmation; permissions are rechecked before confirmation and execution.
- Added real HTTP integration coverage for workspace write and document search, plus restart, persistence rollback, proposal review, concurrency and revocation tests.
- Windows Server 2025 / Python 3.12 GitHub Actions run 50276838064 passed 223 tests, with one POSIX FIFO-only skip; JavaScript syntax validation passed.
- Added docs/agents/BATCH_8_IMPROVEMENT_REPORT.md. Owner review remains required; Batch 8 is not closed or merged.
- Known limitations: agent state is plaintext at rest until Batch 9 encryption; Batch 6 tool-task state is process-local; separate agent credentials, background orchestration and live-model evaluation are not implemented. No automatic code/model changes or release actions.


## 2026-12-18 — Batch 9 initial security primitives

- Added purpose-separated owner-session encryption keys without changing the existing memory-store key path.
- Added atomic, owner-bound AES-256-GCM encrypted JSON persistence with restrictive permissions and fail-closed behavior.
- Added an encrypted credential vault with explicit secret lookup and metadata-only listing/audit events.
- Added an encrypted offline change queue with version reconciliation, idempotent matching and owner-approved conflict resolution.
- Added focused tests for encryption, tampering, purpose separation, restart recovery and conflict handling.
- Batch 9 remains in progress: Batch 7/8 state migration, full-profile backup, secondary backup and Android recovery drills remain unimplemented.

## 2026-12-18 — Batch 9 CI and integration review

- Rechecked the latest Batch 9 branch-head push workflow: Windows Server 2025 / Python 3.12 run `50281589385` completed successfully; the complete Python unittest suite and `node --check web/app.js` passed. One POSIX FIFO-only test is skipped on Windows.
- Retargeted draft PR #4 to `main` after Batch 7 and Batch 8 were merged, so Batch 9 review is no longer stacked on the old Batch 8 branch.
- Corrected `docs/PROJECT_STATUS.md` to record the Batch 7/8 merge commits and the current Batch 9 verification state.
- Batch 9 is still open: document/agent SQLite encryption migration, complete-profile backup/restore, independent secondary backup, recovery/rotation, and real USB/device acceptance remain required. The offline queue is not live cross-device sync.

## 2026-12-18 — Batch 9 encrypted store integration

- Added encrypted active persistence for agent, shared-task and proposal records. Migration runs only after owner authentication, verifies encrypted read-back, and isolates the old SQLite database as a non-active plaintext rollback copy.
- Added encrypted durable document indexing with the same verified migration and rollback behavior.
- Bound both stores to purpose-separated owner-session sealers; wrong-purpose and tampered data fail closed.
- Added migration, restart, encrypted-at-rest and tamper-rejection tests. Latest CI for the integration commit is pending.
- Plaintext migration backups have not been retired; complete-profile backup, secondary backup, recovery and hardware acceptance remain open.

## 2026-12-18 — Batch 9 full-profile, recovery and USB integration

- Added owner-bound encrypted full-profile backup packages covering memory, document index, agents, tasks, proposals, credential vault and chat. Every section is independently checksummed.
- Integrated full-profile create, preview and explicit owner-approved restore into the application API; Android Backup & Restore now uses these endpoints.
- Added primary and independent secondary SAF backup targets with read-back SHA-256 verification, no-overwrite behavior, and restore listing from both storage locations.
- Added password recovery codes, password rotation and recovery without changing the underlying profile data key. Android and web first-setup flows show the recovery code once; both clients provide a recovery entry path.
- Added Batch 9 full-profile and owner recovery tests. Python regression and JS syntax passed in run `50300327986`; the later current run `50300686461` is validating the latest state and Android debug build.
- Physical USB disconnect/reconnect and separate-device restore remain hardware acceptance gates. Live network sync transport remains reserved for Batch 10; the Batch 9 queue is a local encrypted reconciliation primitive.

## 2026-12-18 — Cross-batch coding audit hardening

- Bounded llama.cpp JSON response reads to 4 MiB and added regression coverage for oversized runtime responses.
- Enforced HTTPS for non-loopback model runtime URLs, rejected URL credentials/query/fragment and invalid timeouts, and added constructor validation tests.
- Added authenticated-independent `GET /api/v1/model/status` reporting so application process health is no longer confused with inference readiness; the web UI now displays the model readiness state.
- Disabled `tests.run` in the application tool registry and removed it from agent capabilities. The internal runner remains a trusted developer/CI harness only; it is not an OS sandbox and is not reachable through owner-facing API or agent tools.
- Automated CI for the latest changes is running; do not treat these changes as verified until the branch-head workflow completes.

## 2026-12-18 — Windows package integrity manifest

- Added deterministic SHA-256 inventory generation for every packaged Windows file.
- Added verification for missing/extra/modified files, duplicate and traversal paths, malformed metadata and symlink/special-file rejection.
- Integrated manifest creation and read-back verification into the Windows package build; the manifest labels the artifact as unsigned and unreleased.
- Automated regression tests and branch-head CI are pending.


## 2026-12-18 — Batch 10 conversation learning and Kaggle runtime

- Wired post-chat candidate extraction through the active model gateway. Candidate evidence must exactly match text in the user's message; assistant-generated evidence is rejected.
- Added encrypted MemoryService persistence for eligible low-risk conversation facts, a private owner-review queue for higher-risk proposals, retry-safe owner approval/rejection and review-queue exclusion from model context.
- Added owner-facing Learning Review UI with evidence/confidence display and explicit Approve/Reject controls.
- Added authenticated model telemetry for observed runtime resources. Unknown Kaggle quota/session values remain null rather than estimated.
- Added Kaggle-local llama.cpp/Delta gateway bootstrap and notebook with GGUF header/SHA-256 validation, Kaggle Secrets token handling, loopback-only binding, process cleanup and local smoke testing.
- Verified commit `d7816979cd1f15a3e2f8bf176a84f676c4ecd6ed` in CI run `50343577594`: 300 tests passed, one platform-specific skip; Android debug APK and Windows portable package/benchmark jobs passed.
- Later exact-evidence and unapproved-memory context-isolation tests are newer than that checkpoint; their branch-head CI is pending.
- No real Qwen inference, remote HTTPS ingress, live cross-device sync or automated application rollback is claimed. Batch 10 and the software completion phase remain open.


## 2026-12-18 — Batch 10 verified package rollback foundation

- Added a manifest-verified directory-slot package activation and rollback helper for portable builds.
- Activation preserves the previous verified package; rollback swaps the active and previous package slots.
- Added an atomic deployment journal and deterministic recovery for interrupted activation/rollback rename sequences.
- Added regression tests for normal activation/rollback, tampered candidate rejection, missing rollback targets and interrupted-operation recovery.
- Windows process shutdown remains an explicit operator prerequisite because running executables can lock package files. Android APK downgrade/signature behavior is not covered by this helper.
- New code and regression tests are awaiting branch-head CI; no production installer, signed release or physical rollback acceptance is claimed.


## 2026-12-19 — Android SD primary storage implementation

- Added a dedicated owner-selected removable-volume SAF location for primary Android chat storage, separate from the USB backup target; phone internal storage is rejected.
- Moved encrypted Android chat-journal generations to the selected SD location with read-back byte verification, two-generation recovery and fail-closed handling when the selected SD volume is unavailable.
- Added safe first-use migration of the legacy encrypted internal journal to SD without deleting the original.
- Disabled chat sending until SD primary storage is available.
- Removed the secondary-copy requirement from the Android backup UI; the Android flow now targets one encrypted USB backup location.
- Scope limitation: the Python backend's memory, agent, document, task, proposal and credential-vault data roots are not yet migrated to SD. No Android build or physical SD/USB acceptance was run.
