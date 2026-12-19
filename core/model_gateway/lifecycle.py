"""Provider-neutral compute provider and session lifecycle contracts.

This module deliberately contains no provider SDK, credentials, deployment
assumptions or automatic cloud startup. Concrete provider adapters must
implement the contract and be tested against their real service separately.
"""
from __future__ import annotations

import asyncio
import hashlib
import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import BinaryIO, Mapping, Protocol, runtime_checkable


_PROVIDER_ID = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")
_MODEL_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class ComputeLifecycleError(RuntimeError):
    """Safe lifecycle error; must not contain credentials or private payloads."""


class SessionState(str, Enum):
    IDLE = "idle"
    STARTING = "starting"
    READY = "ready"
    STOPPING = "stopping"
    STOPPED = "stopped"
    FAILED = "failed"


@dataclass(frozen=True)
class ModelArtifactManifest:
    model_id: str
    size_bytes: int
    sha256: str
    format: str = "gguf"

    def __post_init__(self) -> None:
        if not isinstance(self.model_id, str) or not _MODEL_ID.fullmatch(self.model_id):
            raise ValueError("Invalid model identifier.")
        if type(self.size_bytes) is not int or self.size_bytes <= 0:
            raise ValueError("Model artifact size must be a positive integer.")
        if not isinstance(self.sha256, str) or not _SHA256.fullmatch(self.sha256):
            raise ValueError("Model artifact SHA-256 must be 64 lowercase hexadecimal characters.")
        if self.format != "gguf":
            raise ValueError("Unsupported model artifact format.")

    def as_dict(self) -> dict[str, object]:
        return {
            "model_id": self.model_id,
            "size_bytes": self.size_bytes,
            "sha256": self.sha256,
            "format": self.format,
        }


@runtime_checkable
class ComputeProvider(Protocol):
    """Provider adapter contract; provider-specific APIs stay behind adapters."""

    provider_id: str

    async def health(self) -> Mapping[str, object]: ...
    async def start_session(self, model_id: str) -> Mapping[str, object]: ...
    async def session_status(self, session_id: str) -> Mapping[str, object]: ...
    async def stop_session(self, session_id: str) -> None: ...
    async def stage_model(
        self, session_id: str, source: BinaryIO, manifest: Mapping[str, object]
    ) -> Mapping[str, object]: ...


class ProviderManager:
    """Explicit registry and selection; registration never starts a cloud session."""

    def __init__(self) -> None:
        self._providers: dict[str, ComputeProvider] = {}
        self._selected_id: str | None = None

    def register(self, provider: ComputeProvider) -> None:
        provider_id = getattr(provider, "provider_id", None)
        if not isinstance(provider_id, str) or not _PROVIDER_ID.fullmatch(provider_id):
            raise ValueError("Provider adapter has an invalid provider identifier.")
        if provider_id in self._providers:
            raise ValueError("Provider identifier is already registered.")
        self._providers[provider_id] = provider

    def select(self, provider_id: str) -> None:
        if not isinstance(provider_id, str) or provider_id not in self._providers:
            raise ComputeLifecycleError("Requested provider is not registered.")
        self._selected_id = provider_id

    def get(self, provider_id: str) -> ComputeProvider:
        if not isinstance(provider_id, str):
            raise ComputeLifecycleError("Requested provider is not registered.")
        try:
            return self._providers[provider_id]
        except KeyError as exc:
            raise ComputeLifecycleError("Requested provider is not registered.") from exc

    @property
    def selected_id(self) -> str | None:
        return self._selected_id

    @property
    def selected(self) -> ComputeProvider:
        if self._selected_id is None:
            raise ComputeLifecycleError("No compute provider has been selected.")
        return self._providers[self._selected_id]

    @property
    def registered_ids(self) -> tuple[str, ...]:
        return tuple(sorted(self._providers))


@dataclass(frozen=True)
class SessionSnapshot:
    provider_id: str
    session_id: str | None
    model_id: str
    state: SessionState


class SessionManager:
    """Serializes on-demand session lifecycle transitions for one selected provider."""

    def __init__(self, providers: ProviderManager) -> None:
        self._providers = providers
        self._lock = asyncio.Lock()
        self._snapshot: SessionSnapshot | None = None
        self._session_provider: ComputeProvider | None = None

    @property
    def snapshot(self) -> SessionSnapshot | None:
        return self._snapshot

    async def start(self, model_id: str) -> SessionSnapshot:
        if not isinstance(model_id, str) or not _MODEL_ID.fullmatch(model_id):
            raise ValueError("Invalid model identifier.")
        async with self._lock:
            if self._snapshot and self._snapshot.state in {
                SessionState.STARTING, SessionState.READY, SessionState.STOPPING
            }:
                raise ComputeLifecycleError("A compute session is already active.")
            provider = self._providers.selected
            self._session_provider = provider
            self._snapshot = SessionSnapshot(
                provider.provider_id, None, model_id, SessionState.STARTING
            )
            try:
                health = await provider.health()
                if not isinstance(health, Mapping) or health.get("status") != "available":
                    raise ComputeLifecycleError("Selected compute provider is unavailable.")
                result = await provider.start_session(model_id)
                if not isinstance(result, Mapping):
                    raise ComputeLifecycleError("Provider returned an invalid session response.")
                session_id = result.get("session_id")
                state = result.get("state")
                if not isinstance(session_id, str) or not session_id.strip():
                    raise ComputeLifecycleError("Provider did not return a session identifier.")
                if not isinstance(state, str) or state not in {"starting", "ready"}:
                    if isinstance(session_id, str) and session_id.strip():
                        try:
                            await provider.stop_session(session_id)
                        except Exception:
                            pass
                    raise ComputeLifecycleError("Provider returned an unsupported session state.")
                self._snapshot = SessionSnapshot(
                    provider.provider_id, session_id, model_id,
                    SessionState.READY if state == "ready" else SessionState.STARTING,
                )
                return self._snapshot
            except Exception:
                self._snapshot = SessionSnapshot(
                    provider.provider_id, None, model_id, SessionState.FAILED
                )
                self._session_provider = None
                raise

    async def refresh(self) -> SessionSnapshot:
        async with self._lock:
            current = self._snapshot
            if current is None or current.session_id is None:
                raise ComputeLifecycleError("No compute session is available.")
            provider = self._session_provider
            if provider is None or provider.provider_id != current.provider_id:
                raise ComputeLifecycleError("Active provider session reference is unavailable.")
            result = await provider.session_status(current.session_id)
            if not isinstance(result, Mapping):
                raise ComputeLifecycleError("Provider returned an invalid session status.")
            state = result.get("state")
            states = {
                "starting": SessionState.STARTING,
                "ready": SessionState.READY,
                "stopping": SessionState.STOPPING,
                "stopped": SessionState.STOPPED,
                "failed": SessionState.FAILED,
            }
            if not isinstance(state, str) or state not in states:
                raise ComputeLifecycleError("Provider returned an unsupported session state.")
            self._snapshot = SessionSnapshot(
                current.provider_id, current.session_id, current.model_id, states[state]
            )
            return self._snapshot

    async def stop(self) -> SessionSnapshot:
        async with self._lock:
            current = self._snapshot
            if current is None or current.session_id is None:
                raise ComputeLifecycleError("No compute session is available to stop.")
            if current.state == SessionState.STOPPED:
                return current
            provider = self._session_provider
            if provider is None or provider.provider_id != current.provider_id:
                raise ComputeLifecycleError("Active provider session reference is unavailable.")
            self._snapshot = SessionSnapshot(
                current.provider_id, current.session_id, current.model_id,
                SessionState.STOPPING,
            )
            try:
                await provider.stop_session(current.session_id)
            except Exception:
                self._snapshot = SessionSnapshot(
                    current.provider_id, current.session_id, current.model_id,
                    SessionState.FAILED,
                )
                raise
            self._snapshot = SessionSnapshot(
                current.provider_id, current.session_id, current.model_id,
                SessionState.STOPPED,
            )
            return self._snapshot


class ModelTransferManager:
    """Verifies a local artifact before handing its stream to a provider adapter.

    This manager does not claim resumable transfer. An adapter may implement
    resumability internally and must return the verified remote digest.
    """

    def __init__(self, providers: ProviderManager) -> None:
        self._providers = providers

    @staticmethod
    def _verify_local_file(path: Path, manifest: ModelArtifactManifest) -> None:
        if not path.is_file():
            raise ComputeLifecycleError("Model artifact is not a regular file.")
        if path.stat().st_size != manifest.size_bytes:
            raise ComputeLifecycleError("Model artifact size does not match its manifest.")
        digest = hashlib.sha256()
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != manifest.sha256:
            raise ComputeLifecycleError("Model artifact checksum does not match its manifest.")

    async def stage(
        self, session_id: str, source_path: str | Path,
        manifest: ModelArtifactManifest, *, provider_id: str,
    ) -> Mapping[str, object]:
        if not isinstance(session_id, str) or not session_id.strip():
            raise ValueError("A valid compute session identifier is required.")
        path = Path(source_path).expanduser()
        self._verify_local_file(path, manifest)
        provider = self._providers.get(provider_id)
        stage_method = getattr(provider, "stage_model", None)
        if stage_method is None:
            raise ComputeLifecycleError("Selected provider does not support model staging.")
        with path.open("rb") as source:
            result = await stage_method(session_id, source, manifest.as_dict())
        if not isinstance(result, Mapping):
            raise ComputeLifecycleError("Provider returned an invalid model staging response.")
        if result.get("status") != "staged":
            raise ComputeLifecycleError("Provider did not confirm model staging.")
        if result.get("model_id") != manifest.model_id:
            raise ComputeLifecycleError("Provider staged a different model identifier.")
        if result.get("sha256") != manifest.sha256:
            raise ComputeLifecycleError("Provider staging checksum verification failed.")
        return {
            "status": "staged",
            "model_id": manifest.model_id,
            "sha256": manifest.sha256,
            "size_bytes": manifest.size_bytes,
            "provider_id": provider.provider_id,
            "resumable": result.get("resumable") is True,
        }
