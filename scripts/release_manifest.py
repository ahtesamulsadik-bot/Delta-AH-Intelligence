"""Create and verify deterministic SHA-256 manifests for packaged Delta builds."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile


MANIFEST_NAME = "release-manifest.json"
MAX_FILES = 20_000


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _inventory(root: Path) -> list[dict]:
    entries = []
    for current, directories, filenames in os.walk(root, topdown=True, followlinks=False):
        current_path = Path(current)
        safe_dirs = []
        for name in sorted(directories):
            path = current_path / name
            mode = path.lstat().st_mode
            if stat.S_ISLNK(mode) or not stat.S_ISDIR(mode):
                raise ValueError("Package contains a symlink or non-directory entry.")
            safe_dirs.append(name)
        directories[:] = safe_dirs
        for name in sorted(filenames):
            path = current_path / name
            relative = path.relative_to(root).as_posix()
            if relative == MANIFEST_NAME:
                continue
            mode = path.lstat().st_mode
            if stat.S_ISLNK(mode) or not stat.S_ISREG(mode):
                raise ValueError("Package contains a symlink or special file.")
            entries.append({
                "path": relative,
                "size_bytes": path.stat().st_size,
                "sha256": _sha256(path),
            })
            if len(entries) > MAX_FILES:
                raise ValueError("Package contains too many files.")
    return sorted(entries, key=lambda item: item["path"])


def create_manifest(root, *, version: str, commit_sha: str,
                    artifact_type: str = "unsigned-test") -> dict:
    root = Path(root).expanduser()
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Package root must be a real directory.")
    root = root.resolve()
    if not isinstance(version, str) or not version.strip() or len(version) > 64:
        raise ValueError("A bounded package version is required.")
    if (not isinstance(commit_sha, str) or len(commit_sha) not in (40, 64)
            or any(ch not in "0123456789abcdefABCDEF" for ch in commit_sha)):
        raise ValueError("A full Git commit SHA is required.")
    if artifact_type not in {"unsigned-test", "release-candidate"}:
        raise ValueError("Unsupported artifact type.")
    return {
        "schema_version": 1,
        "project": "Delta",
        "version": version.strip(),
        "commit_sha": commit_sha.lower(),
        "artifact_type": artifact_type,
        "release_status": "not_released",
        "files": _inventory(root),
    }


def write_manifest(root, *, version: str, commit_sha: str,
                   artifact_type: str = "unsigned-test") -> Path:
    root = Path(root).expanduser()
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Package root must be a real directory.")
    root = root.resolve()
    manifest = create_manifest(
        root, version=version, commit_sha=commit_sha, artifact_type=artifact_type
    )
    destination = root / MANIFEST_NAME
    if destination.is_symlink():
        raise ValueError("Manifest destination cannot be a symlink.")
    data = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    fd, temporary = tempfile.mkstemp(prefix=".delta-manifest-", dir=str(root))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    verify_manifest(root, manifest)
    return destination


def verify_manifest(root, manifest=None) -> dict:
    root = Path(root).expanduser()
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Package root must be a real directory.")
    root = root.resolve()
    if manifest is None:
        path = root / MANIFEST_NAME
        if path.is_symlink() or not path.is_file():
            raise ValueError("Package manifest is missing or unsafe.")
        manifest = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(manifest, dict) or manifest.get("schema_version") != 1
            or manifest.get("project") != "Delta"
            or manifest.get("release_status") != "not_released"
            or not isinstance(manifest.get("files"), list)
            or len(manifest.get("files", [])) > MAX_FILES):
        raise ValueError("Package manifest is invalid.")
    commit_sha = manifest.get("commit_sha")
    version = manifest.get("version")
    if (not isinstance(commit_sha, str) or len(commit_sha) not in (40, 64)
            or any(ch not in "0123456789abcdef" for ch in commit_sha)
            or not isinstance(version, str) or not version.strip()
            or manifest.get("artifact_type") not in {"unsigned-test", "release-candidate"}):
        raise ValueError("Package manifest metadata is invalid.")
    expected = {}
    for item in manifest["files"]:
        if not isinstance(item, dict) or set(item) != {"path", "size_bytes", "sha256"}:
            raise ValueError("Package manifest entry is invalid.")
        relative = item["path"]
        if (not isinstance(relative, str) or not relative or "\\" in relative
                or Path(relative).is_absolute()
                or any(part in ("", ".", "..") for part in relative.split("/"))):
            raise ValueError("Package manifest path is unsafe.")
        if relative in expected:
            raise ValueError("Package manifest contains duplicate paths.")
        expected[relative] = item
    actual = {item["path"]: item for item in _inventory(root)}
    if set(actual) != set(expected):
        raise ValueError("Package file inventory differs from the manifest.")
    for relative, item in expected.items():
        found = actual[relative]
        if (type(item["size_bytes"]) is not int or item["size_bytes"] < 0
                or item["size_bytes"] != found["size_bytes"]
                or item["sha256"] != found["sha256"]):
            raise ValueError("Package file integrity verification failed.")
    return {"verified": True, "file_count": len(actual),
            "commit_sha": manifest.get("commit_sha")}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--artifact-type", default="unsigned-test",
                        choices=("unsigned-test", "release-candidate"))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        result = verify_manifest(args.root)
    else:
        path = write_manifest(
            args.root, version=args.version, commit_sha=args.commit,
            artifact_type=args.artifact_type,
        )
        result = verify_manifest(args.root)
        print(f"Manifest: {path}")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
