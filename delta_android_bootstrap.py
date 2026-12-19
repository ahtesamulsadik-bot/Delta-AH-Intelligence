"""Embedded Android entry point for the trusted Delta application API."""
from __future__ import annotations

import hashlib
import os
import threading
from pathlib import Path

_server = None
_server_thread = None
_runtime = None
_lock = threading.Lock()


def _verify_android_crypto():
    """Fail closed if Android AES-GCM or password KDF is unavailable."""
    from core.memory.crypto import AESGCMSealer

    sealer = AESGCMSealer(b"delta-android-runtime-self-test-key!!"[:32])
    sample = b"Delta Android encrypted-storage self-test"
    encrypted = sealer.seal(sample)
    if sealer.open(encrypted) != sample:
        raise RuntimeError("Android AES-GCM self-test failed.")

    derived = hashlib.scrypt(
        b"delta-runtime-self-test",
        salt=b"delta-self-test!!",
        n=1 << 14,
        r=8,
        p=1,
        dklen=32,
        maxmem=64 * 1024 * 1024,
    )
    if len(derived) != 32:
        raise RuntimeError("Android password KDF self-test failed.")

    # Cross-check the Android Bouncy Castle bridge against a known Argon2id v1.3 vector.
    from com.ah.delta import DeltaCryptoBridge
    argon_key = bytes(DeltaCryptoBridge.deriveArgon2idKey(
        b"delta-android-argon2-self-test",
        b"delta-argon2-test",
        32, 2, 1024, 1,
    ))
    if argon_key.hex() != "a8a4388a44adccb81987340392f2d02c43f647acef3e81bdee3ef98cd93d7383":
        raise RuntimeError("Android Argon2id KDF self-test failed.")


def start_server(data_root_dir: str, local_client_token: str):
    """Start the loopback API once per Android app process."""
    global _server, _server_thread, _runtime

    if not isinstance(local_client_token, str) or len(local_client_token) < 32:
        raise ValueError("Android local API token is invalid.")

    with _lock:
        if _server is not None and _server_thread is not None and _server_thread.is_alive():
            return {"status": "already_running", "port": 8765}

        # Android passes the app-scoped directory on the owner-selected SD volume.
        # Never silently fall back to phone internal storage for persistent data.
        data_dir = Path(data_root_dir).resolve()
        data_dir.mkdir(parents=True, exist_ok=True)
        os.environ["DELTA_DATA_DIR"] = str(data_dir)
        os.environ["DELTA_DOCUMENT_WORKSPACE"] = str(data_dir / "workspace")
        os.environ["DELTA_CREDENTIAL_PATH"] = str(data_dir / "owner.credential")
        os.environ["DELTA_MEMORY_PATH"] = str(data_dir / "encrypted-memory.bin")

        _verify_android_crypto()

        from core.identity.context import load_identity
        from core.model_gateway.config import GatewayConfig
        from core.model_gateway.gateway import ModelGateway
        from core.model_gateway.llama_cpp_adapter import LlamaCppAdapter
        from core.runtime import DeltaRuntime
        from core.application_api.server import create_application_server

        config = GatewayConfig(
            default_model=os.environ.get("DELTA_MODEL", "qwen3-30b-a3b-q4_k_m"),
            request_timeout_seconds=120.0,
        )
        model_url = os.environ.get("DELTA_LLAMA_URL", "http://127.0.0.1:8081")
        gateway = ModelGateway(
            LlamaCppAdapter(model_url, timeout=config.request_timeout_seconds),
            config,
        )
        identity = load_identity("owner")
        _runtime = DeltaRuntime(
            gateway=gateway,
            owner_id="owner",
            credential_path=os.environ["DELTA_CREDENTIAL_PATH"],
            memory_path=os.environ["DELTA_MEMORY_PATH"],
            identity=identity,
        )
        # Tools, agent state, document library and audit data share this SD-backed root.
        _runtime.project_root = data_dir / "workspace"
        _runtime.model_gateway_configured = False
        _server = create_application_server(
            _runtime, identity, host="127.0.0.1", port=8765,
            local_client_token=local_client_token,
        )
        _server_thread = threading.Thread(
            target=_server.serve_forever,
            name="Delta-Local-API",
            daemon=True,
        )
        _server_thread.start()

        if not _server_thread.is_alive():
            _server.server_close()
            _server = None
            _server_thread = None
            _runtime = None
            raise RuntimeError("Delta local API failed to start.")

        return {"status": "started", "port": 8765}
