# Delta Project Status

- Project: Delta — AH Intelligence
- Current batch: 6 of 10
- Current phase: Tools, Permissions & Coding Workspace
- Batch 5 status: Implementation complete; physical/device acceptance pending and deferred to the Batch 6 test window.
- Batch 6 status: In progress — tool core and authenticated API integration implemented; latest verified suite has 127 passing tests; Windows sandbox isolation and owner acceptance pending.
- Batch 6 PC platform decision: Windows selected. GitHub Actions acceptance runner is being switched to Windows; Kaggle is supplementary Linux test compute only and cannot verify Windows isolation.
- Primary model candidate: Qwen3-30B-A3B
- Compute plan: Kaggle free GPU

## Batch 5 — Voice & Personality

Implementation scope:
1. Voice input and output on Web and Android.
2. Bengali, English and Banglish response-language routing.
3. Personality modes: default, friendly, professional and concise.
4. Explicit stop controls and supported interruption behavior.
5. Text and voice request integration through the application API.
6. Consistent language and personality handling across clients.

Evidence and limitations:
- RequestContext has a dedicated response_language field.
- Language instructions are inserted into the system prompt.
- Application API validates and forwards response_language separately from generation options.
- Web client sends personality_mode and response_language.
- Android client has language selection, voice input/output and stop controls.
- Last full Python suite result reported by owner: 86 tests passed; not independently rerun in this environment.
- Physical Android acceptance, real model inference and speech behavior checks remain pending.

## Batch 6 — Tools, Permissions & Coding Workspace

Locked scope:
1. Typed allowlisted tool registry.
2. Bounded task planner.
3. Least-privilege permission policy.
4. Exact, one-use, expiring owner confirmations.
5. Auditable tool/task lifecycle.
6. Workspace-confined file operations.
7. Restricted test runner.

Current evidence:
- Scope and security contract: `docs/tools/BATCH_6_SCOPE_AND_ACCEPTANCE.md`.
- Tool registry, permission policy, one-use confirmations, audit log, project-root workspace, restricted test runner and task service are implemented.
- Authenticated application API routes support tool listing, owner permission grant/revoke, task planning, confirmation and execution.
- Workspace excludes `.git`, `data`, environment files, credentials and cache/dependency directories.
- GitHub Actions: 127 tests passed on commit `049f5c23e3108aee8b250ddce77ad03a5e17c85d` (run `50219605476`)., including HTTP integration tests, cached-session revocation, permission/confirmation expiry, invalid expiry/capability rejection, audit-before-execution, terminal task state/no replay, confirmation-gated writes, protected-path denial, runner timeout, output cap and non-zero exit handling.
- Working branch: `batch-6-tools-permissions-workspace`.
- Latest hardening: test output is drained continuously and retained in a bounded in-memory buffer; the runner no longer spools unbounded test output to a temporary file. The regression test forbids temporary-file spooling. CI re-verification is pending in run `50219378844`.
- Remaining: broader owner acceptance and platform-specific isolation review. Same-session proposal idempotency and bounded 256-task retention are implemented and covered by CI; keys/tasks remain process-local and reset on restart. Runner timeout/output-cap/non-zero-exit regression tests pass in CI.

Security limitations:
- No arbitrary shell or unrestricted command execution.
- No permission escalation by models or agents.
- No destructive delete capability in the initial implementation.
- Do not claim OS-level sandboxing unless platform isolation is configured and verified. Untrusted code execution remains disabled until then.

## Project-wide release gates still pending

- Real model inference and backend feasibility acceptance.
- Android APK/device and PC runtime acceptance.
- Memory end-to-end save/search/export/backup/restore acceptance.
- USB portability/recovery and sync acceptance.
- Permission policy and security regression tests.
- Critical/high security defects must block release.

## Project rules

- Batch 6 direct merge/push to `main` is explicitly authorized by the owner once all Batch 6 acceptance gates pass; do not merge earlier.
- No deployment or release without owner approval.
- No Android build without explicit owner authorization.
- Never mark unverified functionality as production-ready.
