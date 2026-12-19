# Delta — Unreleased Integration Candidate

> **Current owner scope override — 2026-12-19:** The first release is Android-first. PC/Windows platform work and physical PC acceptance are suspended; preserve existing PC code/package work for a future update. Live Cross-Device Sync is cancelled for this release; preserve local registry/offline-queue/conflict foundations but do not implement transport or pairing. Encrypted USB backup/restore and a physically separate secondary backup remain active. This notice supersedes conflicting older scope text below. See `docs/PROJECT_STATUS.md` and `docs/release/ANDROID_FIRST_RELEASE_AUDIT_2026-12-19.md`. PR #5 remains Draft and unmerged; no signing, publication or release is authorized.


This is a working release-notes draft for Batch 10. It is not a published release.

## Included capabilities under integration testing

- Owner-authenticated personal AI workspace and encrypted memory persistence.
- Web and local file workflows, document ingestion/search, specialist agents and owner-reviewed improvement proposals.
- Encrypted credential vault with explicit secret lookup.
- Encrypted full-profile backup/restore covering memory, documents, agents, tasks, proposals, vault and chat.
- Owner recovery-code, password rotation and recovery workflows.
- Android SAF primary/secondary backup handling with read-back checksum verification.
- Android debug APK build for owner device acceptance; this is not a signed production release.
- Existing Windows portable package work is preserved for a future PC update and is not part of this first release.

## Known limitations

- Live Cross-Device Sync is cancelled for this first release; the local offline queue and conflict-resolution primitive are preserved but are not a network transport.
- Physical USB disconnect/reconnect, permission-loss and separate-device restore acceptance must be recorded on real supported hardware.
- Windows/PC support is deferred from this first release; the existing unsigned package is historical development evidence only.
- Android debug APK is a test build, not a signed release.
- Model inference depends on a compatible local model server and available model files. No inference result is claimed unless a real runtime test succeeds.
- Android performance and the supported-device matrix still require physical measurement. PC measurements are deferred.
- Legacy SQLite migration backups remain isolated for rollback until an owner-approved retirement procedure is completed.

## Security and data migration

- Encrypted active stores fail closed on authentication or integrity errors.
- Legacy plaintext SQLite sources are not automatically deleted.
- Backup restore requires a valid preview and explicit owner approval.
- Keep an independent verified backup before any profile restore or migration-retirement operation.

## Release status

**Not released.** Version, release commit, package checksums, signing and publication will be recorded only after all critical QA gates pass and the owner approves release.
