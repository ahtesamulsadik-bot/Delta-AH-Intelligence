# Batch 6 — Tools, Permissions & Coding Workspace

Status: In progress — core implementation and automated verification passing; owner/platform acceptance and sandbox isolation remain pending.
Baseline: `batch-5-ais` at `4540d4a7006b8bb50613a0f8cdf7338890846613`.
Working branch: `batch-6-tools-permissions-workspace`.

## Owner platform decision

- PC target OS for Batch 6 coding workspace and platform sandbox: **Windows**.
- Linux is not a required PC acceptance target for this batch.
- GitHub Actions acceptance runner is Windows (`windows-latest`) so the Python suite is exercised on the selected PC OS.
- Kaggle may be used as a supplementary Linux-based environment for full-suite runs, stress/load tests, policy/path-validation tests and debugging. Kaggle results do not establish Windows OS-level isolation.
- Windows sandbox isolation must be implemented and verified on Windows before enabling execution of untrusted code.

## 1. Scope (locked to the Master Project Plan)

Batch 6 delivers:
1. A typed, allowlisted tool registry.
2. A task planner that validates one requested tool action into a bounded, inspectable task.
3. A least-privilege permission policy.
4. Explicit, one-use, expiring owner confirmations for consequential actions.
5. An audit log for tool requests, decisions, execution outcomes and failures.
6. A workspace whose file operations are confined to an owner-selected root.
7. A bounded test runner with explicit target and command allowlists.

The deliverable is safe file/code task execution with explicit boundaries.

## 2. Out of scope

- Web research, web browsing, source capture and document ingestion (Batch 7).
- Specialist-agent creation, multi-agent orchestration and self-improvement (Batch 8).
- Encrypted portable containers, credential vault, USB recovery and sync (Batch 9).
- Release packaging or first-release acceptance (Batch 10).
- Arbitrary shell access, unrestricted command execution, remote code execution, or a general-purpose plugin marketplace.
- Changes to model architecture, model weights, memory schema, Android UI, or voice/personality behavior.

## 3. Security invariants

- The registry is closed by default: only explicitly registered tool IDs can be invoked.
- Tool arguments are schema-validated and size-bounded before execution.
- A model/agent may propose a task but cannot grant permissions, approve a request, or mint a confirmation.
- Permission decisions are made by trusted application code using the authenticated owner session.
- Permissions are action- and resource-scoped; read, write, test execution and destructive operations are distinct capabilities.
- Consequential operations require an owner confirmation bound to the exact action, normalized arguments, actor and expiry. Confirmations are one-use and cannot be replayed.
- Denied requests never reach a tool handler.
- Persist `tool_started` before invoking a handler; if that audit write fails, do not execute. Mark handler failures terminal, and mark successful work completed before writing its completion audit so a logging failure cannot replay side effects.
- Workspace paths are confined to the project root; reject traversal, absolute paths, symlinks and special files. Exclude `.git`, `data`, environment files, credentials, caches and dependency folders from access and listings.
- The runner accepts only registered test targets and fixed argument templates. No shell, shell interpolation, arbitrary executable path, or model-generated command string.
- Enforce execution timeout and output limits. Record exit status and a bounded output summary, not secrets or full sensitive file contents. Permission grants and pending tasks are currently process-local and reset when the application restarts.
- Audit records contain IDs, tool/action names, decision, timestamps, result status and safe metadata. Do not record passwords, bearer tokens, credential contents or raw private file contents.
- Fail closed when authentication, policy, path validation, confirmation, audit persistence or runner limits are unavailable.
- Do not claim OS-level process isolation unless a platform sandbox is actually configured and verified. The initial runner is a restricted test harness, not a security boundary against malicious Python code. Untrusted code execution remains disabled until platform isolation is verified.

## 4. Initial capability model

- `workspace.list`: list entries inside the project workspace, excluding protected application state.
- `workspace.read`: read a bounded regular file inside the workspace.
- `workspace.write`: create/update a bounded regular file; requires exact owner confirmation.
- `tests.run`: run a registered test target using a fixed interpreter/module invocation; requires exact owner confirmation.
- `workspace.delete`: not exposed in the initial implementation. Destructive deletion is deferred rather than silently enabled.

The owner may later grant narrower or broader capabilities through trusted application controls. No self-service permission escalation is permitted.

## 5. Task lifecycle

`proposed → permission_checked → awaiting_confirmation (if required) → executing → completed/failed/denied`

Every transition is auditable. Each task ID is executable only once; completed or failed tasks cannot be replayed. API proposals may include a bounded `idempotency_key` (1–128 ASCII letters/digits or `._:-`). Within the same authenticated session, repeating the same key and identical normalized action returns the original task with its current lifecycle state; reusing the key for a different action returns HTTP 409. Capacity exhaustion returns HTTP 429. Proposal audit persistence must succeed before the task/key is retained. The idempotency map and tasks are process-local and reset on restart; cross-session/cross-restart deduplication is not claimed. Each session retains at most 256 tasks; when full, it evicts the oldest completed/failed task, but refuses new proposals if all retained tasks are still non-terminal. Confirmation is bound to one planned step; approving one step does not approve the whole task.

## 6. Verification requirements

Unit tests must cover:
- Unknown tool and malformed argument rejection.
- Permission denial and least-privilege boundaries.
- Owner-session expiry/revocation.
- Confirmation expiry, mismatch, replay and one-use behavior.
- Audit append integrity, bounded fields and secret redaction.
- Workspace traversal, absolute path, symlink escape, special-file and oversized-file rejection.
- Runner target/argument allowlists, timeout, output cap and non-zero exit handling.
- Task state transitions and failure/denial audit records.
- Idempotency: same-key same-action replay, same-key different-action conflict, malformed key rejection, and proposal-audit failure cleanup.
- No handler invocation after a policy or confirmation denial.

Integration tests must prove that authenticated API requests can list tools and plan/execute only permitted actions, while unauthenticated requests are rejected.

## 7. Acceptance and limitations

Batch 6 is not complete until implementation, automated tests and an owner-reviewed end-to-end test demonstrate the deliverable. Current automated evidence: 127 tests passed in GitHub Actions on commit `049f5c23e3108aee8b250ddce77ad03a5e17c85` (run `50219605476`), including authenticated API integration, concurrent idempotency replay and current-state reporting, same-key conflict/malformed-key rejection, bounded task retention and HTTP capacity status, registered-capability enforcement, session/confirmation/permission expiry, audit-first execution/no-replay, workspace path protections and bounded runner timeout/output/exit handling. Subsequent hardening replaced temporary-file output spooling with continuous pipe draining and a fixed-size in-memory capture; its regression test asserts that the runner does not use `TemporaryFile`. Pending confirmation tickets are also capped (512 by default), with expired entries pruned before issuance; capacity and expiry cleanup are regression-tested.
