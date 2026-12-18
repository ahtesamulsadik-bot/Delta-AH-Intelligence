"""Private file and directory ACL helpers for local owner data."""

from __future__ import annotations

import csv
import os
from pathlib import Path
import re
import subprocess


class PrivatePathError(RuntimeError):
    """Raised when owner-only filesystem permissions cannot be enforced."""


def _windows_owner() -> tuple[str, str]:
    try:
        result = subprocess.run(
            ["whoami.exe", "/user", "/fo", "csv", "/nh"],
            check=True, capture_output=True, text=True, timeout=10, shell=False,
        )
        rows = list(csv.reader(result.stdout.splitlines()))
        name, sid = rows[0][0].strip(), rows[0][1].strip()
        if not name or not sid.startswith("S-1-"):
            raise ValueError
        return name, sid
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        raise PrivatePathError("Unable to identify the Windows owner account.") from None


def _windows_acl_principals(target: Path) -> set[str]:
    try:
        result = subprocess.run(
            ["icacls.exe", str(target)],
            check=True, capture_output=True, text=True, timeout=10, shell=False,
        )
        principals = set()
        lines = result.stdout.splitlines()
        if lines:
            lines[0] = re.sub(re.escape(str(target)), "", lines[0], count=1,
                              flags=re.IGNORECASE)
        for line in lines:
            for match in re.finditer(
                    r"([A-Za-z0-9_*.-]+(?: [A-Za-z0-9_*.-]+)*\\[A-Za-z0-9_$.-]+):\(",
                    line):
                principals.add(match.group(1).strip().upper())
        return principals
    except (OSError, subprocess.SubprocessError):
        raise PrivatePathError("Unable to inspect Windows file ACL.") from None


def secure_private_path(path, *, directory=False) -> None:
    """Restrict an existing path to its owner and LocalSystem; fail closed."""
    target = Path(path)
    if not target.exists() or target.is_symlink():
        raise PrivatePathError("Private path must exist and must not be a symlink.")
    if os.name == "nt":
        owner_name, sid = _windows_owner()
        inheritance = ["(OI)", "(CI)"] if directory else []
        rights = "".join(inheritance) + "(F)"
        try:
            subprocess.run(
                ["icacls.exe", str(target), "/reset"],
                check=True, capture_output=True, text=True, timeout=15, shell=False,
            )
            subprocess.run(
                ["icacls.exe", str(target), "/inheritance:r", "/grant:r",
                 f"*{sid}:{rights}", f"*S-1-5-18:{rights}"],
                check=True, capture_output=True, text=True, timeout=15, shell=False,
            )
            principals = _windows_acl_principals(target)
            expected = {owner_name.upper(), "NT AUTHORITY\\SYSTEM"}
            if principals != expected:
                raise ValueError("Unexpected ACL principals: " + repr(sorted(principals)))
        except (OSError, subprocess.SubprocessError, ValueError, PrivatePathError) as exc:
            detail = getattr(exc, "stderr", None) or str(exc)
            raise PrivatePathError(
                "Windows owner-only ACL could not be verified: " + str(detail)[-500:]
            ) from None
        return
    try:
        os.chmod(target, 0o700 if directory else 0o600)
        expected = 0o700 if directory else 0o600
        if target.stat().st_mode & 0o777 != expected:
            raise OSError
    except OSError:
        raise PrivatePathError("Owner-only filesystem permissions could not be enforced.") from None


def private_path_is_secure(path, *, directory=False) -> bool:
    target = Path(path)
    if not target.exists() or target.is_symlink():
        return False
    if os.name != "nt":
        expected = 0o700 if directory else 0o600
        return target.stat().st_mode & 0o777 == expected
    try:
        owner_name, _ = _windows_owner()
        return _windows_acl_principals(target) == {
            owner_name.upper(), "NT AUTHORITY\\SYSTEM"
        }
    except (OSError, subprocess.SubprocessError, PrivatePathError):
        return False
