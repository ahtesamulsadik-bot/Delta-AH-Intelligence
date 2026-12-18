# Delta PC Platform — Master System & Future Update Plan

**Project:** Delta — AH Intelligence  
**Owner:** AH SaDiK  
**Status:** SUSPENDED for the first release; existing implementation is preserved.  
**Planning date:** 2026-12-19  
**Scope authority:** This document records the owner's latest scope decision and supersedes earlier assumptions that PC completion is a first-release gate.

## 1. Executive decision

The PC platform, PC-specific theme/UI work, and further PC-focused system development are paused for the first release. This is a deferral, not deletion or abandonment.

Rules:
- Keep all PC-related code, tests, build scripts, documentation, and completed work in GitHub.
- Do not remove working PC code merely because PC is out of the first-release scope.
- Do not spend first-release development time completing PC-only features, Windows installer polish, PC theme redesign, or PC-specific acceptance.
- Preserve the PC architecture and future work in this document for a later update.
- Shared core features may continue only when they are necessary for the Android-first first release; avoid PC-only branches of that work.
- No PC release, signing, or publication is authorized by this document.

## 2. Intended future PC product

The planned PC target is **Windows**. The repository's Windows package documentation specifies Windows 10/11 x64 and Python 3.12 x64 for building the current portable package.

The future PC product is intended to provide a desktop interface to the same logical Delta identity and profile used by the Android client. It should reuse the shared application core, authentication, permission policy, model gateway, memory, agents, documents, encrypted profile, and backup contracts rather than creating a separate AI identity.

The original master charter describes the PC interface as a responsive web/PWA or desktop wrapper after validation. The current Batch 10 packaging work packages the local Python application API and web UI as a portable Windows one-folder application. The exact long-term desktop shell (PWA, wrapper, or native shell) remains a future architecture decision; it is not locked by the current package.

## 3. Intended PC system architecture

### 3.1 User interface
- Windows desktop entry point and packaged web UI.
- Chat, conversation history, memory access, files/documents, agents/tasks, settings, and owner permission prompts.
- Clear model availability and online/offline state.
- PC-specific theme, layout, accessibility, window lifecycle, and desktop interaction improvements are deferred.

### 3.2 Local application core
- Reuse the shared Python application API and core services.
- Keep owner authentication and session handling.
- Enforce least-privilege permissions and one-use confirmations for sensitive actions.
- Maintain audit events and truthful health/readiness reporting.
- The normal local API must remain bound to loopback by default. Do not expose it to a LAN or public network without a separately reviewed authenticated TLS design.

### 3.3 Model gateway
- Provider-neutral model adapter.
- Kaggle-hosted inference when available, subject to Kaggle session and quota limits.
- A local Windows llama.cpp-compatible runtime may be evaluated for capable PCs.
- Model files are external large artifacts; the current Windows package does not bundle Qwen weights or a llama-server executable and does not guarantee local inference.
- The actual Qwen3-30B-A3B runtime, quantization, memory requirements, and performance must be validated before claiming support.

### 3.4 Data and storage
- Store writable user data under the current user's LocalAppData, not beside the executable in protected install folders.
- Current package path convention: `%LOCALAPPDATA%\AH Intelligence\Delta\data`.
- Reuse encrypted memory/profile/document/agent/vault stores and authenticated backup/restore flows.
- Keep the USB drive as the planned portable master storage and a physically separate secondary backup as the recovery copy.
- Never place passwords, recovery codes, tokens, or private keys in plain text, ordinary chat logs, or package files.

### 3.5 Tools and agents
- Reuse the shared tool registry, permission policy, owner confirmation, audit log, and agent capability ceilings.
- Do not enable arbitrary shell or untrusted code execution.
- Do not claim OS-level sandboxing unless a real platform isolation boundary has been implemented and verified.

### 3.6 Updates and recovery
- Keep versioned package manifests and SHA-256 integrity verification.
- Preserve the existing candidate/current/previous package-slot workflow and interrupted-operation journal.
- A future Windows update manager must stop the running app safely, activate the candidate, start the app, check health, and automatically or owner-guidedly restore the prior package if health checks fail.
- Data-format rollback must be handled separately from binary rollback. Never downgrade encrypted data blindly.
- A physical Windows update/rollback drill is deferred until PC work resumes.

## 4. PC work already present — preserve it

The following work is present in the repository and must not be removed as part of this scope change.

### 4.1 Shared/core components used by PC
- Shared Python application API and local runtime entry point (`run_app.py`).
- Model gateway modules under `core/model_gateway/`, including provider adapter, llama.cpp adapter, configuration, health/readiness, and telemetry.
- Shared memory, identity, agents, task/proposal, document library, security, encrypted profile, backup and restore services.
- Web UI source under `web/`.
- Shared permission and tool boundaries from the earlier batches.

### 4.2 Windows package work on the Batch 10 branch
The current Batch 10 working branch is `batch-10-integration-qa-first-release`; its Draft PR is #5. The following PC work is documented on that branch:
- `packaging/windows/README.md`: portable unsigned one-folder package guidance.
- `scripts/build_windows.ps1`: Windows package build, packaged localhost health smoke test, manifest generation, and SHA-256 output.
- `requirements-windows-package.txt`: Windows packaging dependencies.
- `scripts/package_rollback.py`: verified candidate/current/previous package-slot activation, rollback, and interrupted-operation recovery.
- `packaging/windows/ROLLBACK.md`: manual activation and rollback procedure and limitations.
- `docs/release/ROLLBACK_PLAN.md`: broader application/data recovery plan.
- Release manifest generation and verification support.
- CI coverage for Windows packaging and smoke checks at recorded checkpoints.

These files are preserved on the Batch 10 branch. They are not automatically part of `main` because PR #5 remains a Draft and has not been merged. Do not merge PR #5 as a side effect of this scope change.

### 4.3 Known limits of the existing Windows work
- The package is unsigned and is not a production installer/release.
- It packages the local API and web UI, not the large model weights.
- A compatible local `llama-server` and model files are external dependencies.
- Local health smoke test proves package startup and localhost health only; it does not prove real model inference or full user acceptance.
- Package rollback helper does not stop/restart the running Windows process, install services, migrate user data, or verify post-activation application health.
- Windows physical installation, USB, backup/restore, performance, and rollback acceptance have not been completed.
- Android APK downgrade/rollback is not provided by the Windows package helper.

## 5. PC-only work deferred to a later update

When the owner resumes PC development, plan the work in this order:

1. **Desktop UX/theme:** settle the desktop shell, responsive layout, navigation, theme, accessibility, window sizing, and keyboard behavior.
2. **Windows runtime lifecycle:** controlled start/stop, single-instance behavior, process supervision, logs, crash recovery, and clean shutdown.
3. **Windows update manager:** signed/versioned package verification, safe process shutdown, atomic activation, post-start health checks, rollback, and recovery after interruption.
4. **Desktop integration:** startup behavior only with explicit owner choice, file picker integration, notifications where appropriate, and OS permission prompts.
5. **Local inference validation:** install and verify a compatible llama.cpp runtime and model variant on declared PC hardware; measure RAM/VRAM, speed, and stability.
6. **PC backup and recovery:** verify encrypted profile backup, USB read/write, secondary physical backup, restore, and data-format compatibility.
7. **Security review:** Windows ACLs, LocalAppData permissions, secret handling, package integrity, process/network exposure, and dependency review.
8. **Physical acceptance:** install, upgrade, restart, offline use, backup/restore, USB disconnect/reconnect, and rollback on an actual supported Windows PC.

Each future item requires implementation evidence, tests, known limitations, and owner acceptance. Do not mark PC support complete based only on CI.

## 6. First-release boundary

For the current first-release effort:
- PC theme and PC-only UI polish: **suspended**.
- New PC-only system features: **suspended**.
- Existing PC code and documents: **preserved**.
- Windows production release: **not in first-release scope**.
- Shared backend/model/security work: continue only where needed for the Android-first release.
- Android and shared core acceptance gates remain active.

## 7. Source references in the repository

- Master charter: `docs/PROJECT_STATUS.md` and the project master plan supplied by the owner.
- Windows package: `packaging/windows/README.md` (Batch 10 branch).
- Windows rollback: `packaging/windows/ROLLBACK.md` (Batch 10 branch).
- Package builder: `scripts/build_windows.ps1` (Batch 10 branch).
- Package rollback helper: `scripts/package_rollback.py` (Batch 10 branch).
- General rollback: `docs/release/ROLLBACK_PLAN.md` (Batch 10 branch).
- Model gateway: `core/model_gateway/`.
- Kaggle runtime: `infrastructure/kaggle/` and `scripts/kaggle_runtime.py`.

## 8. Resume rule

PC development resumes only after the owner explicitly requests it. At that time, re-audit the current `main` and preserved Batch 10 branch before coding, reconcile this plan with the then-current master charter, and select a bounded PC update batch. Do not assume this document grants permission to merge, sign, publish, or release anything.
