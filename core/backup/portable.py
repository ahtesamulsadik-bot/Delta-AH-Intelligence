"""Device-independent encrypted backup format and merge rules.

Separate from core/memory/transfer.py, whose memory-only contract is unchanged.
Keys come only from the Backup Password; no device or session key is exported.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import struct
import uuid
from dataclasses import dataclass

from core.memory.privacy import contains_secret
from core.memory.record import check_record, parse_time
from core.memory.transfer import _classify

FORMAT = "delta-portable-backup"
FORMAT_VERSION = "1.0.0"
SCHEMA_VERSION = "1.0"
MAGIC = b"DLTBAK01"
MAX_PACKAGE_BYTES = 8 * 1024 * 1024
MAX_MESSAGES = 5000
REDACTED = "[redacted: possible credential]"
_SECTIONS = ("records", "history", "audit", "journal")
_AUDIT_KEYS = {"operation", "time", "record_count", "owner_id"}
# Argon2id (RFC 9106, low-memory profile): 3 passes, 64 MiB, 4 lanes.
_HEADER_FIXED = {"format": FORMAT, "version": 1, "kdf": "argon2id",
                 "t": 3, "m": 65536, "p": 4, "cipher": "AES-256-GCM"}


class BackupError(ValueError):
    """Messages must never include backup content or passwords."""


class BackupUnavailableError(RuntimeError):
    pass


@dataclass(frozen=True)
class Backup:
    manifest: dict
    records: list
    history: dict
    audit: list
    journal: dict | None


def _dump(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def check_password(password) -> None:
    if not isinstance(password, str) or not 12 <= len(password) <= 1024:
        raise BackupError("Backup password must contain 12 to 1024 characters.")


def _cipher(password: str, salt: bytes):
    try:
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        except ImportError:
            # Android uses the platform JCA AES-GCM provider through a Kotlin bridge.
            from com.ah.delta import DeltaCryptoBridge

            class AESGCM:
                def __init__(self, secret_key):
                    self._key = secret_key

                def encrypt(self, nonce, plaintext, associated_data):
                    return bytes(DeltaCryptoBridge.encrypt(
                        self._key, nonce, plaintext, associated_data
                    ))

                def decrypt(self, nonce, ciphertext, associated_data):
                    return bytes(DeltaCryptoBridge.decrypt(
                        self._key, nonce, ciphertext, associated_data
                    ))

        try:
            from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
        except ImportError:
            # Android's pure-Java Bouncy Castle bridge implements the same Argon2id v1.3
            # parameters. No weaker KDF fallback is permitted.
            from com.ah.delta import DeltaCryptoBridge
            key = bytes(DeltaCryptoBridge.deriveArgon2idKey(
                password.encode("utf-8"), salt, 32,
                _HEADER_FIXED["t"], _HEADER_FIXED["m"], _HEADER_FIXED["p"],
            ))
        else:
            key = Argon2id(
                salt=salt, length=32, iterations=_HEADER_FIXED["t"],
                lanes=_HEADER_FIXED["p"], memory_cost=_HEADER_FIXED["m"],
            ).derive(password.encode("utf-8"))
        return AESGCM(key)
    except Exception:
        # Fail closed: never fall back to a weaker KDF or unauthenticated cipher.
        raise BackupUnavailableError(
            "Argon2id/AES-256-GCM is unavailable. Check the Android crypto bridge, "
            "cryptography 44+ installation, and available memory."
        ) from None


def clean_journal(journal, *, redact: bool):
    """Return (validated copy or None, redacted count)."""
    if journal is None:
        return None, 0
    try:
        if journal["schema"] != 1:
            raise ValueError
        conversation_id = journal["conversation_id"]
        if not isinstance(conversation_id, str) or not 1 <= len(conversation_id) <= 128:
            raise ValueError
        messages = journal["messages"]
        if not isinstance(messages, list) or len(messages) > MAX_MESSAGES:
            raise ValueError
        cleaned, redacted = [], 0
        for message in messages:
            role, text = message["role"], message["text"]
            status = message.get("status", "complete")
            if (role not in ("user", "assistant") or not isinstance(text, str)
                    or status not in ("complete", "pending")):
                raise ValueError
            if contains_secret(text):
                if not redact:
                    raise ValueError
                text, redacted = REDACTED, redacted + 1
            cleaned.append({"role": role, "text": text, "status": status})
    except (KeyError, TypeError, ValueError, AttributeError):
        raise BackupError("Chat journal is invalid.") from None
    return {"schema": 1, "conversation_id": conversation_id,
            "messages": cleaned}, redacted


def _check_memory(owner_id, records, history, audit) -> None:
    if (not isinstance(records, list) or not isinstance(history, dict)
            or not isinstance(audit, list)):
        raise BackupError("Backup memory data has the wrong shape.")
    by_id = {}
    for record in records:
        _check_one(owner_id, record)
        if record["memory_id"] in by_id:
            raise BackupError("Backup repeats a record ID.")
        by_id[record["memory_id"]] = record
    for memory_id, versions in history.items():
        current = by_id.get(memory_id)
        if current is None or current["status"] == "deleted" or not isinstance(versions, list):
            raise BackupError("Backup history does not match its records.")
        for record in versions:
            _check_one(owner_id, record)
            if record["memory_id"] != memory_id:
                raise BackupError("Backup history does not match its records.")
    for entry in audit:
        if (not isinstance(entry, dict) or set(entry) - _AUDIT_KEYS
                or entry.get("owner_id") != owner_id or contains_secret(entry)):
            raise BackupError("Backup audit metadata is invalid.")


def _check_one(owner_id, record) -> None:
    try:
        check_record(record)
    except Exception:
        raise BackupError("Backup contains an invalid memory record.") from None
    if record["owner_id"] != owner_id or record["category"] == "working":
        raise BackupError("Backup contains a record that cannot be restored.")
    if record["status"] == "deleted" and record["content"] is not None:
        raise BackupError("Deleted records must have no content.")
    if contains_secret(record["content"]) or contains_secret(record["source"]):
        raise BackupError("Stopped: a credential was detected in memory.")


def build_backup(owner_id, state, journal, password, created_at):
    """Return (package bytes, summary). The result is re-opened to verify it."""
    check_password(password)
    records, history, audit = state
    records = sorted(records, key=lambda r: r["memory_id"])
    _check_memory(owner_id, records, history, audit)
    journal, redacted = clean_journal(journal, redact=True)
    values = {"records": records, "history": history,
              "audit": audit, "journal": journal}
    data = {name: _dump(values[name]) for name in _SECTIONS}
    manifest = {
        "format": FORMAT, "format_version": FORMAT_VERSION,
        "schema_version": SCHEMA_VERSION, "backup_id": f"backup_{uuid.uuid4().hex}",
        "created_at": created_at, "owner_id": owner_id,
        "counts": {
            "records": len(records),
            "history": sum(len(v) for v in history.values()),
            "audit": len(audit),
            "messages": len(journal["messages"]) if journal else 0,
        },
        "sha256": {name: hashlib.sha256(data[name]).hexdigest() for name in _SECTIONS},
    }
    plaintext = _dump({
        "manifest": manifest,
        "sections": {name: base64.b64encode(data[name]).decode("ascii")
                     for name in _SECTIONS},
    })
    salt, nonce = os.urandom(16), os.urandom(12)
    header = _dump({**_HEADER_FIXED,
                    "salt": base64.b64encode(salt).decode("ascii"),
                    "nonce": base64.b64encode(nonce).decode("ascii")})
    prefix = MAGIC + struct.pack(">I", len(header)) + header
    package = prefix + _cipher(password, salt).encrypt(nonce, plaintext, prefix)
    if len(package) > MAX_PACKAGE_BYTES:
        raise BackupError("Backup exceeds the 8 MiB limit.")
    open_backup(package, password, owner_id)
    return package, {**manifest["counts"], "redacted_messages": redacted,
                     "created_at": created_at}


def open_backup(package: bytes, password: str, owner_id: str) -> Backup:
    """Authenticate and fully validate. Changes nothing."""
    check_password(password)
    if (not package.startswith(MAGIC) or len(package) > MAX_PACKAGE_BYTES
            or len(package) < len(MAGIC) + 4 + 16):
        raise BackupError("This is not a supported Delta portable backup.")
    try:
        start = len(MAGIC) + 4
        length = struct.unpack(">I", package[len(MAGIC):start])[0]
        if not 0 < length <= 1024:
            raise ValueError
        header = json.loads(package[start:start + length])
        if (set(header) != set(_HEADER_FIXED) | {"salt", "nonce"}
                or any(header[k] != v for k, v in _HEADER_FIXED.items())):
            raise ValueError
        salt = base64.b64decode(header["salt"], validate=True)
        nonce = base64.b64decode(header["nonce"], validate=True)
        if len(salt) != 16 or len(nonce) != 12:
            raise ValueError
    except Exception:
        raise BackupError("Unsupported backup version or damaged header.") from None
    cipher = _cipher(password, salt)
    try:
        plaintext = cipher.decrypt(nonce, package[start + length:],
                                   package[:start + length])
    except Exception:
        raise BackupError("Wrong backup password or damaged file.") from None
    try:
        document = json.loads(plaintext)
        manifest = document["manifest"]
        if (manifest["format"] != FORMAT
                or manifest["format_version"] != FORMAT_VERSION
                or manifest["schema_version"] != SCHEMA_VERSION):
            raise ValueError
        values = {}
        for name in _SECTIONS:
            data = base64.b64decode(document["sections"][name], validate=True)
            if hashlib.sha256(data).hexdigest() != manifest["sha256"][name]:
                raise ValueError
            values[name] = json.loads(data)
        parse_time(manifest["created_at"])
        backup_owner = manifest["owner_id"]
        counts = manifest["counts"]
    except Exception:
        raise BackupError("Backup manifest, version or checksum is invalid.") from None
    if backup_owner != owner_id:
        raise BackupError("Backup belongs to a different owner.")
    _check_memory(owner_id, values["records"], values["history"], values["audit"])
    journal, _ = clean_journal(values["journal"], redact=False)
    actual = {
        "records": len(values["records"]),
        "history": sum(len(v) for v in values["history"].values()),
        "audit": len(values["audit"]),
        "messages": len(journal["messages"]) if journal else 0,
    }
    if counts != actual:
        raise BackupError("Backup record counts do not match.")
    return Backup(manifest, values["records"], values["history"],
                  values["audit"], journal)


def fingerprint(state) -> str:
    return hashlib.sha256(_dump(list(state))).hexdigest()


def plan_restore(store, backup: Backup) -> dict:
    """Group record IDs. Locally deleted records are always blocked."""
    plan = _classify(store, backup.records)
    incoming = {r["memory_id"]: r for r in backup.records}
    newer, kept = [], []
    for memory_id in plan.conflicts:
        local, record = store.get(memory_id), incoming[memory_id]
        is_newer = (
            local is not None and record["version"] > local["version"]
            and parse_time(record["updated_at"]) >= parse_time(local["updated_at"])
        )
        (newer if is_newer else kept).append(memory_id)
    return {"new": list(plan.new), "duplicates": list(plan.duplicates),
            "newer": newer, "kept_local": kept, "blocked": list(plan.blocked)}


def merge_state(state, backup: Backup, plan: dict, *, replace_newer: bool):
    """Build the post-restore state without touching the live store."""
    records_list, history, audit = state
    records = {r["memory_id"]: r for r in records_list}
    incoming = {r["memory_id"]: r for r in backup.records}
    replaced = set(plan["newer"]) if replace_newer else set()
    for memory_id in [*plan["new"], *plan["duplicates"], *replaced]:
        record = incoming[memory_id]
        if record["status"] == "deleted":
            records[memory_id] = record
            history.pop(memory_id, None)
            continue
        versions = list(history.get(memory_id, []))
        if memory_id in replaced:
            versions.append(records[memory_id])
        versions += backup.history.get(memory_id, [])
        unique = {_dump(v): v for v in versions if v != record}
        if unique:
            history[memory_id] = sorted(unique.values(), key=lambda v: v["version"])
        records[memory_id] = record
    audit = audit + [e for e in backup.audit if e not in audit]
    return list(records.values()), history, audit, len(plan["new"]), len(replaced)
