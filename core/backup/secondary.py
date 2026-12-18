"""Verified secondary copies of already-encrypted Delta backup packages."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import tempfile

from core.file_security import secure_private_path


class SecondaryBackupError(RuntimeError):
    pass


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def create_secondary_backup(source, destination, *, expected_sha256=None) -> dict:
    """Copy an encrypted package atomically without overwriting an existing backup."""
    source = Path(source).expanduser()
    destination = Path(destination).expanduser()
    if source.is_symlink() or not source.is_file():
        raise SecondaryBackupError("Primary backup must be a regular file.")
    if destination.is_symlink() or destination.exists():
        raise SecondaryBackupError("Secondary backup already exists or is unsafe.")
    destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    secure_private_path(destination.parent, directory=True)
    source_hash = _sha256(source)
    if (expected_sha256 is not None and
            (not isinstance(expected_sha256, str) or source_hash != expected_sha256.casefold())):
        raise SecondaryBackupError("Primary backup checksum does not match.")
    fd = None
    temp_name = None
    try:
        fd, temp_name = tempfile.mkstemp(prefix=f".{destination.name}.",
                                         dir=str(destination.parent))
        if hasattr(os, "fchmod"):
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as output, source.open("rb") as input_stream:
            fd = None
            while True:
                chunk = input_stream.read(1024 * 1024)
                if not chunk:
                    break
                output.write(chunk)
            output.flush()
            os.fsync(output.fileno())
        secure_private_path(temp_name)
        if _sha256(Path(temp_name)) != source_hash:
            raise SecondaryBackupError("Secondary backup read-back verification failed.")
        # Exclusive creation prevents replacing a destination created concurrently.
        try:
            target_fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            raise SecondaryBackupError("Secondary backup already exists.") from None
        try:
            with os.fdopen(target_fd, "wb") as target, open(temp_name, "rb") as verified:
                while True:
                    chunk = verified.read(1024 * 1024)
                    if not chunk:
                        break
                    target.write(chunk)
                target.flush()
                os.fsync(target.fileno())
        except Exception:
            destination.unlink(missing_ok=True)
            raise
        secure_private_path(destination)
        if _sha256(destination) != source_hash:
            destination.unlink(missing_ok=True)
            raise SecondaryBackupError("Secondary backup read-back verification failed.")
        if os.name != "nt":
            directory_fd = os.open(destination.parent, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        return {"path": str(destination), "sha256": source_hash,
                "size_bytes": destination.stat().st_size, "verified": True}
    except SecondaryBackupError:
        raise
    except Exception:
        destination.unlink(missing_ok=True)
        raise SecondaryBackupError("Secondary backup could not be created safely.") from None
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        if temp_name is not None:
            try:
                os.unlink(temp_name)
            except OSError:
                pass


def verify_secondary_backup(path, *, expected_sha256: str) -> dict:
    path = Path(path).expanduser()
    if path.is_symlink() or not path.is_file():
        raise SecondaryBackupError("Secondary backup is missing or unsafe.")
    actual = _sha256(path)
    if not isinstance(expected_sha256, str) or actual != expected_sha256.casefold():
        raise SecondaryBackupError("Secondary backup checksum verification failed.")
    return {"sha256": actual, "size_bytes": path.stat().st_size, "verified": True}
