"""Embedded Android entry point for the trusted Delta application API."""
from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
import threading
from pathlib import Path

_server = None
_server_thread = None
_runtime = None
_lock = threading.Lock()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _migrate_legacy_data(source_root: str | None, target_root: Path) -> None:
    """Copy prior internal runtime data to SD without deleting or overwriting sources."""
    if not source_root:
        return
    source_input = Path(source_root).expanduser()
    target_input = target_root.expanduser()
    if source_input.is_symlink() or target_input.is_symlink():
        raise RuntimeError("Delta data migration root must not be a symbolic link.")
    source = source_input.resolve()
    target = target_input.resolve()
    if source == target or not source.exists():
        return
    if source in target.parents or target in source.parents:
        raise RuntimeError("Legacy and SD data migration roots must not overlap.")
    if not source.is_dir():
        raise RuntimeError("Legacy Delta data directory is unsafe.")

    files: list[tuple[Path, Path]] = []
    total_bytes = 0
    for current, directories, names in os.walk(source, followlinks=False):
        current_path = Path(current)
        for directory in list(directories):
            candidate = current_path / directory
            if current_path == source and directory == "workspace":
                # Raw workspace files are not yet transparently encrypted; keep
                # the legacy source untouched until the encrypted workspace migration.
                directories.remove(directory)
                continue
            if candidate.is_symlink():
                raise RuntimeError("Legacy Delta data contains a symbolic link; migration stopped.")
        for name in names:
            source_file = current_path / name
            if source_file.is_symlink() or not source_file.is_file():
                raise RuntimeError("Legacy Delta data contains a symbolic link or unsafe file; migration stopped.")
            if source_file.suffix.casefold() == ".gguf":
                raise RuntimeError("Model artifacts require separate capacity verification; automatic migration stopped.")
            relative = source_file.relative_to(source)
            files.append((source_file, target / relative))
            total_bytes += source_file.stat().st_size

    target.mkdir(parents=True, exist_ok=True)
    free_bytes = shutil.disk_usage(target).free
    if total_bytes + 16 * 1024 * 1024 > free_bytes:
        raise RuntimeError("SD card does not have enough verified free space for safe data migration.")

    for source_file, target_file in files:
        relative = target_file.relative_to(target)
        current = target
        for part in relative.parts[:-1]:
            current = current / part
            if current.is_symlink():
                raise RuntimeError("Existing SD data directory is a symbolic link; migration stopped.")
            current.mkdir(exist_ok=True)
        if target_file.is_symlink():
            raise RuntimeError("Existing SD data file is a symbolic link; migration stopped.")
        if target_file.exists():
            if not target_file.is_file():
                raise RuntimeError("Existing SD data path is unsafe; migration stopped.")
            if _sha256_file(source_file) != _sha256_file(target_file):
                raise RuntimeError("SD data conflicts with legacy internal data; migration stopped.")
            continue

        fd, temporary_name = tempfile.mkstemp(
            prefix=f".{target_file.name}.migration-", dir=str(target_file.parent)
        )
        try:
            with os.fdopen(fd, "wb") as output, source_file.open("rb") as input_stream:
                shutil.copyfileobj(input_stream, output, length=1024 * 1024)
                output.flush()
                os.fsync(output.fileno())
            os.chmod(temporary_name, 0o600)
            temporary = Path(temporary_name)
            if _sha256_file(source_file) != _sha256_file(temporary):
                raise RuntimeError("SD data migration read-back verification failed.")
            if target_file.exists():
                raise RuntimeError("SD data appeared during migration; refusing to overwrite it.")
            os.replace(temporary, target_file)
            if _sha256_file(source_file) != _sha256_file(target_file):
                raise RuntimeError("SD data migration target verification failed.")
        finally:
            try:
                os.unlink(temporary_name)
            except FileNotFoundError:
                pass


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


def start_server(
    data_root_dir: str, local_client_token: str, legacy_data_root: str | None = None
):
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
        _migrate_legacy_data(legacy_data_root, data_dir)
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
