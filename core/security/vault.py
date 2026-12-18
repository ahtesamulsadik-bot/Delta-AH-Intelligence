"""Owner-controlled encrypted credential vault; secrets are never logged."""
from __future__ import annotations

import copy
import re
import threading
import time

from .encrypted_file import EncryptedJsonFile


_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


class CredentialVaultError(ValueError):
    pass


class CredentialVault:
    MAX_ENTRIES = 128
    MAX_SECRET_BYTES = 8192

    def __init__(self, path, *, owner_id: str, sealer, audit=None):
        self._file = EncryptedJsonFile(
            path, owner_id=owner_id, format_name="delta-credential-vault",
            sealer=sealer, max_bytes=2 * 1024 * 1024,
        )
        self.owner_id = owner_id
        self.audit = audit
        self._lock = threading.RLock()
        loaded = self._file.load()
        self._entries = {} if loaded is None else self._validate_entries(loaded.get("entries"))
        if loaded is None:
            self._persist({})

    @staticmethod
    def _name(name):
        if not isinstance(name, str) or not _NAME.fullmatch(name):
            raise CredentialVaultError("Credential name is invalid.")
        return name

    def _validate_entries(self, entries):
        if not isinstance(entries, dict) or len(entries) > self.MAX_ENTRIES:
            raise CredentialVaultError("Credential vault contents are invalid.")
        result = {}
        for name, item in entries.items():
            self._name(name)
            if (not isinstance(item, dict)
                    or set(item) != {"username", "secret", "notes", "created_at", "updated_at"}
                    or not isinstance(item["username"], str)
                    or len(item["username"]) > 256
                    or not isinstance(item["secret"], str)
                    or not item["secret"]
                    or len(item["secret"].encode("utf-8")) > self.MAX_SECRET_BYTES
                    or not isinstance(item["notes"], str) or len(item["notes"]) > 1024
                    or type(item["created_at"]) not in (int, float)
                    or type(item["updated_at"]) not in (int, float)):
                raise CredentialVaultError("Credential vault contents are invalid.")
            result[name] = copy.deepcopy(item)
        return result

    def _persist(self, entries):
        self._file.save({"owner_id": self.owner_id, "entries": entries})

    def put(self, name, secret, *, username="", notes=""):
        name = self._name(name)
        if (not isinstance(secret, str) or not secret
                or len(secret.encode("utf-8")) > self.MAX_SECRET_BYTES
                or not isinstance(username, str) or len(username) > 256
                or not isinstance(notes, str) or len(notes) > 1024):
            raise CredentialVaultError("Credential fields are invalid.")
        with self._lock:
            if name not in self._entries and len(self._entries) >= self.MAX_ENTRIES:
                raise CredentialVaultError("Credential vault capacity reached.")
            now = time.time()
            old = self._entries.get(name)
            updated = dict(self._entries)
            updated[name] = {
                "username": username, "secret": secret, "notes": notes,
                "created_at": old["created_at"] if old else now,
                "updated_at": now,
            }
            self._persist(updated)
            self._entries = updated
            if self.audit:
                self.audit("credential_put", name=name)

    def get(self, name):
        name = self._name(name)
        with self._lock:
            item = self._entries.get(name)
            if item is None:
                raise CredentialVaultError("Credential was not found.")
            return copy.deepcopy(item)

    def list_entries(self):
        with self._lock:
            return [{"name": name, "created_at": item["created_at"],
                     "updated_at": item["updated_at"]}
                    for name, item in sorted(self._entries.items())]

    def delete(self, name):
        name = self._name(name)
        with self._lock:
            if name not in self._entries:
                return False
            updated = dict(self._entries)
            del updated[name]
            self._persist(updated)
            self._entries = updated
            if self.audit:
                self.audit("credential_delete", name=name)
            return True


    def export_entries(self):
        """Return a private in-memory snapshot for encrypted portable backup."""
        with self._lock:
            return [
                {"name": name, **copy.deepcopy(item), "owner_id": self.owner_id}
                for name, item in sorted(self._entries.items())
            ]

    def replace_entries(self, entries):
        """Atomically replace vault contents after full-profile validation."""
        if not isinstance(entries, list):
            raise CredentialVaultError("Credential vault import is invalid.")
        updated = {}
        for item in entries:
            if not isinstance(item, dict) or item.get("owner_id") != self.owner_id:
                raise CredentialVaultError("Credential vault owner mismatch.")
            value = {key: item.get(key) for key in (
                "username", "secret", "notes", "created_at", "updated_at"
            )}
            name = self._name(item.get("name"))
            if name in updated:
                raise CredentialVaultError("Credential vault contains duplicate names.")
            updated[name] = value
        checked = self._validate_entries(updated)
        with self._lock:
            self._persist(checked)
            self._entries = checked
