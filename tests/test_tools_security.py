import json
import os
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from pathlib import Path

from core.file_security import private_path_is_secure
from core.tools_api import ToolsApi
from core.tools import (
    AuditLog, CodingWorkspace, ConfirmationStore, PermissionPolicy,
    RestrictedTestRunner, TestRunnerError, ToolError, ToolPermissionError,
    ToolRegistry, ToolRegistryError, ToolService, ToolSpec, WorkspaceError,
    build_tool_environment,
)


class ToolSecurityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.active = True

        def validate():
            if not self.active:
                raise PermissionError("revoked")

        self.validate = validate
        self.audit = AuditLog(self.root / "audit.jsonl")
        self.policy = PermissionPolicy()
        self.policy.grant(owner_id="owner", actor_id="owner",
                          capabilities={"workspace.read", "workspace.write"},
                          expires_at=time.time() + 60, requester_id="owner",
                          session_validator=self.validate)

    def tearDown(self):
        self.temp.cleanup()

    def test_registry_closed_and_sealed(self):
        registry = ToolRegistry()
        spec = ToolSpec("workspace.read", "Read", "workspace.read", False,
                        lambda args: dict(args), lambda args: {"ok": True})
        registry.register(spec)
        with self.assertRaises(ToolRegistryError):
            registry.register(spec)
        registry.seal()
        with self.assertRaises(ToolRegistryError):
            registry.register(spec)
        with self.assertRaises(ToolRegistryError):
            registry.get("unknown.tool")

    def test_permission_grant_rejects_unknown_capabilities(self):
        with self.assertRaises(ValueError):
            self.policy.grant(
                owner_id="owner", actor_id="owner", capabilities={"system.shell"},
                expires_at=time.time() + 60, requester_id="owner",
                session_validator=self.validate)
        with self.assertRaises(ValueError):
            self.policy.grant(
                owner_id="owner", actor_id="owner", capabilities={"tests.run"},
                expires_at=time.time() + 60, requester_id="owner",
                session_validator=self.validate)

    def test_policy_denies_missing_capability_and_revoked_session(self):
        self.policy.require(owner_id="owner", actor_id="owner",
                            capability="workspace.read", session_validator=self.validate)
        with self.assertRaises(ToolPermissionError):
            self.policy.require(owner_id="owner", actor_id="agent",
                                capability="workspace.read", session_validator=self.validate)
        with self.assertRaises(ToolPermissionError):
            self.policy.require(owner_id="owner", actor_id="owner",
                                capability="admin", session_validator=self.validate)
        self.active = False
        with self.assertRaises(ToolPermissionError):
            self.policy.require(owner_id="owner", actor_id="owner",
                                capability="workspace.read", session_validator=self.validate)

    def test_permission_grant_rejects_string_as_capability_collection(self):
        with self.assertRaises(ValueError):
            self.policy.grant(
                owner_id="owner", actor_id="agent", capabilities="workspace.read",
                expires_at=time.time() + 60, requester_id="owner",
                session_validator=self.validate)

    def test_permission_grant_rejects_non_finite_and_boolean_expiry(self):
        for expiry in (float("nan"), float("inf"), float("-inf"), True):
            with self.subTest(expiry=expiry):
                with self.assertRaises(ValueError):
                    self.policy.grant(
                        owner_id="owner", actor_id="agent",
                        capabilities={"workspace.read"}, expires_at=expiry,
                        requester_id="owner", session_validator=self.validate)

    def test_permission_grant_expires_and_revoke_takes_effect(self):
        now = time.time()
        self.policy.grant(
            owner_id="owner", actor_id="agent", capabilities={"workspace.read"},
            expires_at=now + 1, requester_id="owner",
            session_validator=self.validate)
        with patch("core.tools.time.time", return_value=now + 2):
            with self.assertRaises(ToolPermissionError):
                self.policy.require(owner_id="owner", actor_id="agent",
                                    capability="workspace.read", session_validator=self.validate)
        self.policy.grant(
            owner_id="owner", actor_id="agent", capabilities={"workspace.read"},
            expires_at=time.time() + 60, requester_id="owner",
            session_validator=self.validate)
        self.policy.require(owner_id="owner", actor_id="agent",
                            capability="workspace.read", session_validator=self.validate)
        self.policy.revoke(owner_id="owner", actor_id="agent", requester_id="owner",
                           session_validator=self.validate)
        with self.assertRaises(ToolPermissionError):
            self.policy.require(owner_id="owner", actor_id="agent",
                                capability="workspace.read", session_validator=self.validate)

    def test_non_owner_cannot_grant(self):
        with self.assertRaises(ToolPermissionError):
            self.policy.grant(owner_id="owner", actor_id="agent", capabilities={"admin"},
                              expires_at=time.time()+60, requester_id="agent",
                              session_validator=self.validate)

    def test_confirmation_is_bound_to_exact_action_and_one_use(self):
        store = ConfirmationStore(ttl_seconds=10)
        payload = {"path": "file.txt", "content": "one"}
        token = store.issue(owner_id="owner", actor_id="owner", payload=payload)
        with self.assertRaises(ToolPermissionError):
            store.consume(token, owner_id="owner", actor_id="owner",
                          payload={"path": "file.txt", "content": "two"})
        with self.assertRaises(ToolPermissionError):
            store.consume(token, owner_id="owner", actor_id="owner", payload=payload)
        token = store.issue(owner_id="owner", actor_id="owner", payload=payload)
        store.consume(token, owner_id="owner", actor_id="owner", payload=payload)
        with self.assertRaises(ToolPermissionError):
            store.consume(token, owner_id="owner", actor_id="owner", payload=payload)

    def test_confirmation_token_expires(self):
        store = ConfirmationStore(ttl_seconds=1)
        payload = {"path": "file.txt", "content": "approved"}
        now = time.time()
        with patch("core.tools.time.time", return_value=now):
            token = store.issue(owner_id="owner", actor_id="owner", payload=payload)
        with patch("core.tools.time.time", return_value=now + 2):
            with self.assertRaises(ToolPermissionError):
                store.consume(token, owner_id="owner", actor_id="owner", payload=payload)

    def test_confirmation_store_caps_tickets_and_prunes_expired_entries(self):
        store = ConfirmationStore(ttl_seconds=1, max_tickets=1)
        payload = {"path": "file.txt"}
        now = time.time()
        with patch("core.tools.time.time", return_value=now):
            first = store.issue(owner_id="owner", actor_id="owner", payload=payload)
            with self.assertRaises(ToolError):
                store.issue(owner_id="owner", actor_id="owner", payload=payload)
        with patch("core.tools.time.time", return_value=now + 2):
            second = store.issue(owner_id="owner", actor_id="owner", payload=payload)
            self.assertEqual(len(store._tickets), 1)
            with self.assertRaises(ToolPermissionError):
                store.consume(first, owner_id="owner", actor_id="owner", payload=payload)
            store.consume(second, owner_id="owner", actor_id="owner", payload=payload)

    def test_audit_allowlists_metadata_and_private_file_mode(self):
        path = self.root / "audit.jsonl"
        AuditLog(path).append("tool_requested", tool_id="workspace.read",
                              actor_id="owner", password="not-for-audit")
        record = json.loads(path.read_text(encoding="utf-8"))
        self.assertNotIn("password", record["metadata"])
        self.assertTrue(private_path_is_secure(path))

    def test_workspace_read_write_list_and_size_limit(self):
        workspace = CodingWorkspace(self.root / "workspace", max_file_bytes=32)
        workspace.write("src/main.py", "print('ok')")
        self.assertEqual(workspace.read("src/main.py"), "print('ok')")
        self.assertEqual(workspace.list("src")[0]["name"], "main.py")
        with self.assertRaises(WorkspaceError):
            workspace.write("large.txt", "x" * 33)

    def test_workspace_rejects_traversal_absolute_and_symlink(self):
        workspace = CodingWorkspace(self.root / "workspace")
        for path in ("../outside.txt", str(self.root / "outside.txt"), "a/../../b"):
            with self.assertRaises(WorkspaceError):
                workspace.read(path)
        outside = self.root / "outside"
        outside.mkdir()
        (workspace.root / "escape").symlink_to(outside, target_is_directory=True)
        with self.assertRaises(WorkspaceError):
            workspace.write("escape/file.txt", "blocked")

    def test_workspace_blocks_private_state_and_git_metadata(self):
        workspace = CodingWorkspace(self.root / "workspace")
        for path in ("data/owner.credential", ".git/config", ".env", "nested/data/file"):
            with self.assertRaises(WorkspaceError):
                workspace.read(path)
        self.assertEqual(workspace.list(), [])

    def test_workspace_rejects_special_file(self):
        if not hasattr(os, "mkfifo"):
            self.skipTest("FIFO is unavailable on this platform")
        workspace = CodingWorkspace(self.root / "workspace")
        os.mkfifo(workspace.root / "pipe")
        with self.assertRaises(WorkspaceError):
            workspace.read("pipe")

    def test_service_requires_confirmation_before_write_handler(self):
        called = []
        registry = ToolRegistry()
        registry.register(ToolSpec(
            "workspace.write", "Write", "workspace.write", True,
            lambda args: {"path": args["path"], "content": args["content"]}
            if set(args) == {"path", "content"} else (_ for _ in ()).throw(ValueError()),
            lambda args: called.append(args) or {"written": True}))
        registry.seal()
        service = ToolService(owner_id="owner", actor_id="owner",
                              session_validator=self.validate, registry=registry,
                              policy=self.policy, confirmations=ConfirmationStore(),
                              audit=self.audit)
        task = service.plan("workspace.write", {"path": "x.txt", "content": "hello"})
        with self.assertRaises(ToolPermissionError):
            service.execute(task["task_id"])
        self.assertEqual(called, [])
        ticket = service.request_confirmation(task["task_id"])
        result = service.execute(task["task_id"],
                                 confirmation_token=ticket["confirmation_token"])
        self.assertEqual(result["state"], "completed")
        self.assertEqual(len(called), 1)
        with self.assertRaises(ToolError):
            service.execute(task["task_id"])

    def test_audit_start_failure_prevents_handler_execution(self):
        called = []
        registry = ToolRegistry()
        registry.register(ToolSpec(
            "workspace.read", "Read", "workspace.read", False,
            lambda args: dict(args), lambda args: called.append(args) or {"ok": True}))
        registry.seal()

        class FailingAudit:
            def append(inner, event, **metadata):
                if event == "tool_started":
                    raise OSError("audit unavailable")
                return self.audit.append(event, **metadata)

        service = ToolService(owner_id="owner", actor_id="owner",
                              session_validator=self.validate, registry=registry,
                              policy=self.policy, confirmations=ConfirmationStore(),
                              audit=FailingAudit())
        task = service.plan("workspace.read", {})
        with self.assertRaises(ToolError):
            service.execute(task["task_id"])
        self.assertEqual(called, [])

    def test_handler_failure_marks_task_terminal_and_prevents_replay(self):
        called = []
        registry = ToolRegistry()
        def handler(args):
            called.append(args)
            raise RuntimeError("partial side effect")
        registry.register(ToolSpec(
            "workspace.read", "Read", "workspace.read", False,
            lambda args: dict(args), handler))
        registry.seal()
        service = ToolService(owner_id="owner", actor_id="owner",
                              session_validator=self.validate, registry=registry,
                              policy=self.policy, confirmations=ConfirmationStore(),
                              audit=self.audit)
        task = service.plan("workspace.read", {})
        with self.assertRaises(ToolError):
            service.execute(task["task_id"])
        with self.assertRaises(ToolError):
            service.execute(task["task_id"])
        self.assertEqual(len(called), 1)
        self.assertEqual(service.tasks[task["task_id"]].state, "failed")

    def test_completion_audit_failure_does_not_replay_completed_handler(self):
        called = []
        registry = ToolRegistry()
        registry.register(ToolSpec(
            "workspace.read", "Read", "workspace.read", False,
            lambda args: dict(args), lambda args: called.append(args) or {"ok": True}))
        registry.seal()

        class CompletionFailAudit:
            def append(inner, event, **metadata):
                if event == "tool_completed":
                    raise OSError("audit unavailable")
                return self.audit.append(event, **metadata)

        service = ToolService(owner_id="owner", actor_id="owner",
                              session_validator=self.validate, registry=registry,
                              policy=self.policy, confirmations=ConfirmationStore(),
                              audit=CompletionFailAudit())
        task = service.plan("workspace.read", {})
        with self.assertRaises(ToolError):
            service.execute(task["task_id"])
        with self.assertRaises(ToolError):
            service.execute(task["task_id"])
        self.assertEqual(len(called), 1)
        self.assertEqual(service.tasks[task["task_id"]].state, "completed")
        events = [json.loads(line)["event"] for line in
                  (self.root / "audit.jsonl").read_text().splitlines()]
        self.assertIn("tool_started", events)
        self.assertNotIn("tool_failed", events)

    def test_task_capacity_rejects_pending_overflow_and_evicts_oldest_terminal(self):
        registry = ToolRegistry()
        registry.register(ToolSpec(
            "workspace.read", "Read", "workspace.read", False,
            lambda args: dict(args), lambda args: {"ok": True}))
        registry.seal()
        service = ToolService(owner_id="owner", actor_id="owner",
                              session_validator=self.validate, registry=registry,
                              policy=self.policy, confirmations=ConfirmationStore(),
                              audit=self.audit)
        with patch.object(ToolService, "MAX_TASKS", 1):
            first = service.plan("workspace.read", {})
            with self.assertRaises(ToolError):
                service.plan("workspace.read", {"path": "second"})
            service.execute(first["task_id"])
            second = service.plan("workspace.read", {"path": "second"})
        self.assertNotIn(first["task_id"], service.tasks)
        self.assertIn(second["task_id"], service.tasks)
        self.assertEqual(len(service.tasks), 1)

    def test_proposal_audit_failure_discards_task(self):
        registry = ToolRegistry()
        registry.register(ToolSpec(
            "workspace.read", "Read", "workspace.read", False,
            lambda args: dict(args), lambda args: {"ok": True}))
        registry.seal()

        class FailingAudit:
            def append(self, event, **metadata):
                raise OSError("audit unavailable")

        service = ToolService(owner_id="owner", actor_id="owner",
                              session_validator=self.validate, registry=registry,
                              policy=self.policy, confirmations=ConfirmationStore(),
                              audit=FailingAudit())
        with self.assertRaises(OSError):
            service.plan("workspace.read", {})
        self.assertEqual(service.tasks, {})
        self.assertEqual(service._idempotency, {})

    def test_denied_tool_is_not_invoked_and_is_audited(self):
        called = []
        registry = ToolRegistry()
        registry.register(ToolSpec("tests.run", "Run", "tests.run", True,
                                   lambda args: dict(args),
                                   lambda args: called.append(args) or {}))
        registry.seal()
        service = ToolService(owner_id="owner", actor_id="agent",
                              session_validator=self.validate, registry=registry,
                              policy=self.policy, confirmations=ConfirmationStore(),
                              audit=self.audit)
        task = service.plan("tests.run", {"target": "tests.sample"})
        with self.assertRaises(ToolPermissionError):
            service.execute(task["task_id"])
        self.assertEqual(called, [])
        events = [json.loads(x)["event"] for x in
                  (self.root / "audit.jsonl").read_text().splitlines()]
        self.assertIn("tool_failed", events)

    def test_runner_uses_allowlisted_target_only(self):
        workspace = CodingWorkspace(self.root / "workspace")
        runner = RestrictedTestRunner(workspace, {"tests.test_runner_fixture"}, timeout_seconds=5)
        with self.assertRaises(TestRunnerError):
            runner.run("os.system")
        (workspace.root / "tests").mkdir()
        (workspace.root / "tests/__init__.py").write_text("")
        (workspace.root / "tests/test_runner_fixture.py").write_text(
            "import unittest\nclass T(unittest.TestCase):\n def test_ok(self): self.assertEqual(2+2,4)\n")
        result = runner.run("tests.test_runner_fixture")
        self.assertEqual(result["exit_code"], 0, result["output"])
        self.assertFalse(result["timed_out"])

    def test_runner_reports_nonzero_exit_for_failing_tests(self):
        workspace = CodingWorkspace(self.root / "workspace")
        (workspace.root / "tests").mkdir()
        (workspace.root / "tests/__init__.py").write_text("")
        (workspace.root / "tests/test_runner_failure.py").write_text(
            "import unittest\nclass T(unittest.TestCase):\n def test_fail(self): self.fail('expected')\n")
        runner = RestrictedTestRunner(workspace, {"tests.test_runner_failure"}, timeout_seconds=5)
        result = runner.run("tests.test_runner_failure")
        self.assertEqual(result["exit_code"], 1)
        self.assertFalse(result["timed_out"])

    def test_runner_enforces_output_limit(self):
        workspace = CodingWorkspace(self.root / "workspace")
        (workspace.root / "tests").mkdir()
        (workspace.root / "tests/__init__.py").write_text("")
        (workspace.root / "tests/test_runner_output.py").write_text(
            "import unittest\nclass T(unittest.TestCase):\n def test_output(self): print('x' * 10000)\n")
        runner = RestrictedTestRunner(
            workspace, {"tests.test_runner_output"}, timeout_seconds=5, max_output_bytes=1024)
        # The runner must cap output while streaming, not spool unbounded output to disk.
        with patch("core.tools.tempfile.TemporaryFile",
                   side_effect=AssertionError("runner must not spool output to disk")):
            result = runner.run("tests.test_runner_output")
        self.assertEqual(result["exit_code"], 0, result["output"])
        self.assertTrue(result["output_truncated"])
        self.assertEqual(len(result["output"].encode("utf-8")), 1024)

    def test_runner_enforces_timeout(self):
        workspace = CodingWorkspace(self.root / "workspace")
        (workspace.root / "tests").mkdir()
        (workspace.root / "tests/__init__.py").write_text("")
        (workspace.root / "tests/test_runner_timeout.py").write_text(
            "import time\ntime.sleep(5)\n")
        runner = RestrictedTestRunner(workspace, {"tests.test_runner_timeout"}, timeout_seconds=1, max_output_bytes=2048)
        result = runner.run("tests.test_runner_timeout")
        self.assertTrue(result["timed_out"], result["output"])
        self.assertIsNone(result["exit_code"])

    def test_default_registry_exposes_only_bounded_tools(self):
        env = build_tool_environment(self.root / "workspace", self.root / "audit.jsonl",
                                     {"tests.test_tools_security"})
        ids = {item["tool_id"] for item in env.registry.describe()}
        self.assertEqual(ids, {"workspace.list", "workspace.read", "workspace.write"})
        self.assertTrue(env.registry.get("workspace.write").requires_confirmation)
        self.assertNotIn("tests.run", ids)



class ToolsApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)

        class Session:
            def __init__(self):
                self.active = True

            def require_valid(self):
                if not self.active:
                    raise PermissionError("session revoked")

        class Authenticator:
            owner_id = "owner"

        class Runtime:
            memory_path = root / "encrypted-memory.bin"
            session = Session()
            authenticator = Authenticator()

        self.project_root = root / "project"
        self.project_root.mkdir()
        self.runtime = Runtime()
        self.api = ToolsApi(self.runtime, workspace_root=self.project_root)

    def tearDown(self):
        self.temp.cleanup()

    def test_api_requires_session_and_lists_registered_tools(self):
        status, payload = self.api.handle_get("/api/v1/tools", "session-token")
        self.assertEqual(status, 200)
        self.assertEqual({x["tool_id"] for x in payload["tools"]},
                         {"workspace.list", "workspace.read", "workspace.write"})
        self.assertEqual(self.api.handle_get("/api/v1/other", "session-token")[0], 404)

    def test_api_cached_service_rejects_revoked_owner_session(self):
        status, _ = self.api.handle_get("/api/v1/tools", "session-token")
        self.assertEqual(status, 200)
        self.runtime.session.active = False
        status, payload = self.api.handle_get("/api/v1/tools", "session-token")
        self.assertEqual(status, 401)
        self.assertEqual(payload, {"error": "Authentication required."})

    def test_api_grant_plan_confirm_and_execute_write(self):
        token = "owner-session"
        status, payload = self.api.handle_post(
            "/api/v1/tools/permissions/grant",
            {"capabilities": ["workspace.write"], "expires_in_seconds": 300}, token)
        self.assertEqual(status, 200, payload)
        status, plan = self.api.handle_post(
            "/api/v1/tools/tasks",
            {"tool_id": "workspace.write",
             "arguments": {"path": "notes/hello.txt", "content": "Delta"}}, token)
        self.assertEqual(status, 201, plan)
        status, denied = self.api.handle_post(
            f"/api/v1/tools/tasks/{plan['task_id']}/execute", {}, token)
        self.assertEqual(status, 403, denied)
        status, ticket = self.api.handle_post(
            f"/api/v1/tools/tasks/{plan['task_id']}/confirm", {}, token)
        self.assertEqual(status, 200, ticket)
        status, result = self.api.handle_post(
            f"/api/v1/tools/tasks/{plan['task_id']}/execute",
            {"confirmation_token": ticket["confirmation_token"]}, token)
        self.assertEqual(status, 200, result)
        self.assertEqual(result["result"]["bytes_written"], 5)
        self.assertEqual(self.api.environment.workspace.read("notes/hello.txt"), "Delta")

    def test_api_idempotency_reuses_same_task_for_duplicate_proposal(self):
        token = "owner-session"
        body = {
            "tool_id": "workspace.read",
            "arguments": {"path": "README.md"},
            "idempotency_key": "client-request-001",
        }
        status, first = self.api.handle_post("/api/v1/tools/tasks", body, token)
        self.assertEqual(status, 201, first)
        self.assertFalse(first["idempotent_replay"])
        status, second = self.api.handle_post("/api/v1/tools/tasks", body, token)
        self.assertEqual(status, 200, second)
        self.assertTrue(second["idempotent_replay"])
        self.assertEqual(first["task_id"], second["task_id"])
        self.assertEqual(len(self.api._services[token].tasks), 1)

    def test_api_idempotent_replay_reports_terminal_task_state(self):
        token = "owner-session"
        status, _ = self.api.handle_post(
            "/api/v1/tools/permissions/grant",
            {"capabilities": ["workspace.read"], "expires_in_seconds": 300}, token)
        self.assertEqual(status, 200)
        body = {
            "tool_id": "workspace.list",
            "arguments": {},
            "idempotency_key": "completed-task-request",
        }
        status, plan = self.api.handle_post("/api/v1/tools/tasks", body, token)
        self.assertEqual(status, 201, plan)
        status, result = self.api.handle_post(
            f"/api/v1/tools/tasks/{plan['task_id']}/execute", {}, token)
        self.assertEqual(status, 200, result)
        status, replay = self.api.handle_post("/api/v1/tools/tasks", body, token)
        self.assertEqual(status, 200, replay)
        self.assertEqual(replay["task_id"], plan["task_id"])
        self.assertEqual(replay["state"], "completed")
        self.assertTrue(replay["idempotent_replay"])

    def test_api_concurrent_duplicate_proposals_create_one_task(self):
        token = "owner-session"
        self.assertEqual(self.api.handle_get("/api/v1/tools", token)[0], 200)
        body = {
            "tool_id": "workspace.read",
            "arguments": {"path": "README.md"},
            "idempotency_key": "concurrent-request-001",
        }
        barrier = threading.Barrier(2)
        results = []

        def submit():
            barrier.wait()
            results.append(self.api.handle_post("/api/v1/tools/tasks", body, token))

        workers = [threading.Thread(target=submit) for _ in range(2)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(timeout=5)
        self.assertTrue(all(not worker.is_alive() for worker in workers))
        self.assertEqual(sorted(status for status, _ in results), [200, 201])
        self.assertEqual(results[0][1]["task_id"], results[1][1]["task_id"])
        self.assertEqual(len(self.api._services[token].tasks), 1)

    def test_api_returns_capacity_status_when_all_tasks_are_pending(self):
        token = "owner-session"
        with patch.object(ToolService, "MAX_TASKS", 1):
            first = self.api.handle_post(
                "/api/v1/tools/tasks",
                {"tool_id": "workspace.read", "arguments": {"path": "one"}},
                token)
            self.assertEqual(first[0], 201, first[1])
            status, payload = self.api.handle_post(
                "/api/v1/tools/tasks",
                {"tool_id": "workspace.read", "arguments": {"path": "two"}},
                token)
        self.assertEqual(status, 429, payload)

    def test_api_idempotency_key_cannot_be_reused_for_different_action(self):
        token = "owner-session"
        first = {
            "tool_id": "workspace.read",
            "arguments": {"path": "README.md"},
            "idempotency_key": "client-request-002",
        }
        self.assertEqual(self.api.handle_post("/api/v1/tools/tasks", first, token)[0], 201)
        changed = {
            "tool_id": "workspace.read",
            "arguments": {"path": "CHANGELOG.md"},
            "idempotency_key": "client-request-002",
        }
        status, payload = self.api.handle_post("/api/v1/tools/tasks", changed, token)
        self.assertEqual(status, 409, payload)
        self.assertEqual(len(self.api._services[token].tasks), 1)

    def test_api_rejects_malformed_idempotency_key(self):
        status, payload = self.api.handle_post(
            "/api/v1/tools/tasks",
            {"tool_id": "workspace.read", "arguments": {"path": "README.md"},
             "idempotency_key": "invalid key with spaces"},
            "owner-session")
        self.assertEqual(status, 400, payload)
        self.assertEqual(self.api._services["owner-session"].tasks, {})

    def test_api_rejects_unknown_permission_capability(self):
        status, payload = self.api.handle_post(
            "/api/v1/tools/permissions/grant",
            {"capabilities": ["system.shell"], "expires_in_seconds": 300},
            "owner-session")
        self.assertEqual(status, 400, payload)

    def test_api_rejects_non_object_request_body(self):
        status, payload = self.api.handle_post(
            "/api/v1/tools/tasks", ["not", "an", "object"], "owner-session")
        self.assertEqual(status, 400, payload)

    def test_api_rejects_unknown_tool_and_unapproved_actor(self):
        token = "owner-session"
        self.assertEqual(self.api.handle_post(
            "/api/v1/tools/permissions/grant",
            {"actor_id": "agent", "capabilities": ["workspace.write"]}, token)[0], 403)
        self.assertEqual(self.api.handle_post(
            "/api/v1/tools/tasks", {"tool_id": "system.shell", "arguments": {}}, token)[0], 404)

if __name__ == "__main__":
    unittest.main()
