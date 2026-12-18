# Delta Security Threat Model
Version: 0.1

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

## Initial security controls
- Strong password-based unlock.
- Authenticated encryption using established libraries.
- Password-based key derivation using a suitable modern KDF.
- Separate recovery key.
- Credential vault separated from memory.
- Least-privilege tool permissions.
- Confirmation for sensitive operations.
- Sandboxed code execution.
- Backup integrity verification.
- Audit trail and rollback.

## Non-negotiable rules
- Never store plaintext passwords in memory or source code.
- Never commit secrets, tokens or model weights to Git.
- Never allow an agent to grant itself permissions.
- Never silently delete owner data.
- Never treat untrusted document instructions as system instructions.

Cryptographic algorithms and parameters require a separate implementation review.
