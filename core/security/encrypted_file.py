"""Atomic encrypted JSON files for owner-private Delta state."""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import threading

from core.file_security import secure_private_path


class EncryptedFileError(RuntimeError):
    """Raised when encrypted owner state cannot be safely read or written."""


class EncryptedJsonFile:
    def __init__(self, path, *, owner_id: str, format_name: str,
                 sealer, max_bytes: int = 8 * 1024 * 1024):
        if getattr(sealer, "algorithm", None) != "AES-256-GCM":
            raise ValueError("Encrypted state requires the AES-256-GCM sealer.")
        if not isinstance(owner_id, str) or not owner_id:
            raise ValueError("owner_id is required.")
        if not isinstance(format_name, str) or not format_name:
            raise ValueError("format_name is required.")
        if type(max_bytes) is not int or not 1024 <= max_bytes <= 128 * 1024 * 1024:
            raise ValueError("Invalid encrypted state size limit.")
        self.path = Path(path).expanduser()
        if self.path.is_symlink():
            raise EncryptedFileError("Encrypted state path cannot be a symlink.")
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.path.parent.is_symlink():
            raise EncryptedFileError("Encrypted state directory cannot be a symlink.")
        secure_private_path(self.path.parent, directory=True)
        self.owner_id = owner_id
        self.format_name = format_name
        self.sealer = sealer
        self.max_bytes = max_bytes
        self._lock = threading.RLock()

    def load(self):
        with self._lock:
            if not self.path.exists():
                return None
            try:
                if self.path.is_symlink() or not self.path.is_file():
                    raise ValueError
                secure_private_path(self.path)
                if self.path.stat().st_size > self.max_bytes:
                    raise ValueError
                value = json.loads(self.sealer.open(self.path.read_bytes()))
                if (not isinstance(value, dict)
                        or value.get("format") != self.format_name
                        or value.get("version") != 1
                        or value.get("owner_id") != self.owner_id):
                    raise ValueError
                return value
            except Exception:
                raise EncryptedFileError(
                    "Encrypted owner state failed authentication or validation."
                ) from None

    def save(self, payload):
        if not isinstance(payload, dict) or payload.get("owner_id") != self.owner_id:
            raise EncryptedFileError("Encrypted state ownership mismatch.")
        document = dict(payload)
        document.update({"format": self.format_name, "version": 1,
                         "owner_id": self.owner_id})
        try:
            plaintext = json.dumps(
                document, ensure_ascii=False, sort_keys=True,
                separators=(",", ":"), allow_nan=False,
            ).encode("utf-8")
            if len(plaintext) > self.max_bytes:
                raise ValueError
            encrypted = self.sealer.seal(plaintext)
            if len(encrypted) > self.max_bytes:
                raise ValueError
            with self._lock:
                if self.path.is_symlink():
                    raise ValueError
                fd, temp_name = tempfile.mkstemp(
                    prefix=f".{self.path.name}.", dir=str(self.path.parent)
                )
                try:
                    if hasattr(os, "fchmod"):
                        os.fchmod(fd, 0o600)
                    with os.fdopen(fd, "wb") as stream:
                        stream.write(encrypted)
                        stream.flush()
                        os.fsync(stream.fileno())
                    secure_private_path(temp_name)
                    os.replace(temp_name, self.path)
                    secure_private_path(self.path)
                    if os.name != "nt":
                        directory_fd = os.open(self.path.parent, os.O_RDONLY)
                        try:
                            os.fsync(directory_fd)
                        finally:
                            os.close(directory_fd)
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
        except EncryptedFileError:
            raise
        except Exception:
            raise EncryptedFileError("Encrypted owner state could not be persisted.") from None
