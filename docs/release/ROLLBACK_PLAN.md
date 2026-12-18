# Delta Batch 10 — Rollback Plan

> **Current owner scope override — 2026-12-19:** The first release is Android-first. PC/Windows platform work and physical PC acceptance are suspended; preserve existing PC code/package work for a future update. Live Cross-Device Sync is cancelled for this release; preserve local registry/offline-queue/conflict foundations but do not implement transport or pairing. Encrypted USB backup/restore and a physically separate secondary backup remain active. This notice supersedes conflicting older scope text below. See `docs/PROJECT_STATUS.md` and `docs/release/ANDROID_FIRST_RELEASE_AUDIT_2026-12-19.md`. PR #5 remains Draft and unmerged; no signing, publication or release is authorized.


This plan is a draft until exercised on the supported Android phone and Windows PC.

## Before an upgrade

1. Record the current application commit, package version and SHA-256.
2. Create a full-profile encrypted backup using a backup password distinct from the owner password.
3. Copy the same encrypted package to a physically separate secondary drive.
4. Read both files back and verify that their SHA-256 values match.
5. Keep the previous known-good application package and its checksum.
6. Do not delete isolated plaintext SQLite migration backups until a separate encrypted backup has been restored successfully and the owner approves retirement.

## Application rollback

1. Stop the Delta process and ensure no writes are in progress.
2. Preserve the current data directory as a forensic/rollback copy; do not overwrite it.
3. Reinstall or start the previous known-good package.
4. If the previous package can open the current encrypted data format, verify owner login, memory, document index, agent state and vault.
5. If it cannot read the newer format, do not attempt an automatic downgrade or plaintext fallback. Keep both data copies and restore a compatible full-profile backup into the previous version only after format compatibility is verified.
6. Confirm the model gateway reports its actual state and that owner permissions remain intact.

## Data restore

1. Use the secondary physical backup if the primary device/media is unavailable.
2. Verify the package checksum and owner binding.
3. Preview the backup; check section counts and creation date.
4. Confirm the target owner identity and explicitly approve restore.
5. Verify memory, documents, agents, tasks, proposals, vault and chat after restore.
6. Retain the backup package and previous data copy until the owner confirms recovery.

## Failure handling

- Authentication or integrity failures must fail closed.
- Do not delete or replace the source backup on failed restore.
- Do not automatically resolve sync conflicts.
- Do not automatically delete plaintext migration rollback files.
- Record the commit, error, affected store and recovery action without logging secrets or recovery codes.

## Acceptance evidence required

- Successful rollback to the previous Android build.
- Successful rollback to the previous Windows package.
- Successful restore from the secondary physical drive.
- Verified password recovery after rollback.
- No missing, duplicated or exposed profile data.
- Owner acceptance recorded before release.
