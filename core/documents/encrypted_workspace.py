"""Transparent AES-256-GCM encryption for owner workspace files."""
from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path

from core.documents.workspace import (
    DocumentWorkspace, DocumentWorkspaceError, _is_link, _is_protected,
)
from core.memory.crypto import EncryptionError

_MAGIC = b"DAG1"


class EncryptedDocumentWorkspace(DocumentWorkspace):
    """Encrypt every regular workspace file at rest after owner authentication.

    Relative names and directory structure remain visible; file contents do not.
    Legacy plaintext files are encrypted in place using atomic replacement.
    """

    def __init__(self, root, *, sealer, max_file_bytes=5 * 1024 * 1024,
                 max_list_items=5000):
        if getattr(sealer, "algorithm", None) != "AES-256-GCM":
            raise ValueError("Workspace encryption requires AES-256-GCM.")
        if type(max_file_bytes) is not int or not 1 <= max_file_bytes <= 50 * 1024 * 1024 - 32:
            raise ValueError("Invalid encrypted workspace file-size limit.")
        self.sealer = sealer
        self._max_plaintext_bytes = max_file_bytes
        # AES-GCM envelope adds 32 bytes (magic + nonce + tag).
        super().__init__(
            root, max_file_bytes=max_file_bytes + 32, max_list_items=max_list_items
        )
        self.encrypt_existing_files()

    def _encrypt_file_atomically(self, path: Path, plaintext: bytes, *,
                                 allow_overwrite: bool = True) -> None:
        encrypted = self.sealer.seal(plaintext)
        fd, temporary_name = tempfile.mkstemp(
            prefix=".delta-encrypted-", dir=str(path.parent)
        )
        try:
            if hasattr(os, "fchmod"):
                os.fchmod(fd, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(encrypted)
                stream.flush()
                os.fsync(stream.fileno())
            if _is_link(path):
                raise DocumentWorkspaceError("Workspace file changed to a link.")
            if allow_overwrite:
                os.replace(temporary_name, path)
            else:
                # Hard-link creation is atomic and refuses a target created
                # after the earlier existence check.
                try:
                    os.link(temporary_name, path)
                except FileExistsError:
                    raise DocumentWorkspaceError(
                        "Target appeared during encrypted write; refusing to overwrite."
                    ) from None
                os.unlink(temporary_name)
            if os.name != "nt":
                directory_fd = os.open(path.parent, os.O_RDONLY)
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
                os.unlink(temporary_name)
            except OSError:
                pass
            raise

    def encrypt_existing_files(self) -> int:
        """Encrypt legacy plaintext files; refuse unsafe or oversized content."""
        changed = 0
        for current, directories, files in os.walk(
            self.root, topdown=True, followlinks=False
        ):
            parent = Path(current)
            directories[:] = [
                name for name in directories
                if not _is_link(parent / name)
                and not _is_protected((parent / name).relative_to(self.root))
            ]
            for name in files:
                path = parent / name
                relative = path.relative_to(self.root)
                if _is_protected(relative):
                    continue
                if _is_link(path):
                    raise DocumentWorkspaceError(
                        "Workspace contains a symbolic link; encryption migration stopped."
                    )
                try:
                    info = path.stat(follow_symlinks=False)
                    if not path.is_file():
                        continue
                    if info.st_size > self.max_file_bytes + 64:
                        raise DocumentWorkspaceError(
                            "Workspace file exceeds the encryption migration limit."
                        )
                    raw = path.read_bytes()
                    if raw.startswith(_MAGIC):
                        # Authenticate existing encrypted files; never treat corrupt
                        # ciphertext as plaintext or silently overwrite it.
                        self.sealer.open(raw)
                        continue
                    if len(raw) > self._max_plaintext_bytes:
                        raise DocumentWorkspaceError(
                            "Workspace file exceeds the configured size limit."
                        )
                    self._encrypt_file_atomically(path, raw)
                    changed += 1
                except DocumentWorkspaceError:
                    raise
                except Exception:
                    raise DocumentWorkspaceError(
                        "Workspace encryption migration failed; source was preserved."
                    ) from None
        return changed

    def read_bytes(self, path: str) -> bytes:
        _relative, target = self._resolve(path)
        try:
            raw = super().read_bytes(path)
            if not raw.startswith(_MAGIC):
                raise DocumentWorkspaceError(
                    "Workspace file is not encrypted; owner migration is required."
                )
            plaintext = self.sealer.open(raw)
            if len(plaintext) > self._max_plaintext_bytes:
                raise DocumentWorkspaceError("Decrypted workspace file exceeds its limit.")
            return plaintext
        except DocumentWorkspaceError:
            raise
        except Exception:
            raise DocumentWorkspaceError(
                "Workspace file failed encryption authentication."
            ) from None

    def write_bytes(self, path: str, content: bytes, *, allow_overwrite=False) -> dict:
        if not isinstance(content, bytes) or len(content) > self._max_plaintext_bytes:
            raise DocumentWorkspaceError("Invalid or oversized file content.")
        relative, target = self._resolve(path, allow_missing=True)
        parent = target.parent
        try:
            parent.mkdir(parents=True, exist_ok=True)
            self._resolve(path, allow_missing=True)
            if _is_link(target) or (target.exists() and not target.is_file()):
                raise DocumentWorkspaceError("Target must be a regular file.")
            if target.exists() and not allow_overwrite:
                raise DocumentWorkspaceError("File already exists; explicit overwrite approval is required.")
            self._encrypt_file_atomically(
                target, content, allow_overwrite=allow_overwrite
            )
            return {"path": relative.as_posix(), "size": len(content),
                    "sha256": hashlib.sha256(content).hexdigest()}
        except DocumentWorkspaceError:
            raise
        except OSError:
            raise DocumentWorkspaceError("Unable to write encrypted workspace file.") from None

    def update_bytes(self, path: str, content: bytes, *, expected_sha256: str) -> dict:
        current = self.read_bytes(path)
        if not hashlib.sha256(current).hexdigest() == expected_sha256:
            raise DocumentWorkspaceError("File changed after it was read; reload before updating.")
        result = self.write_bytes(path, content, allow_overwrite=True)
        result["updated"] = True
        return result
