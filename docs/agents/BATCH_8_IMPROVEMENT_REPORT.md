# Batch 8 — Owner Improvement and Acceptance Report

**Current status (2026-12-21):** Batch 8 implementation is merged into `main` through PR #3 (merge `30f52c779a41c0ab756f32a09d6cfa359c956eba`). Later main-branch integration includes PR #27. The original “not closed or merged” status below is historical and no longer current. Automated CI has passed; physical/device and live-model acceptance are separate outstanding project gates.


## Executive summary

Batch 8 now has an authenticated owner-facing agent management API, bounded agent/task/proposal workflow, durable owner-private SQLite state, and an adapter that routes agent tool requests through the existing Batch 6 tool service. The permission path requires both the agent's inherited capability ceiling and an active owner-issued grant in the existing Batch 6/7 policy. Write-capable tool execution remains behind the existing one-use owner confirmation.

No autonomous model execution, automatic code changes, model-weight changes, merge, deployment or release is claimed.

## Implemented

- Specialist agent registry with owner-authorized root creation, validated roles and bounded instructions.
- Child delegation core with parent capability/task ceilings, depth limit and cascading disable.
- Shared task lifecycle with optimistic versions, owner access, evidence-gated completion and persisted state.
- Evidence-backed improvement proposals with owner-only decisions.
- Deterministic evaluation harness and self-evaluation separated from verified task completion.
- Authenticated API routes for agent creation/list/disable, permission grant/revoke, task create/list/detail/transition and proposal review.
- Owner-private SQLite persistence for agent, shared-task and proposal records; transactional replacement, integrity checks, schema/reference validation and restart recovery.
- Agent tool-service adapter for Batch 6 workspace tools and Batch 7 document tools.
- Agent tool authorization re-checks the agent ceiling and underlying owner grant before planning, confirmation and execution.
- One-use confirmation remains mandatory for registered write tools. Agents cannot create grants, issue owner confirmations, or bypass policy.
- Audit events are written before permission mutation; state mutation rolls back in memory if persistence fails.

## Verification evidence

- Windows Server 2025 / Python 3.12 GitHub Actions run 50276838064:
  - 223 tests passed.
  - 1 POSIX FIFO-only test skipped because the Windows runner does not support that special file.
  - node --check web/app.js passed.
- Earlier complete-suite run 50275731032: 217 tests passed, 1 platform-specific skip; JavaScript syntax check passed.
- Test coverage added for capability mapping, owner-only grants, inherited ceilings, real HTTP workspace/document tool routes, one-use Batch 6 confirmation, revoked grants, restart recovery, proposal submission/owner decision, persistence rollback, concurrent task updates, cascading disable and evidence-gated completion.

The task-list/detail API change passed in the full-suite run above.

## Security and privacy boundaries

- Agent state SQLite is restricted to the owner account and LocalSystem on Windows / owner-only permissions on POSIX.
- Agent state is plaintext at rest in this batch. Batch 9 encryption is still required.
- Agent tool tasks use the existing process-local Batch 6 ToolService task store. Shared agent/task/proposal records are durable; pending tool execution tasks are not guaranteed to survive process restart.
- The API is owner-authenticated. There is no separate agent credential/session system in this batch; tool plans and owner confirmations are mediated by the authenticated owner API.
- No arbitrary shell or dynamic code execution, autonomous permission changes, automatic proposal application, model training, merge, deployment or release.

## Remaining acceptance gates

1. Confirm the newest full-suite run for the task-list/detail API change passes.
2. Review the permission and confirmation flow and the plaintext-at-rest limitation.
3. Review the deterministic evaluation evidence and accept that live-model behavior remains unverified.
4. Owner acceptance is required before Batch 8 closure and before merging PR #3.

## Rollback

Disable the /api/v1/agents API entry points and stop new agent tool-task requests. Existing Batch 6 and Batch 7 endpoints remain independent. Preserve the owner-private SQLite file and audit log for investigation; do not delete records as part of rollback.
