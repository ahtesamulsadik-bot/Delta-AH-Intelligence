# Batch 6 — Tools, Permissions & Coding Workspace

Status: Implementation complete — automated Windows verification passing; owner end-to-end acceptance remains pending. Untrusted code execution is disabled; no OS sandbox claim is made.
Baseline: `batch-5-ais` at `4540d4a7006b8bb50613a0f8cdf7338890846613`.
Working branch: `batch-6-tools-permissions-workspace`.

## Owner platform decision

- PC target OS for Batch 6 coding workspace and platform sandbox: **Windows**.
- Linux is not a required PC acceptance target for this batch.
- GitHub Actions acceptance runner is Windows (`windows-latest`) so the Python suite is exercised on the selected PC OS.
- Private local data uses owner-only Windows ACLs (owner SID and LocalSystem only), with inherited access removed and ACL entries verified through `icacls`. POSIX private files/directories use `0600`/`0700` modes.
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
7. A trusted developer/CI test runner, kept outside the owner-editable application tool registry until OS-level isolation is implemented and verified.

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
- The internal runner accepts only registered test targets and fixed argument templates. It is not exposed through the application registry because owner-editable workspace files could otherwise be imported and executed. No shell, shell interpolation, arbitrary executable path, or model-generated command string.
- Enforce execution timeout and output limits. Record exit status and a bounded output summary, not secrets or full sensitive file contents. Permission grants and pending tasks are currently process-local and reset when the application restarts.
- Audit records contain IDs, tool/action names, decision, timestamps, result status and safe metadata. Do not record passwords, bearer tokens, credential contents or raw private file contents.
- Encrypted memory and audit data enforce private filesystem access: POSIX uses `0600` files / `0700` directories; Windows resets inherited ACLs and grants full access only to the authenticated owner SID and LocalSystem, then verifies the resulting principals.
- Fail closed when authentication, policy, path validation, confirmation, audit persistence or runner limits are unavailable.
- Do not claim OS-level process isolation unless a platform sandbox is actually configured and verified. The initial runner is a restricted test harness, not a security boundary against malicious Python code. Untrusted code execution remains disabled until platform isolation is verified.

## 4. Initial capability model

- `workspace.list`: list entries inside the project workspace, excluding protected application state.
- `workspace.read`: read a bounded regular file inside the workspace.
- `workspace.write`: create/update a bounded regular file; requires exact owner confirmation.
- `tests.run`: not exposed to the application. The internal allowlisted runner is for trusted developer/CI use only and is not an OS sandbox.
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

Windows CI evidence: **127 tests passed** on Windows Server 2025, Python 3.12, commit `282c4dc670053c672291488e0ffe27721fc1fbcb` (push run `50234908795`; pull-request run `50234914910`). One FIFO-only test is skipped because Windows does not provide POSIX FIFOs. Coverage includes authenticated API integration, concurrent idempotency replay/current-state reporting, same-key conflict and malformed-key rejection, bounded task retention/HTTP capacity, capability enforcement, session/confirmation/permission expiry, audit-first execution/no-replay, workspace path protections, and runner timeout/output/exit handling. The Windows run also verifies owner-only ACLs for encrypted memory and audit files. The runner is deliberately limited to trusted allowlisted project tests; it is not an OS sandbox and arbitrary/untrusted code execution remains disabled. Output is continuously drained into a fixed-size memory buffer (no temporary-file spooling), and pending confirmation tickets are capped at 512 with expired entries pruned before issuance. **Remaining owner action:** review/accept the end-to-end coding-workspace workflow. No Kaggle work or deployment is required for this Windows CI result.
