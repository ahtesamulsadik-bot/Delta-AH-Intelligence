import asyncio
import json
import sys
import tempfile
import unittest
from types import SimpleNamespace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.assistant_context import build_messages, respond
from core.identity import IdentityError, identity_for, load_identity
from core.memory import (MemoryAccess, MemoryPermissionError, MemoryService,
                         MemoryStore, OwnerAuthenticator)
from core.model_gateway import GatewayConfig, ModelGateway, RequestContext

_AUTH_TMP = tempfile.TemporaryDirectory()
_AUTH = OwnerAuthenticator("owner_delta", Path(_AUTH_TMP.name) / "owner.auth")
_AUTH.initialize("identity test owner password 2026")
_OWNER_SESSION = _AUTH.authenticate("identity test owner password 2026")
OWNER = _OWNER_SESSION.owner_access()


class FakeAdapter:
    async def generate(self, request):
        self.request = request
        return {"content": "ok"}

    async def health(self):
        return {}


class IdentityTests(unittest.TestCase):
    def test_loads_from_config_and_matches_schema(self):
        data = load_identity("owner_delta").to_dict()
        self.assertEqual(data["owner_name"], "AH SaDiK")
        schema = json.loads(
            (ROOT / "schemas/identity/identity-context.schema.json").read_text())
        self.assertEqual(set(data), set(schema["required"]))

    def test_permissions(self):
        identity = load_identity("owner_delta")
        for access in (MemoryAccess("owner_delta", "agent"),
                       MemoryAccess.owner("other")):
            with self.assertRaises(MemoryPermissionError):
                identity_for(identity, access)

    def test_bad_config_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "x.json"
            path.write_text("{}")
            with self.assertRaises(IdentityError):
                load_identity("owner_delta", path)


class GatewayIntegrationTests(unittest.TestCase):
    def test_memory_and_identity_reach_the_gateway(self):
        service = MemoryService(MemoryStore("owner_delta"), require_authenticated=False)
        service.capture(OWNER, category="long_term_personal",
                        content="likes tea", source="owner_explicit")
        adapter = FakeAdapter()
        gateway = ModelGateway(adapter, GatewayConfig("any-model"))
        response = asyncio.run(respond(
            gateway, RequestContext("r", "c", "owner_delta"), service,
            load_identity("owner_delta"), OWNER, "tea please"))
        self.assertEqual(response.content, "ok")
        system = adapter.request["messages"][0]["content"]
        self.assertIn("likes tea", system)
        self.assertIn("AH SaDiK", system)
        self.assertNotIn("owner_delta", system)
        self.assertEqual(len(service.store.all()), 1)

    def test_unapproved_learning_review_items_never_enter_model_context(self):
        results = [
            SimpleNamespace(record={
                "category": "knowledge", "content": "unapproved proposal content",
                "updated_at": "2026-12-18T00:00:00Z",
                "source": {"type": "learning_review_queue"},
            }),
            SimpleNamespace(record={
                "category": "conversation", "content": "approved owner memory",
                "updated_at": "2026-12-18T00:00:00Z",
                "source": {"type": "owner_approved"},
            }),
        ]
        messages = build_messages(load_identity("owner_delta").to_dict(), results, "hello")
        self.assertIn("approved owner memory", messages[0]["content"])
        self.assertNotIn("unapproved proposal content", messages[0]["content"])

    def test_history_cannot_inject_system_message(self):
        with self.assertRaises(ValueError):
            build_messages({}, [], "hi", [{"role": "system", "content": "x"}])


if __name__ == "__main__":
    unittest.main()
