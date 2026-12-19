# Delta — Official Architecture & Development Plan v1.3

**Owner:** AH SaDiK  
**Creator/community:** AH Intelligence  
**Approval:** Owner-approved on 2026-12-19  
**Status:** Official planning baseline.

## 1. Authority

This document is Delta's single source of truth for future architecture and development decisions. It supersedes the earlier Master Project Plan wherever they conflict. The previous ten-batch structure is retained unchanged.

Existing code and completed work are not automatically discarded. Audit and reuse compatible work; change only what is necessary. Conflicts are resolved in favour of this plan unless the owner approves a later revision.

## 2. Product direction

- First release is Android-first. The APK is a lightweight control centre, not the host for the large Qwen model.
- Primary model candidate: Qwen3-30B-A3B, subject to artifact, licence, runtime, memory and compatibility validation.
- Model files and primary local Delta data reside on the owner's 32 GB SD card.
- Inference uses on-demand cloud compute. No provider is selected by this plan.
- Cloud runtime may need a staged model copy; the SD card is not directly mounted into a remote cloud machine.
- Provider-specific details are hidden behind a provider-neutral gateway and adapters.
- PC/Windows work is suspended for first release. Preserve existing code; do not add PC-only scope or use PC physical acceptance as an Android-first release gate.
- Live cross-device sync is cancelled for first release. Preserve local queue/conflict primitives; do not add network pairing or transport.
- No signing, publication, deployment or release without explicit owner approval.

## 3. Storage architecture

### 3.1 SD card — primary storage

The 32 GB SD card is the primary local storage target for:
- Qwen model artifacts and manifests/checksums;
- encrypted Delta memory, conversations, profile, settings and agent state;
- encrypted credential-vault data;
- required metadata, logs and bounded cache.

Proposed logical layout:

    DELTA_STORAGE/
      models/qwen3-30b-a3b/
        model.gguf
        manifest.json
        checksums.sha256
      encrypted_data/
        memory/
        conversations/
        profile/
        settings/
        agent_state/
        credential_vault/
      cache/
      backups/
      logs/

This is a logical layout, not permission to store sensitive data in plaintext. Passwords and raw encryption keys must not be stored in plaintext on the SD card, in the APK or in the repository.

Before any large write or formatting operation:
1. Detect the actual filesystem.
2. Measure usable capacity and free space.
3. Verify exact model artifact size and file-splitting requirements.
4. Check filesystem single-file limits (FAT32 cannot hold a single file larger than 4 GiB; exFAT supports larger files).
5. Preserve sufficient free-space reserve.
6. Do not format or perform destructive changes without a verified backup and explicit owner approval.

No filesystem format is selected in this plan.

### 3.2 USB — one encrypted backup

The owner selected exactly one encrypted USB backup in addition to SD-card primary storage. A third physical backup medium is not mandatory.

Backup requirements:
- Owner-bound encrypted backup package.
- Integrity/checksum verification after writing and before restore.
- Read-back verification where supported by Android Storage Access Framework.
- Explicit owner confirmation for restore and destructive replacement.
- Recovery metadata and instructions.
- USB possession alone must not unlock personal data.

Whether large model artifacts are included in each backup is configurable, considering capacity and backup time. Personal Delta data must be covered. The backup process must report which sections were included.

## 4. Provider-neutral compute architecture

The APK communicates with Delta's stable application/model gateway contract. Provider-specific APIs remain behind adapters.

Core components:
- Provider Manager: selects an enabled compute adapter.
- Provider Adapter: translates the common contract to a provider's supported API/runtime.
- Connection Manager: opens, monitors and closes connections.
- Authentication Manager: handles short-lived credentials and secure session authentication.
- Model Transfer Manager: stages model artifacts, supports resumable transfer where available, and verifies SHA-256.
- Inference Router: routes requests to a ready model runtime.
- Session Manager: starts, monitors, times out and stops compute sessions.
- Health Monitor: reports provider, runtime and model readiness separately.

Common operations cover session start/status/stop, model readiness and inference requests. Exact wire schemas must be versioned and documented before implementation.

Provider changes must not require changes to the APK, canonical memory schema or model artifact format, provided the new provider supports the required runtime/model capabilities and the adapter satisfies the common contract. Provider-neutrality does not guarantee identical GPU capacity, quota, cost, storage persistence, networking or runtime support.

## 5. On-demand cloud lifecycle

1. User requests remote inference from the APK.
2. Gateway checks provider availability and required capacity.
3. Model Transfer Manager checks whether a verified model artifact is already staged.
4. If necessary, model is transferred/staged using resumable transfer where supported and checksum verification.
5. Runtime loads the model into cloud RAM/VRAM.
6. Authenticated inference requests are processed and responses returned to the APK.
7. On user stop or idle timeout, the session is shut down.
8. Short-lived credentials are revoked where supported and temporary data cleanup is requested/verified where provider APIs allow it.

The system must not claim a staged model copy was deleted merely because a session stopped. Provider storage retention and deletion semantics must be documented per adapter. Cloud compute is not assumed to be always available or free.

## 6. Android APK responsibilities

The APK remains lightweight and provides:
- owner login and session handling;
- text/voice chat UI and language/personality settings;
- memory/profile/settings controls;
- SD-card selection and storage status;
- model/provider connection status;
- cloud session start/stop and inference requests;
- clear online/offline/connecting/unavailable/error states.

The APK must not load the 30B model into phone RAM. Large inference is remote. Local features remain available when possible; unavailable remote inference must never be represented as a successful model response.

## 7. Security and data handling

- Password-derived key handling and authenticated encryption use vetted libraries and existing reviewed project primitives.
- Preserve purpose separation for memory, documents, agent state, vault and backup data.
- Keep provider secrets out of APK assets, source control and ordinary chat/memory.
- Use authenticated HTTPS for remote traffic.
- Use least privilege, short-lived credentials where supported, bounded requests, timeouts and strict response validation.
- Minimize personal data sent to cloud inference.
- Maintain audit records without recording passwords, raw keys or provider secrets.
- USB possession alone does not unlock the encrypted profile.
- Document recovery limitations; loss of both password and recovery material may make data unrecoverable.

## 8. Online and offline behaviour

Online mode may use remote inference when provider and model are ready. Offline mode retains locally available UI, memory and file features. Remote inference and online research must be shown as unavailable when no connection exists. Existing offline queue/conflict primitives may be preserved locally, but no live cross-device sync transport or pairing is in first-release scope.

## 9. Retained ten-batch development structure

1. Architecture & feasibility: architecture decisions, threat model, schemas and compatibility evidence.
2. Model gateway & inference: provider-neutral gateway, adapters, runtime readiness and graceful unavailable state.
3. Memory & identity: canonical profile, memory, identity manifest, encrypted persistence and migration.
4. Android & PC interfaces: Android-first client and SD-card storage integration; PC scope remains suspended.
5. Voice & personality: multilingual text/voice and owner-selected personality modes.
6. Tools, permissions & coding workspace: permission-bound tools, confirmations, audit and restricted execution.
7. Web, files & document library: owner-authorized file/document workflows, storage abstraction and bounded indexing.
8. Agents & improvement workflow: agents inherit owner permission policy; proposals require owner review.
9. Encryption, USB portability & sync: SD-card primary storage, one encrypted USB backup, recovery and local offline queue/conflict primitives; no live sync transport.
10. Integration, QA & first release: integrate the complete implementation, perform comprehensive QA, document limitations and prepare a release candidate only after gates pass.

Existing batch implementations and CI evidence must be audited. This plan does not falsely mark unverified physical or real-model behaviour as complete.

## 10. Owner-selected development and testing workflow

The owner selected a coding-first workflow:

**Complete all planned coding and implementation work across the ten-batch scope to 100% before starting the comprehensive testing phase.**

During implementation, only lightweight checks needed to prevent broken changes from accumulating are permitted (for example syntax/type checks, focused validation and build checks when authorised). These checks are not the comprehensive QA phase.

After implementation reaches 100%:
1. Freeze the implementation candidate.
2. Run the full functional, integration, security, regression, performance and compatibility test plan.
3. Fix discovered defects and repeat affected tests.
4. Produce evidence, limitations, recovery instructions and a final acceptance report.
5. Obtain explicit owner approval before signing, publishing or releasing.

Do not claim implementation is 100% complete based only on stubs, mocks, design documents or compilation. Real Qwen inference, provider ingress, physical Android operation, SD-card behaviour and USB restore require their own evidence. Physical checks requiring owner hardware must be reported as pending rather than fabricated.

## 11. Progress and governance

Every batch/workstream report must distinguish implementation progress, lightweight development validation, comprehensive QA status, real-provider/model evidence, physical-device/storage acceptance and unresolved limitations.

Progress percentages must reflect completed, evidence-backed tasks rather than unsupported estimates. Keep PROJECT_STATUS.md and CHANGELOG.md aligned with this plan. Owner approval is required for scope changes, destructive storage operations, sensitive permission changes, signing, publication and release.

## 12. Current implementation constraints

- Do not start Kaggle/Colab inference or another cloud session without the owner's decision.
- Do not format the SD card or write large model files before filesystem/capacity verification and owner confirmation.
- Do not perform an Android build without explicit owner authorization.
- Preserve existing PC and live-sync code, but do not expand those suspended/cancelled first-release scopes.
- Never claim a provider, model, backup, restore or physical workflow works without direct evidence.
