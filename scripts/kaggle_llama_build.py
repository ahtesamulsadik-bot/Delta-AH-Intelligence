"""Reproducible CUDA build helper for llama.cpp on Kaggle GPU notebooks."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess

LLAMA_CPP_REPOSITORY = "https://github.com/ggml-org/llama.cpp.git"
DEFAULT_LLAMA_CPP_COMMIT = "79513e8fbb9d1d668b5d5f085789576aa077b061"


def ensure_llama_server(*, binary=None, source_dir="/kaggle/working/delta-llama.cpp",
                        commit=None, build_timeout=1800):
    """Return (executable path, build metadata); never download a prebuilt binary."""
    candidate = binary.strip() if isinstance(binary, str) else ""
    if not candidate:
        candidate = shutil.which("llama-server") or ""
    if candidate:
        path = Path(candidate).expanduser().resolve()
        if not path.is_file() or not os.access(path, os.X_OK):
            raise PermissionError("Configured llama-server is not an executable file.")
        return str(path), {"source": "owner-provided", "commit": None}

    selected_commit = commit or DEFAULT_LLAMA_CPP_COMMIT
    if (not isinstance(selected_commit, str) or len(selected_commit) != 40
            or any(ch not in "0123456789abcdef" for ch in selected_commit.lower())):
        raise ValueError("llama.cpp source revision must be a full 40-character commit SHA.")

    for command in ("git", "cmake", "nvcc", "nvidia-smi"):
        if not shutil.which(command):
            raise FileNotFoundError(
                f"{command} is required to build the CUDA llama-server on Kaggle."
            )

    source = Path(source_dir).expanduser().resolve()
    build = source / "build"
    if source.exists():
        if not (source / ".git").is_dir():
            raise FileExistsError("llama.cpp build directory exists but is not a Git checkout.")
    else:
        source.mkdir(parents=True, exist_ok=False)
        subprocess.run(["git", "init", str(source)], check=True, timeout=60)
        subprocess.run(
            ["git", "-C", str(source), "remote", "add", "origin", LLAMA_CPP_REPOSITORY],
            check=True, timeout=60,
        )

    subprocess.run(
        ["git", "-C", str(source), "fetch", "--depth", "1", "origin", selected_commit],
        check=True, timeout=300,
    )
    subprocess.run(
        ["git", "-C", str(source), "checkout", "--detach", "FETCH_HEAD"],
        check=True, timeout=60,
    )
    actual_commit = subprocess.run(
        ["git", "-C", str(source), "rev-parse", "HEAD"],
        check=True, capture_output=True, text=True, timeout=30,
    ).stdout.strip()
    if actual_commit != selected_commit:
        raise RuntimeError("llama.cpp checkout did not match the pinned source revision.")

    subprocess.run(
        [
            "cmake", "-S", str(source), "-B", str(build),
            "-DGGML_CUDA=ON", "-DCMAKE_BUILD_TYPE=Release", "-DLLAMA_CURL=OFF",
        ],
        check=True, timeout=300,
    )
    workers = max(1, min(os.cpu_count() or 1, 4))
    subprocess.run(
        [
            "cmake", "--build", str(build), "--config", "Release",
            "--target", "llama-server", "--parallel", str(workers),
        ],
        check=True, timeout=build_timeout,
    )

    executable = build / "bin" / "llama-server"
    if not executable.is_file() or not os.access(executable, os.X_OK):
        raise FileNotFoundError("CUDA build completed without an executable llama-server.")
    return str(executable), {
        "source": LLAMA_CPP_REPOSITORY,
        "commit": actual_commit,
        "cuda_enabled": True,
        "build_workers": workers,
    }
