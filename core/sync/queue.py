"""Encrypted offline change queue and explicit version-conflict resolution."""
from __future__ import annotations

import copy
import hashlib
import json
import math
import threading
import time
import uuid

from core.security.encrypted_file import EncryptedJsonFile


class SyncQueueError(ValueError):
    pass


def _digest(value):
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class OfflineChangeQueue:
    MAX_CHANGES = 500
    MAX_PAYLOAD_BYTES = 256_000

    def __init__(self, path, *, owner_id: str, sealer):
        self.owner_id = owner_id
        self._file = EncryptedJsonFile(
            path, owner_id=owner_id, format_name="delta-offline-sync-queue",
            sealer=sealer, max_bytes=8 * 1024 * 1024,
        )
        self._lock = threading.RLock()
        loaded = self._file.load()
        self._changes = [] if loaded is None else self._validate(loaded.get("changes"))
        if loaded is None:
            self._persist(self._changes)

    def _validate(self, changes):
        if not isinstance(changes, list) or len(changes) > self.MAX_CHANGES:
            raise SyncQueueError("Offline sync queue is invalid or full.")
        seen, result = set(), []
        for item in changes:
            if (not isinstance(item, dict)
                    or set(item) != {"change_id", "entity_type", "entity_id", "operation",
                                     "base_version", "payload", "created_at", "state",
                                     "remote_version"}):
                raise SyncQueueError("Offline sync entry is invalid.")
            if (not isinstance(item["change_id"], str) or not item["change_id"]
                    or item["change_id"] in seen
                    or item["entity_type"] not in {"memory", "document", "agent"}
                    or not isinstance(item["entity_id"], str) or not item["entity_id"]
                    or item["operation"] not in {"upsert", "delete"}
                    or type(item["base_version"]) is not int or item["base_version"] < 0
                    or item["state"] not in {"pending", "ready", "conflict", "synced", "discarded"}
                    or type(item["created_at"]) not in (int, float)
                    or not math.isfinite(item["created_at"])):
                raise SyncQueueError("Offline sync entry is invalid.")
            if item["operation"] == "delete" and item["payload"] is not None:
                raise SyncQueueError("Delete entries cannot contain a payload.")
            if item["operation"] == "upsert":
                if not isinstance(item["payload"], dict):
                    raise SyncQueueError("Upsert entries require an object payload.")
                encoded = json.dumps(item["payload"], ensure_ascii=False,
                                     allow_nan=False).encode("utf-8")
                if len(encoded) > self.MAX_PAYLOAD_BYTES:
                    raise SyncQueueError("Offline change payload is oversized.")
            remote = item["remote_version"]
            if remote is not None and (type(remote) is not int or remote < 0):
                raise SyncQueueError("Remote version is invalid.")
            seen.add(item["change_id"])
            result.append(copy.deepcopy(item))
        return result

    def _persist(self, changes):
        self._file.save({"owner_id": self.owner_id, "changes": changes})

    def enqueue(self, *, entity_type, entity_id, operation, base_version, payload=None):
        item = {
            "change_id": "chg_" + uuid.uuid4().hex,
            "entity_type": entity_type, "entity_id": entity_id,
            "operation": operation, "base_version": base_version,
            "payload": copy.deepcopy(payload), "created_at": time.time(),
            "state": "pending", "remote_version": None,
        }
        with self._lock:
            checked = self._validate([*self._changes, item])
            if len(checked) > self.MAX_CHANGES:
                raise SyncQueueError("Offline sync queue capacity reached.")
            self._persist(checked)
            self._changes = checked
        return copy.deepcopy(item)

    def list_changes(self, *, include_resolved=False):
        with self._lock:
            values = self._changes if include_resolved else [
                item for item in self._changes
                if item["state"] not in {"synced", "discarded"}
            ]
            return copy.deepcopy(values)

    def reconcile(self, change_id, *, remote_version, remote_payload=None):
        with self._lock:
            updated = copy.deepcopy(self._changes)
            item = self._find_in(updated, change_id)
            if item["state"] != "pending":
                raise SyncQueueError("Only pending changes can be reconciled.")
            if remote_version is not None and (type(remote_version) is not int or remote_version < 0):
                raise SyncQueueError("Remote version is invalid.")
            if item["operation"] == "delete" and remote_version is None:
                item["state"] = "synced"
            elif (item["operation"] == "upsert" and remote_payload is not None
                  and _digest(item["payload"]) == _digest(remote_payload)):
                item["state"] = "synced"
                item["remote_version"] = remote_version
            elif ((remote_version is None and item["base_version"] == 0
                    and item["operation"] == "upsert")
                  or remote_version == item["base_version"]):
                item["state"] = "ready"
                item["remote_version"] = remote_version
            else:
                item["state"] = "conflict"
                item["remote_version"] = remote_version
            self._persist(updated)
            self._changes = updated
            return copy.deepcopy(item)

    def acknowledge(self, change_id, *, new_version):
        with self._lock:
            updated = copy.deepcopy(self._changes)
            item = self._find_in(updated, change_id)
            if item["state"] != "ready" or type(new_version) is not int or new_version <= item["base_version"]:
                raise SyncQueueError("Change is not ready for acknowledgement.")
            item["state"] = "synced"
            item["remote_version"] = new_version
            self._persist(updated)
            self._changes = updated
            return copy.deepcopy(item)

    def resolve_conflict(self, change_id, *, choice, owner_approved):
        if owner_approved is not True or choice not in {"keep_local", "keep_remote"}:
            raise SyncQueueError("Owner must explicitly choose a valid conflict resolution.")
        with self._lock:
            updated = copy.deepcopy(self._changes)
            item = self._find_in(updated, change_id)
            if item["state"] != "conflict":
                raise SyncQueueError("Change is not in conflict.")
            if choice == "keep_remote":
                item["state"] = "discarded"
            else:
                item["base_version"] = item["remote_version"] or 0
                item["remote_version"] = None
                item["state"] = "pending"
            self._persist(updated)
            self._changes = updated
            return copy.deepcopy(item)

    def _find_in(self, changes, change_id):
        if not isinstance(change_id, str):
            raise SyncQueueError("Change ID is invalid.")
        for item in changes:
            if item["change_id"] == change_id:
                return item
        raise SyncQueueError("Change was not found.")

    def _find(self, change_id):
        return self._find_in(self._changes, change_id)
