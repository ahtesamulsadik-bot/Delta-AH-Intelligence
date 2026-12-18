# Batch 3 security completion patch handoff

## Included implementation

- AES-256-GCM package sealer (`core/memory/crypto.py`), with random nonce,
  authenticated envelope, size limits, and fail-closed tamper handling.
- scrypt password verifier and derived memory key; short-lived, revocable
  owner sessions; session-bound owner/agent access (`core/memory/auth.py`).
- `MemoryService` now requires authenticated access by default. The explicit
  `require_authenticated=False` setting is retained only for isolated tests.
- Encrypted persistent store (`core/memory/persistent_store.py`) for records,
  history, and metadata-only audit events. Writes are atomic and restrictive
  file permissions are applied where supported.
- Production memory export/import rejects non-AES-256-GCM sealers.
- Identity reads require an authenticated session.
- New security tests and integration documentation.

## Validation performed in the patch workspace

- 28 memory lifecycle/retrieval/security tests passed.
- `compileall` passed for memory, identity, assistant-context, and tests.
- The full project suite could not be run in this workspace because the
  uploaded Batch 3 ZIP does not include the existing Batch 1 validator scripts
  or the Batch 2 `core/model_gateway` source. The user's Termux project has
  those files; run the full suite after applying this patch.
- Temporary validator stubs used only to run the uploaded memory tests were
  excluded from the deliverable.

## Remaining security work (not falsely claimed complete)

- Password/key rotation and recovery.
- Android Keystore / desktop OS keychain integration.
- Biometric unlock and login throttling.
- Cross-device secure key transfer and sync conflict handling.
- Preventing untrusted in-process plugins from importing internal Python
  modules; enforce this at the app/process boundary.
- Remote inference privacy policy: retrieved memory may be sent to the active
  model provider.

## Apply

Extract this ZIP at the repository root with overwrite enabled. It deliberately
omits `docs/PROJECT_STATUS.md` so the user's Batch 2 status edits are preserved.
No Git commit, push, Kaggle operation, or model download is included.
