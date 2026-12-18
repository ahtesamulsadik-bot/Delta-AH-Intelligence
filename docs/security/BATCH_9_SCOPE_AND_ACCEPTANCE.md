# Batch 9 — Encryption, USB Portability & Sync

Status: Initial security primitives implemented; integration and acceptance are pending.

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

## Not yet integrated / acceptance blockers

- Added encrypted active persistence for the Batch 7 document index and Batch 8 agent/task/proposal state. On first authenticated owner access, each store migrates to a purpose-separated AES-256-GCM file, reopens and verifies the encrypted payload, then isolates the original SQLite file as a `.plaintext-migration-backup`. The active application path no longer falls back to the SQLite source. Migration/restart/tamper tests have been added; latest CI is pending.
- Portable backup currently protects memory/history/audit/chat only; agent state, document index and vault are not yet included in a complete profile container.
- Android USB backup UI exists, but device-level disconnect/reconnect, read-back and recovery drills are not verified.
- Secondary backup copy policy, password rotation/recovery, and real cross-device sync transport remain pending.
- Offline queue is a persistence/reconciliation primitive; it does not claim live network synchronization.
- Password loss can make encrypted profile data unrecoverable. No recovery secret is generated or stored yet.

## Acceptance tests required

1. Wrong password, wrong owner, wrong purpose and tampering fail closed without exposing plaintext.
2. Document and agent stores migrate to encrypted files; raw storage inspection finds no indexed text or agent instructions.
3. A complete portable profile round-trips memory, documents, agents, vault entries and chat with checksums and owner binding.
4. USB write/read-back hash verification survives disconnect/reconnect and never overwrites an existing backup.
5. A secondary backup copy is independently readable and restore drill leaves current data intact until owner approval.
6. Offline queue survives restart; stale versions become conflicts; owner resolution is required.
7. Full regression suite and Android build/tests pass on supported runners.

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
