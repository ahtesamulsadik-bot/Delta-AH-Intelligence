# Delta Security Threat Model
Version: 0.2

## Assets to protect
- Owner identity and profile
- Conversations and memory
- Model configuration
- Credentials and tokens
- Documents and files
- USB backup data
- Device synchronization data
- Source code and release keys

## Main threats
- Unauthorized access to a device or USB drive
- Lost or stolen storage
- Credential leakage
- Malicious or compromised agents
- Unauthorized tool execution
- Sync conflicts or data corruption
- Malicious documents and web content
- Untrusted model output
- Accidental destructive operations

## Implemented security controls and explicit limits
- Strong password-based owner unlock and authenticated encryption for protected profile stores.
- Password-based key derivation using the configured modern KDF and a separately handled recovery code.
- Credential vault separated from ordinary memory.
- Least-privilege tool permissions and one-use owner confirmations for sensitive operations.
- Untrusted code execution is disabled in owner-facing application and agent APIs. The remaining trusted-test runner is not an OS sandbox; do not execute untrusted code through it.
- Encrypted backup integrity verification, owner-approved restore and rollback snapshots.
- Audit trail and verified package-manifest/rollback primitives.
- Offline sync queue is encrypted and conflict-aware, but live cross-device transport is not implemented.

## Non-negotiable rules
- Never store plaintext passwords in memory or source code.
- Never commit secrets, tokens or model weights to Git.
- Never allow an agent to grant itself permissions.
- Never silently delete owner data.
- Never treat untrusted document instructions as system instructions.
- Never claim OS-level sandboxing, live cross-device sync, physical USB safety or real-device compatibility without corresponding implementation and evidence.

Cryptographic algorithms and parameters require a separate implementation review. Physical device and recovery acceptance remain outstanding.
