"""Start a verified, loopback-only Delta inference runtime inside an owner-started Colab VM.

This module never starts a Colab session, transfers a model, creates a public
tunnel, or persists credentials. The owner must supply an already-present GGUF
file, its SHA-256, a compatible llama-server binary, and a short-lived gateway
token at runtime.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
from urllib.request import Request, urlopen


MAX_RESPONSE_BYTES = 4 * 1024 * 1024


def _positive_int(value, name: str, *, minimum: int = 1, maximum: int = 32768) -> int:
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


def resolve_model(path_value: str, expected_sha256: str) -> tuple[Path, str]:
    if not isinstance(path_value, str) or not path_value.strip():
        raise ValueError("A path to an already-present GGUF model is required.")
    if (not isinstance(expected_sha256, str) or len(expected_sha256) != 64
            or any(c not in "0123456789abcdefABCDEF" for c in expected_sha256)):
        raise ValueError("Expected model SHA-256 must contain 64 hexadecimal characters.")
    path = Path(path_value).expanduser()
    if path.is_symlink() or not path.is_file() or path.suffix.lower() != ".gguf":
        raise ValueError("Model path must be a regular, non-symlink .gguf file.")
    try:
        if path.stat().st_size <= 4:
            raise ValueError("Model file is empty or truncated.")
        with path.open("rb") as stream:
            if stream.read(4) != b"GGUF":
                raise ValueError("Model file does not have a GGUF header.")
        actual = _sha256_file(path)
    except OSError:
        raise ValueError("Model file cannot be read.") from None
    if actual.casefold() != expected_sha256.casefold():
        raise ValueError("Model SHA-256 does not match the supplied value.")
    return path.resolve(), actual


def resolve_server(binary_value: str | None = None) -> str:
    candidate = binary_value.strip() if isinstance(binary_value, str) else ""
    found = None
    if candidate:
        explicit = Path(candidate).expanduser()
        found = str(explicit) if explicit.is_file() else shutil.which(candidate)
    else:
        found = shutil.which("llama-server")
    if not found:
        raise FileNotFoundError("A compatible llama-server executable was not found.")
    path = Path(found).resolve()
    if not path.is_file() or not os.access(path, os.X_OK):
        raise PermissionError("llama-server must be an executable regular file.")
    return str(path)


def _ensure_loopback_port_free(port: int) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            raise RuntimeError(f"Required loopback port {port} is already in use.")


def _request(url: str, *, token: str | None = None, payload=None, timeout: float = 5):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = Request(url, data=data, headers=headers)
    with urlopen(request, timeout=timeout) as response:
        raw = response.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise RuntimeError("Runtime response exceeded the configured size limit.")
        return json.loads(raw.decode("utf-8"))


class ColabDeltaRuntime:
    """Manage one local inference process pair inside an already-running Colab VM."""

    def __init__(
        self, *, model_path: str, expected_model_sha256: str, gateway_token: str,
        llama_server_bin: str | None = None, context_size: int = 4096,
        gpu_layers: int = 999, startup_timeout: int = 600,
        work_dir: str | Path = "/content",
    ):
        if not isinstance(gateway_token, str) or not 32 <= len(gateway_token) <= 512:
            raise ValueError("Gateway token must contain 32-512 characters.")
        self.model_path, self.model_sha256 = resolve_model(model_path, expected_model_sha256)
        self.server_bin = resolve_server(llama_server_bin)
        self.context_size = _positive_int(context_size, "context_size", maximum=32768)
        self.gpu_layers = _positive_int(gpu_layers, "gpu_layers", minimum=0, maximum=999)
        self.startup_timeout = _positive_int(
            startup_timeout, "startup_timeout", minimum=10, maximum=1800
        )
        self.work_dir = Path(work_dir).expanduser().resolve()
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self.token = gateway_token
        self.model_name = self.model_path.name
        self.llama_process = None
        self.gateway_process = None
        self._logs = []

    def _spawn(self, command: list[str], *, env: dict[str, str], label: str):
        handle = (self.work_dir / f"delta-colab-{label}.log").open("ab")
        self._logs.append(handle)
        try:
            return subprocess.Popen(
                command, stdin=subprocess.DEVNULL, stdout=handle,
                stderr=subprocess.STDOUT, env=env, cwd=Path(__file__).resolve().parents[1],
                close_fds=True,
            )
        except Exception:
            handle.close()
            raise

    @staticmethod
    def _wait_ready(process, url: str, *, token: str | None, timeout: int):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError("A Delta runtime process exited during startup; inspect its local log.")
            try:
                result = _request(url, token=token, timeout=2)
                if isinstance(result, dict) and result.get("status") in {"ready", "ok"}:
                    return result
            except Exception:
                pass
            time.sleep(1)
        raise TimeoutError("Delta runtime did not become ready before the startup timeout.")

    def start(self):
        if self.llama_process is not None or self.gateway_process is not None:
            raise RuntimeError("Delta Colab runtime has already been started.")
        _ensure_loopback_port_free(8081)
        _ensure_loopback_port_free(8080)
        base_env = os.environ.copy()
        llama_command = [
            self.server_bin, "--model", str(self.model_path),
            "--alias", self.model_name, "--host", "127.0.0.1", "--port", "8081",
            "--n-gpu-layers", str(self.gpu_layers), "--split-mode", "layer",
            "--ctx-size", str(self.context_size), "--parallel", "1",
        ]
        self.llama_process = self._spawn(llama_command, env=base_env, label="llama")
        try:
            self._wait_ready(
                self.llama_process, "http://127.0.0.1:8081/health",
                token=None, timeout=self.startup_timeout,
            )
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
            result = self._wait_ready(
                self.gateway_process, "http://127.0.0.1:8080/health/ready",
                token=self.token, timeout=self.startup_timeout,
            )
            return {
                "status": "ready",
                "model": self.model_name,
                "model_size_bytes": self.model_path.stat().st_size,
                "model_sha256": self.model_sha256,
                "network_scope": "loopback_only",
                "public_ingress": "not_configured",
                "gateway": result,
            }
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
        try:
            content = response["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError("Delta gateway returned an invalid chat response.") from exc
        if not isinstance(content, str) or "DELTA_RUNTIME_READY" not in content:
            raise RuntimeError("Model inference smoke check did not return the expected marker.")
        return {
            "status": "inference_verified",
            "model": self.model_name,
            "model_sha256": self.model_sha256,
            "response_marker": "DELTA_RUNTIME_READY",
            "network_scope": "loopback_only",
            "public_ingress": "not_configured",
        }

    def stop(self):
        errors = []
        for process in (self.gateway_process, self.llama_process):
            if process is None:
                continue
            try:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=5)
            except OSError:
                errors.append("process_stop_failed")
        self.gateway_process = None
        self.llama_process = None
        for handle in self._logs:
            try:
                handle.close()
            except OSError:
                errors.append("log_close_failed")
        self._logs.clear()
        if errors:
            raise RuntimeError("Colab runtime cleanup was incomplete.")
