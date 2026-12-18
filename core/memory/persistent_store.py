"""Crash-safe encrypted persistence for Delta memory records and history."""

from __future__ import annotations

import copy
import json
import os
import tempfile
from pathlib import Path

from core.file_security import secure_private_path

from .record import MemoryValidationError, check_record
from .store import MemoryStore

_FORMAT = "delta-encrypted-memory-store"
_VERSION = 1
_MAX_FILE_BYTES = 129 * 1024 * 1024


class EncryptedMemoryStoreError(RuntimeError):
    pass


class EncryptedFileMemoryStore(MemoryStore):
    """Persist all memory state in one AES-GCM authenticated encrypted file.

    The caller must provide a real authenticated sealer, normally
    ``OwnerSession.sealer()``. The file is never written in plaintext.
    """

    def __init__(self, owner_id: str, path, sealer):
        super().__init__(owner_id)
        if not callable(getattr(sealer, "seal", None)) or not callable(getattr(sealer, "open", None)):
            raise TypeError("sealer must implement authenticated seal/open")
        if getattr(sealer, "algorithm", None) != "AES-256-GCM":
            raise ValueError("Persistent storage requires the AES-256-GCM production sealer.")
        self.path = Path(path)
        self.sealer = sealer
        if self.path.is_symlink():
            raise EncryptedMemoryStoreError("Memory store path must not be a symlink.")
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.path.parent.is_symlink():
            raise EncryptedMemoryStoreError("Memory store directory must not be a symlink.")
        secure_private_path(self.path.parent, directory=True)
        if self.path.exists():
            self._load()

    def _serialize(self, records, history, audit):
        payload = {
            "format": _FORMAT,
            "version": _VERSION,
            "owner_id": self.owner_id,
            "records": list(records.values()),
            "history": history,
            "audit": audit,
        }
        return json.dumps(payload, ensure_ascii=False, sort_keys=True,
                          separators=(",", ":"), allow_nan=False).encode("utf-8")

    @property
    def recovery_path(self) -> Path:
        """Encrypted copy of the state that existed before the last restore."""
        return self.path.with_name(self.path.name + ".pre-restore")

    def snapshot_state(self):
        """Consistent copy of (records, history, audit)."""
        with self._lock:
            return (copy.deepcopy(list(self._records.values())),
                    copy.deepcopy(self._history), copy.deepcopy(self.audit))

    def restore_state(self, records_list, history, audit):
        """Validate, keep a recovery snapshot, then replace the state atomically."""
        records_list, history, audit = copy.deepcopy((records_list, history, audit))
        records = self._validate_state(records_list, history, audit)
        with self._lock:
            current = self._serialize(self._records, self._history, self.audit)
            self._atomic_write(self.recovery_path, self.sealer.seal(current))
            if self.sealer.open(self.recovery_path.read_bytes()) != current:
                raise EncryptedMemoryStoreError("Recovery snapshot verification failed.")
            self._persist_state(records, history, audit)
            self._records, self._history, self.audit = records, history, audit

    def put_many(self, records):
        records = list(records)
        with self._lock:
            # A deletion must not leave the content behind in a recovery copy.
            if any(r["status"] == "deleted" for r in records):
                self.recovery_path.unlink(missing_ok=True)
            super().put_many(records)

    def _persist_state(self, records, history, audit):
        with self._lock:
            plaintext = self._serialize(records, history, audit)
            self._atomic_write(self.path, self.sealer.seal(plaintext))

    def _atomic_write(self, path, encrypted):
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        secure_private_path(path.parent, directory=True)
        fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.",
                                         dir=str(path.parent))
        try:
            if hasattr(os, "fchmod"):
                os.fchmod(fd, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(encrypted)
                stream.flush()
                os.fsync(stream.fileno())
            secure_private_path(temp_name)
            os.replace(temp_name, path)
            secure_private_path(path)
            if os.name != "nt":
                dir_fd = os.open(path.parent, os.O_RDONLY)
                try:
                    os.fsync(dir_fd)
                finally:
                    os.close(dir_fd)
        except Exception:
            try:
                os.close(fd)
            except OSError:
                pass
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise

    def _load(self):
        with self._lock:
            if self.path.is_symlink() or not self.path.is_file():
                raise EncryptedMemoryStoreError("Memory store must be a regular file.")
            if self.path.stat().st_size > _MAX_FILE_BYTES:
                raise EncryptedMemoryStoreError("Encrypted memory store exceeds size limit.")
            try:
                raw = self.path.read_bytes()
                payload = json.loads(self.sealer.open(raw))
                if (payload.get("format") != _FORMAT
                        or payload.get("version") != _VERSION
                        or payload.get("owner_id") != self.owner_id):
                    raise ValueError
                history = payload["history"]
                audit = payload["audit"]
                records = self._validate_state(payload["records"], history, audit)
            except Exception:
                raise EncryptedMemoryStoreError(
                    "Encrypted memory store cannot be authenticated or validated."
                ) from None
            self._records = records
            self._history = history
            self.audit = audit

    def _validate_state(self, records_list, history, audit):
        if not isinstance(records_list, list) or not isinstance(history, dict) or not isinstance(audit, list):
            raise ValueError
        records = {}
        for record in records_list:
            check_record(record)
            if record["owner_id"] != self.owner_id or record["memory_id"] in records:
                raise ValueError
            records[record["memory_id"]] = record
        for memory_id, versions in history.items():
            if not isinstance(memory_id, str) or not isinstance(versions, list):
                raise ValueError
            for record in versions:
                check_record(record)
                if record["owner_id"] != self.owner_id or record["memory_id"] != memory_id:
                    raise ValueError
        if any(not isinstance(item, dict) for item in audit):
            raise ValueError
        return records
