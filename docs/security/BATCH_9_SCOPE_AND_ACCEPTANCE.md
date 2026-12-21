# Batch 9 — Encryption, USB Portability & Sync

**Current status (2026-12-21):** Core SD-primary storage and encrypted document workspace implementation is merged to `main` through PR #18 (merge `94a98b21d773048e0a666ba47e50013f39f8de15`). Main push CI #789 passed Python tests and the Windows package; Android build was skipped on that push, while PR #27 CI #788 passed the Android build on its merged PR head. Physical USB disconnect/reconnect, separate-media restore and device recovery acceptance remain pending.


## Scope from the master plan

- Password unlock and encrypted data container.
- Credential vault.
- Secondary backup and recovery drill.
- Offline change queue and explicit conflict resolution.
- Verified encrypted portable profile and tested recovery procedure.

## Implemented in the initial checkpoint

- Purpose-separated AES-256-GCM session sealers for memory, agent state, document index, vault and sync data. The existing memory sealer retains its original key derivation and format.
- Atomic encrypted JSON persistence primitive with owner binding, authenticated decryption, restrictive file permissions, symlink rejection, size limits and fail-closed behavior.
- Owner-controlled encrypted credential vault. Secret values are returned only by explicit lookup; listing and audit metadata do not include secret values.
- Encrypted offline change queue with restart recovery, optimistic base versions, idempotent remote-match detection, and explicit owner-only keep-local / keep-remote conflict decisions.
- Automated tests cover vault confidentiality, tamper rejection, purpose separation, queue restart recovery, idempotency, conflict resolution and persistence rollback.
- Portable backup tests cover encrypted package confidentiality, journal credential redaction, wrong-password rejection, owner binding and authenticated-ciphertext tampering. Windows CI run 50281231040 passed 241 tests with one POSIX FIFO-only skip; JavaScript syntax check passed.

## Integrated in the current Batch 9 implementation

- Agent/task/proposal SQLite state migrates after owner authentication into purpose-separated encrypted persistence. The encrypted result is reopened and compared before the legacy database is isolated as a rollback copy.
- The Batch 7 document index follows the same verified encrypted migration. The active application path no longer reads the legacy SQLite file.
- A complete encrypted profile container now includes memory, document index, agents, shared tasks, improvement proposals, credential vault and server chat. Every section has a SHA-256 checksum; the manifest is owner-bound and the package uses Argon2id + AES-256-GCM.
- Full-profile restore has a session-bound, expiring preview token and explicit owner approval. The server takes rollback snapshots before applying the profile sections.
- Android Backup & Restore now creates the full-profile package, verifies the primary storage write after final rename, creates a second copy on a separately selected physical storage location, and lists backups from both locations for restore.
- Owner credentials now support a one-time high-entropy recovery code, password rotation without changing the underlying data key, and password recovery using the separately stored recovery code. Android and web first-setup flows show the code once; Android exposes password rotation and both clients expose recovery.
- The offline queue persists encrypted changes, detects stale versions and requires explicit owner conflict resolution. It remains a local queue/reconciliation primitive; live network sync transport is not claimed.
- Windows CI has passed the complete Python unittest suite and JavaScript syntax validation in run `50300327986`. A later full run and Android Gradle build are in progress; use their final conclusions before closure.

## Remaining acceptance boundary

- Physical USB disconnect/reconnect, read-only media, permission revocation and real-device restore must be tested on the supported Android phone and a separate physical backup device. GitHub CI cannot prove those hardware behaviors.
- The secondary backup location must be a different physical device/media, not merely another folder on the primary drive.
- Cross-device live sync transport and conflict reconciliation across two running devices remain a Batch 10 integration task; do not claim live sync from the local queue.
- Plaintext SQLite migration backups remain isolated for rollback. Do not delete them automatically; retirement requires owner-approved verification and a separate recovery copy.

## Acceptance tests

1. Wrong password, recovery code, owner, purpose and ciphertext tampering fail closed.
2. Document and agent stores migrate, reopen after restart and do not expose indexed text or agent instructions in active encrypted files.
3. Full-profile backup round-trips memory, documents, agents, tasks, proposals, vault and chat with owner binding and section checksums.
4. Full-profile restore requires a valid preview token and owner approval; invalid data is rejected and prior data is retained on failure.
5. Password rotation and recovery preserve the same underlying data key; old password stops working and new password/recovery code works.
6. Primary and secondary Android backup writes are read back and SHA-256 verified; existing backup files are not overwritten.
7. Physical USB disconnect/reconnect and actual second-device restore are manually verified before first-release approval.
8. Full Python regression, JavaScript syntax validation and Android debug build pass.

## Rollback

- Keep original files untouched until encrypted migration has been verified and owner-approved.
- For each store, write encrypted data to a new .enc path, read it back and verify the decrypted state before switching the active path.
- Preserve the prior owner-private file as a rollback copy only while migration is in progress; securely remove plaintext only after verified migration and owner approval.
- Disable sync queue processing if reconciliation or conflict tests fail. Never auto-apply conflicts.


## Batch 9 integration checkpoint — 2026-12-18

- `core/agents/storage.py` now provides `EncryptedAgentStateStore`; `AgentsApi` initializes it only after an authenticated owner session is available.
- Existing agent SQLite data is read and validated, written to the encrypted file, reopened and compared, then renamed to a non-active plaintext migration backup. An existing backup is never overwritten.
- `core/documents/encrypted_library.py` provides encrypted durable document indexing; `DocumentsApi` binds it to the authenticated session and the documents-purpose sealer.
- Existing document SQLite records are read, encrypted, reopened and compared before the old database is isolated as a plaintext migration backup.
- New tests cover agent/document migration, encrypted-at-rest content checks, restart recovery, wrong-purpose rejection and ciphertext tampering. GitHub Actions run for commit `989c66ef7c999a580813a26f393a2ac900fca51b` is pending.
- The plaintext migration backups remain present for rollback and must not be described as fully retired. Owner approval and a verified retirement procedure are still required before their deletion.
