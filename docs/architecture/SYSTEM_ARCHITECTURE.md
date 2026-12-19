# Delta System Architecture

**Version:** 1.3  
**Owner:** AH SaDiK  
**Creator/community:** AH Intelligence  
**Authority:** `docs/DELTA_ARCHITECTURE_PLAN_V1.3.md`

## 1. Product and first-release boundary

Delta is an owner-controlled personal AI assistant and agent system. The first release is Android-first. The APK is a lightweight control centre for owner authentication, chat, voice, memory/profile controls, storage status and remote model sessions. It does not load the Qwen3-30B-A3B model into phone RAM.

PC/Windows code is preserved but its first-release development is suspended. Live cross-device sync transport and pairing are cancelled for the first release; existing local offline queue and conflict-resolution primitives may remain.

## 2. High-level architecture

```text
Android control-centre APK
          |
          | authenticated application contract
          v
Delta Core API
  |-- Owner identity and encrypted profile
  |-- Memory and conversation services
  |-- Permission and confirmation boundary
  |-- Tool and document services
  |-- Agent and owner-review workflow
  |-- Audit and versioned state
  |
  v
Provider-neutral Model Gateway
  |-- Provider adapter contract
  |-- Provider selection and connection lifecycle (implementation work)
  |-- Authentication/session management (implementation work)
  |-- Model staging and integrity verification (implementation work)
  |-- Inference routing and health/readiness
  |
  v
On-demand cloud model runtime (provider not selected)

SD card: primary local model-artifact and encrypted personal-data storage
One encrypted USB: owner-bound portable backup
```

The architecture diagram identifies required responsibilities; it does not claim that every gateway lifecycle component or physical storage workflow is already implemented.

## 3. Model gateway and provider neutrality

Existing code provides a provider adapter protocol, a ModelGateway orchestrator, a llama.cpp adapter and an authenticated HTTPS adapter for a remote Delta Gateway contract. These are implementation foundations, not proof of a completed multi-provider lifecycle manager.

The v1.3 target separates provider management, adapter translation, connection lifecycle, authentication, model transfer/staging, inference routing, session management and health monitoring. Provider changes should not require APK, canonical memory-schema or model-artifact-format changes when the new provider supports the required runtime and contract.

Provider neutrality does not guarantee equal GPU capacity, quotas, cost, persistence, networking or runtime compatibility. No provider is selected. Real Qwen inference and Android remote access remain unverified.

## 4. Compute lifecycle

1. Owner requests remote inference.
2. Gateway checks provider availability and capacity.
3. Model staging checks for an already verified artifact.
4. If needed, transfer is resumed where supported and SHA-256 is verified.
5. Runtime loads the model into cloud RAM/VRAM.
6. Authenticated inference is routed through the gateway.
7. Owner stop or idle timeout shuts down the session.
8. Credential revocation and temporary-data cleanup are requested and verified where provider APIs support them.

Stopping a session is not proof that a provider deleted staged model files. Provider retention and deletion semantics must be documented by adapter.

## 5. Storage

The SD card is primary for model artifacts, manifests/checksums and encrypted Delta personal data. The logical layout is defined in the v1.3 plan. Before large writes, verify filesystem, usable capacity, exact artifact size, single-file limits and free-space reserve. Do not format or make destructive changes without a verified backup and explicit owner approval.

Exactly one encrypted USB backup is required. Personal Delta data must be included; model artifacts may be configurable. Backup writes require integrity/read-back verification where supported, and restore requires owner confirmation. USB possession alone does not unlock data.

## 6. Identity, memory and security

- Stable owner identity is separate from conversational memory.
- Personal memory, conversations, profile, settings, agent state and credential-vault data are encrypted at rest.
- Credential vault remains separate from ordinary chat and memory.
- Provider secrets are not stored in APK assets, source control or ordinary memory.
- Remote traffic uses authenticated HTTPS, bounded requests, timeouts and strict response validation.
- Agents inherit owner permission ceilings; consequential actions require explicit owner confirmation.
- Audit logs must not contain passwords, raw encryption keys or provider secrets.
- No consciousness claim is made.

## 7. Online and offline behaviour

Offline mode retains locally available UI, memory and file capabilities. Remote inference and online research must be clearly unavailable without a working connection. Local queue/conflict primitives may remain, but no first-release pairing or network sync transport is in scope.

## 8. Development and release governance

The ten-batch structure is retained. All planned implementation across the ten batches must reach 100% before comprehensive functional, integration, security, regression, performance and compatibility QA begins. Lightweight development checks remain permitted to prevent broken changes.

Physical Android, SD-card, USB and real-model behaviour require direct evidence. No signing, publication, deployment or release without explicit owner approval.
