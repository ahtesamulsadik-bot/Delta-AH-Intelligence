"""Production authenticated encryption for Delta memory packages and storage.

AES-256-GCM is provided by the established ``cryptography`` package. No
home-grown cipher or unauthenticated fallback is permitted.
"""

from __future__ import annotations

import os

_MAGIC = b"DAG1"
_NONCE_BYTES = 12
_KEY_BYTES = 32
_MAX_CIPHERTEXT = 128 * 1024 * 1024
_AAD = b"AH-Intelligence/Delta/Memory/AES-256-GCM/v1"


class EncryptionError(ValueError):
    """Raised when encrypted memory data cannot be safely processed."""


class AESGCMSealer:
    algorithm = "AES-256-GCM"

    def __init__(self, key: bytes):
        if not isinstance(key, bytes) or len(key) != _KEY_BYTES:
            raise ValueError("AESGCMSealer requires exactly 32 key bytes.")
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        except ImportError as exc:
            # Android uses the platform JCA AES/GCM provider through a tiny
            # Kotlin bridge. This preserves the exact AES-GCM envelope and
            # avoids shipping an outdated native cryptography wheel.
            try:
                from com.ah.delta import DeltaCryptoBridge
            except ImportError:
                raise RuntimeError(
                    "Secure memory requires cryptography or the Android AES-GCM provider."
                ) from exc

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

        self._cipher = AESGCM(key)

    def seal(self, plaintext: bytes) -> bytes:
        if not isinstance(plaintext, bytes):
            raise TypeError("plaintext must be bytes")
        if len(plaintext) > _MAX_CIPHERTEXT:
            raise EncryptionError("Plaintext exceeds the maximum package size.")
        nonce = os.urandom(_NONCE_BYTES)
        return _MAGIC + nonce + self._cipher.encrypt(nonce, plaintext, _AAD)

    def open(self, sealed: bytes) -> bytes:
        if not isinstance(sealed, bytes) or not (
            len(sealed) >= len(_MAGIC) + _NONCE_BYTES + 16
            and len(sealed) <= _MAX_CIPHERTEXT + len(_MAGIC) + _NONCE_BYTES + 16
            and sealed.startswith(_MAGIC)
        ):
            raise EncryptionError("Encrypted data has an invalid envelope.")
        nonce_start = len(_MAGIC)
        nonce = sealed[nonce_start:nonce_start + _NONCE_BYTES]
        ciphertext = sealed[nonce_start + _NONCE_BYTES:]
        try:
            return self._cipher.decrypt(nonce, ciphertext, _AAD)
        except Exception:
            raise EncryptionError("Encrypted data failed authentication.") from None
