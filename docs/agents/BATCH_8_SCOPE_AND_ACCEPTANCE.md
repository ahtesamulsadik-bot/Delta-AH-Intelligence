# Batch 8 — Agents & Improvement Workflow

Status: Integrated owner API, Batch 6/7 tool authorization adapter and durable state implemented; latest task API test and owner review remain pending.
Working branch: `batch-8-agents-improvement-workflow`.
Authority: Delta Master Project Charter & 10-Batch Development Plan, Batch 8.

## Deliverable

A bounded multi-agent task prototype and an owner-reviewed improvement report. Agents must not autonomously change permissions, apply software/model changes, or release a new version.

## Locked scope

1. Dynamic specialist-agent creation from validated configuration and approved templates.
2. Shared task state with explicit ownership, bounded lifecycle and conflict-safe updates.
3. Agent permission inheritance that can only preserve or reduce the creator's effective permissions.
4. Self-evaluation against explicit task criteria, evidence and safety checks.
5. Next-version improvement proposals with impact, evidence, risks, tests and rollback notes.
6. A repeatable evaluation harness for multi-agent task workflows.
7. An owner-reviewed improvement report.

## Architecture boundaries

- Reuse Batch 6 task planner, typed tool registry, permission policy, one-use confirmations and audit log. Agents have no parallel tool-execution path.
- Reuse Batch 7 document and web workflows only through their existing authenticated, permissioned interfaces.
- Agent definitions are data/configuration, not dynamically imported Python, shell scripts or executable plugins.
- Each agent has a stable ID, role, bounded instructions, allowed task types, creator/parent identity, inherited capability ceiling, lifecycle state and version.
- Shared task state is versioned and includes task ID, parent task ID, owner, assigned agents, status, bounded input/output references, evidence references, timestamps and optimistic version number.
- Agent output is untrusted data; it cannot override policy, grant permissions, approve confirmations or modify another agent's instructions.
- A child agent's effective capabilities must be a subset of its parent's effective capabilities. No privilege escalation or capability union is allowed.
- Revoking a parent grant or disabling an agent invalidates descendant work and pending confirmations tied to that grant.
- Audit state transitions, delegation, permission decisions, evaluation results and proposals without logging secrets or full private documents.

## Security and privacy invariants

- Owner authentication is required for agent administration and task execution.
- Default agent capabilities are empty/read-only. Write, web, file or other tools require explicit owner-granted capabilities through the Batch 6 policy.
- Agents cannot grant/revoke permissions, mint/consume owner confirmations, approve proposals or bypass task confirmation gates.
- Sensitive/destructive actions remain owner-confirmed at execution time and bound to exact arguments and current resource hashes where applicable.
- Bound agent count, delegation depth, tasks per agent, task/input/output size, execution time, retries, evaluation cases and retained history.
- Reject cyclic delegation, stale task versions, duplicate agent IDs, invalid roles and unsupported capability names.
- No arbitrary code execution, shell access, hidden network access, credential exposure or unrestricted file access.
- Treat tool results, documents and web content as untrusted input; preserve instruction/data separation.
- Fail closed when authentication, permission checks, audit/state persistence or quotas are unavailable.
- Evaluation logs store references and hashes where possible, not credentials or full source documents.

## Evaluation harness

- Deterministic unit/integration fixtures work without a live model or paid external API.
- Evaluate task completion, evidence quality, source attribution, permission compliance, confirmation handling, delegation bounds, failure recovery and reproducibility.
- Include adversarial tests for prompt injection, permission escalation, cyclic delegation, stale state writes, revoked grants and prohibited-action requests.
- Report metrics, pass/fail, fixture/version and limitations. Agent self-scores are not proof of correctness.
- Real-model evaluation remains unverified until a supported model runtime is available and actually tested.

## Improvement workflow

- Agents may create proposals only. Each proposal includes problem, evidence, expected benefit, compatibility impact, security/privacy risks, test plan, rollback plan and affected components.
- Proposal states: draft, submitted, owner-approved, rejected, implemented, verified. Only the owner can approve.
- Approval is not implementation authorization for sensitive changes, permission changes, model changes or release actions; these remain separately owner-controlled.
- No automatic self-modification, model-weight training, merge, deployment or release.
- Produce an owner-reviewable report with proposal comparisons and evaluation evidence.

## Acceptance gates

- Dynamic agent creation validates schema, IDs, roles, quotas and capability ceilings.
- Agent permissions never exceed the creator's effective permissions; parent revocation cascades.
- Shared task state handles concurrent updates safely and rejects stale versions.
- Delegation is bounded, acyclic and auditable.
- Agents use only registered tools through Batch 6 authorization and confirmation boundaries.
- Self-evaluation is evidence-backed and cannot mark an unverified task as passed.
- Agents cannot approve or apply improvement proposals.
- Evaluation harness covers normal, failure and adversarial scenarios and produces deterministic reports.
- Windows Server 2025 / Python 3.12 CI passed 201 tests, one POSIX FIFO-only test skipped; `node --check web/app.js` passed (run `50266113227`).
- Owner reviews the final improvement report before Batch 8 closure.

## Explicit exclusions

Batch 9 encryption container, credential vault, USB portability, backup and sync; Batch 10 release packaging; autonomous permission changes, self-approval, automatic code changes, model-weight training, automatic merge/deploy/release, unrestricted agents, arbitrary shell/code execution and paid external AI services.

## Rollback

Disable the agent registry and delegation entry points, stop new agent tasks, revoke active agent grants and restore the last verified task-state snapshot. Batch 6 tools and Batch 7 workflows must remain usable without agents. Preserve proposals and evaluation reports as read-only records.

## Initial implementation sequence

1. Agent manifest/schema and validator.
2. Agent registry with create/list/disable lifecycle.
3. Shared task-state store with versioned transitions.
4. Permission inheritance and cascading revocation.
5. Delegation orchestrator through the existing task service.
6. Self-evaluation and proposal records.
7. Deterministic evaluation harness and owner report.


## Implementation checkpoint

- Completed: agent schema/registry, owner-authorized root creation, bounded child delegation, parent capability and task-type ceilings, cascading disable, shared in-memory task state with optimistic versions, evidence-gated completion, self-evaluation, owner-only proposal decisions, deterministic evaluation harness and audit-before-mutation hooks.
- Automated evidence: 201 tests passed, one platform-specific FIFO test skipped; UI JavaScript syntax check passed on Windows CI run `50266113227`.
- Completed in the integration checkpoint: owner-authenticated agent/task/proposal API, SQLite restart recovery, fail-closed permission adapter, Batch 6 ToolService bridge, one-use owner confirmation for write tools, task list/detail routes, concurrency and revocation tests.
- Latest completed full-suite evidence: 219 tests passed, one POSIX FIFO-only skip; node --check web/app.js passed (run 50275982528). The task-list/detail API change after that run is pending its own full-suite result.
- Owner review report: docs/agents/BATCH_8_IMPROVEMENT_REPORT.md.
- Agent state is owner-private but plaintext at rest until Batch 9. Batch 6 tool-task state remains process-local. No live model execution, autonomous code/model changes, merge, deployment or release is implemented.
