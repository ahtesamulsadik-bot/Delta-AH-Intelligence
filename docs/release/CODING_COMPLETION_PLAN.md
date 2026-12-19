# Delta — Coding-Only Completion Plan

> **Current owner scope override — 2026-12-19:** The first release is Android-first. PC/Windows platform work and physical PC acceptance are suspended; preserve existing PC code/package work for a future update. Live Cross-Device Sync is cancelled for this release; preserve local registry/offline-queue/conflict foundations but do not implement transport or pairing. Encrypted USB backup/restore and a physically separate secondary backup remain active. This notice supersedes conflicting older scope text below. See `docs/PROJECT_STATUS.md` and `docs/release/ANDROID_FIRST_RELEASE_AUDIT_2026-12-19.md`. PR #5 remains Draft and unmerged; no signing, publication or release is authorized.


Owner: AH SaDiK  
Repository: `ahtesamulsadik-bot/Delta-AH-Intelligence`  
Working integration branch: `batch-10-integration-qa-first-release`

## Owner-approved execution order

The project is split into two sequential phases:

1. **Coding and software completion across all ten batches.** Finish, integrate and verify every task that can be implemented or tested in software/CI without the owner's physical phone, PC or USB hardware.
2. **Physical-device acceptance and project closure.** Only after the coding phase is complete, perform the remaining real-device, USB, recovery and cross-device acceptance checks with the owner. Close the project only after all required gates pass.

Do not treat a physical test as a software coding blocker if its test harness, diagnostics, recovery path or automation can be completed beforehand. Do not claim the physical test passed until it is actually performed.

## Working rules

- Audit current source, tests, CI and batch acceptance contracts before changing code.
- Preserve working features; make bounded changes and avoid unrelated rewrites.
- Add or update automated tests for each software change.
- Run the relevant full regression suite and platform CI after changes.
- Fix failures before integrating dependent work.
- Keep Batch 9 and Batch 10 draft until their coding and acceptance prerequisites are met; do not merge a branch with failing or unverified changes.
- Do not sign, publish or release an artifact without owner approval.
- Do not claim live model inference, live cross-device sync, OS sandboxing, physical USB safety or real-device compatibility unless the corresponding implementation and evidence exist.
- Keep secrets, signing keys and owner credentials out of source control and logs.

## Coding completion audit — all batches

### Batch 1 — Architecture and feasibility
- [ ] Reconcile architecture decisions with the implemented source and current platform constraints.
- [ ] Verify model candidate, license, quantization, runtime and compute assumptions using reproducible reports; distinguish verified facts from open assumptions.
- [ ] Ensure API/data contracts, threat model, dependency/license inventory and minimal end-to-end architecture documentation match the code.
- [ ] Add missing automated architecture/contract checks where practical.

### Batch 2 — Model gateway and inference
- [ ] Audit provider-neutral gateway, request/response normalization, timeouts, cancellation, health states and error handling.
- [ ] Implement or complete the selected inference adapter(s) and configuration without embedding credentials.
- [ ] Implement explicit online/offline/unavailable reporting and a truthful fallback path.
- [ ] Add deterministic adapter tests and integration tests using a local mock server.
- [ ] Verify a real model connection only where credentials/runtime and compute are legitimately available; mocks must never be reported as real inference.
- [ ] Document deployment/session limitations for temporary Kaggle compute and local PC inference.

### Batch 3 — Memory and identity
- [ ] Audit conversation persistence, structured memory, semantic retrieval, canonical IDs, migrations and owner profile behavior.
- [ ] Verify export/import, integrity checks, backup/restore interfaces and restart recovery in automated tests.
- [ ] Verify memory behavior after the Batch 9 encrypted-store migration and full-profile restore.
- [ ] Add missing regression tests for schema migration, corruption, interrupted writes and retrieval boundaries.

### Batch 4 — Android and PC interfaces
- [ ] Audit authentication/session lifecycle, shared profile contract, navigation and API error states.
- [ ] Complete software-side storage-provider abstractions, safe mount/unmount state handling and reconnect/error UX.
- [ ] Ensure Android and PC clients use consistent API/data contracts and expose capability limitations accurately.
- [ ] Add UI/API contract and lifecycle tests that can run in CI.
- [ ] Defer only actual installation, device behavior and physical USB interaction to Phase 2.

### Batch 5 — Voice and personality
- [ ] Audit voice input/output adapters, language routing (Bangla, Banglish and English), personality modes, stop/cancel behavior and request integration.
- [ ] Complete software-side permission, state, error and unavailable-provider handling.
- [ ] Add automated tests for language routing, cancellation, interrupted requests and text/voice parity.
- [ ] Keep real microphone, speaker, latency and recognition-quality acceptance for Phase 2.

### Batch 6 — Tools, permissions and coding workspace
- [ ] Audit tool registry, bounded planner, least-privilege grants, one-use confirmations, audit lifecycle and workspace confinement.
- [x] Decide and document the supported execution boundary: untrusted code execution is explicitly unsupported; the trusted-test-only runner is not an OS sandbox.
- [x] Lock application execution off: `tests.run` is absent from the application tool registry and agent capability ceiling, so it is inaccessible through owner-facing API and agent tool paths. Re-enable only after platform isolation is implemented and adversarially verified.
- [ ] Add regression tests for path traversal, symlinks, resource limits, permission revocation, replayed confirmations and process restart behavior.

### Batch 7 — Web, files and document library
- [ ] Audit source capture, SSRF protections, file operations, duplicate preview, ingestion, search and generation against the locked contract.
- [ ] Verify file size/time bounds, content-type handling, hash-guarded writes, confirmation expiry and untrusted-content boundaries.
- [ ] Verify document index backup, encrypted migration, restart recovery and restore.
- [ ] Fix any missing automated regression or security tests.

### Batch 8 — Agents and improvement workflow
- [ ] Audit dynamic agent creation, capability ceilings, permission inheritance/revocation, shared task state and optimistic concurrency.
- [ ] Complete deterministic evaluation harness and evidence-backed improvement reports.
- [ ] Verify proposal approval/rejection and that agents cannot approve their own proposals, expand permissions, modify stable weights or release versions.
- [ ] Add integration tests for concurrent tasks, persistence/restart, failure rollback and revoked permissions.
- [ ] Distinguish self-evaluation from externally verified task completion.

### Batch 9 — Encryption, USB portability and sync
- [ ] Audit encryption, key derivation/wrapping, recovery codes, password rotation, encrypted stores, full-profile backup and owner-approved restore.
- [ ] Complete software-side migration verification, integrity/read-back checks, rollback handling and safe cleanup workflow for isolated plaintext migration backups. Destructive cleanup must remain owner-confirmed.
- [ ] Complete offline queue durability, idempotency, version reconciliation and conflict-resolution tests.
- [ ] Implement and test any remaining software-side storage-provider and recovery diagnostics.
- [ ] Physical USB disconnect/reconnect, separate physical media and owner recovery drill remain Phase 2 only.

### Batch 10 — Integration, QA and first release
- [x] Implement deterministic SHA-256 package manifests, verification, fixed-slot package activation/rollback and interrupted-operation recovery; automated tests cover tamper rejection and recovery windows. This is package-level software automation, not process/service management or Android APK rollback.
- [x] OUT OF SCOPE for Android-first first release: Windows process stop/restart and Windows package update lifecycle. Preserve existing package code for a future PC update; do not count it as a release gate.
- [x] OUT OF SCOPE for first release by owner decision: live cross-device sync transport, pairing and network conflict tests. Preserve the local device registry, offline queue and conflict primitives; do not implement network transport in this release.
- [ ] Verify model gateway behavior and integration without representing mocks as live inference.
- [ ] Complete automated application/data rollback tests and artifact integrity/checksum verification.
- [ ] Keep Android release signing disabled until owner approval and signing-key custody are explicitly configured; release publication remains gated on physical acceptance and owner approval.

## Phase 1 completion criteria

The coding phase is complete only when:

1. Every applicable coding checklist item above is either implemented and tested, or explicitly marked out-of-scope with an owner-visible rationale.
2. All ten batch acceptance contracts and current implementation agree.
3. The full automated regression and security suites pass on the supported CI matrix, with every skip explained.
4. The Android build pipeline succeeds. Preserved Windows package CI is informational only and is not an Android-first release gate.
5. No known critical/high security defect remains open.
6. Documentation, changelog, project status, manifests and rollback instructions match the actual code.
7. The remaining work list contains only genuine physical-device/owner acceptance tasks and owner-gated signing/release actions.

## Phase 2 — physical acceptance (do not start until Phase 1 is complete)

- [ ] Install and launch the Android app on the owner's supported phone.
- [x] OUT OF SCOPE for first release: Windows PC installation and physical PC acceptance are suspended by owner decision.
- [ ] Verify login, password lock/unlock and recovery behavior on real devices.
- [ ] Test primary USB disconnect/reconnect, read-only media and permission-loss behavior.
- [ ] Verify backup to a physically separate secondary drive and restore on a separate device.
- [x] OUT OF SCOPE for first release: live cross-device synchronization acceptance is cancelled; USB backup/restore remains in scope.
- [ ] Measure device-level performance and voice behavior.
- [ ] Perform the owner recovery drill and full rollback drill.
- [ ] Record evidence, resolve failures, obtain owner approval and only then close the project/release.

## Current evidence snapshot

- Latest Batch 10 branch-head CI run `50364629054` on `b5246e7117091c8bf77b97650a570d888a1852ca`: all three jobs passed; 316 Python tests passed with one POSIX FIFO-only skip, Android debug build passed, and preserved Windows package job passed.
- Batch 9 physical acceptance is still outstanding.
- Batch 10 PR #5 remains draft and stacked on Batch 9 PR #4.
- This plan is a work-control document, not evidence that the unchecked items are complete.


## Audit checkpoint — 2026-12-18

- Added 4 MiB model-runtime response bounds with oversized-response regression coverage.
- Added remote HTTPS enforcement and URL/timeout validation to the llama.cpp adapter.
- Added application-level model readiness reporting and UI status display.
- Disabled untrusted test execution in application/agent tool surfaces; trusted developer/CI runner remains non-sandboxed.
- Latest verified CI on the current branch head is run `50364629054` (all three jobs passed). This checkpoint records implementation activity, not completion of the full ten-batch coding audit.
