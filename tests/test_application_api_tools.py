import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from core.application_api.server import create_application_server
from core.memory.auth import OwnerAuthenticator


class _Runtime:
    def __init__(self, root):
        self.memory_path = root / "data" / "encrypted-memory.bin"
        self.project_root = root / "project"
        self.project_root.mkdir(parents=True)
        self.session = None
        self.memory_service = None
        self.authenticator = OwnerAuthenticator(
            "owner", root / "data" / "owner.auth"
        )
        self.authenticator.initialize("valid-owner-password")
        self.identity = type("Identity", (), {"to_dict": lambda self: {"owner_id": "owner"}})()

    def authenticate(self, password):
        self.session = self.authenticator.authenticate(password)

    def logout(self):
        if self.session is not None:
            self.session.revoke()
        self.session = None

    def initialize_owner(self, password):
        raise AssertionError("Setup is not part of this test.")


class ApplicationToolsHttpTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.runtime = _Runtime(Path(self.temp.name))
        self.server = create_application_server(self.runtime, self.runtime.identity, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temp.cleanup()

    def request(self, method, path, body=None, cookie=None):
        data = None if body is None else json.dumps(body).encode("utf-8")
        headers = {}
        if data is not None:
            headers["Content-Type"] = "application/json"
        if cookie:
            headers["Cookie"] = cookie
        request = Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urlopen(request, timeout=5) as response:
                return response.status, json.load(response), response.headers
        except HTTPError as exc:
            return exc.code, json.load(exc), exc.headers

    def test_model_status_is_truthful_when_no_inference_gateway_is_configured(self):
        status, payload, _ = self.request("GET", "/api/v1/model/status")
        self.assertEqual(status, 200)
        self.assertEqual(payload, {
            "status": "unavailable", "reason": "not_configured", "model": None,
        })

    def test_authenticated_http_tool_workflow_and_confirmation_gate(self):
        status, _, _ = self.request("GET", "/api/v1/tools")
        self.assertEqual(status, 401)

        status, login, headers = self.request(
            "POST", "/api/v1/login",
            {"password": "valid-owner-password", "client": "web"})
        self.assertEqual(status, 200, login)
        cookie = headers.get("Set-Cookie").split(";", 1)[0]

        status, listing, _ = self.request("GET", "/api/v1/tools", cookie=cookie)
        self.assertEqual(status, 200)
        listed_tool_ids = {item["tool_id"] for item in listing["tools"]}
        self.assertIn("workspace.write", listed_tool_ids)
        self.assertNotIn("tests.run", listed_tool_ids)

        status, grant, _ = self.request(
            "POST", "/api/v1/tools/permissions/grant",
            {"capabilities": ["workspace.write"], "expires_in_seconds": 300}, cookie)
        self.assertEqual(status, 200, grant)

        status, task, _ = self.request(
            "POST", "/api/v1/tools/tasks",
            {"tool_id": "workspace.write",
             "arguments": {"path": "notes/http.txt", "content": "HTTP approved"}},
            cookie)
        self.assertEqual(status, 201, task)

        status, _, _ = self.request(
            "POST", f"/api/v1/tools/tasks/{task['task_id']}/execute", {}, cookie)
        self.assertEqual(status, 403)

        status, ticket, _ = self.request(
            "POST", f"/api/v1/tools/tasks/{task['task_id']}/confirm", {}, cookie)
        self.assertEqual(status, 200, ticket)

        status, result, _ = self.request(
            "POST", f"/api/v1/tools/tasks/{task['task_id']}/execute",
            {"confirmation_token": ticket["confirmation_token"]}, cookie)
        self.assertEqual(status, 200, result)
        written = self.runtime.project_root / "notes" / "http.txt"
        self.assertEqual(written.read_text(encoding="utf-8"), "HTTP approved")

    def test_authenticated_agent_tool_route_reuses_batch6_confirmation(self):
        status, _, _ = self.request("GET", "/api/v1/agents")
        self.assertEqual(status, 401)

        status, _, headers = self.request(
            "POST", "/api/v1/login",
            {"password": "valid-owner-password", "client": "web"})
        self.assertEqual(status, 200)
        cookie = headers.get("Set-Cookie").split(";", 1)[0]

        status, grant, _ = self.request(
            "POST", "/api/v1/tools/permissions/grant",
            {"capabilities": ["workspace.write"], "expires_in_seconds": 300}, cookie)
        self.assertEqual(status, 200, grant)

        status, created, _ = self.request(
            "POST", "/api/v1/agents",
            {"agent_id": "http_writer", "role": "code_reviewer",
             "instructions": "Write only explicitly approved files.",
             "task_types": ["code_review"], "capabilities": ["workspace.write"]},
            cookie)
        self.assertEqual(status, 201, created)

        status, grant, _ = self.request(
            "POST", "/api/v1/agents/http_writer/permissions/grant",
            {"capabilities": ["workspace.write"], "expires_in_seconds": 300}, cookie)
        self.assertEqual(status, 200, grant)

        status, task, _ = self.request(
            "POST", "/api/v1/agents/http_writer/tools/workspace/tasks",
            {"tool_id": "workspace.write",
             "arguments": {"path": "agent/http.txt", "content": "Owner confirmed agent write"}},
            cookie)
        self.assertEqual(status, 201, task)

        status, _, _ = self.request(
            "POST", f"/api/v1/agents/http_writer/tools/workspace/tasks/{task['tool_task']['task_id']}/execute",
            {}, cookie)
        self.assertEqual(status, 403)

        status, ticket, _ = self.request(
            "POST", f"/api/v1/agents/http_writer/tools/workspace/tasks/{task['tool_task']['task_id']}/confirm",
            {}, cookie)
        self.assertEqual(status, 200, ticket)

        status, result, _ = self.request(
            "POST", f"/api/v1/agents/http_writer/tools/workspace/tasks/{task['tool_task']['task_id']}/execute",
            {"confirmation_token": ticket["confirmation_token"]}, cookie)
        self.assertEqual(status, 200, result)
        written = self.runtime.project_root / "agent" / "http.txt"
        self.assertEqual(written.read_text(encoding="utf-8"), "Owner confirmed agent write")

    def test_authenticated_agent_document_tool_route_uses_batch7_policy(self):
        status, _, headers = self.request(
            "POST", "/api/v1/login",
            {"password": "valid-owner-password", "client": "web"})
        self.assertEqual(status, 200)
        cookie = headers.get("Set-Cookie").split(";", 1)[0]

        status, grant, _ = self.request(
            "POST", "/api/v1/documents/permissions/grant",
            {"capabilities": ["documents.read"], "expires_in_seconds": 300}, cookie)
        self.assertEqual(status, 200, grant)

        status, created, _ = self.request(
            "POST", "/api/v1/agents",
            {"agent_id": "http_analyst", "role": "document_analyst",
             "instructions": "Search only the owner document library.",
             "task_types": ["document_analysis"],
             "capabilities": ["documents.read"]},
            cookie)
        self.assertEqual(status, 201, created)

        status, grant, _ = self.request(
            "POST", "/api/v1/agents/http_analyst/permissions/grant",
            {"capabilities": ["documents.read"], "expires_in_seconds": 300}, cookie)
        self.assertEqual(status, 200, grant)

        status, task, _ = self.request(
            "POST", "/api/v1/agents/http_analyst/tools/documents/tasks",
            {"tool_id": "documents.search",
             "arguments": {"query": "Delta", "limit": 5}},
            cookie)
        self.assertEqual(status, 201, task)

        status, result, _ = self.request(
            "POST", f"/api/v1/agents/http_analyst/tools/documents/tasks/{task['tool_task']['task_id']}/execute",
            {}, cookie)
        self.assertEqual(status, 200, result)
        self.assertEqual(result["state"], "completed")
        self.assertEqual(result["result"]["results"], [])

    def test_authenticated_api_cannot_access_protected_app_data(self):
        status, _, headers = self.request(
            "POST", "/api/v1/login",
            {"password": "valid-owner-password", "client": "web"})
        self.assertEqual(status, 200)
        cookie = headers.get("Set-Cookie").split(";", 1)[0]
        self.request("POST", "/api/v1/tools/permissions/grant",
                     {"capabilities": ["workspace.read"], "expires_in_seconds": 300}, cookie)
        status, task, _ = self.request(
            "POST", "/api/v1/tools/tasks",
            {"tool_id": "workspace.read", "arguments": {"path": "data/owner.credential"}},
            cookie)
        self.assertEqual(status, 201, task)
        status, result, _ = self.request(
            "POST", f"/api/v1/tools/tasks/{task['task_id']}/execute", {}, cookie)
        self.assertEqual(status, 400, result)


if __name__ == "__main__":
    unittest.main()
