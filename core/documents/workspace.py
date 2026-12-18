"""Owner-workspace file operations and read-only duplicate previews.

This module never deletes files. Callers must enforce the authenticated
Batch 6 permission and confirmation policy before writes or overwrites.
"""
from __future__ import annotations

import hashlib
import hmac
import os
from pathlib import Path, PurePosixPath
import stat
import tempfile
from typing import Iterable


class DocumentWorkspaceError(RuntimeError):
    """Raised when a workspace operation is unsafe or invalid."""


PROTECTED_NAMES = {
    ".git", ".hg", ".svn", ".env", ".venv", "venv", "__pycache__",
    "node_modules", ".pytest_cache", ".mypy_cache", "data", "secrets",
    "credentials", "backups", "dist", "build",
}
DEFAULT_MAX_FILE_BYTES = 5 * 1024 * 1024
DEFAULT_MAX_LIST_ITEMS = 5000
CHUNK_SIZE = 1024 * 1024


def _is_protected(relative: Path) -> bool:
    for part in relative.parts:
        lower = part.casefold()
        if lower in PROTECTED_NAMES or lower.startswith(".env."):
            return True
    return False


def _is_link(path: Path) -> bool:
    """Treat symlinks and Windows directory junctions as links."""
    try:
        if path.is_symlink():
            return True
        junction_check = getattr(path, "is_junction", None)
        return bool(junction_check and junction_check())
    except OSError:
        return True


class DocumentWorkspace:
    """Confined file manager rooted at one owner-selected directory."""

    def __init__(
        self,
        root: str | Path,
        *,
        max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
        max_list_items: int = DEFAULT_MAX_LIST_ITEMS,
    ):
        if type(max_file_bytes) is not int or not 1 <= max_file_bytes <= 50 * 1024 * 1024:
            raise ValueError("Invalid workspace file-size limit.")
        if type(max_list_items) is not int or not 1 <= max_list_items <= 20_000:
            raise ValueError("Invalid workspace listing limit.")
        supplied_root = Path(root).expanduser()
        if _is_link(supplied_root):
            raise DocumentWorkspaceError("Workspace root must not be a symbolic link.")
        self.root = supplied_root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        if _is_link(self.root) or not self.root.is_dir():
            raise DocumentWorkspaceError("Workspace root must be a real directory.")
        self.max_file_bytes = max_file_bytes
        self.max_list_items = max_list_items

    def _relative(self, value: str | Path) -> Path:
        if not isinstance(value, (str, Path)):
            raise DocumentWorkspaceError("Invalid workspace path.")
        raw = str(value)
        if not raw or "\x00" in raw or len(raw) > 1024:
            raise DocumentWorkspaceError("Invalid workspace path.")
        # Treat both separators consistently, including Windows paths.
        normalized = raw.replace("\\", "/")
        pure = PurePosixPath(normalized)
        if pure.is_absolute() or any(part in ("", ".", "..") for part in pure.parts):
            raise DocumentWorkspaceError("Path must be a clean relative workspace path.")
        if any(":" in part for part in pure.parts):
            raise DocumentWorkspaceError("Drive-qualified paths and alternate data streams are not allowed.")
        if os.name == "nt":
            reserved = {"CON", "PRN", "AUX", "NUL"} | {
                f"{prefix}{number}" for prefix in ("COM", "LPT") for number in range(1, 10)
            }
            for part in pure.parts:
                if part.endswith((".", " ")):
                    raise DocumentWorkspaceError("Windows paths cannot end in a dot or space.")
                if part.split(".", 1)[0].upper() in reserved:
                    raise DocumentWorkspaceError("Reserved Windows device names are not allowed.")
        relative = Path(*pure.parts)
        if _is_protected(relative):
            raise DocumentWorkspaceError("Protected application paths are not accessible.")
        return relative

    def _resolve(self, value: str | Path, *, allow_missing: bool = False) -> tuple[Path, Path]:
        relative = self._relative(value)
        target = self.root.joinpath(relative)
        current = self.root
        for part in relative.parts:
            current = current / part
            if _is_link(current):
                raise DocumentWorkspaceError("Symbolic links are not allowed in the workspace.")
        try:
            resolved = target.resolve(strict=not allow_missing)
            resolved.relative_to(self.root)
        except (OSError, ValueError):
            raise DocumentWorkspaceError("Path escapes the workspace or is unavailable.") from None
        return relative, target

    def list(self, directory: str = "", *, recursive: bool = False) -> list[dict]:
        if directory:
            _relative, base = self._resolve(directory)
        else:
            base = self.root
        if not base.exists() or not base.is_dir() or _is_link(base):
            raise DocumentWorkspaceError("Workspace directory is unavailable.")
        output = []

        def add_entry(item: Path):
            relative = item.relative_to(self.root)
            if _is_protected(relative) or _is_link(item):
                return
            info = item.stat(follow_symlinks=False)
            if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
                return
            output.append({
                "path": relative.as_posix(),
                "name": item.name,
                "kind": "directory" if stat.S_ISDIR(info.st_mode) else "file",
                "size": info.st_size if stat.S_ISREG(info.st_mode) else None,
                "modified_ns": info.st_mtime_ns,
            })
            if len(output) > self.max_list_items:
                raise DocumentWorkspaceError("Workspace listing limit exceeded.")

        try:
            if recursive:
                def walk_error(_error):
                    raise DocumentWorkspaceError("Unable to list workspace safely.")
                for current, directories, files in os.walk(
                    base, topdown=True, followlinks=False, onerror=walk_error
                ):
                    current_path = Path(current)
                    directories[:] = [
                        name for name in directories
                        if not _is_link(current_path / name)
                        and not _is_protected((current_path / name).relative_to(self.root))
                    ]
                    for name in directories + files:
                        add_entry(current_path / name)
            else:
                for item in base.iterdir():
                    add_entry(item)
        except DocumentWorkspaceError:
            raise
        except OSError:
            raise DocumentWorkspaceError("Unable to list workspace.") from None
        return sorted(output, key=lambda entry: entry["path"].casefold())

    def read_bytes(self, path: str) -> bytes:
        _relative, target = self._resolve(path)
        try:
            info = target.stat(follow_symlinks=False)
            if not stat.S_ISREG(info.st_mode):
                raise DocumentWorkspaceError("Only regular files can be read.")
            if info.st_size > self.max_file_bytes:
                raise DocumentWorkspaceError("File exceeds the configured size limit.")
            flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
            fd = os.open(target, flags)
            try:
                chunks = []
                total = 0
                while True:
                    chunk = os.read(fd, min(CHUNK_SIZE, self.max_file_bytes + 1 - total))
                    if not chunk:
                        break
                    chunks.append(chunk)
                    total += len(chunk)
                    if total > self.max_file_bytes:
                        raise DocumentWorkspaceError("File exceeds the configured size limit.")
                return b"".join(chunks)
            finally:
                os.close(fd)
        except DocumentWorkspaceError:
            raise
        except OSError:
            raise DocumentWorkspaceError("Unable to read workspace file.") from None

    def read_text(self, path: str, *, encoding: str = "utf-8") -> str:
        try:
            return self.read_bytes(path).decode(encoding)
        except UnicodeError:
            raise DocumentWorkspaceError("File is not valid text in the requested encoding.") from None

    def write_bytes(self, path: str, content: bytes, *, allow_overwrite: bool = False) -> dict:
        if not isinstance(content, bytes) or len(content) > self.max_file_bytes:
            raise DocumentWorkspaceError("Invalid or oversized file content.")
        relative, target = self._resolve(path, allow_missing=True)
        parent = target.parent
        try:
            parent.mkdir(parents=True, exist_ok=True)
            # Revalidate after directory creation to reject symlinked parents.
            self._resolve(path, allow_missing=True)
            if _is_link(target) or (target.exists() and not target.is_file()):
                raise DocumentWorkspaceError("Target must be a regular file, not a link or special file.")
            if target.exists() and not allow_overwrite:
                raise DocumentWorkspaceError("File already exists; explicit overwrite approval is required.")
            fd, temporary_name = tempfile.mkstemp(prefix=".delta-write-", dir=str(parent))
            temporary = Path(temporary_name)
            try:
                with os.fdopen(fd, "wb") as stream:
                    stream.write(content)
                    stream.flush()
                    os.fsync(stream.fileno())
                # Atomic no-clobber creation avoids a check-then-replace race.
                if allow_overwrite:
                    if target.is_symlink():
                        raise DocumentWorkspaceError("Refusing to replace a symbolic link.")
                    os.replace(temporary, target)
                else:
                    try:
                        os.link(temporary, target)
                    except FileExistsError:
                        raise DocumentWorkspaceError(
                            "Target appeared during write; refusing to overwrite."
                        ) from None
                    temporary.unlink()
            finally:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass
            return {"path": relative.as_posix(), "size": len(content),
                    "sha256": hashlib.sha256(content).hexdigest()}
        except DocumentWorkspaceError:
            raise
        except OSError:
            raise DocumentWorkspaceError("Unable to write workspace file.") from None

    def update_bytes(self, path: str, content: bytes, *, expected_sha256: str) -> dict:
        """Replace an existing regular file only if its confirmed hash still matches."""
        if not isinstance(content, bytes) or len(content) > self.max_file_bytes:
            raise DocumentWorkspaceError("Invalid or oversized update content.")
        if (not isinstance(expected_sha256, str) or len(expected_sha256) != 64
                or any(char not in "0123456789abcdef" for char in expected_sha256)):
            raise DocumentWorkspaceError("Invalid expected file hash.")
        relative, target = self._resolve(path)
        if _is_link(target) or not target.is_file():
            raise DocumentWorkspaceError("Only an existing regular file can be updated.")
        current = self.read_bytes(path)
        if not hmac.compare_digest(hashlib.sha256(current).hexdigest(), expected_sha256):
            raise DocumentWorkspaceError("File changed after it was read; reload before updating.")
        fd, temporary_name = tempfile.mkstemp(prefix=".delta-update-", dir=str(target.parent))
        temporary = Path(temporary_name)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            # Recheck the target state immediately before replacement.
            if _is_link(target):
                raise DocumentWorkspaceError("Refusing to replace a symbolic link.")
            latest = self.read_bytes(path)
            if not hashlib.compare_digest(hashlib.sha256(latest).hexdigest(), expected_sha256):
                raise DocumentWorkspaceError("File changed during update; replacement cancelled.")
            os.replace(temporary, target)
        except DocumentWorkspaceError:
            raise
        except OSError:
            raise DocumentWorkspaceError("Unable to update workspace file safely.") from None
        finally:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
        return {
            "path": relative.as_posix(), "size": len(content),
            "sha256": hashlib.sha256(content).hexdigest(), "updated": True,
        }

    def update_text(self, path: str, content: str, *, expected_sha256: str) -> dict:
        if not isinstance(content, str):
            raise DocumentWorkspaceError("Text content must be a string.")
        return self.update_bytes(
            path, content.encode("utf-8"), expected_sha256=expected_sha256
        )

    def write_text(self, path: str, content: str, *, allow_overwrite: bool = False) -> dict:
        if not isinstance(content, str):
            raise DocumentWorkspaceError("Text content must be a string.")
        return self.write_bytes(path, content.encode("utf-8"), allow_overwrite=allow_overwrite)

    def move(self, source_path: str, destination_path: str,
             *, expected_sha256: str | None = None) -> dict:
        """Move one regular file without replacement, optionally hash-bound."""
        source_relative, source = self._resolve(source_path)
        destination_relative, destination = self._resolve(destination_path, allow_missing=True)
        if expected_sha256 is not None:
            if (not isinstance(expected_sha256, str) or len(expected_sha256) != 64
                    or any(char not in "0123456789abcdef" for char in expected_sha256)):
                raise DocumentWorkspaceError("Invalid source confirmation hash.")
            current_hash = hashlib.sha256(self.read_bytes(source_path)).hexdigest()
            if current_hash != expected_sha256:
                raise DocumentWorkspaceError("Source file changed after owner confirmation.")
        if source_relative == destination_relative:
            raise DocumentWorkspaceError("Source and destination are identical.")
        try:
            info = source.stat(follow_symlinks=False)
            if not stat.S_ISREG(info.st_mode) or info.st_size > self.max_file_bytes:
                raise DocumentWorkspaceError("Only bounded regular files can be moved.")
            destination.parent.mkdir(parents=True, exist_ok=True)
            self._resolve(destination_path, allow_missing=True)
            if destination.exists() or _is_link(destination):
                raise DocumentWorkspaceError("Destination already exists.")
            # A hard-link + unlink sequence is no-clobber on the same filesystem.
            # If unlinking the source fails, roll back the destination link.
            try:
                os.link(source, destination)
            except FileExistsError:
                raise DocumentWorkspaceError("Destination appeared during move.") from None
            if expected_sha256 is not None:
                linked_hash = hashlib.sha256(self.read_bytes(destination_relative.as_posix())).hexdigest()
                if linked_hash != expected_sha256:
                    destination.unlink(missing_ok=True)
                    raise DocumentWorkspaceError("Source changed during move; operation cancelled.")
            try:
                source.unlink()
            except OSError:
                try:
                    destination.unlink(missing_ok=True)
                except OSError:
                    pass
                raise
            return {
                "moved": True, "source": source_relative.as_posix(),
                "destination": destination_relative.as_posix(),
                "size": info.st_size,
            }
        except DocumentWorkspaceError:
            raise
        except OSError:
            raise DocumentWorkspaceError("Unable to move workspace file safely.") from None

    def duplicate_preview(self, *, max_files: int = 5000) -> dict:
        """Return deterministic same-content groups; never modifies source files."""
        if type(max_files) is not int or not 1 <= max_files <= self.max_list_items:
            raise DocumentWorkspaceError("Invalid duplicate scan limit.")
        candidates = []
        total_scan_bytes = 0
        visited_files = 0

        def walk_error(_error):
            raise DocumentWorkspaceError("Unable to scan workspace safely.")

        try:
            for current, directories, files in os.walk(
                self.root, topdown=True, followlinks=False, onerror=walk_error
            ):
                current_path = Path(current)
                directories[:] = [
                    name for name in directories
                    if not (current_path / name).is_symlink()
                    and not _is_protected((current_path / name).relative_to(self.root))
                ]
                for name in files:
                    item = current_path / name
                    relative = item.relative_to(self.root)
                    if _is_protected(relative) or item.is_symlink():
                        continue
                    try:
                        info = item.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if not stat.S_ISREG(info.st_mode):
                        continue
                    visited_files += 1
                    if visited_files > max_files:
                        raise DocumentWorkspaceError("Duplicate scan file limit exceeded.")
                    if info.st_size == 0 or info.st_size > self.max_file_bytes:
                        continue
                    total_scan_bytes += info.st_size
                    if total_scan_bytes > 100 * 1024 * 1024:
                        raise DocumentWorkspaceError("Duplicate scan byte budget exceeded.")
                    candidates.append((item, relative, info.st_size))
        except DocumentWorkspaceError:
            raise
        except OSError:
            raise DocumentWorkspaceError("Unable to scan workspace safely.") from None

        by_size: dict[int, list[tuple[Path, Path, int]]] = {}
        for entry in candidates:
            by_size.setdefault(entry[2], []).append(entry)

        groups = []
        for size, entries in by_size.items():
            if len(entries) < 2:
                continue
            by_hash: dict[str, list[str]] = {}
            for item, relative, _ in entries:
                digest = hashlib.sha256()
                try:
                    with item.open("rb") as stream:
                        for chunk in iter(lambda: stream.read(CHUNK_SIZE), b""):
                            digest.update(chunk)
                except OSError:
                    continue
                by_hash.setdefault(digest.hexdigest(), []).append(relative.as_posix())
            for digest, paths in by_hash.items():
                if len(paths) > 1:
                    ordered = sorted(paths, key=str.casefold)
                    groups.append({
                        "group_id": hashlib.sha256((digest + "\\n" + "\\n".join(ordered)).encode()).hexdigest(),
                        "sha256": digest,
                        "size": size,
                        "paths": ordered,
                        "suggested_keep": ordered[0],
                        "deletion_required": False,
                    })
        groups.sort(key=lambda group: (group["sha256"], group["paths"]))
        return {
            "groups": groups, "files_scanned": len(candidates),
            "files_examined": visited_files, "read_only": True,
        }
