## Main branch audit snapshot — 2026-12-21

This is the latest verified repository snapshot and supersedes earlier status statements below where they conflict.

- Main branch HEAD: `65e1ff170c4bdebc28548ca7c88d1d6ffe6200b7`.
- PR #18 (SD primary storage), PR #25 (Android chat layout and launcher icon), and PR #27 (chat history and workspace status) are merged into `main`. PR #3 (Batch 8 agents) is also merged. At the time this main-branch snapshot was recorded, before PR #28 was opened, GitHub reported no open pull requests.
- Main push CI run #789 (`50792512058`) completed successfully: full Python unittest job and Windows portable-package job passed. Android build was **skipped** on the main push by the current workflow condition.
- Android debug build and crypto unit tests passed in PR #27 CI run #788 (`50791406124`) for the exact PR head that was merged. This is build evidence, not physical-device acceptance.
- Owner operating restriction: the downloaded GGUF model artifact is storage-only. Do not open, load, execute or run inference with it without separate explicit owner permission. Older Colab/Kaggle planning text below is historical and is not authorization to start compute or load the model.
- Still unverified: physical Android UI and SD-card behavior; USB backup/restore on physically separate media; real remote model connection/inference; and complete device-level acceptance. The Files/Memory/Security screens also retain documented read-only or partial-management limits.
- No signing, publication or release is implied by these CI results.

## Colab runtime bootstrap implementation (2026-12-21)

- Added owner-started Colab-local llama.cpp + Delta gateway bootstrap on loopback only; it verifies the already-present GGUF header and SHA-256 before process startup.
- Gateway token is supplied at runtime and is not embedded in notebook source. No public ingress, model transfer, Colab session start or model load is automatic.
- Added notebook start, local inference smoke-check and stop steps. Real Colab GPU placement and inference remain unverified until the owner runs it in a suitable runtime.
- Windows CI initially exposed a test-cleanup defect: mocked child processes left log handles open. The test now stops the runtime in tearDown so logs close before temporary-directory cleanup.

# Owner decision update — Google Colab selected (2026-12-19)

This update records the owner's later provider choice and supersedes the earlier
"no provider selected" status statement only.

- Google Colab is selected as Delta's initial on-demand compute environment.
- The provider-neutral gateway and adapter boundary remain unchanged.
- This selection does not claim that Colab supports the required model, GPU
  placement, durable staging, Android HTTPS ingress or real inference.
- No Colab session has been started; no model transfer or inference has run.
- The first implementation slice is a non-destructive resource/model preflight
  on PR #19. Actual runtime capacity must be measured before model transfer.
- Colab Free availability and runtime limits are variable; do not assume a GPU,
  disk size, memory profile or always-on availability.
- Do not treat Google Drive as the model staging volume; the current candidate
  artifact is larger than the standard 15 GB shared Google Account storage
  allowance.

# Current authority — Delta v1.3 reconciliation (2026-12-19)

This block is the current project-level status and supersedes older snapshots and batch notes below wherever they conflict. Older entries are retained as historical evidence, not as the current plan.

- Official owner-approved architecture baseline: `docs/DELTA_ARCHITECTURE_PLAN_V1.3.md` (merged to `main` by PR #12; squash commit `96ce38b58a76c28122d1397f5706f32d674c7d03`).
- Retained structure: exactly 10 batches. Coding-first workflow: complete all planned implementation across the ten-batch scope before comprehensive QA. Lightweight checks during implementation remain permitted.
- First release is Android-first. PC/Windows scope is suspended; preserve existing code without expanding it. Live cross-device sync is cancelled for first release; preserve local queue/conflict primitives without adding pairing or transport.
- Storage: SD card is primary; exactly one encrypted USB backup is required. Do not format or write large model files until filesystem, usable capacity and exact artifact size are verified. No destructive operation without verified backup and explicit owner approval.
- Compute: provider-neutral gateway, on-demand cloud sessions; no provider is selected. No Kaggle/Colab inference or cloud session until owner decision. The Android APK is a lightweight control centre and must not load the 30B model locally.
- PR #12 merged successfully. Other verified merged PRs include #2, #3, #4, #5, #7, #8, #9, #10 and #11. PR #6 was closed without merge and is not product implementation evidence.
- PR #16 (provider-neutral model session and model-staging lifecycle) and PR #17 (v1.3 Android-first audit reconciliation) are merged to `main`. PR #16 CI run `50488720221` and PR #17 CI run `50489445501` completed successfully; Python tests and unsigned Windows package passed, Android build was skipped by the explicit authorization gate.
- Current SD implementation work is on `implementation/sd-primary-chat-storage` (PR #18, open and not merged): Android startup requires an owner-selected removable SD volume; the embedded Python backend data root and Android encrypted chat journal target that volume. The chat journal uses read-back verification and two-generation recovery. Structured memory, credential vault, agent state, document index, audit paths and the active workspace resolve beneath the SD-backed root. Eligible files in the active workspace are migrated to purpose-separated AES-256-GCM encryption after owner authentication; filenames remain visible. The legacy internal workspace is deliberately not copied or deleted. CI is being rerun after document API validator rebinding, encrypted-file size handling and authenticated duplicate-preview fixes. No Android build or physical SD acceptance is claimed.
- Verified automated CI evidence available from branch head `f0964254ed367b2c8a8727471a6ab2d1e1d80d91`, run `50440701706`: 323 Python tests passed with one platform-specific skip, JavaScript syntax validation passed, Android debug APK build passed, and unsigned Windows package/benchmark job passed. This is historical branch-head evidence, not a fresh CI result for the current `main` after later merges.
- No current evidence establishes real Qwen inference, public/remote authenticated ingress, physical Android acceptance, USB restore/recovery or Android update recovery. The new SD chat-journal implementation remains unmerged and has no physical-device verification; full backend data migration to SD is still required.
- Comprehensive QA has not started under v1.3's coding-first workflow. Do not infer batch completion percentages from historical CI counts; a cross-batch implementation audit and reconciliation against v1.3 are required first.
- No signing, publication, deployment or release is authorized without separate explicit owner approval. No Android build without explicit authorization.

## Current testing authority — 2026-12-19

- Batch 10 PR #5 was merged into `main`; verified main merge commit: `c4e2283e0752e7cda810eed5046a22816e210a62`.
- Temporary acceptance branch: `testing/first-release-acceptance`; testing PR #7 is open and targets `main`.
- Latest patched-head CI: run [50440701706](https://github.com/ahtesamulsadik-bot/Delta-AH-Intelligence/actions/runs/50440701706), exact branch head `f0964254ed367b2c8a8727471a6ab2d1e1d80d91). All three jobs passed: 323 Python tests (one platform-specific skip), JavaScript syntax validation, Android debug APK build/artifact upload, and preserved unsigned Windows package/benchmark job.
- Security review found that the remote gateway HTTP client followed redirects by default, which could forward a bearer Authorization header to a redirect target. The testing branch now rejects redirects and includes two regression tests; both pass in run `50440701706`.
- CI workflow push triggers are being corrected to include `main`; prior to that correction, no post-merge push run existed for merge commit `c4e2283`.
- This is automated CI evidence only. Real Kaggle Qwen inference, reviewed HTTPS ingress and phone-to-Kaggle chat, physical Android runtime, encrypted USB/secondary recovery, and Android upgrade/rollback remain unverified.
- No signing, publication, or release is authorized.

---

## Owner scope override — 2026-12-19 (current authority)

This section supersedes older roadmap/status statements below wherever they conflict.

- **First release: Android-first.**
- **Live Cross-Device Sync: CANCELLED** as an active first-release project. Preserve existing partial registry/queue/conflict code; do not add network transport or pairing in this release.
- **PC/Windows platform and PC theme work: SUSPENDED** for first release. Preserve existing PC/Windows code and package work; do not add PC-only development or count PC physical acceptance as an Android-first release gate.
- **Encrypted USB backup/restore and a physically separate secondary backup remain active first-release requirements.**
- **PR #5 is the Batch 10 integration candidate.** Owner has authorized merging software work to `main`; real inference and physical acceptance remain release gates.
- Latest verified branch-head CI: run `50417745126`, exact commit `1cc08b2c9540eaf84130d155647cff9db24fe950`; all three jobs passed (316 Python tests with one platform-specific skip, UI JavaScript validation, Android debug APK build/artifact upload, unsigned Windows package/benchmark).
- Coordinated Android-first audit: [Android-first First-Release Audit](docs/release/ANDROID_FIRST_RELEASE_AUDIT_2026-12-19.md).

### Active seven workstreams

1. Real Qwen3-30B-A3B inference on Kaggle.
2. Reviewed authenticated HTTPS model access from Android.
3. Cross-batch security/regression audit and final CI.
4. Physical Android installation/runtime acceptance.
5. Encrypted USB backup, read-back, restore and separate-secondary recovery.
6. Android update/recovery verification.
7. Release documentation and explicit owner approval.

Do not mark a workstream complete from design files, stubs, mocked runtimes or compilation alone. Keep implementation, CI, real inference and physical acceptance evidence separate.

---

# Delta Project Status

- Project: Delta — AH Intelligence
- Current batch: 10 of 10
- Current phase: Integration, QA & First Release
- Batch 5 status: Implementation complete; physical/device acceptance pending and deferred to the later integration test window.
- Batch 6 status: Implementation complete; Windows CI passed 127 tests (push run `50234908795`, PR run `50234914910`); owner end-to-end acceptance remains pending. Arbitrary/untrusted code execution is disabled; no OS sandbox is claimed.
- Batch 6 PC platform decision: Windows selected. GitHub Actions runs on `windows-latest`; Kaggle is optional supplementary Linux test compute and was not used for this verification.
- Batch 6 working branch: `batch-6-tools-permissions-workspace`; direct merge to `main` remains gated on owner end-to-end acceptance.
- Batch 7 status: Implementation merged into `main` (PR #2, merge `955cca09436a35d7653417c5e847c09f6e773054`). Branch-head CI passed 190 tests with one POSIX FIFO-only skip; `node --check web/app.js` passed. Owner end-to-end review remains pending; its SQLite document index is still plaintext pending Batch 9 migration.
- Batch 7 PR #2 is merged and closed.
- Batch 8 status: Owner-authenticated agent API, Batch 6/7 tool adapter, durable SQLite state and proposal review workflow merged into `main` (PR #3, merge `30f52c779a41c0ab756f32a09d6cfa359c956eba`). Branch-head CI passed 223 tests with one POSIX FIFO-only skip and JavaScript syntax validation (run `50277347276`). Owner end-to-end review remains pending; agent SQLite state is still plaintext pending Batch 9 migration.
- Primary model candidate: Qwen3-30B-A3B
- Compute plan: Kaggle free GPU; not required for Batch 7 initial implementation.

## Batch 5 — Voice & Personality

Implementation scope:
1. Voice input and output on Web and Android.
2. Bengali, English and Banglish response-language routing.
3. Personality modes: default, friendly, professional and concise.
4. Explicit stop controls and supported interruption behavior.
5. Text and voice request integration through the application API.
6. Consistent language and personality handling across clients.

Evidence and limitations:
- RequestContext has a dedicated response_language field.
- Language instructions are inserted into the system prompt.
- Application API validates and forwards response_language separately from generation options.
- Web client sends personality_mode and response_language.
- Android client has language selection, voice input/output and stop controls.
- Last full Python suite result reported by owner: 86 tests passed; not independently rerun in this environment.
- Physical Android acceptance, real model inference and speech behavior checks remain pending.

## Batch 6 — Tools, Permissions & Coding Workspace

Locked scope:
1. Typed allowlisted tool registry.
2. Bounded task planner.
3. Least-privilege permission policy.
4. Exact, one-use, expiring owner confirmations.
5. Auditable tool/task lifecycle.
6. Workspace-confined file operations.
7. Restricted test runner.

Current evidence:
- Scope and security contract: `docs/tools/BATCH_6_SCOPE_AND_ACCEPTANCE.md`.
- Tool registry, permission policy, one-use confirmations, audit log, project-root workspace, restricted test runner and task service are implemented.
- Authenticated application API routes support tool listing, owner permission grant/revoke, task planning, confirmation and execution.
- Workspace excludes `.git`, `data`, environment files, credentials and cache/dependency directories.
- Windows Server 2025 / Python 3.12 GitHub Actions: 127 tests passed (push run `50234908795`; pull-request run `50234914910`); one POSIX FIFO-only test is skipped on Windows.
- Windows private memory/audit files use owner SID + LocalSystem ACLs with inherited access removed and verified.
- Remaining: owner end-to-end acceptance. Same-session proposal idempotency and bounded 256-task retention are implemented and covered by CI; keys/tasks remain process-local and reset on restart. The runner is restricted to trusted allowlisted tests, not an OS sandbox; untrusted code execution remains disabled.

Security limitations:
- No arbitrary shell or unrestricted command execution.
- No permission escalation by models or agents.
- No destructive delete capability in the initial implementation.
- Do not claim OS-level sandboxing unless platform isolation is configured and verified. Untrusted code execution remains disabled until then.

## Batch 7 — Web, Files & Document Library

Locked scope:
1. Web research adapter and source capture.
2. Owner-authorized workspace file manager.
3. Read-only duplicate detection preview.
4. PDF, DOCX, TXT and source-code document ingestion.
5. Search over ingested documents and captured sources.
6. Bounded document generation.

Scope and acceptance contract: `docs/web/BATCH_7_SCOPE_AND_ACCEPTANCE.md`.

Security requirements:
- Reuse Batch 6 authenticated owner session, permission policy and audit boundary.
- Treat all external web content and ingested files as untrusted data, never as instructions.
- Enforce workspace confinement, path validation, size/time limits and SSRF-resistant web URL validation.
- Duplicate detection is preview-only; no automatic deletion.
- File writes, hash-guarded updates, moves, uploads and document generation require one-use owner confirmation. Update confirmation is bound to the current file SHA-256; upload confirmation is bound to path, size and SHA-256. Blind overwrites are disabled; duplicate preview is read-only.
- No OCR, macro execution, arbitrary code execution, paid APIs or remote AI providers in this batch.

Current evidence:
- Scope and acceptance contract: `docs/web/BATCH_7_SCOPE_AND_ACCEPTANCE.md`.
- Implemented authenticated workspace file list/read/create/hash-guarded update/move, 5 MiB two-phase hash-bound uploads, read-only duplicate preview, PDF/DOCX/TXT/source-code ingestion, bounded document search, TXT/Markdown/DOCX generation and public HTTP(S) source capture. The index and captured source text persist in a private SQLite database under the protected workspace data directory.
- Application API routes reuse owner authentication, scoped permission grants, one-use confirmation tickets and the Batch 6 audit log; logout/session expiry clears Batch 7 permissions and upload tickets.
- Web UI includes file listing/reading/uploading, organization/move, ingestion, duplicate preview, search, document generation and direct-URL source capture.
- Automated tests cover workspace confinement, duplicate previews, ingestion, generation, SSRF URL/DNS/redirect/response validation, authenticated API workflow, confirmation, upload hash integrity and session permission revocation.
- Earlier Windows CI checkpoint passed the full suite on run `50243420238` before the latest upload/resource-hardening changes. Latest branch-head CI passed: Windows Server 2025 / Python 3.12, 187 tests passed (one FIFO-only platform skip), and `node --check web/app.js` passed.
- Durable recovery tests now cover both library reconstruction and a full application-server restart. The database is owner-private but plaintext at rest until Batch 9 encryption work. Owner workflow acceptance remains pending. DuckDuckGo HTML search is subject to markup/availability changes; OCR, PDF generation, API overwrites and automatic deletion remain disabled.

## Project-wide release gates still pending

- Real model inference and backend feasibility acceptance.
- Android APK/device and PC runtime acceptance.
- Memory end-to-end save/search/export/backup/restore acceptance.
- USB portability/recovery and sync acceptance.
- Permission policy and security regression tests.
- Critical/high security defects must block release.

## Project rules

- Batch 6 direct merge/push to `main` is explicitly authorized by the owner once all Batch 6 acceptance gates pass; do not merge earlier.
- Batch 7 work is isolated on `batch-7-web-files-document-library`.
- No deployment or release without owner approval.
- No Android build without explicit owner authorization.
- Never mark unverified functionality as production-ready.


## Batch 8 — Agents & Improvement Workflow

Scope and acceptance contract: `docs/agents/BATCH_8_SCOPE_AND_ACCEPTANCE.md`.

- Dynamic specialist agents use validated configuration, not executable code; root creation is owner-authorized and child capabilities/task types cannot exceed parent ceilings.
- Shared task state is bounded and uses optimistic version checks for safe transitions.
- Agent capabilities are restricted to a subset of the creator's effective permissions; revocation cascades.
- Agents use Batch 6 tools and confirmations; no self-approval or permission changes.
- Self-evaluation is separated from verified task completion; improvement proposals require evidence and only the owner can approve or reject.
- A deterministic evaluation harness and owner-reviewed improvement report are required for closure.
- Implemented core modules: `core/agents/workflow.py` and `core/agents/__init__.py`; tests: `tests/test_agents_workflow.py`.
- Integrated owner-authenticated API for agent creation/list/disable, permission grant/revoke, shared task create/list/detail/transition, proposal submit/list/owner decision and tool-task plan/confirm/execute.
- Agent/task/proposal state persists in owner-private SQLite with transactional writes, integrity checks, restart recovery and rollback on persistence failure. The database remains plaintext at rest until Batch 9 encryption.
- Agent tool requests route through Batch 6 ToolService and Batch 7 document tools; the agent capability ceiling and active owner grant are rechecked before planning, confirmation and execution. Write tools require the existing one-use owner confirmation.
- Real HTTP integration tests cover workspace writes with owner confirmation and Batch 7 document search. Additional coverage includes restart recovery, proposal persistence, concurrent task version conflicts, cascading disable and permission revocation.
- Latest verified full-suite checkpoint: 223 tests passed, one POSIX FIFO-only skip; JavaScript syntax check passed (run `50276838064`). Final documentation/locking commit CI is pending.
- Limitations: no live model execution or model-quality evidence; no separate agent credentials/background orchestration; Batch 6 tool-task state remains process-local; no automatic code/model changes, model-weight training, merge, deployment or release.


## Batch 9 — Encryption, USB Portability & Sync

Scope and acceptance contract: `docs/security/BATCH_9_SCOPE_AND_ACCEPTANCE.md`.

- Working branch: `batch-9-encryption-usb-portability-sync`; PR #4 is open and targets `main`.
- Purpose-separated AES-256-GCM sealers protect memory, agents, documents, vault and sync queue data. Existing memory data-key compatibility is preserved through owner credential v2 key wrapping.
- Owner credentials support one-time recovery codes, password rotation and recovery without re-encrypting the profile data key. The Android and web first-setup flows display the recovery code once; web and Android expose password recovery, and Android exposes password rotation.
- Agent/task/proposal and document SQLite stores migrate to encrypted files after owner authentication. Encrypted read-back is verified before the old SQLite files are isolated as plaintext rollback backups. Those backups have not been deleted.
- Full-profile encrypted backup now includes memory, documents, agents, tasks, proposals, vault and chat. Each section is checksummed; the package is owner-bound and encrypted with Argon2id + AES-256-GCM.
- Full-profile restore is previewed with an expiring session-bound token and requires explicit owner approval. Server-side snapshots support rollback if a section restore fails.
- Android Backup & Restore uses the full-profile API, verifies the primary USB/SAF write after rename, supports a separately selected secondary physical storage target, and lists backup files from both targets.
- Secondary backup files are read back and SHA-256 verified. The app rejects selecting the exact same SAF tree for primary and secondary; the owner must choose a different physical drive/media.
- Encrypted offline queue persists changes, detects version divergence and requires owner conflict resolution. It is not live cross-device transport; that integration is reserved for Batch 10.
- Windows CI run `50301033870` passed 259 Python tests (one POSIX FIFO-only skip), JavaScript syntax validation and Android Gradle `assembleDebug`. Physical USB disconnect/reconnect and separate-device restore remain manual acceptance gates.
- Remaining physical acceptance: real Android USB disconnect/reconnect, read-only media, permission loss, separate-device secondary backup and restore. These require actual hardware and cannot be verified by GitHub Actions.
- Batch 9 software integration and automated CI are complete; formal closure still requires physical USB disconnect/reconnect, secondary-device restore and owner recovery-drill acceptance.

## Batch 10 — Integration, QA & First Release

- Active branch: `batch-10-integration-qa-first-release`; draft PR #5 targets Batch 9 branch until Batch 9 is accepted and merged.
- Scope and release gates: `docs/release/BATCH_10_SCOPE_AND_ACCEPTANCE.md`.
- QA matrix: `docs/release/QA_TEST_MATRIX.md`.
- Added a live HTTP full-profile restore integration test across memory, documents and vault.
- Added a Windows one-folder PyInstaller package script, per-user data path and package health smoke test.
- Latest Batch 10 branch-head CI push run `50303844306` passed all three jobs: 261 Python tests passed (one POSIX FIFO-only skip), JavaScript syntax validation, Android Gradle `assembleDebug`, Windows portable package build, packaged localhost health smoke test, encrypted storage/full-profile benchmark and unsigned artifact upload (artifact `17229826928`).
- Windows packaged localhost health smoke test passed in run `50302754361`.
- Host-side encrypted storage/full-profile benchmark and baseline JSON artifact passed in run `50303590090`.
- Remaining release gates: physical USB/recovery acceptance, Windows/Android device installation and runtime smoke tests, device-level performance profiling, rollback drill, live cross-device sync transport (not implemented), and owner-approved signing/release.


## Cross-batch coding audit checkpoint — 2026-12-18

- Model adapter hardening: bounded JSON response reads, remote HTTPS enforcement, URL/timeout validation and regression tests added on the Batch 10 integration branch.
- Application model readiness: `GET /api/v1/model/status` and web UI readiness display added. API process health and inference readiness are separate states.
- Batch 6 execution boundary: `tests.run` removed from the application registry and agent capability ceiling because the current runner is not an OS sandbox. It remains trusted developer/CI-only; untrusted code execution is unavailable through application and agent APIs.
- Latest CI for these changes is pending. Existing last completed baseline remains run `50303844306` (261 passed, one platform-specific skip); do not apply that older count to the new changes.


## Verified Batch 10 CI checkpoint — 2026-12-18

- Branch-head tested commit: `3a84c36f4ae7ad879651f28b1b987708cad844a7`.
- GitHub Actions run: `50310092841`; all three jobs passed (unit tests, Windows package/benchmark/artifact, Android debug APK).
- Python suite: 271 tests passed; one POSIX FIFO-only test skipped on Windows.
- `node --check web/app.js` passed.
- Windows package build, SHA-256 release manifest generation/verification and packaged localhost health smoke test passed.
- Android Gradle `assembleDebug` passed.
- Windows artifact is unsigned and unreleased; no production release is claimed.
- Documentation was updated after this tested code commit; no code changes were made after the tested commit in this documentation update.
- Batch 9 PR #4 and Batch 10 PR #5 remain open draft PRs. Batch 10 is stacked on Batch 9; neither was merged.
- Remaining software gaps: live cross-device sync transport and automated application rollback remain incomplete; real model inference remains unverified without a compatible live runtime.
- Remaining owner/hardware gates: Android and Windows installation/runtime, physical USB disconnect/reconnect and separate-drive restore, recovery drill, device performance/voice and physical rollback acceptance.
- Phase 1 coding completion is therefore NOT declared. Phase 2 USB acceptance must wait until the software gaps are resolved or explicitly accepted as scope exclusions by the owner.


## Batch 10 continuation — conversation learning and Kaggle runtime — 2026-12-18

- Added conversation candidate extraction after successful chat. A candidate is accepted only when its evidence is an exact substring of the user's own message; assistant-generated text cannot be used as evidence.
- Added authenticated owner review queue API, retry-safe approve/reject decisions and a Learning Review interface in the shared web UI. Unapproved review items are excluded from model context.
- Added authenticated model runtime telemetry for observed CPU, RAM, disk and GPU values. Kaggle quota and notebook session age remain `unknown` unless a verified source exists.
- Added Kaggle-local inference bootstrap and notebook. It requires an owner-supplied GGUF file, validates its header and SHA-256, reads the gateway token from Kaggle Secrets, starts llama.cpp and Delta gateway on loopback, and performs a local smoke request. It does not configure public ingress or claim Qwen inference is verified.
- Verified checkpoint: commit `d7816979cd1f15a3e2f8bf176a84f676c4ecd6ed`, CI run `50343577594`: 300 Python tests passed, one platform-specific skip; Android debug APK build and Windows portable package/benchmark jobs passed.
- Later learning-evidence hardening and review-context regression tests are on the current branch after that checkpoint; their CI is pending. Do not apply the 300-test count to later commits.
- Remaining software gaps: live cross-device sync transport, automated application rollback, real Qwen model inference on Kaggle, reviewed authenticated HTTPS ingress for remote client access, remaining cross-batch security/regression audit, and final release evidence. Phase 1 coding completion is NOT declared.
- Physical Android/Windows installation, USB reconnect, separate-media restore and owner recovery/rollback drills remain Phase 2 tasks. PR #5 remains draft; no merge, signing or release has occurred.


## Batch 10 package rollback implementation — 2026-12-18

- Added `scripts/package_rollback.py` for portable package activation and rollback using fixed `candidate`, `current` and `previous` slots. Every slot is verified against its SHA-256 release manifest before activation or rollback.
- Added an atomic journal and recovery logic for interrupted directory rename sequences. Tests cover normal activation/rollback, tampered candidate rejection, missing rollback targets and interrupted activation/rollback recovery.
- Windows must be fully stopped before package directory replacement; the helper does not manage processes or Windows services. Android APK downgrade/signing and data migration remain separate unresolved constraints.
- New rollback helper tests are pending branch-head CI. The previous completed CI on commit `886fb95cb5b50df652c18acaf8155d479120e1a4`, run `50344265295`, passed unit tests, Android debug build and Windows package build.
- Remaining software gaps: live cross-device sync transport, real Qwen inference on Kaggle, reviewed authenticated HTTPS ingress, cross-batch security/regression audit and final release evidence. Package rollback foundation is implemented but still requires Windows runtime integration and device acceptance.
