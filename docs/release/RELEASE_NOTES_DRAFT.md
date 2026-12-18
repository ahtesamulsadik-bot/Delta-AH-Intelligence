# Delta — Unreleased Integration Candidate

This is a working release-notes draft for Batch 10. It is not a published release.

## Included capabilities under integration testing

- Owner-authenticated personal AI workspace and encrypted memory persistence.
- Web and local file workflows, document ingestion/search, specialist agents and owner-reviewed improvement proposals.
- Encrypted credential vault with explicit secret lookup.
- Encrypted full-profile backup/restore covering memory, documents, agents, tasks, proposals, vault and chat.
- Owner recovery-code, password rotation and recovery workflows.
- Android SAF primary/secondary backup handling with read-back checksum verification.
- Windows portable one-folder package build with localhost health smoke test and deterministic SHA-256 file-integrity manifest.

## Known limitations

- Live cross-device sync transport is not yet implemented; the offline queue and conflict-resolution primitive are local.
- Physical USB disconnect/reconnect, permission-loss and separate-device restore acceptance must be recorded on real supported hardware.
- The Windows package is unsigned and is not a production installer.
- Android debug APK is a test build, not a signed release.
- Model inference depends on a compatible local model server and available model files. No inference result is claimed unless a real runtime test succeeds.
- Windows/Android performance baselines and supported-device matrix are still being measured.
- Legacy SQLite migration backups remain isolated for rollback until an owner-approved retirement procedure is completed.

## Security and data migration

- Encrypted active stores fail closed on authentication or integrity errors.
- Legacy plaintext SQLite sources are not automatically deleted.
- Backup restore requires a valid preview and explicit owner approval.
- Keep an independent verified backup before any profile restore or migration-retirement operation.

## Release status

**Not released.** Version, release commit, package checksums, signing and publication will be recorded only after all critical QA gates pass and the owner approves release.
