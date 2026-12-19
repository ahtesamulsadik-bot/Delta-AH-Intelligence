# Batch 10 — Integration, QA & First Release

> **Current owner scope override — 2026-12-19:** The first release is Android-first. PC/Windows platform work and physical PC acceptance are suspended; preserve existing PC code/package work for a future update. Live Cross-Device Sync is cancelled for this release; preserve local registry/offline-queue/conflict foundations but do not implement transport or pairing. Encrypted USB backup/restore and a physically separate secondary backup remain active. This notice supersedes conflicting older scope text below. See `docs/PROJECT_STATUS.md` and `docs/release/ANDROID_FIRST_RELEASE_AUDIT_2026-12-19.md`. PR #5 remains Draft and unmerged; no signing, publication or release is authorized.


Status: Started as an integration/QA branch. No release is authorized or claimed.

## Master-plan scope

1. Integrate the accepted Batch 1–9 software components into one owner workflow.
2. Run full regression and security tests across memory, model gateway, voice, tools, documents, agents, vault, backup and restore.
3. Verify Android and Windows PC compatibility and record actual device/build evidence.
4. Profile startup time, memory use, storage use, backup/restore time and model gateway latency where available.
5. Produce installation packages and checksums for supported targets.
6. Prepare release notes, a supported-device matrix, known-limitations list and recovery guide.
7. Define and test rollback to the last verified stable build and data format.

## Locked release gates

- Android app installs, opens, authenticates and locks on the declared supported phone.
- Windows PC client/build installs and starts on a declared supported Windows version.
- Owner password and recovery-code workflows pass; incorrect credentials expose no personal data.
- USB primary and physically separate secondary backup writes are read-back verified.
- USB disconnect/reconnect does not corrupt the encrypted package; restore from the secondary device succeeds.
- Full-profile memory, documents, agents, tasks, proposals, vault and chat backup/restore pass end-to-end.
- Model gateway reports available/unavailable state honestly; no fake successful inference.
- Offline mode only exposes locally available features; live network sync is not claimed unless transport is implemented and tested.
- Tool and agent permissions remain least-privilege; sensitive/destructive operations require owner confirmation.
- All critical tests pass. Any unresolved critical/high security issue blocks release.

## Planned QA work

- Build a single integration test matrix for API, UI and persistence.
- Add end-to-end tests for first setup, login, logout, recovery, password rotation, file/document workflows, agent workflow and full-profile restore.
- Add Android Gradle build and Windows package/build verification to CI.
- Add repeatable performance probes with bounded thresholds; report actual measurements rather than estimates.
- Generate release manifest, package checksums, release notes and known limitations.
- Verify rollback using a retained previous package and a copy of test data.

## Current known limitations carried forward

- Live cross-device sync transport is not implemented; Batch 9 provides an encrypted offline queue and conflict-resolution primitive.
- Physical USB disconnect/reconnect and second-device restore require manual hardware acceptance.
- Model inference and Qwen3-30B-A3B runtime compatibility must be reported from real execution; Kaggle availability is not a permanent hosting guarantee.
- Windows/Android performance and supported device list must be measured, not assumed.
- Plaintext SQLite migration rollback backups remain isolated pending owner-approved retirement after a verified independent backup.

## Governance

- No signing, publishing, deployment or release without owner approval.
- Do not label a debug APK as a production release.
- Every release candidate must have a version, immutable commit SHA, checksums, test report, known limitations and rollback instructions.
- If any release gate fails, keep the candidate unreleased and record the blocker.
