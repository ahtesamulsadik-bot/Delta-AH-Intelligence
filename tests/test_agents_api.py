import tempfile
import unittest

from core.agents.api import AgentsApi
from core.memory.auth import OwnerAuthenticator
from core.tools import ConfirmationStore, ToolRegistry, ToolSpec


class _Policy:
    def __init__(self):
        self.grants = {}

    def grant(self, *, owner_id, actor_id, capabilities, expires_at,
              requester_id, session_validator):
        session_validator()
        if requester_id != owner_id:
            raise PermissionError("owner only")
        self.grants[(owner_id, actor_id)] = (set(capabilities), expires_at)

    def revoke(self, *, owner_id, actor_id, requester_id, session_validator):
        session_validator()
        self.grants.pop((owner_id, actor_id), None)

    def require(self, *, owner_id, actor_id, capability, session_validator):
        session_validator()
        grant = self.grants.get((owner_id, actor_id))
        if grant is None or grant[1] <= __import__("time").time() or capability not in grant[0]:
            raise PermissionError("not granted")


class _Audit:
    def __init__(self):
        self.events = []

    def append(self, event, **metadata):
        self.events.append((event, metadata))


class _Runtime:
    def __init__(self, memory_path):
        self.authenticator = OwnerAuthenticator(
            "owner", __import__("pathlib").Path(memory_path).parent / "owner.auth"
        )
        self.authenticator.initialize("correct horse battery staple 2026")
        self.session = self.authenticator.authenticate("correct horse battery staple 2026")
        self.memory_path = memory_path


class _ToolsApi:
    def __init__(self):
        registry = ToolRegistry()
        self.writes = []
        def validate_write(values):
            if not isinstance(values, dict) or set(values) != {"content"}:
                raise ValueError("invalid write")
            return values
        registry.register(ToolSpec(
            "workspace.write", "Write a workspace artifact", "workspace.write", True,
            validate_write,
            lambda values: (self.writes.append(values["content"]) or {"written": True}),
        ))
        registry.seal()
        self.environment = type("Environment", (), {
            "policy": _Policy(), "audit": _Audit(),
            "registry": registry, "confirmations": ConfirmationStore(),
        })()


class _DocumentsApi:
    def __init__(self):
        self.policy = _Policy()


class AgentsApiTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.runtime = _Runtime(self.tempdir.name + "/memory.enc")
        self.tools = _ToolsApi()
        self.documents = _DocumentsApi()
        self.tools.environment.policy.grant(
            owner_id="owner", actor_id="owner",
            capabilities={"workspace.read", "workspace.write", "tests.run"},
            expires_at=9999999999, requester_id="owner",
            session_validator=self.runtime.session.require_valid,
        )
        self.documents.policy.grant(
            owner_id="owner", actor_id="owner",
            capabilities={"documents.read", "documents.write", "web.research"},
            expires_at=9999999999, requester_id="owner",
            session_validator=self.runtime.session.require_valid,
        )
        self.api = AgentsApi(self.runtime, self.tools, self.documents)

    def create_agent(self):
        status, payload = self.api.handle_post("/api/v1/agents", {
            "agent_id": "root_planner",
            "role": "planner",
            "instructions": "Plan tasks and return evidence.",
            "task_types": ["planning", "research"],
            "capabilities": ["workspace.read", "documents.read"],
            "allow_delegation": True,
        })
        self.assertEqual(status, 201, payload)
        return payload["agent"]

    def test_owner_can_create_and_list_agent(self):
        created = self.create_agent()
        self.assertEqual(created["agent_id"], "root_planner")
        status, payload = self.api.handle_get("/api/v1/agents")
        self.assertEqual(status, 200)
        self.assertEqual(payload["agents"][0]["agent_id"], "root_planner")

    def test_agent_grant_must_stay_inside_registry_ceiling(self):
        self.create_agent()
        status, _ = self.api.handle_post(
            "/api/v1/agents/root_planner/permissions/grant",
            {"capabilities": ["workspace.write"]},
        )
        self.assertEqual(status, 403)

    def test_agent_grant_uses_existing_policy_and_owner_gate(self):
        self.create_agent()
        status, payload = self.api.handle_post(
            "/api/v1/agents/root_planner/permissions/grant",
            {"capabilities": ["workspace.read", "documents.read"]},
        )
        self.assertEqual(status, 200, payload)
        self.api.authorization.require(
            agent_id="root_planner", capability="workspace.read"
        )
        self.api.authorization.require(
            agent_id="root_planner", capability="documents.read"
        )

    def test_owner_task_workflow_requires_evidence_for_completion(self):
        self.create_agent()
        status, payload = self.api.handle_post("/api/v1/agents/tasks", {
            "task_type": "research", "title": "Collect sources",
            "assigned_agent_ids": ["root_planner"],
        })
        self.assertEqual(status, 201, payload)
        task_id = payload["task"]["task_id"]
        status, payload = self.api.handle_post(
            f"/api/v1/agents/tasks/{task_id}/transition",
            {"expected_version": 1, "new_state": "in_progress"},
        )
        self.assertEqual(status, 200, payload)
        status, _ = self.api.handle_post(
            f"/api/v1/agents/tasks/{task_id}/transition",
            {"expected_version": 2, "new_state": "completed"},
        )
        self.assertEqual(status, 400)
        status, payload = self.api.handle_post(
            f"/api/v1/agents/tasks/{task_id}/transition",
            {"expected_version": 2, "new_state": "completed",
             "output_ref": "workspace://reports/result.md",
             "evidence_refs": ["https://example.org/source"]},
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["task"]["state"], "completed")
        status, listing = self.api.handle_get("/api/v1/agents/tasks")
        self.assertEqual(status, 200)
        self.assertEqual(listing["tasks"][0]["task_id"], task_id)
        status, detail = self.api.handle_get(f"/api/v1/agents/tasks/{task_id}")
        self.assertEqual(status, 200)
        self.assertEqual(detail["task"]["state"], "completed")

    def test_agent_and_task_state_survive_api_restart(self):
        self.create_agent()
        status, payload = self.api.handle_post("/api/v1/agents/tasks", {
            "task_type": "research", "title": "Persistent task",
            "assigned_agent_ids": ["root_planner"],
        })
        self.assertEqual(status, 201, payload)
        task_id = payload["task"]["task_id"]
        restarted = AgentsApi(self.runtime, self.tools, self.documents)
        status, payload = restarted.handle_get("/api/v1/agents")
        self.assertEqual(status, 200)
        self.assertEqual(payload["agents"][0]["agent_id"], "root_planner")
        task = restarted.tasks.get(task_id, requester_id="owner")
        self.assertEqual(task.title, "Persistent task")

    def test_failed_state_persistence_rolls_back_memory_mutation(self):
        def fail(*_args, **_kwargs):
            raise RuntimeError("disk unavailable")

        self.api._validate_session()
        self.api.state_store.replace_all = fail
        status, _ = self.api.handle_post("/api/v1/agents", {
            "agent_id": "root_planner", "role": "planner",
            "instructions": "Plan safely.", "task_types": ["planning"],
            "capabilities": [],
        })
        self.assertEqual(status, 500)
        status, payload = self.api.handle_get("/api/v1/agents")
        self.assertEqual(status, 200)
        self.assertEqual(payload["agents"], [])

    def test_agent_tool_api_routes_through_owner_confirmation(self):
        status, payload = self.api.handle_post("/api/v1/agents", {
            "agent_id": "writer_agent", "role": "code_reviewer",
            "instructions": "Write only owner-approved artifacts.",
            "task_types": ["code_review"],
            "capabilities": ["workspace.write"],
        })
        self.assertEqual(status, 201, payload)
        status, payload = self.api.handle_post(
            "/api/v1/agents/writer_agent/permissions/grant",
            {"capabilities": ["workspace.write"]},
        )
        self.assertEqual(status, 200, payload)
        status, payload = self.api.handle_post(
            "/api/v1/agents/writer_agent/tools/workspace/tasks",
            {"tool_id": "workspace.write", "arguments": {"content": "owner approved"}},
        )
        self.assertEqual(status, 201, payload)
        task_id = payload["tool_task"]["task_id"]
        status, _ = self.api.handle_post(
            f"/api/v1/agents/writer_agent/tools/workspace/tasks/{task_id}/execute", {},
        )
        self.assertEqual(status, 403)
        status, ticket = self.api.handle_post(
            f"/api/v1/agents/writer_agent/tools/workspace/tasks/{task_id}/confirm", {},
        )
        self.assertEqual(status, 200, ticket)
        status, result = self.api.handle_post(
            f"/api/v1/agents/writer_agent/tools/workspace/tasks/{task_id}/execute",
            {"confirmation_token": ticket["confirmation_token"]},
        )
        self.assertEqual(status, 200, result)
        self.assertEqual(self.tools.writes, ["owner approved"])

    def test_improvement_proposal_persists_until_owner_decision(self):
        self.create_agent()
        status, payload = self.api.handle_post("/api/v1/agents/proposals/submit", {
            "agent_id": "root_planner",
            "title": "Improve agent state validation",
            "problem": "Persisted state needs a documented acceptance record.",
            "evidence_refs": ["https://example.org/evidence"],
            "expected_benefit": "Clearer owner review.",
            "compatibility_impact": "No public API change.",
            "security_risks": "No new execution surface.",
            "test_plan": "Run the complete automated suite.",
            "rollback_plan": "Revert the isolated proposal change.",
            "affected_components": ["core/agents/workflow.py"],
        })
        self.assertEqual(status, 201, payload)
        proposal_id = payload["proposal"]["proposal_id"]
        restarted = AgentsApi(self.runtime, self.tools, self.documents)
        status, listing = restarted.handle_get("/api/v1/agents/proposals")
        self.assertEqual(status, 200)
        self.assertEqual(listing["proposals"][0]["state"], "submitted")
        status, decided = restarted.handle_post("/api/v1/agents/proposals/decision", {
            "proposal_id": proposal_id, "decision": "rejected",
            "expected_version": 1,
        })
        self.assertEqual(status, 200, decided)
        self.assertEqual(decided["proposal"]["state"], "rejected")

    def test_expired_session_is_rejected(self):
        self.runtime.session.valid = False
        status, _ = self.api.handle_get("/api/v1/agents")
        self.assertEqual(status, 401)


if __name__ == "__main__":
    unittest.main()
