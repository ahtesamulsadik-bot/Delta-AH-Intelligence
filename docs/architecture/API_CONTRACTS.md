# Delta API Contracts
Version: 0.1 — Draft

Base path: /api/v1

All endpoints require authenticated device or owner authorization,
except the health endpoint.

## Health
GET /health

Returns service status and version.

## Identity
GET /identity
GET /identity/profile

## Conversations
POST /conversations
GET /conversations
GET /conversations/{conversation_id}
POST /conversations/{conversation_id}/messages

## Model
GET /models
GET /models/active
POST /inference

## Memory
GET /memory
POST /memory
PATCH /memory/{memory_id}
DELETE /memory/{memory_id}

## Tasks
POST /tasks
GET /tasks
GET /tasks/{task_id}
PATCH /tasks/{task_id}

## Agents
GET /agents
POST /agents
GET /agents/{agent_id}

## Permissions
GET /permissions
POST /permissions/requests
POST /permissions/requests/{request_id}/approve

## Batch 7 — Web, Files & Document Library

Authenticated endpoints:
- GET /api/v1/documents/tools
- POST /api/v1/documents/permissions/grant
- POST /api/v1/documents/permissions/revoke
- POST /api/v1/documents/tasks
- POST /api/v1/documents/tasks/{task_id}/confirm
- POST /api/v1/documents/tasks/{task_id}/execute
- POST /api/v1/documents/uploads/prepare
- POST /api/v1/documents/uploads/commit

Registered document tools:
- files.list, files.read, files.write, files.update, files.move, files.duplicates.preview
- documents.ingest, documents.search, documents.generate
- web.search, web.fetch

Uploads are capped at 5 MiB and use SHA-256-bound, one-use owner confirmation. File writes, hash-guarded updates, moves and document generation require one-use owner confirmation. Blind overwrites and automatic deletion are disabled. Web fetch accepts only public HTTP(S) destinations and revalidates redirects.

## Synchronization
POST /sync/changes
GET /sync/changes
POST /sync/resolve

## Security requirements
- Authenticated requests.
- Request validation.
- Per-device identity.
- Scoped permissions.
- Rate limiting.
- Audit logging.
- No credentials in URLs.
- No secret values in ordinary logs.

These contracts are drafts, not implemented endpoints.
