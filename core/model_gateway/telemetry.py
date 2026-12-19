"""Truthful, best-effort runtime telemetry for temporary model hosts.

Only observed process/system metrics are returned. Kaggle quota and notebook
session age remain unknown because this process has no verified source for them.
"""
from __future__ import annotations

import csv
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import subprocess
import time

_PROCESS_STARTED_MONOTONIC = time.monotonic()
_PROCESS_STARTED_AT = datetime.now(timezone.utc)


def _memory_metrics():
    values = {}
    try:
        with open("/proc/meminfo", "r", encoding="ascii") as stream:
            for line in stream:
                key, separator, value = line.partition(":")
                if separator and key in {"MemTotal", "MemAvailable"}:
                    amount = value.strip().split()[0]
                    values[key] = int(amount) * 1024
    except (OSError, ValueError, IndexError):
        return {"total_bytes": None, "available_bytes": None}
    return {
        "total_bytes": values.get("MemTotal"),
        "available_bytes": values.get("MemAvailable"),
    }


def _gpu_metrics():
    try:
        result = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,utilization.gpu,memory.used,memory.total",
                "--format=csv,noheader,nounits",
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=2,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    rows = []
    try:
        for row in csv.reader(result.stdout.splitlines()):
            if len(row) != 4:
                continue
            name, utilization, used, total = (part.strip() for part in row)
            def number(value):
                try:
                    return int(value)
                except (TypeError, ValueError):
                    return None
            rows.append({
                "name": name[:128] or None,
                "utilization_percent": number(utilization),
                "memory_used_mib": number(used),
                "memory_total_mib": number(total),
            })
    except csv.Error:
        return None
    return rows or None


def collect_runtime_telemetry():
    """Return observed metrics with explicit nulls for unavailable measurements."""
    disk_path = "/kaggle/working" if os.path.isdir("/kaggle/working") else os.getcwd()
    try:
        disk = shutil.disk_usage(disk_path)
        disk_metrics = {
            "path": disk_path,
            "total_bytes": disk.total,
            "free_bytes": disk.free,
        }
    except OSError:
        disk_metrics = {"path": None, "total_bytes": None, "free_bytes": None}

    uptime = max(0, int(time.monotonic() - _PROCESS_STARTED_MONOTONIC))
    return {
        "sampled_at": datetime.now(timezone.utc).isoformat(),
        "runtime_process": {
            "started_at": _PROCESS_STARTED_AT.isoformat(),
            "uptime_seconds": uptime,
        },
        "kaggle_session": {
            "started_at": None,
            "uptime_seconds": None,
            "status": "unknown",
        },
        "cpu": {"logical_cores": os.cpu_count()},
        "memory": _memory_metrics(),
        "disk": disk_metrics,
        "gpus": _gpu_metrics(),
        "kaggle_quota": {
            "remaining": None,
            "reset_at": None,
            "status": "unknown",
            "reason": "No supported, verified quota source is configured.",
        },
    }
