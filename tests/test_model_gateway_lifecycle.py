"""Focused tests for provider-neutral compute lifecycle contracts."""
import asyncio
import hashlib
import tempfile
import unittest
from pathlib import Path

from core.model_gateway.lifecycle import (
    ComputeLifecycleError,
    ModelArtifactManifest,
    ModelTransferManager,
    ProviderManager,
    SessionManager,
    SessionState,
)


class FakeProvider:
    provider_id = "test_provider"

    def __init__(self):
        self.started = []
        self.stopped = []
        self.staged = []
        self.next_state = "ready"
        self.available = True
        self.remote_hash = None

    async def health(self):
        return {"status": "available" if self.available else "unavailable"}

    async def start_session(self, model_id):
        self.started.append(model_id)
        return {"session_id": "session-123", "state": self.next_state}

    async def session_status(self, session_id):
        return {"state": self.next_state}

    async def stop_session(self, session_id):
        self.stopped.append(session_id)

    async def stage_model(self, session_id, source, manifest):
        data = source.read()
        digest = hashlib.sha256(data).hexdigest()
        self.staged.append((session_id, manifest["model_id"], len(data)))
        return {
            "status": "staged",
            "model_id": manifest["model_id"],
            "sha256": self.remote_hash or digest,
            "resumable": False,
        }


class ProviderManagerTests(unittest.TestCase):
    def test_no_provider_selected_by_default(self):
        manager = ProviderManager()
        with self.assertRaises(ComputeLifecycleError):
            _ = manager.selected

    def test_register_and_select_provider(self):
        manager = ProviderManager()
        provider = FakeProvider()
        manager.register(provider)
        manager.select("test_provider")
        self.assertEqual(manager.selected_id, "test_provider")
        self.assertEqual(manager.registered_ids, ("test_provider",))

    def test_duplicate_provider_is_rejected(self):
        manager = ProviderManager()
        manager.register(FakeProvider())
        with self.assertRaises(ValueError):
            manager.register(FakeProvider())

    def test_unknown_provider_is_rejected(self):
        manager = ProviderManager()
        with self.assertRaises(ComputeLifecycleError):
            manager.select("not_registered")


class SessionManagerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.providers = ProviderManager()
        self.provider = FakeProvider()
        self.providers.register(self.provider)
        self.providers.select("test_provider")
        self.sessions = SessionManager(self.providers)

    async def test_start_refresh_and_stop(self):
        started = await self.sessions.start("qwen3-30b-a3b")
        self.assertEqual(started.state, SessionState.READY)
        self.assertEqual(started.session_id, "session-123")
        refreshed = await self.sessions.refresh()
        self.assertEqual(refreshed.state, SessionState.READY)
        stopped = await self.sessions.stop()
        self.assertEqual(stopped.state, SessionState.STOPPED)
        self.assertEqual(self.provider.stopped, ["session-123"])

    async def test_session_uses_original_provider_after_selection_changes(self):
        await self.sessions.start("qwen3-30b-a3b")
        other = FakeProvider()
        other.provider_id = "other_provider"
        self.providers.register(other)
        self.providers.select("other_provider")
        refreshed = await self.sessions.refresh()
        self.assertEqual(refreshed.provider_id, "test_provider")
        stopped = await self.sessions.stop()
        self.assertEqual(stopped.state, SessionState.STOPPED)
        self.assertEqual(self.provider.stopped, ["session-123"])
        self.assertEqual(other.stopped, [])

    async def test_unavailable_provider_does_not_start_session(self):
        self.provider.available = False
        with self.assertRaises(ComputeLifecycleError):
            await self.sessions.start("qwen3-30b-a3b")
        self.assertEqual(self.provider.started, [])
        self.assertEqual(self.sessions.snapshot.state, SessionState.FAILED)

    async def test_second_active_session_is_rejected(self):
        await self.sessions.start("qwen3-30b-a3b")
        with self.assertRaises(ComputeLifecycleError):
            await self.sessions.start("another-model")

    async def test_starting_state_is_preserved(self):
        self.provider.next_state = "starting"
        result = await self.sessions.start("qwen3-30b-a3b")
        self.assertEqual(result.state, SessionState.STARTING)

    async def test_unhashable_provider_state_is_rejected_safely(self):
        self.provider.next_state = []
        with self.assertRaises(ComputeLifecycleError):
            await self.sessions.start("qwen3-30b-a3b")
        self.assertEqual(self.sessions.snapshot.state, SessionState.FAILED)

    async def test_invalid_provider_session_response_fails_closed(self):
        async def invalid_start(model_id):
            return {"state": "ready"}
        self.provider.start_session = invalid_start
        with self.assertRaises(ComputeLifecycleError):
            await self.sessions.start("qwen3-30b-a3b")
        self.assertEqual(self.sessions.snapshot.state, SessionState.FAILED)


class ModelTransferManagerTests(unittest.IsolatedAsyncioTestCase):
    async def test_verifies_local_file_and_remote_digest(self):
        data = b"delta-model-fixture"
        digest = hashlib.sha256(data).hexdigest()
        manager = ProviderManager()
        provider = FakeProvider()
        manager.register(provider)
        manager.select("test_provider")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "model.gguf"
            path.write_bytes(data)
            manifest = ModelArtifactManifest("qwen3-30b-a3b", len(data), digest)
            result = await ModelTransferManager(manager).stage(
                "session-123", path, manifest, provider_id="test_provider"
            )
        self.assertEqual(result["status"], "staged")
        self.assertEqual(result["sha256"], digest)
        self.assertEqual(provider.staged, [("session-123", "qwen3-30b-a3b", len(data))])

    async def test_rejects_wrong_local_checksum(self):
        data = b"delta-model-fixture"
        manager = ProviderManager()
        provider = FakeProvider()
        manager.register(provider)
        manager.select("test_provider")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "model.gguf"
            path.write_bytes(data)
            manifest = ModelArtifactManifest("qwen3-30b-a3b", len(data), "0" * 64)
            with self.assertRaises(ComputeLifecycleError):
                await ModelTransferManager(manager).stage(
                    "session-123", path, manifest, provider_id="test_provider"
                )
        self.assertEqual(provider.staged, [])

    async def test_rejects_remote_checksum_mismatch(self):
        data = b"delta-model-fixture"
        digest = hashlib.sha256(data).hexdigest()
        manager = ProviderManager()
        provider = FakeProvider()
        provider.remote_hash = "0" * 64
        manager.register(provider)
        manager.select("test_provider")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "model.gguf"
            path.write_bytes(data)
            manifest = ModelArtifactManifest("qwen3-30b-a3b", len(data), digest)
            with self.assertRaises(ComputeLifecycleError):
                await ModelTransferManager(manager).stage(
                    "session-123", path, manifest, provider_id="test_provider"
                )

    async def test_rejects_size_mismatch(self):
        data = b"delta-model-fixture"
        digest = hashlib.sha256(data).hexdigest()
        manager = ProviderManager()
        manager.register(FakeProvider())
        manager.select("test_provider")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "model.gguf"
            path.write_bytes(data)
            manifest = ModelArtifactManifest("qwen3-30b-a3b", len(data) + 1, digest)
            with self.assertRaises(ComputeLifecycleError):
                await ModelTransferManager(manager).stage(
                    "session-123", path, manifest, provider_id="test_provider"
                )


if __name__ == "__main__":
    unittest.main()
