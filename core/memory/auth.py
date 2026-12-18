"""Password-based owner authentication and short-lived memory capabilities."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from .crypto import AESGCMSealer, EncryptionError
from .permissions import MemoryAccess
from .record import CATEGORIES

_KDF_N = 1 << 15
_KDF_R = 8
_KDF_P = 1
_KDF_MAXMEM = 64 * 1024 * 1024
_CREDENTIAL_VERSION = 1


class OwnerAuthenticationError(PermissionError):
    pass


def _derive(password: str, salt: bytes) -> tuple[bytes, bytes]:
    raw = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=_KDF_N, r=_KDF_R,
        p=_KDF_P, dklen=32, maxmem=_KDF_MAXMEM,
    )
    verifier = hmac.new(
        raw, b"Delta owner password verifier v1", hashlib.sha256
    ).digest()
    encryption_key = hmac.new(
        raw, b"Delta memory encryption key v1", hashlib.sha256
    ).digest()
    return verifier, encryption_key


def _atomic_private_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.parent.is_symlink():
        raise OwnerAuthenticationError("Credential directory must not be a symlink.")
    try:
        os.chmod(path.parent, 0o700)
    except OSError:
        pass
    if path.is_symlink():
        raise OwnerAuthenticationError("Credential path must not be a symlink.")
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        if hasattr(os, "fchmod"):
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, path)
        try:
            os.chmod(path, 0o600)
            dir_fd = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass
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


class SessionBoundSealer:
    """AES-GCM sealer that checks the owning session on every operation."""

    algorithm = "AES-256-GCM"

    def __init__(self, session: "OwnerSession", purpose: str = "memory"):
        session.require_valid()
        if purpose not in {"memory", "agents", "documents", "vault", "sync"}:
            raise ValueError("Unsupported encryption purpose.")
        self._session = session
        key = session._encryption_key
        if purpose != "memory":
            key = hmac.new(
                key, f"Delta/{purpose}/AES-256-GCM/v1".encode("ascii"),
                hashlib.sha256,
            ).digest()
        self._sealer = AESGCMSealer(key)

    def seal(self, plaintext: bytes) -> bytes:
        self._session.require_valid()
        return self._sealer.seal(plaintext)

    def open(self, ciphertext: bytes) -> bytes:
        self._session.require_valid()
        return self._sealer.open(ciphertext)


@dataclass
class OwnerSession:
    owner_id: str
    _encryption_key: bytes = field(repr=False)
    expires_at: float = field(repr=False)
    session_id: str = field(default_factory=lambda: secrets.token_urlsafe(24))
    _revoked: bool = field(default=False, repr=False)

    def require_valid(self) -> None:
        if self._revoked or time.monotonic() >= self.expires_at:
            raise OwnerAuthenticationError("Owner session expired or was revoked.")

    def revoke(self) -> None:
        self._revoked = True

    def sealer(self, purpose: str = "memory") -> SessionBoundSealer:
        """Return a session-bound AES-GCM sealer with purpose-separated keys."""
        self.require_valid()
        return SessionBoundSealer(self, purpose)

    def owner_access(self) -> MemoryAccess:
        self.require_valid()
        return MemoryAccess(
            self.owner_id, self.owner_id, True, CATEGORIES, CATEGORIES,
            "sensitive", True, _session_validator=self.require_valid,
        )

    def agent_access(self, actor_id: str, *, read_categories=(),
                     write_categories=(), max_sensitivity="normal",
                     can_read_identity=False) -> MemoryAccess:
        self.require_valid()
        return MemoryAccess(
            self.owner_id, actor_id, False, frozenset(read_categories),
            frozenset(write_categories), max_sensitivity, can_read_identity,
            _session_validator=self.require_valid,
        )


class OwnerAuthenticator:
    """Stores a salted verifier and mints expiring owner/agent capabilities."""

    def __init__(self, owner_id: str, credential_path, *, session_ttl_seconds=1800):
        if not isinstance(owner_id, str) or not owner_id.strip():
            raise ValueError("owner_id must be a non-empty string")
        if not isinstance(session_ttl_seconds, int) or not 60 <= session_ttl_seconds <= 86400:
            raise ValueError("session_ttl_seconds must be between 60 and 86400")
        self.owner_id = owner_id
        self.path = Path(credential_path)
        self.session_ttl_seconds = session_ttl_seconds

    def initialize(self, password: str) -> str:
        if self.path.exists():
            raise OwnerAuthenticationError("Owner authentication is already initialized.")
        self._validate_password(password)
        _, data_key = _derive(password, os.urandom(16))
        recovery_code = secrets.token_urlsafe(32)
        document = self._build_v2_document(password, data_key, recovery_code)
        _atomic_private_write(
            self.path, json.dumps(document, sort_keys=True).encode("utf-8")
        )
        return recovery_code

    def _build_v2_document(self, password, data_key, recovery_code=None,
                           recovery_salt=None, recovery_wrap=None):
        self._validate_password(password)
        salt = os.urandom(16)
        verifier, password_key = _derive(password, salt)
        if recovery_code is not None:
            recovery_salt = recovery_salt or os.urandom(16)
            _, recovery_key = _derive(recovery_code, recovery_salt)
            recovery_wrap = AESGCMSealer(recovery_key).seal(data_key).hex()
        if not isinstance(recovery_salt, bytes) or not isinstance(recovery_wrap, str):
            raise OwnerAuthenticationError("Recovery material is invalid.")
        return {
            "version": 2, "owner_id": self.owner_id, "kdf": "scrypt",
            "n": _KDF_N, "r": _KDF_R, "p": _KDF_P,
            "salt": salt.hex(), "verifier": verifier.hex(),
            "password_wrap": AESGCMSealer(password_key).seal(data_key).hex(),
            "recovery_salt": recovery_salt.hex(),
            "recovery_wrap": recovery_wrap,
        }

    @staticmethod
    def _validate_password(password: str) -> None:
        if not isinstance(password, str) or not 12 <= len(password) <= 1024:
            raise ValueError("Owner password must contain 12 to 1024 characters.")

    def authenticate(self, password: str) -> OwnerSession:
        self._validate_password(password)
        if self.path.is_symlink() or not self.path.is_file():
            raise OwnerAuthenticationError("Owner authentication is not initialized.")
        try:
            if self.path.stat().st_size > 4096:
                raise ValueError
            doc = json.loads(self.path.read_text(encoding="utf-8"))
            if (doc.get("version") not in (1, 2)
                    or doc.get("owner_id") != self.owner_id
                    or doc.get("kdf") != "scrypt"
                    or doc.get("n") != _KDF_N or doc.get("r") != _KDF_R
                    or doc.get("p") != _KDF_P):
                raise ValueError
            salt = bytes.fromhex(doc["salt"])
            expected = bytes.fromhex(doc["verifier"])
            if len(salt) != 16 or len(expected) != 32:
                raise ValueError
        except Exception:
            raise OwnerAuthenticationError(
                "Owner credential record is invalid."
            ) from None
        actual, password_key = _derive(password, salt)
        if not hmac.compare_digest(actual, expected):
            raise OwnerAuthenticationError("Invalid owner password.")
        if doc["version"] == 1:
            data_key = password_key
        else:
            try:
                data_key = AESGCMSealer(password_key).open(
                    bytes.fromhex(doc["password_wrap"])
                )
                if len(data_key) != 32:
                    raise ValueError
            except Exception:
                raise OwnerAuthenticationError(
                    "Owner credential key wrap is invalid."
                ) from None
        return OwnerSession(
            self.owner_id, data_key,
            time.monotonic() + self.session_ttl_seconds,
        )

    def recover_password(self, recovery_code: str, new_password: str) -> None:
        self._validate_password(new_password)
        if not isinstance(recovery_code, str) or not 32 <= len(recovery_code) <= 256:
            raise OwnerAuthenticationError("Recovery code is invalid.")
        try:
            if self.path.is_symlink() or not self.path.is_file() or self.path.stat().st_size > 4096:
                raise ValueError
            doc = json.loads(self.path.read_text(encoding="utf-8"))
            if (doc.get("version") != 2 or doc.get("owner_id") != self.owner_id
                    or doc.get("kdf") != "scrypt"):
                raise ValueError
            recovery_salt = bytes.fromhex(doc["recovery_salt"])
            recovery_wrap = bytes.fromhex(doc["recovery_wrap"])
            if len(recovery_salt) != 16:
                raise ValueError
            _, recovery_key = _derive(recovery_code, recovery_salt)
            data_key = AESGCMSealer(recovery_key).open(recovery_wrap)
            if len(data_key) != 32:
                raise ValueError
            updated = self._build_v2_document(
                new_password, data_key, recovery_salt=recovery_salt,
                recovery_wrap=doc["recovery_wrap"],
            )
            _atomic_private_write(
                self.path, json.dumps(updated, sort_keys=True).encode("utf-8")
            )
        except Exception:
            raise OwnerAuthenticationError(
                "Recovery failed. Check the recovery code; owner data was not changed."
            ) from None

    def change_password(self, current_password: str, new_password: str):
        self._validate_password(new_password)
        session = self.authenticate(current_password)
        try:
            doc = json.loads(self.path.read_text(encoding="utf-8"))
            recovery_code = None
            if doc.get("version") == 2:
                updated = self._build_v2_document(
                    new_password, session._encryption_key,
                    recovery_salt=bytes.fromhex(doc["recovery_salt"]),
                    recovery_wrap=doc["recovery_wrap"],
                )
            else:
                recovery_code = secrets.token_urlsafe(32)
                updated = self._build_v2_document(
                    new_password, session._encryption_key, recovery_code
                )
            _atomic_private_write(
                self.path, json.dumps(updated, sort_keys=True).encode("utf-8")
            )
            return recovery_code
        except Exception:
            raise OwnerAuthenticationError(
                "Password rotation failed. Existing owner data was kept."
            ) from None
        finally:
            session.revoke()
