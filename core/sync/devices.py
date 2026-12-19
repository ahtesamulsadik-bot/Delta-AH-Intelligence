"""Encrypted registry for explicitly paired Delta sync peers.

Peer registration must only be called after the transport's authenticated pairing
ceremony has verified the remote device identity and certificate fingerprint.
"""
from __future__ import annotations

import copy
import math
import re
import threading
import time
import uuid

from core.security.encrypted_file import EncryptedJsonFile


class SyncDeviceError(ValueError):
    """Invalid or unauthorized sync-device registry operation."""


_FINGERPRINT = re.compile(r"^[0-9a-f]{64}$")
_DEVICE_ID = re.compile(r"^[A-Za-z0-9_-]{8,96}$")
_ALLOWED_SCOPES = frozenset({"memory", "documents", "agents", "chat"})
_MAX_PEERS = 16


class SyncDeviceRegistry:
    """Persist the local device identity and pinned, revocable peer identities."""

    def __init__(self, path, *, owner_id: str, sealer):
        self.owner_id = owner_id
        self._file = EncryptedJsonFile(
            path, owner_id=owner_id, format_name="delta-sync-devices",
            sealer=sealer, max_bytes=256 * 1024,
        )
        self._lock = threading.RLock()
        loaded = self._file.load()
        if loaded is None:
            state = {"local_device_id": "dev_" + uuid.uuid4().hex, "peers": []}
            self._persist(state)
            self._state = state
        else:
            self._state = self._validate(loaded)

    def _validate(self, state):
        if (not isinstance(state, dict)
                or set(state) != {"owner_id", "format", "version", "local_device_id", "peers"}
                or state.get("owner_id") != self.owner_id
                or state.get("format") != "delta-sync-devices"
                or state.get("version") != 1):
            raise SyncDeviceError("Sync device registry is invalid.")
        local_id = state["local_device_id"]
        peers = state["peers"]
        if not isinstance(local_id, str) or not _DEVICE_ID.fullmatch(local_id):
            raise SyncDeviceError("Local device identity is invalid.")
        if not isinstance(peers, list) or len(peers) > _MAX_PEERS:
            raise SyncDeviceError("Sync peer registry is invalid or full.")
        seen = set()
        checked = []
        for peer in peers:
            if (not isinstance(peer, dict)
                    or set(peer) != {"device_id", "certificate_sha256", "scopes",
                                     "paired_at", "revoked_at"}
                    or not isinstance(peer["device_id"], str)
                    or not _DEVICE_ID.fullmatch(peer["device_id"])
                    or peer["device_id"] == local_id
                    or peer["device_id"] in seen
                    or not isinstance(peer["certificate_sha256"], str)
                    or not _FINGERPRINT.fullmatch(peer["certificate_sha256"])
                    or not isinstance(peer["scopes"], list)
                    or not peer["scopes"]
                    or any(not isinstance(scope, str) for scope in peer["scopes"])
                    or len(peer["scopes"]) != len(set(peer["scopes"]))
                    or any(scope not in _ALLOWED_SCOPES for scope in peer["scopes"])
                    or type(peer["paired_at"]) not in (int, float)
                    or not math.isfinite(peer["paired_at"]) or peer["paired_at"] <= 0
                    or (peer["revoked_at"] is not None
                        and (type(peer["revoked_at"]) not in (int, float)
                             or not math.isfinite(peer["revoked_at"])
                             or peer["revoked_at"] < peer["paired_at"]))):
                raise SyncDeviceError("Sync peer record is invalid.")
            seen.add(peer["device_id"])
            checked.append(copy.deepcopy(peer))
        return {"local_device_id": local_id, "peers": checked}

    def _persist(self, state):
        self._file.save({"owner_id": self.owner_id, **state})

    @property
    def local_device_id(self):
        return self._state["local_device_id"]

    def list_peers(self, *, include_revoked=False):
        with self._lock:
            peers = self._state["peers"]
            if not include_revoked:
                peers = [peer for peer in peers if peer["revoked_at"] is None]
            return copy.deepcopy(peers)

    def register_paired_peer(self, *, device_id, certificate_sha256, scopes):
        """Register a peer only after an external authenticated pairing ceremony."""
        if not isinstance(device_id, str) or not _DEVICE_ID.fullmatch(device_id):
            raise SyncDeviceError("Peer device identity is invalid.")
        if device_id == self.local_device_id:
            raise SyncDeviceError("A device cannot pair with itself.")
        if (not isinstance(certificate_sha256, str)
                or not _FINGERPRINT.fullmatch(certificate_sha256)):
            raise SyncDeviceError("Peer certificate fingerprint is invalid.")
        if (not isinstance(scopes, (list, tuple)) or not scopes
                or len(scopes) != len(set(scopes))
                or any(scope not in _ALLOWED_SCOPES for scope in scopes)):
            raise SyncDeviceError("Peer sync scopes are invalid.")
        with self._lock:
            state = copy.deepcopy(self._state)
            existing = next((p for p in state["peers"] if p["device_id"] == device_id), None)
            if existing is not None:
                if existing["revoked_at"] is None:
                    raise SyncDeviceError("Peer is already paired.")
                state["peers"].remove(existing)
            if len(state["peers"]) >= _MAX_PEERS:
                raise SyncDeviceError("Sync peer registry capacity reached.")
            peer = {
                "device_id": device_id,
                "certificate_sha256": certificate_sha256,
                "scopes": sorted(scopes),
                "paired_at": time.time(),
                "revoked_at": None,
            }
            state["peers"].append(peer)
            self._persist(state)
            self._state = state
            return copy.deepcopy(peer)

    def is_authorized(self, *, device_id, certificate_sha256, scope):
        if scope not in _ALLOWED_SCOPES:
            return False
        with self._lock:
            for peer in self._state["peers"]:
                if peer["device_id"] != device_id or peer["revoked_at"] is not None:
                    continue
                # Exact fingerprint comparison is safe here: both values are fixed-length hex.
                return (peer["certificate_sha256"] == certificate_sha256
                        and scope in peer["scopes"])
        return False

    def revoke_peer(self, device_id):
        with self._lock:
            state = copy.deepcopy(self._state)
            peer = next((p for p in state["peers"] if p["device_id"] == device_id), None)
            if peer is None:
                raise SyncDeviceError("Paired device was not found.")
            if peer["revoked_at"] is None:
                peer["revoked_at"] = time.time()
            self._persist(state)
            self._state = state
            return copy.deepcopy(peer)
