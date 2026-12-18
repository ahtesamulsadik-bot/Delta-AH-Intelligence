"""Repeatable host-side baseline for encrypted profile operations (not a device claim)."""
from __future__ import annotations

import json
import os
import platform
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.backup.full_profile import build_profile_backup, open_profile_backup
from core.memory.auth import OwnerAuthenticator
from core.security.encrypted_file import EncryptedJsonFile


OWNER = "delta-benchmark-owner"
OWNER_PASSWORD = "benchmark owner password 2026"
BACKUP_PASSWORD = "benchmark backup password 2026"


def measure(call, iterations=5):
    values = []
    for _ in range(iterations):
        start = time.perf_counter()
        call()
        values.append((time.perf_counter() - start) * 1000)
    return {
        "median_ms": round(statistics.median(values), 2),
        "min_ms": round(min(values), 2),
        "max_ms": round(max(values), 2),
        "iterations": iterations,
    }


def main():
    with tempfile.TemporaryDirectory(prefix="delta-batch10-bench-") as directory:
        root = Path(directory)
        authenticator = OwnerAuthenticator(OWNER, root / "owner.auth")
        recovery_code = authenticator.initialize(OWNER_PASSWORD)
        session = authenticator.authenticate(OWNER_PASSWORD)

        encrypted = EncryptedJsonFile(
            root / "benchmark.enc", owner_id=OWNER, format_name="delta-benchmark",
            sealer=session.sealer("memory"), max_bytes=4 * 1024 * 1024,
        )
        payload = {"owner_id": OWNER, "records": [
            {"record_id": str(index), "content": "delta-benchmark-data-" * 120}
            for index in range(100)
        ]}
        encrypted.save(payload)

        profile = {
            "memory": [{"owner_id": OWNER, "kind": "record",
                        "data": {"owner_id": OWNER, "memory_id": str(index),
                                 "content": "memory benchmark " * 20}}
                       for index in range(100)],
            "documents": [{"source_id": str(index), "source_kind": "document",
                           "title": f"Doc {index}", "text": "document benchmark " * 20,
                           "path": None, "url": None, "captured_at": float(index)}
                          for index in range(100)],
            "agents": [], "tasks": [], "proposals": [], "vault": [],
            "chat": {"messages": []},
        }

        package_result = {}

        def build_and_open():
            package, _ = build_profile_backup(
                OWNER, profile, BACKUP_PASSWORD, "2026-12-18T00:00:00Z"
            )
            opened = open_profile_backup(package, BACKUP_PASSWORD, OWNER)
            package_result["bytes"] = len(package)
            if opened["profile"] != profile:
                raise RuntimeError("Benchmark backup round-trip mismatch.")

        results = {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "cpu_count": os.cpu_count(),
            "encrypted_store_save_1mb": measure(lambda: encrypted.save(payload)),
            "encrypted_store_load_1mb": measure(encrypted.load),
            "owner_authenticate": measure(
                lambda: authenticator.authenticate(OWNER_PASSWORD).revoke()
            ),
            "full_profile_build_and_open": measure(build_and_open, iterations=3),
            "full_profile_package_bytes": package_result.get("bytes"),
            "recovery_code_generated": bool(recovery_code),
            "scope": "host-side baseline only; not Android/PC acceptance",
        }
        session.revoke()
        print(json.dumps(results, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
