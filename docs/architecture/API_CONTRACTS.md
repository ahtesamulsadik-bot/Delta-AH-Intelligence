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
