"""Non-destructive Google Colab runtime and GGUF preflight."""
from __future__ import annotations
import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

GIB = 1024 ** 3

def _available_memory_bytes():
    try:
        for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        return None
    return None

def _gpu_devices():
    command = ["nvidia-smi", "--query-gpu=index,name,memory.total,memory.free",
               "--format=csv,noheader,nounits"]
    try:
        result = subprocess.run(command, check=True, capture_output=True,
                                text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return []
    devices = []
    for line in result.stdout.splitlines():
        parts = [part.strip() for part in line.split(",")]
        if len(parts) != 4:
            continue
        try:
            devices.append({"index": int(parts[0]), "name": parts[1],
                            "memory_total_mib": int(parts[2]),
                            "memory_free_mib": int(parts[3])})
        except ValueError:
            continue
    return devices

def inspect_runtime(destination="/content"):
    target = Path(destination).expanduser()
    if not target.exists() or not target.is_dir() or target.is_symlink():
        raise ValueError("Destination must be an existing, non-symlink directory.")
    usage = shutil.disk_usage(target)
    gpus = _gpu_devices()
    return {
        "environment": "google_colab" if Path("/etc/colab-release").exists()
                       else "unknown_notebook_runtime",
        "destination": str(target.resolve()),
        "disk_total_bytes": usage.total,
        "disk_free_bytes": usage.free,
        "memory_available_bytes": _available_memory_bytes(),
        "gpus": gpus,
        "gpu_available": bool(gpus),
        "model_load_test": "not_run",
        "network_ingress": "not_configured",
    }

def _sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def verify_model(model_path, expected_sha256, *, destination="/content",
                 reserve_bytes=2 * GIB):
    if not isinstance(expected_sha256, str) or len(expected_sha256) != 64:
        raise ValueError("Expected SHA-256 must contain exactly 64 hexadecimal characters.")
    if any(char not in "0123456789abcdefABCDEF" for char in expected_sha256):
        raise ValueError("Expected SHA-256 must contain exactly 64 hexadecimal characters.")
    if type(reserve_bytes) is not int or reserve_bytes < 0:
        raise ValueError("Reserve bytes must be a non-negative integer.")
    path = Path(model_path).expanduser()
    if path.is_symlink() or not path.is_file() or path.suffix.lower() != ".gguf":
        raise ValueError("Model path must be a regular, non-symlink .gguf file.")
    try:
        with path.open("rb") as stream:
            if stream.read(4) != b"GGUF":
                raise ValueError("Model file does not have a valid GGUF header.")
        size = path.stat().st_size
        if size <= 4:
            raise ValueError("Model file is empty or truncated.")
        actual = _sha256_file(path)
    except OSError:
        raise ValueError("Model file cannot be read.") from None
    if actual.casefold() != expected_sha256.casefold():
        raise ValueError("Model SHA-256 does not match the owner-supplied checksum.")
    resources = inspect_runtime(destination)
    required_for_copy = size + reserve_bytes
    free_bytes = resources["disk_free_bytes"]
    return {
        "status": "model_file_verified",
        "model_file_name": path.name,
        "model_size_bytes": size,
        "model_sha256": actual,
        "destination_free_bytes": free_bytes,
        "additional_copy_required_bytes": required_for_copy,
        "additional_copy_fits": free_bytes >= required_for_copy,
        "runtime": resources,
        "inference_status": "not_tested",
        "transfer_status": "not_started",
    }

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", default="/content")
    parser.add_argument("--model-path")
    parser.add_argument("--sha256")
    parser.add_argument("--reserve-gib", type=float, default=2.0)
    args = parser.parse_args()
    if args.reserve_gib < 0:
        parser.error("--reserve-gib must be non-negative")
    if bool(args.model_path) != bool(args.sha256):
        parser.error("--model-path and --sha256 must be supplied together")
    if args.model_path:
        result = verify_model(args.model_path, args.sha256,
                              destination=args.destination,
                              reserve_bytes=int(args.reserve_gib * GIB))
    else:
        result = inspect_runtime(args.destination)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
