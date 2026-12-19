"""Kaggle-local Delta inference bootstrap and deterministic smoke test.

The model and gateway bind to loopback only. This module deliberately does not
create a public tunnel or claim that a notebook is an always-on remote server.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import Request, urlopen


def _positive_int(value, name, *, minimum=1, maximum=32768):
    if isinstance(value, bool):
        raise ValueError(f"{name} must be an integer.")
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be an integer.") from None
    if str(parsed) != str(value).strip() or not minimum <= parsed <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}.")
    return parsed


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_model(path_value: str | None, expected_sha256: str) -> tuple[Path, str]:
    if not isinstance(path_value, str) or not path_value.strip():
        raise ValueError("Set DELTA_MODEL_PATH to one owner-supplied GGUF file.")
    if (not isinstance(expected_sha256, str)
            or len(expected_sha256) != 64
            or any(char not in "0123456789abcdefABCDEF" for char in expected_sha256)):
        raise ValueError("Set DELTA_MODEL_SHA256 to the model's 64-character SHA-256.")
    path = Path(path_value).expanduser()
    if path.is_symlink() or not path.is_file() or path.suffix.lower() != ".gguf":
        raise ValueError("DELTA_MODEL_PATH must be a regular, non-symlink .gguf file.")
    try:
        with path.open("rb") as stream:
            magic = stream.read(4)
        if magic != b"GGUF":
            raise ValueError("DELTA_MODEL_PATH does not have a valid GGUF header.")
        actual_sha256 = _sha256_file(path)
    except OSError:
        raise ValueError("DELTA_MODEL_PATH cannot be read.") from None
    if actual_sha256.casefold() != expected_sha256.casefold():
        raise ValueError("Model SHA-256 does not match the supplied checksum.")
    return path.resolve(), actual_sha256


def resolve_server(binary_value: str | None) -> str:
    candidate = binary_value.strip() if isinstance(binary_value, str) else ""
    if candidate:
        explicit = Path(candidate).expanduser()
        found = str(explicit) if explicit.is_file() else shutil.which(candidate)
    else:
        found = shutil.which("llama-server")
    if not found:
        raise FileNotFoundError(
            "llama-server was not found. Provide a compatible executable in "
            "DELTA_LLAMA_SERVER_BIN; this bootstrap does not download binaries."
        )
    path = Path(found).resolve()
    if not path.is_file() or not os.access(path, os.X_OK):
        raise PermissionError("llama-server is not an executable regular file.")
    return str(path)


def _ensure_loopback_port_free(port: int):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            raise RuntimeError(f"Required loopback port {port} is already in use.")


def _request(url: str, *, token: str | None = None, payload=None, timeout=2):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = Request(url, data=data, headers=headers)
    with urlopen(request, timeout=timeout) as response:
        raw = response.read(4 * 1024 * 1024 + 1)
        if len(raw) > 4 * 1024 * 1024:
            raise RuntimeError("Runtime response exceeded the 4 MiB limit.")
        return json.loads(raw.decode("utf-8"))


def _gpu_memory_snapshot():
    """Return per-device used VRAM in MiB, or None when nvidia-smi is unavailable."""
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=index,memory.used",
             "--format=csv,noheader,nounits"],
            check=True, capture_output=True, text=True, timeout=3,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    values = []
    try:
        for line in result.stdout.splitlines():
            index, used = (part.strip() for part in line.split(",", 1))
            values.append((int(index), int(used)))
    except (ValueError, TypeError):
        return None
    return values or None


def _parse_gpu_offload(log_text):
    """Parse llama.cpp's explicit layer-offload evidence from its startup log."""
    matches = re.findall(
        r"offloaded\s+(\d+)\s*/\s*(\d+)\s+layers to GPU",
        log_text or "", flags=re.IGNORECASE,
    )
    if not matches:
        return None
    layers_offloaded, layers_total = (int(value) for value in matches[-1])
    return {"layers_offloaded": layers_offloaded, "layers_total": layers_total}


def _gpu_placement_report(offload, before, after, *, minimum_delta_mib=256):
    deltas = []
    if before is not None and after is not None:
        before_map, after_map = dict(before), dict(after)
        if before_map.keys() == after_map.keys():
            deltas = [
                {"gpu_index": index, "memory_delta_mib": after_map[index] - before_map[index]}
                for index in sorted(before_map)
            ]
    active = [item for item in deltas if item["memory_delta_mib"] >= minimum_delta_mib]
    verified = (
        offload is not None and offload["layers_offloaded"] > 0
        and len(active) >= 2
    )
    return {
        "status": "verified" if verified else "not_verified",
        "layers_offloaded": offload["layers_offloaded"] if offload else None,
        "layers_total": offload["layers_total"] if offload else None,
        "gpu_count": len(deltas),
        "active_gpu_count": len(active),
        "gpu_memory_delta_mib": deltas,
        "evidence": "llama.cpp layer-offload log plus per-GPU VRAM increase",
    }

class KaggleDeltaRuntime:
    def __init__(self, *, model_path: str, expected_model_sha256: str,
                 gateway_token: str, llama_server_bin: str | None = None, context_size=4096,
                 gpu_layers=999, startup_timeout=600):
        if not isinstance(gateway_token, str) or len(gateway_token) < 32:
            raise ValueError("DELTA_GATEWAY_TOKEN must contain at least 32 characters.")
        self.model_path, self.model_sha256 = resolve_model(model_path, expected_model_sha256)
        self.server_bin = resolve_server(llama_server_bin)
        self.context_size = _positive_int(context_size, "context_size", maximum=32768)
        self.gpu_layers = _positive_int(gpu_layers, "gpu_layers", minimum=0, maximum=999)
        self.startup_timeout = _positive_int(
            startup_timeout, "startup_timeout", minimum=10, maximum=1800
        )
        self.token = gateway_token
        self.model_name = self.model_path.name
        self.llama_process = None
        self.gateway_process = None
        self._log_handles = []
        self.gpu_memory_before = None
        self.gpu_memory_after = None

    def _spawn(self, command, *, env, label):
        log_path = Path.cwd() / f"delta-{label}.log"
        handle = log_path.open("ab")
        self._log_handles.append(handle)
        try:
            return subprocess.Popen(
                command, stdin=subprocess.DEVNULL, stdout=handle,
                stderr=subprocess.STDOUT, env=env, cwd=Path(__file__).resolve().parents[1],
                close_fds=(os.name != "nt"),
            )
        except Exception:
            handle.close()
            raise

    @staticmethod
    def _wait_ready(process, url, *, token=None, timeout):
        deadline = time.monotonic() + timeout
        last_error = None
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError("A Delta runtime process exited during startup; inspect its local log.")
            try:
                result = _request(url, token=token, timeout=2)
                if result.get("status") == "ready" or result.get("status") == "ok":
                    return result
            except Exception as exc:
                last_error = type(exc).__name__
            time.sleep(1)
        raise TimeoutError(
            "Runtime did not become ready before timeout"
            + (f" ({last_error})" if last_error else "") + "."
        )

    def start(self):
        if self.llama_process is not None or self.gateway_process is not None:
            raise RuntimeError("Delta runtime has already been started.")
        _ensure_loopback_port_free(8081)
        _ensure_loopback_port_free(8080)
        base_env = os.environ.copy()
        llama_command = [
            self.server_bin, "--model", str(self.model_path),
            "--alias", self.model_name,
            "--host", "127.0.0.1", "--port", "8081",
            "--n-gpu-layers", str(self.gpu_layers), "--split-mode", "layer",
            "--ctx-size", str(self.context_size), "--parallel", "1",
        ]
        self.gpu_memory_before = _gpu_memory_snapshot()
        self.llama_process = self._spawn(llama_command, env=base_env, label="llama")
        try:
            self._wait_ready(
                self.llama_process, "http://127.0.0.1:8081/health",
                timeout=self.startup_timeout,
            )
            self.gpu_memory_after = _gpu_memory_snapshot()
            gateway_env = base_env.copy()
            gateway_env.update({
                "DELTA_MODEL": self.model_name,
                "DELTA_LLAMA_URL": "http://127.0.0.1:8081",
                "DELTA_GATEWAY_TOKEN": self.token,
                "DELTA_PORT": "8080",
                "DELTA_TIMEOUT": "120",
            })
            self.gateway_process = self._spawn(
                [sys.executable, "-m", "core.model_gateway.server"],
                env=gateway_env, label="gateway",
            )
            readiness = self._wait_ready(
                self.gateway_process, "http://127.0.0.1:8080/health/ready",
                timeout=self.startup_timeout,
            )
            return readiness
        except Exception:
            self.stop()
            raise

    def smoke_test(self):
        if self.gateway_process is None or self.gateway_process.poll() is not None:
            raise RuntimeError("Delta gateway is not running.")
        response = _request(
            "http://127.0.0.1:8080/v1/chat/completions",
            token=self.token,
            payload={
                "model": self.model_name,
                "messages": [{"role": "user", "content":
                              "Reply with exactly: DELTA_RUNTIME_READY"}],
                "max_tokens": 32,
                "temperature": 0,
            },
            timeout=180,
        )
        content = response["choices"][0]["message"]["content"]
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError("The model returned no text.")
        if "DELTA_RUNTIME_READY" not in content:
            raise RuntimeError("The model did not return the expected smoke-test marker.")
        telemetry = _request(
            "http://127.0.0.1:8080/v1/telemetry",
            token=self.token, timeout=5,
        )
        usage = response.get("usage")
        try:
            llama_log = (Path.cwd() / "delta-llama.log").read_text(
                encoding="utf-8", errors="replace"
            )
        except OSError:
            llama_log = ""
        gpu_placement = _gpu_placement_report(
            _parse_gpu_offload(llama_log),
            self.gpu_memory_before,
            self.gpu_memory_after,
        )
        return {
            "status": "smoke_test_passed",
            "gpu_placement": gpu_placement,
            "model": self.model_name,
            "model_size_bytes": self.model_path.stat().st_size,
            "model_sha256": self.model_sha256,
            "response_text": content[:300],
            "usage": usage if isinstance(usage, dict) else None,
            "telemetry": telemetry,
            "network_scope": "loopback_only",
            "public_ingress": "not_configured",
        }

    def stop(self):
        for process in (self.gateway_process, self.llama_process):
            if process is not None and process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
        self.gateway_process = None
        self.llama_process = None
        for handle in self._log_handles:
            try:
                handle.close()
            except OSError:
                pass
        self._log_handles.clear()
