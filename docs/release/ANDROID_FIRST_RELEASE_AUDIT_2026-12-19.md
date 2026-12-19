# Superseding post-merge status — 2026-12-19

This note supersedes pre-merge statements in the historical audit below.

- Batch 10 PR #5 is merged into `main` at `c4e2283e0752e7cda810eed5046a22816e210a62`.
- The Android client now has a Model Settings flow and calls the local application API to configure the authenticated HTTPS Delta Gateway adapter. The adapter is implemented and covered by automated tests. The older statement below that this adapter is absent is stale.
- No owner-approved HTTPS ingress has been deployed for Kaggle; the Kaggle gateway remains loopback-only. Live phone-to-Kaggle chat is not verified.
- Latest patched testing-branch CI run `50440701706` on `f0964254ed367b2c8a8727471a6ab2d1e1d80d91` passed all jobs: 323 Python tests (one platform-specific skip), JavaScript syntax validation, Android debug APK build, and preserved unsigned Windows package/benchmark.
- A bearer-token redirect risk was found in the remote adapter and fixed on the testing branch by rejecting redirects; dedicated regression tests pass.
- Physical Galaxy A10 acceptance, actual Qwen inference, encrypted USB and separate-secondary restore, and Android APK upgrade/rollback drills remain pending.
- No signing, publication, or release is authorized.

---

# Android-First First-Release Coordinated Audit

Date: 2026-12-19  
Repository: `ahtesamulsadik-bot/Delta-AH-Intelligence`  
Audited candidate: `batch-10-integration-qa-first-release` at `b5246e7117091c8bf77b97650a570d888a1852ca`  
Scope authority: `docs/PROJECT_STATUS.md` owner override dated 2026-12-19.

## Executive result

The current Batch 10 candidate has a green three-job CI run, including 316 Python tests (one Windows-inapplicable POSIX FIFO test skipped), Android debug APK compilation, and the preserved Windows package job. This is strong automated evidence, but it is not a first-release acceptance pass.

The Android-first release remains blocked by real model execution and a reviewed remote model-access path, physical Android installation, encrypted USB/secondary-media recovery acceptance, Android update/recovery verification, and owner release approval.

No merge, signing, publication, or release is authorized by this audit. PR #5 remains Draft and unmerged.

## Seven workstreams

### 1. Real Qwen3-30B-A3B inference

**Implemented evidence**
- Kaggle runtime bootstrap and notebook exist: `scripts/kaggle_runtime.py`, `infrastructure/kaggle/delta_runtime.ipynb`.
- Bootstrap requires an owner-supplied GGUF, verifies GGUF header and SHA-256, checks executable and resource bounds, reads the gateway token from Kaggle Secrets, starts llama.cpp and Delta gateway on loopback, performs an actual chat smoke request, and collects observed telemetry.
- Automated bootstrap tests are included in the 316-test suite.

**Not verified**
- No model artifact is present in the repository or supplied to this run.
- No compatible `llama-server` binary + Qwen model was loaded in an actual Kaggle session during this audit.
- No first inference, GPU placement, memory/performance, Bangla/Banglish quality, or session-recovery result is available.

**Status:** Bootstrap/software preparation present; real inference acceptance BLOCKED pending owner Kaggle session and compatible model artifact. GPU detection or a fake runtime test must not be reported as Qwen inference.

### 2. Secure Android model access

**Implemented evidence**
- Kaggle runtime and model gateway bind to loopback; the notebook deliberately creates no public ingress.
- The Delta model gateway requires bearer authentication for `/v1/*`, uses constant-time token comparison, bounds request and response sizes, and requires HTTPS for remote runtime URLs.
- Android app API binds to `127.0.0.1` and uses a per-install local client token. Android cleartext policy denies non-loopback HTTP.

**Blocking architecture gap**
- Android bootstrap currently defaults `DELTA_LLAMA_URL` to `http://127.0.0.1:8081` and constructs a direct llama.cpp adapter. On a physical phone this loopback is the phone itself, not the Kaggle notebook.
- The Kaggle notebook exposes the authenticated Delta gateway contract, not a public llama.cpp server. Android does not yet have a configured authenticated HTTPS client adapter to that Delta gateway.
- No owner-approved HTTPS ingress/tunnel, endpoint, or Android credential provisioning flow is configured.

**Status:** Local boundaries are implemented; secure phone-to-Kaggle connectivity is NOT IMPLEMENTED. Do not solve this by exposing the loopback API, embedding a secret in source, or using an unreviewed public tunnel.

### 3. Security and regression audit

**Verified**
- Latest CI run `50364629054` on exact candidate SHA `b5246e7117091c8bf77b97650a570d888a1852ca` passed all three jobs: `unit-tests`, `android-build`, and the preserved `windows-package` job.
- Python suite: 316 passed; one POSIX FIFO-only test skipped on Windows.
- Android debug build and unsigned Windows package build both passed in CI. Neither establishes physical device acceptance.
- Python suite: 316 passed, one POSIX FIFO-only skip.
- Gateway rejects non-HTTPS remote runtime URLs and URL-embedded credentials; request/response bounds and authentication have tests.
- Owner permissions, confirmation, encrypted stores, backup/restore rollback and web URL safety have broad automated coverage.

**Hardening included in this audit**
- The gateway request parser previously accepted arbitrary message-role strings despite the published JSON schema restricting roles to `system`, `user`, and `assistant`.
- This patch aligns runtime validation with the schema and adds negative tests for `tool` and `developer` roles.

**Still required**
- CI has now passed on the patched current branch head `b5246e7`; repeat CI after any subsequent code change.
- Complete a final code-level security review of every Android/API/backup/update boundary and resolve all critical/high findings before release.
- Complete a final code-level security review of every Android/API/backup/update boundary and resolve all critical/high findings before release.

**Status:** Current CI PASS; final patched-head audit pending.

### 4. Android installation and runtime acceptance

**Verified**
- Android project targets API 35, minimum API 26, and packages `armeabi-v7a` plus `arm64-v8a`.
- CI successfully ran `gradle -p android assembleDebug` and uploaded debug artifact `17252218877`.

**Not verified**
- No physical installation, launch, login, voice permission, app restart, offline behavior, storage picker, or stability test was performed in this audit.
- Debug APK build success does not prove installation compatibility on the owner's Galaxy A10.

**Status:** Build PASS; physical device acceptance PENDING.

### 5. Encrypted USB backup, restore and secondary recovery

**Implemented evidence**
- Full-profile backup/restore covers memory, documents, agents/tasks/proposals, vault and chat journal, with encryption, checksums, preview/approval and rollback tests.
- Android SAF backup writes a temporary file, reads it back, checks SHA-256, renames it, and verifies the final file. Secondary storage requires a separately selected SAF tree and read-back verification.
- Existing hardware record confirms the owner-identified 8 GB Pendrive microSD passed a basic plain-file write/read and reconnect persistence check.

**Not verified**
- The Pendrive test is not a Delta encrypted-backup test and does not include a recorded matching pre/post reconnect hash.
- Encrypted Delta backup/read-back on the physical Pendrive, a physically separate secondary medium, read-only/permission-loss handling, restore to a clean profile/device, and recovery drill remain untested.

**Status:** Software and automated integration coverage present; physical encrypted recovery acceptance PENDING.

### 6. Android update and recovery

**Verified**
- Android build version currently declares `versionCode = 2`, `versionName = 0.2.1`.
- Android debug build passes in CI.
- A package rollback helper exists for the preserved Windows package workflow; it is not Android APK rollback.

**Not verified / gap**
- No Android APK upgrade compatibility test, previous-version reinstall/rollback drill, data migration rollback, or interrupted-update recovery evidence exists.
- Android signing secrets are not configured; release signing is not authorized.

**Status:** Android update/recovery acceptance PENDING. Do not represent the Windows package rollback helper as Android rollback support.

### 7. Release documentation and owner approval

**Prepared**
- QA matrix, rollback plan, Android signing instructions, threat model and project status documents exist.
- This audit records current evidence and the remaining gates.

**Pending**
- Final patched-head CI evidence.
- Supported-device statement based on actual testing.
- Known limitations and tested recovery instructions updated from physical evidence.
- Explicit owner approval before signing, merging, publication or release.

**Status:** Documentation baseline present; final release pack and owner approval PENDING.

## Scope exclusions retained

- Live Cross-Device Sync remains cancelled for first release. Preserve existing partial code; do not add transport/pairing.
- PC/Windows platform and PC theme work remain suspended. Preserve existing work; do not count it as a first-release blocker.
- USB encrypted backup/restore and separate physical secondary backup remain active.
- PR #5 must remain Draft and unmerged unless the owner separately authorizes a merge.

## Exact acceptance evidence still needed from the owner

1. Run the prepared Kaggle notebook with a legally usable, checksum-verified Qwen3-30B-A3B GGUF and compatible `llama-server`; retain the real smoke-test output and resource telemetry.
2. Approve the HTTPS ingress design/provider and provision the Android endpoint/token through a secure configuration path. No secrets in Git or chat.
3. Install the debug candidate on the actual Android phone and record launch, login, restart, offline and backup UI results.
4. Run encrypted backup/read-back/reconnect/restore on the target Pendrive and a physically separate secondary medium; record hashes and restore evidence.
5. Perform an Android upgrade/recovery test using non-production test data and record data integrity.
6. Review the final QA report and explicitly approve or reject signing/release.

## Evidence references

- CI run: `https://github.com/ahtesamulsadik-bot/Delta-AH-Intelligence/actions/runs/50364629054`
- Android debug artifact is available from the successful `android-build` job in run `50364629054`; build success is not physical installation evidence.
- Draft PR #5: `https://github.com/ahtesamulsadik-bot/Delta-AH-Intelligence/pull/5`
- Kaggle runtime notebook: `infrastructure/kaggle/delta_runtime.ipynb`
- USB physical evidence: `docs/hardware/ANDROID_REMOVABLE_STORAGE_ACCEPTANCE.md`
