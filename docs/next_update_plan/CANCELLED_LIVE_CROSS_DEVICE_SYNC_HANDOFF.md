# Live Cross-Device Sync — Cancellation & Technical Handoff

**Project:** Delta — AH Intelligence  
**Status:** CANCELLED as a first-release software project by owner decision on 2026-12-19.  
**Code status:** Existing partial foundations are preserved; no deletion is authorized or required.  
**Purpose:** Detailed handoff so a future conversation can understand exactly what was built, what was not built, and why the feature is excluded.

## 1. Owner decision

The standalone software project named **Live Cross-Device Sync** is cancelled and removed from the active first-release target.

This means:
- Do not continue implementing live peer sync for the current first release.
- Do not add a sync listener, pairing flow, LAN transport, remote relay, or sync UI as part of current release work.
- Do not treat Live Cross-Device Sync as a remaining release blocker.
- Preserve existing sync code, tests, design documents, and encrypted offline queue as repository history/future reference.
- Do not delete or disable existing code unless a separate compatibility or security reason is identified and approved.
- Any future revival requires a new explicit owner decision and a fresh scope.

This cancellation is separate from the existing USB backup/restore feature. USB backup and restore remain part of the first-release storage/recovery scope.

## 2. What exists today

### 2.1 Device registry and identity foundations
The repository includes `core/sync/devices.py` and `core/sync/__init__.py` on the Batch 9/10 development line. The design and implementation cover persistent device identity and an encrypted paired-peer registry, with device status/revocation and allowed data scopes.

Important limitation: the existence of a local device registry does not prove two devices can discover, pair, authenticate, or communicate over a network.

### 2.2 Offline change queue
The repository includes `core/sync/queue.py` and tests including `tests/test_offline_sync_queue.py`. The queue provides encrypted persistent queued changes, bounded storage, version-divergence detection, idempotent acknowledgement, and explicit conflict-resolution primitives.

Important limitation: a local queue is not a transport. It does not deliver queued changes to another device by itself.

### 2.3 Design document
`docs/sync/LIVE_SYNC_TRANSPORT_DESIGN.md` describes a proposed direct owner-controlled LAN design, a separate narrow listener, authenticated pairing, TLS peer identity pinning, scoped data envelopes, retries, revocation, and acceptance gates.

This is a design proposal, not proof that the transport exists.

### 2.4 Related contracts and current application boundary
- `docs/architecture/API_CONTRACTS.md` lists `/sync/changes` and `/sync/resolve` as draft contracts.
- The regular application API is designed to remain loopback-only.
- The Android bootstrap binds the local application API to `127.0.0.1:8765`.
- Existing full-profile backup/restore is a password-protected, owner-confirmed transfer flow. It is not automatic live synchronization.

## 3. What was not implemented

The following capabilities are **not implemented and must not be described as working**:
1. Live network peer listener/transport.
2. Secure device-to-device pairing ceremony.
3. QR or one-time pairing challenge flow.
4. Mutual peer authentication over a network.
5. Bidirectional change exchange between independently running devices.
6. Automatic delivery/replay of offline queue entries to a peer.
7. Network-integrated conflict detection and owner resolution.
8. Peer discovery, reconnect lifecycle, retry/backoff across real devices.
9. Remote device revocation enforced at a live transport boundary.
10. End-to-end two-device integration/acceptance tests.

## 4. Security boundaries from the original design

If the feature is ever reconsidered:
- Never expose the ordinary application API to LAN as a shortcut.
- Use a separate, narrow, authenticated sync listener.
- Use maintained TLS/platform cryptography; do not invent cryptographic algorithms.
- A certificate fingerprint alone is not a complete authenticated pairing ceremony.
- Do not sync credential-vault secrets, owner passwords, recovery codes, session tokens, device private keys, model weights, caches, or logs by default.
- Keep device-local encryption keys local; use explicit authenticated data envelopes for any future cross-device transfer.
- Conflicts must not silently overwrite owner data.
- Revoked devices must not be able to establish new sessions.
- No paid relay, hosted service, public tunnel, or third-party always-on server was approved in the previous design.

These are preserved design notes, not authorization to restart development.

## 5. Why it is excluded from the first release

The first-release target has been narrowed. The owner has chosen to stop the standalone live-sync project and suspend PC-focused development for now. Live network sync is not required to deliver the current Android-first release candidate because encrypted USB backup/restore and a separate secondary backup provide the planned portable recovery path.

This does not imply that USB backup is the same as live sync. They are different capabilities:
- **USB backup/restore:** owner initiates a protected backup or restore using physical storage.
- **Live sync:** devices automatically exchange ongoing changes over a network.

Only the first remains in the active first-release target.

## 6. Repository preservation map

Preserve these existing paths and their history:
- `core/sync/devices.py`
- `core/sync/queue.py`
- `core/sync/__init__.py`
- `tests/test_sync_devices.py`
- `tests/test_offline_sync_queue.py`
- `docs/sync/LIVE_SYNC_TRANSPORT_DESIGN.md`

The exact presence of each file on `main` versus the Batch 10 working branch must be checked before future edits. PR #5 remains a Draft and is not merged by this cancellation.

## 7. Future revival checklist (not active work)

Only if the owner explicitly revives this project:
- Reconfirm supported device combinations and network scope.
- Reconfirm exact data scope and exclusions.
- Reconfirm pairing, revocation, offline replay, and conflict policies.
- Threat-model the separate listener and protocol.
- Implement in a dedicated branch with bounded changes.
- Prove real two-device pairing and bidirectional persistence.
- Prove rejection of unpaired/revoked peers and safe disconnect/restart recovery.
- Obtain owner acceptance before merging or releasing.

## 8. Current status summary

| Area | Status |
|---|---|
| Encrypted local device registry foundation | Existing partial implementation; preserve |
| Encrypted offline queue | Existing implementation; preserve |
| Conflict primitives | Existing local primitives; no live transport |
| Pairing and peer authentication | Not implemented |
| Live network transport | Not implemented |
| Automatic cross-device sync | Not implemented |
| First-release requirement | Cancelled / excluded |
| Future work | Only after fresh owner authorization |
