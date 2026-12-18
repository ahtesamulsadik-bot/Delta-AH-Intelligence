import unittest

from core.agents.permissions import AgentCapabilityProvider, AgentToolAuthorization
from core.agents.workflow import AgentPermissionError


class _Policy:
    def __init__(self, grants=()):
        self.grants = set(grants)

    def require(self, *, owner_id, actor_id, capability, session_validator):
        session_validator()
        if (actor_id, capability) not in self.grants:
            raise PermissionError("not granted")


class _Registry:
    def __init__(self, capabilities):
        self.capabilities = set(capabilities)

    def require_capability(self, agent_id, capability):
        if capability not in self.capabilities:
            raise AgentPermissionError("not in agent ceiling")


class AgentPermissionAdapterTests(unittest.TestCase):
    def setUp(self):
        self.valid = True

        def validate():
            if not self.valid:
                raise PermissionError("expired")

        self.validate = validate
        self.workspace = _Policy({
            ("owner", "workspace.read"),
            ("owner", "tests.run"),
            ("agent_a", "workspace.read"),
        })
        self.documents = _Policy({
            ("owner", "documents.read"),
            ("agent_a", "documents.read"),
        })

    def test_provider_returns_only_current_owner_grants(self):
        provider = AgentCapabilityProvider(
            owner_id="owner", actor_id="owner",
            session_validator=self.validate,
            workspace_policy=self.workspace,
            documents_policy=self.documents,
        )
        self.assertEqual(
            provider(),
            frozenset({"workspace.read", "tests.run", "documents.read"}),
        )

    def test_provider_fails_closed_when_owner_session_expires(self):
        self.valid = False
        provider = AgentCapabilityProvider(
            owner_id="owner", actor_id="owner",
            session_validator=self.validate,
            workspace_policy=self.workspace,
            documents_policy=self.documents,
        )
        with self.assertRaises(PermissionError):
            provider()

    def test_agent_needs_both_inherited_ceiling_and_batch_policy_grant(self):
        registry = _Registry({"workspace.read", "documents.read"})
        adapter = AgentToolAuthorization(
            registry=registry, workspace_policy=self.workspace,
            documents_policy=self.documents, owner_id="owner",
            session_validator=self.validate,
        )
        adapter.require(agent_id="agent_a", capability="workspace.read")
        adapter.require(agent_id="agent_a", capability="documents.read")

        with self.assertRaises(AgentPermissionError):
            adapter.require(agent_id="agent_a", capability="tests.run")

    def test_registry_grant_alone_cannot_authorize_agent_tool(self):
        registry = _Registry({"web.research"})
        adapter = AgentToolAuthorization(
            registry=registry, workspace_policy=self.workspace,
            documents_policy=self.documents, owner_id="owner",
            session_validator=self.validate,
        )
        with self.assertRaises(AgentPermissionError):
            adapter.require(agent_id="agent_a", capability="web.research")

    def test_unsupported_capability_is_rejected(self):
        adapter = AgentToolAuthorization(
            registry=_Registry({"shell.exec"}),
            workspace_policy=self.workspace, documents_policy=self.documents,
            owner_id="owner", session_validator=self.validate,
        )
        with self.assertRaises(AgentPermissionError):
            adapter.require(agent_id="agent_a", capability="shell.exec")


if __name__ == "__main__":
    unittest.main()
