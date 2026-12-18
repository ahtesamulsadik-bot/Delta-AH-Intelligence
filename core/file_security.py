"""Private file and directory ACL helpers for local owner data."""

from __future__ import annotations

import csv
import os
from pathlib import Path
import subprocess


class PrivatePathError(RuntimeError):
    """Raised when owner-only filesystem permissions cannot be enforced."""


def _windows_owner_sid() -> str:
    try:
        result = subprocess.run(
            ["whoami.exe", "/user", "/fo", "csv", "/nh"],
            check=True, capture_output=True, text=True, timeout=10, shell=False,
        )
        rows = list(csv.reader(result.stdout.splitlines()))
        sid = rows[0][-1].strip() if rows and rows[0] else ""
        if not sid.startswith("S-1-"):
            raise ValueError
        return sid
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        raise PrivatePathError("Unable to identify the Windows owner account.") from None


def secure_private_path(path, *, directory=False) -> None:
    """Restrict an existing path to its owner and LocalSystem; fail closed."""
    target = Path(path)
    if not target.exists() or target.is_symlink():
        raise PrivatePathError("Private path must exist and must not be a symlink.")
    if os.name == "nt":
        sid = _windows_owner_sid()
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
            verify_env = os.environ.copy()
            verify_env["DELTA_PRIVATE_PATH"] = str(target)
            verify = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                 "$ErrorActionPreference='Stop'; "
                 "$acl=Get-Acl -LiteralPath $env:DELTA_PRIVATE_PATH; "
                 "foreach($entry in $acl.Access) { "
                 "$entry.IdentityReference.Translate([System.Security.Principal.SecurityIdentifier]).Value }"],
                check=True, capture_output=True, text=True, timeout=15,
                shell=False, env=verify_env,
            )
            principals = {line.strip().upper() for line in verify.stdout.splitlines()
                          if line.strip().upper().startswith("S-1-")}
            if principals != {sid.upper(), "S-1-5-18"}:
                raise ValueError
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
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
        sid = _windows_owner_sid()
        env = os.environ.copy()
        env["DELTA_PRIVATE_PATH"] = str(target)
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
             "$ErrorActionPreference='Stop'; "
             "$acl=Get-Acl -LiteralPath $env:DELTA_PRIVATE_PATH; "
             "foreach($entry in $acl.Access) { "
             "$entry.IdentityReference.Translate([System.Security.Principal.SecurityIdentifier]).Value }"],
            check=True, capture_output=True, text=True, timeout=15,
            shell=False, env=env,
        )
        principals = {line.strip().upper() for line in result.stdout.splitlines()
                      if line.strip().upper().startswith("S-1-")}
        return principals == {sid.upper(), "S-1-5-18"}
    except (OSError, subprocess.SubprocessError):
        return False
