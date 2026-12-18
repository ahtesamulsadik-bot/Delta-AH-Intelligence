# Delta Memory Security Implementation

## Implemented

- Production package encryption: AES-256-GCM via the `cryptography` package.
  Each envelope uses a fresh random 96-bit nonce and an authenticated version
  header. Authentication failure is fail-closed; there is no plaintext or XOR
  fallback.
- Password-based owner authentication: scrypt derives a verifier and a
  separately domain-separated memory key. Only the salt and verifier are
  stored; the password is not persisted. Password verification uses
  constant-time comparison.
- Short-lived, revocable in-process owner sessions. The default
  `MemoryService` requires a session-backed `MemoryAccess`; direct construction
  of `MemoryAccess.owner()` is not accepted by the default service. Agent
  access is issued by an owner session with explicit category/sensitivity
  scopes. Identity reads also require a live authenticated session.
- Encrypted persistent memory store. Records, version history, and metadata-only
  audit entries are serialized into one AES-GCM encrypted file. Writes use a
  same-directory temporary file, restrictive permissions, fsync, and atomic
  replacement. A failed write does not update in-memory state.

## Setup

Install `requirements-memory-security.txt`. On first run, initialize
`OwnerAuthenticator(owner_id, credential_path)` with a strong owner password.
On subsequent runs, authenticate to obtain an `OwnerSession`; use
`session.sealer()` with `EncryptedFileMemoryStore` and `session.owner_access()`
with `MemoryService`.

The credential file and encrypted memory file should be stored in the
application's private data directory, not in a public shared folder or on an
untrusted removable drive. Back up the encrypted files separately. Losing the
password means the encrypted memory cannot be recovered.

## Security boundaries and remaining work

- Python cannot guarantee zeroization of immutable password/key byte strings;
  process memory and device compromise remain outside this module's protection.
- Password reset/rotation, key rotation, multi-device key transfer, recovery,
  OS keystore integration, biometric unlock, and login throttling are not
  implemented.
- The app must never expose `MemoryAccess` construction or the in-process
  store directly to untrusted plugins/agents. Route all access through the
  authenticated application boundary.
- File encryption protects data at rest, not memory after it is decrypted for
  an active session. Remote inference providers may receive retrieved memory.
- Existing test-only `FakeSealer` instances are deliberately not accepted by
  `EncryptedFileMemoryStore`; they must never be used outside tests.

## Minimal integration example

```python
from getpass import getpass
from pathlib import Path

from core.memory import (
    EncryptedFileMemoryStore, MemoryService, OwnerAuthenticator,
)

owner_id = "owner_delta"
private_dir = Path.home() / ".delta-private"
private_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
auth = OwnerAuthenticator(owner_id, private_dir / "owner.auth")

# Run exactly once during first-time setup:
# auth.initialize(getpass("Create owner password: "))

session = auth.authenticate(getpass("Owner password: "))
store = EncryptedFileMemoryStore(
    owner_id, private_dir / "memory.enc", session.sealer()
)
service = MemoryService(store)  # authenticated access is required by default
access = session.owner_access()
```

Do not hardcode the password, put it in shell history, or send it to a model.
The example directory is private to the current OS user; the app should use
its platform-private application data directory in the final clients.
