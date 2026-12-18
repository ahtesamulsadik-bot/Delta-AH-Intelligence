import unittest

from core.agents.permissions import AgentCapabilityProvider, AgentToolAuthorization, AgentToolServiceAdapter
from core.agents.workflow import AgentPermissionError
from core.tools import ConfirmationStore, ToolPermissionError, ToolRegistry, ToolSpec


class _Policy:
    def __init__(self, grants=()):
        self.grants = set(grants)

    def require(self, *, owner_id, actor_id, capability, session_validator):
        session_validator()
        if (actor_id, capability) not in self.grants:
            raise PermissionError("not granted")

    def grant(self, *, owner_id, actor_id, capabilities, expires_at,
              requester_id, session_validator):
        session_validator()
        if requester_id != owner_id:
            raise PermissionError("owner only")
        for capability in capabilities:
            self.grants.add((actor_id, capability))

    def revoke(self, *, owner_id, actor_id, requester_id, session_validator):
        session_validator()
        self.grants = {item for item in self.grants if item[0] != actor_id}


class _Audit:
    def __init__(self):
        self.events = []

    def append(self, event, **metadata):
        self.events.append((event, metadata))


class _Registry:
    def __init__(self, capabilities):
        self.capabilities = set(capabilities)

    def require_capability(self, agent_id, capability):
        if capability not in self.capabilities:
            raise AgentPermissionError("not in agent ceiling")

    def get(self, agent_id):
        return agent_id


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
        registry = _Registry({"workspace.read", "workspace.write", "documents.read"})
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

    def test_owner_can_grant_agent_only_existing_policy_capabilities(self):
        registry = _Registry({"workspace.read", "workspace.write", "documents.read"})
        adapter = AgentToolAuthorization(
            registry=registry, workspace_policy=self.workspace,
            documents_policy=self.documents, owner_id="owner",
            session_validator=self.validate,
        )
        adapter.grant(
            agent_id="agent_a", capabilities={"workspace.write", "documents.read"},
            expires_at=9999999999, requester_id="owner",
        )
        self.assertIn(("agent_a", "workspace.write"), self.workspace.grants)
        self.assertIn(("agent_a", "documents.read"), self.documents.grants)
        adapter.require(agent_id="agent_a", capability="workspace.write")

    def test_non_owner_cannot_grant_agent_capabilities(self):
        adapter = AgentToolAuthorization(
            registry=_Registry({"workspace.read"}), workspace_policy=self.workspace,
            documents_policy=self.documents, owner_id="owner",
            session_validator=self.validate,
        )
        with self.assertRaises(AgentPermissionError):
            adapter.grant(
                agent_id="agent_a", capabilities={"workspace.read"},
                expires_at=9999999999, requester_id="agent_a",
            )

    def test_agent_tool_service_uses_batch6_confirmation_boundary(self):
        calls = []
        tool_registry = ToolRegistry()
        def validate_args(values):
            if not isinstance(values, dict) or set(values) != {"content"}:
                raise ValueError("bad args")
            return values
        tool_registry.register(ToolSpec(
            "workspace.write", "Write a test artifact", "workspace.write", True,
            validate_args,
            lambda values: (calls.append(values["content"]) or {"written": True}),
        ))
        tool_registry.seal()
        policy = _Policy({("agent_a", "workspace.write")})
        authorization = AgentToolAuthorization(
            registry=_Registry({"workspace.write"}), workspace_policy=policy,
            documents_policy=_Policy(), owner_id="owner",
            session_validator=self.validate,
        )
        adapter = AgentToolServiceAdapter(
            authorization=authorization, owner_id="owner",
            session_validator=self.validate, registry=tool_registry,
            policy=policy, confirmations=ConfirmationStore(), audit=_Audit(),
        )
        planned = adapter.plan(
            agent_id="agent_a", tool_id="workspace.write",
            arguments={"content": "approved content"},
        )
        task_id = planned["task_id"]
        with self.assertRaises(ToolPermissionError):
            adapter.execute(
                agent_id="agent_a", task_id=task_id, requester_id="owner"
            )
        with self.assertRaises(AgentPermissionError):
            adapter.request_confirmation(
                agent_id="agent_a", task_id=task_id, requester_id="agent_a"
            )
        ticket = adapter.request_confirmation(
            agent_id="agent_a", task_id=task_id, requester_id="owner"
        )
        result = adapter.execute(
            agent_id="agent_a", task_id=task_id, requester_id="owner",
            confirmation_token=ticket["confirmation_token"],
        )
        self.assertEqual(result["state"], "completed")
        self.assertEqual(calls, ["approved content"])

    def test_revoked_agent_tool_grant_blocks_pending_confirmation(self):
        calls = []
        tool_registry = ToolRegistry()
        def validate_args(values):
            if not isinstance(values, dict) or set(values) != {"content"}:
                raise ValueError("bad args")
            return values
        tool_registry.register(ToolSpec(
            "workspace.write", "Write a test artifact", "workspace.write", True,
            validate_args,
            lambda values: (calls.append(values["content"]) or {"written": True}),
        ))
        tool_registry.seal()
        policy = _Policy({("agent_a", "workspace.write")})
        registry = _Registry({"workspace.write"})
        authorization = AgentToolAuthorization(
            registry=registry, workspace_policy=policy,
            documents_policy=_Policy(), owner_id="owner",
            session_validator=self.validate,
        )
        adapter = AgentToolServiceAdapter(
            authorization=authorization, owner_id="owner",
            session_validator=self.validate, registry=tool_registry,
            policy=policy, confirmations=ConfirmationStore(), audit=_Audit(),
        )
        task = adapter.plan(
            agent_id="agent_a", tool_id="workspace.write",
            arguments={"content": "must not execute"},
        )
        policy.revoke(
            owner_id="owner", actor_id="agent_a", requester_id="owner",
            session_validator=self.validate,
        )
        with self.assertRaises(AgentPermissionError):
            adapter.request_confirmation(
                agent_id="agent_a", task_id=task["task_id"], requester_id="owner"
            )
        self.assertEqual(calls, [])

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
