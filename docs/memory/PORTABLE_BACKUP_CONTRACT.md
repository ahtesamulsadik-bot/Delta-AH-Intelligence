# Delta Portable Backup Contract

Version 1.0.0. Implementation written; not yet tested.
The memory-only contract (MEMORY_EXPORT_IMPORT_CONTRACT.md) is unchanged.

## File
`DLTBAK01` | header length (4 bytes, big-endian) | JSON header | AES-256-GCM ciphertext.
The header holds Argon2id parameters (t=3, m=64 MiB, p=4), salt and nonce, and is
authenticated as AAD. Owner ID, counts and timestamps are inside the ciphertext.
Sections: records, history, audit, journal, each with SHA-256. Limit: 8 MiB.

## Restore rules
- Preview validates the whole file and changes nothing. It expires in 10 minutes.
- Owner approval is required. A change to live memory invalidates the preview.
- New records are added. Locally deleted records are never restored.
- Existing records change only if the backup is newer AND the owner opts in.
- Chat is replaced only if the owner opts in.
- Recovery copies: `<memory file>.pre-restore` (encrypted with the owner key; removed on
  the next memory deletion) and `delta-chat-journal.pre-restore` (Android app storage).
  Neither has a restore button. To recover memory manually, stop the server and copy the
  `.pre-restore` file over the memory file.

## Limitations
- A fresh or reset device has no deletion tombstones, so an old backup can bring back
  memories deleted after it was made. Check the date in the preview.
- Credential detection is pattern-based. Matching chat messages are redacted.
- Journal and password cross loopback HTTP unencrypted; another local process that
  takes port 8765 could receive them.
- Memory and chat are not one atomic transaction. An interrupted chat restore stays
  staged until the owner applies or discards it.
- Read-back verification may be served from cache; eject USB storage safely.
- The `.pre-restore` chat copy survives until the next chat restore.
- Old `export_memory` (DAG1) packages are not accepted by these endpoints.
- The destination must use the same DELTA_OWNER_ID.
