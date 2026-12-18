"""Authenticated encrypted full-profile backup container.

All profile sections are serialized independently, checksummed, owner-bound and
encrypted together. Restore is a preview/approval operation owned by the caller.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import struct
import uuid

from .portable import _cipher, _HEADER_FIXED, BackupError, BackupUnavailableError, check_password

MAGIC = b"DLTPRF01"
MAX_PROFILE_BYTES = 16 * 1024 * 1024
SECTIONS = ("memory", "documents", "agents", "tasks", "proposals", "vault", "chat")


def _dump(value):
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True,
                          separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError):
        raise BackupError("Profile contains unsupported data.") from None


def _validate(owner_id, profile):
    if not isinstance(owner_id, str) or not owner_id or len(owner_id) > 128:
        raise BackupError("Profile owner is invalid.")
    if not isinstance(profile, dict) or set(profile) != set(SECTIONS):
        raise BackupError("Profile sections are incomplete.")
    for section in SECTIONS:
        value = profile[section]
        if section in ("memory", "documents", "agents", "tasks", "proposals", "vault"):
            if not isinstance(value, list) or len(value) > 10000:
                raise BackupError("Profile section exceeds its record limit.")
            for record in value:
                if not isinstance(record, dict):
                    raise BackupError("Profile section contains an invalid record.")
                if record.get("owner_id") not in (None, owner_id):
                    raise BackupError("Profile record belongs to a different owner.")
        elif not isinstance(value, dict):
            raise BackupError("Profile chat section is invalid.")
        else:
            messages = value.get("messages", [])
            if not isinstance(messages, list) or len(messages) > 5000:
                raise BackupError("Profile chat history is invalid or oversized.")
            for message in messages:
                if (not isinstance(message, dict)
                        or not isinstance(message.get("conversation_id"), str)
                        or not 1 <= len(message["conversation_id"]) <= 128
                        or message.get("role") not in ("user", "assistant")
                        or not isinstance(message.get("content"), str)
                        or len(message["content"]) > 100_000):
                    raise BackupError("Profile chat message is invalid.")
            journal = value.get("android_journal")
            if journal is not None and not isinstance(journal, dict):
                raise BackupError("Android chat journal is invalid.")
    return profile


def build_profile_backup(owner_id, profile, password, created_at):
    check_password(password)
    _validate(owner_id, profile)
    sections = {name: _dump(profile[name]) for name in SECTIONS}
    manifest = {
        "format": "delta-full-profile", "version": 1,
        "backup_id": "profile_" + uuid.uuid4().hex,
        "owner_id": owner_id, "created_at": created_at,
        "counts": {name: len(profile[name]) if isinstance(profile[name], list)
                   else len(profile[name].get("messages", []))
                   for name in SECTIONS},
        "sha256": {name: hashlib.sha256(data).hexdigest()
                   for name, data in sections.items()},
    }
    payload = _dump({
        "manifest": manifest,
        "sections": {name: base64.b64encode(data).decode("ascii")
                     for name, data in sections.items()},
    })
    salt, nonce = os.urandom(16), os.urandom(12)
    header = _dump({**_HEADER_FIXED,
                    "salt": base64.b64encode(salt).decode("ascii"),
                    "nonce": base64.b64encode(nonce).decode("ascii")})
    prefix = MAGIC + struct.pack(">I", len(header)) + header
    package = prefix + _cipher(password, salt).encrypt(nonce, payload, prefix)
    if len(package) > MAX_PROFILE_BYTES:
        raise BackupError("Full profile backup exceeds the 64 MiB limit.")
    opened = open_profile_backup(package, password, owner_id)
    return package, opened["manifest"]


def open_profile_backup(package, password, owner_id):
    check_password(password)
    if (not isinstance(package, bytes) or not package.startswith(MAGIC)
            or len(package) > MAX_PROFILE_BYTES or len(package) < 64):
        raise BackupError("This is not a supported Delta full-profile backup.")
    try:
        start = len(MAGIC) + 4
        header_size = struct.unpack(">I", package[len(MAGIC):start])[0]
        if not 0 < header_size <= 1024:
            raise ValueError
        header = json.loads(package[start:start + header_size])
        if (set(header) != set(_HEADER_FIXED) | {"salt", "nonce"}
                or any(header[k] != v for k, v in _HEADER_FIXED.items())):
            raise ValueError
        salt = base64.b64decode(header["salt"], validate=True)
        nonce = base64.b64decode(header["nonce"], validate=True)
        if len(salt) != 16 or len(nonce) != 12:
            raise ValueError
    except Exception:
        raise BackupError("Full-profile header is invalid.") from None
    try:
        plaintext = _cipher(password, salt).decrypt(
            nonce, package[start + header_size:], package[:start + header_size]
        )
        document = json.loads(plaintext)
        manifest = document["manifest"]
        if (manifest["format"] != "delta-full-profile" or manifest["version"] != 1
                or manifest["owner_id"] != owner_id):
            raise ValueError
        profile = {}
        for name in SECTIONS:
            raw = base64.b64decode(document["sections"][name], validate=True)
            if hashlib.sha256(raw).hexdigest() != manifest["sha256"][name]:
                raise ValueError
            profile[name] = json.loads(raw)
        _validate(owner_id, profile)
        actual = {name: len(profile[name]) if isinstance(profile[name], list)
                  else len(profile[name].get("messages", []))
                  for name in SECTIONS}
        if manifest["counts"] != actual:
            raise ValueError
    except BackupUnavailableError:
        raise
    except Exception:
        raise BackupError("Wrong password, owner mismatch or damaged profile backup.") from None
    return {"manifest": manifest, "profile": profile}
