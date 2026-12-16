# Delta Memory System Data Contract

Version: 1.0
Status: Batch 1 - Draft
Owner: AH SaDiK
Project: Delta / AH Intelligence

## 1. Purpose

Define a consistent, provider-independent data contract for
Delta's memory system across Android, PC and future clients.

The memory system must preserve useful context while protecting
owner privacy and maintaining user control.

## 2. Memory Categories

### 2.1 Conversation Memory
- Conversation identifiers
- Messages and timestamps
- Message roles
- Session metadata
- Conversation summaries

### 2.2 Long-term Personal Memory
- User-approved preferences
- Stable project context
- Important decisions
- User-approved facts
- Memory creation and update timestamps

### 2.3 Working Memory
- Active task context
- Temporary reasoning context
- Current project state
- Short-lived execution metadata

Working memory must not automatically become permanent memory.

### 2.4 Knowledge Memory
- Document references
- Source metadata
- Extracted knowledge
- Semantic retrieval metadata
- Links to original files

Knowledge memory must preserve source attribution.

## 3. Common Memory Record

Every persistent memory record should support:

- memory_id: unique identifier
- owner_id: owner identity reference
- category: memory category
- content: stored information
- created_at: creation timestamp
- updated_at: last update timestamp
- source: origin of information
- version: record version
- status: active, archived or deleted
- sensitivity: classification level

## 4. Memory Lifecycle

1. Capture
2. Validate
3. Classify
4. Apply permission policy
5. Store
6. Retrieve when relevant
7. Update or archive
8. Export or delete when requested

Memory extraction must not treat every conversation statement
as a permanent fact.

## 5. Memory Creation Rules

- Explicit owner instructions take priority.
- Temporary information should remain temporary.
- Uncertain information must retain uncertainty.
- Sensitive credentials must never enter ordinary memory.
- Memory updates must preserve provenance.
- Conflicting facts must not be silently merged.
- User-controlled deletion must be supported.

## 6. Retrieval Contract

Retrieval should consider:

- Semantic relevance
- Exact keyword matches
- Recency
- Memory category
- Source reliability
- Permission scope

Retrieved memories must not override current explicit instructions.

## 7. Privacy and Security

- Encrypt persistent personal memory at rest.
- Restrict access by owner identity and permission.
- Never store passwords, access tokens or private keys.
- Avoid logging full private memory content.
- Support export and deletion.
- Apply least-privilege access.
- Protect memory from unauthorized agent modification.

## 8. Versioning and Conflict Resolution

- Every persistent update must increment its version.
- Preserve update timestamps.
- Track the source of changes.
- Detect conflicting updates across devices.
- Do not silently overwrite conflicting owner data.
- Provide a recoverable previous version where practical.

## 9. Cross-device Synchronization

- Android and PC clients use the same logical memory identifiers.
- Synchronization must support offline changes.
- Conflict resolution must be explicit and auditable.
- Encrypted backups must preserve record metadata.
- USB storage acts as a portable backup, not an automatic
  guarantee of synchronization.

## 10. Backup and Restore

Export must preserve:
- Memory records
- Record identifiers
- Versions
- Timestamps
- Categories
- Source metadata

Restore must validate integrity and detect duplicate records.

Deletion and restoration must not silently reintroduce
records that the owner intentionally deleted.

## 11. Agent Permissions

- Agents may read only authorized memory categories.
- Agents cannot expand their own memory permissions.
- Persistent memory writes must follow the permission policy.
- High-impact memory changes require owner approval.
- All agent-originated updates must identify their source.

## 12. Acceptance Criteria

- Memory categories are clearly separated.
- Temporary context is not automatically permanent.
- Persistent records are versioned.
- Retrieval respects permissions.
- Cross-device conflicts are detectable.
- Export and restore preserve record identity.
- Sensitive credentials are excluded.
- Owner-controlled deletion is supported.

## 13. Implementation Status

This document defines the planned data contract only.

No memory database, embedding engine, synchronization
service or production memory API is claimed to be implemented.
