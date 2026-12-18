# Delta Memory Retrieval and Lifecycle

Implements parts of MEMORY_DATA_CONTRACT.md. Code: `core/memory/`.

## Retrieval
- Filters: owner, actor permission, category, status, sensitivity, overridden topics.
- Levels: public < normal < private < sensitive. Unknown labels are never retrieved.
- `deleted` is never retrievable; `archived` only when requested.
- Ranking: relevance (token coverage + phrase bonus), source reliability
  (owner_explicit > owner_approved > document > other), recency, memory_id.
- With query text, records with no matching token are dropped.
- Results keep the full record, including provenance.

## Lifecycle
- `working` memory is never persisted.
- Agents need owner approval for long-term, sensitive, owner-sourced writes
  and for every update. Delete, export, import, history are owner only.
- `content.topic` marks facts that can conflict. Only an `owner_explicit`
  instruction supersedes (old record is archived, not merged).
- Delete purges content and history, leaving a content-free tombstone.

## Export / import
- Production exports should use `AESGCMSealer` from `core.memory.crypto`;
  test-only sealers are used only by unit tests.
- Import is preview first, owner approved, atomic. Conflicts stop it unless
  the owner chooses to skip them. Tombstoned records are never restored.

## Security and persistence
- `OwnerAuthenticator` uses scrypt and issues expiring/revocable sessions.
- `MemoryService` requires authenticated access by default. The explicit
  `require_authenticated=False` option is for isolated tests only.
- `EncryptedFileMemoryStore` persists records, history, and metadata-only
  audit entries in an AES-256-GCM encrypted file with atomic replacement.
- See `MEMORY_SECURITY_IMPLEMENTATION.md` for setup and security boundaries.

## Not implemented
- Key/password rotation, recovery, OS keystore integration, biometric unlock,
  multi-device key transfer, and login throttling.
- Semantic or cross-language retrieval (Banglish will not match Bangla).
- Automatic extraction or classification: the caller supplies the category.
- An imported deletion does not remove an active local record (conflict).
- Version history is not exported.
- Credential detection is pattern based: it can miss secrets and can reject
  harmless text such as "token is expired".
- Retrieved memory is sent to whichever model adapter is configured. A remote
  runtime therefore receives it.
