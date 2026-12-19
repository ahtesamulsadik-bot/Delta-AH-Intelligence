import base64
import hashlib
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from core.documents.web_research import CapturedSource
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from core.application_api.server import create_application_server
from core.memory.auth import OwnerAuthenticator


class _Runtime:
    def __init__(self, root):
        self.memory_path = root / "data" / "encrypted-memory.bin"
        self.project_root = root / "workspace"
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


class ApplicationDocumentsHttpTests(unittest.TestCase):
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

    def login(self):
        status, payload, headers = self.request(
            "POST", "/api/v1/login",
            {"password": "valid-owner-password", "client": "web"})
        self.assertEqual(status, 200, payload)
        return headers.get("Set-Cookie").split(";", 1)[0]

    def grant(self, cookie, capabilities):
        status, payload, _ = self.request(
            "POST", "/api/v1/documents/permissions/grant",
            {"capabilities": capabilities, "expires_in_seconds": 300}, cookie)
        self.assertEqual(status, 200, payload)

    def create_and_execute(self, cookie, tool_id, arguments):
        status, task, _ = self.request(
            "POST", "/api/v1/documents/tasks",
            {"tool_id": tool_id, "arguments": arguments}, cookie)
        self.assertEqual(status, 201, task)
        confirmation = None
        if task["requires_confirmation"]:
            status, ticket, _ = self.request(
                "POST", f"/api/v1/documents/tasks/{task['task_id']}/confirm", {}, cookie)
            self.assertEqual(status, 200, ticket)
            confirmation = ticket["confirmation_token"]
        body = {"confirmation_token": confirmation} if confirmation else {}
        status, result, _ = self.request(
            "POST", f"/api/v1/documents/tasks/{task['task_id']}/execute", body, cookie)
        self.assertEqual(status, 200, result)
        return result["result"]

    def test_unauthenticated_document_routes_are_rejected(self):
        status, _, _ = self.request("GET", "/api/v1/documents/tools")
        self.assertEqual(status, 401)
        status, _, _ = self.request(
            "POST", "/api/v1/documents/tasks",
            {"tool_id": "files.list", "arguments": {}})
        self.assertEqual(status, 401)
        status, _, _ = self.request(
            "POST", "/api/v1/documents/uploads/commit", {"malformed": True})
        self.assertEqual(status, 401)

    def test_authenticated_document_workflow_and_confirmation_gate(self):
        cookie = self.login()
        status, listing, _ = self.request("GET", "/api/v1/documents/tools", cookie=cookie)
        self.assertEqual(status, 200)
        tool_ids = {item["tool_id"] for item in listing["tools"]}
        self.assertTrue({"files.list", "files.read", "files.write",
                         "files.duplicates.preview", "files.update", "documents.ingest",
                         "documents.search", "documents.generate", "files.move",
                         "web.search", "web.fetch"}.issubset(tool_ids))

        self.grant(cookie, ["workspace.read", "workspace.write", "documents.read", "documents.write"])
        write = self.create_and_execute(cookie, "files.write", {
            "path": "notes/source.txt", "content": "Delta document search source"})
        self.assertEqual(write["size"], len("Delta document search source"))

        read = self.create_and_execute(cookie, "files.read", {"path": "notes/source.txt"})
        self.assertEqual(read["content"], "Delta document search source")
        updated = self.create_and_execute(cookie, "files.update", {
            "path": "notes/source.txt", "content": "Delta document search source updated",
            "expected_sha256": read["sha256"]})
        self.assertTrue(updated["updated"])
        self.assertEqual(
            self.create_and_execute(cookie, "files.read", {"path": "notes/source.txt"})["content"],
            "Delta document search source updated")
        self.assertTrue(
            (self.runtime.project_root / "notes" / "source.txt").read_bytes().startswith(b"DAG1"))

        ingest = self.create_and_execute(cookie, "documents.ingest", {"path": "notes/source.txt"})
        self.assertEqual(ingest["title"], "source.txt")

        search = self.create_and_execute(cookie, "documents.search", {"query": "document search"})
        self.assertEqual(len(search["results"]), 1)
        self.assertEqual(search["results"][0]["source_id"], ingest["source_id"])

        moved = self.create_and_execute(cookie, "files.move", {
            "source_path": "notes/source.txt", "destination_path": "archive/source.txt"})
        self.assertTrue(moved["moved"])
        self.assertEqual(
            self.create_and_execute(cookie, "files.read", {"path": "archive/source.txt"})["content"],
            "Delta document search source updated")
        self.assertTrue(
            (self.runtime.project_root / "archive" / "source.txt").read_bytes().startswith(b"DAG1"))

        duplicate = self.create_and_execute(cookie, "files.duplicates.preview", {})

        self.assertTrue(duplicate["read_only"])
        self.assertEqual(duplicate["groups"], [])

        generated = self.create_and_execute(cookie, "documents.generate", {
            "path": "reports/summary.md", "content": "# Delta report"})
        self.assertTrue(generated["generated"])
        self.assertEqual(
            self.create_and_execute(cookie, "files.read", {"path": "reports/summary.md"})["content"],
            "# Delta report")
        self.assertTrue(
            (self.runtime.project_root / "reports" / "summary.md").read_bytes().startswith(b"DAG1"))

        generated_docx = self.create_and_execute(cookie, "documents.generate", {
            "path": "reports/summary.docx", "content": "DOCX output"})
        self.assertEqual(
            generated_docx["media_type"],
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        self.assertTrue((self.runtime.project_root / "reports" / "summary.docx").is_file())

    def test_update_confirmation_rejects_stale_file_version(self):
        cookie = self.login()
        self.grant(cookie, ["workspace.read", "workspace.write"])
        self.create_and_execute(cookie, "files.write", {
            "path": "notes/version.txt", "content": "version one"})
        read = self.create_and_execute(cookie, "files.read", {"path": "notes/version.txt"})
        status, task, _ = self.request(
            "POST", "/api/v1/documents/tasks",
            {"tool_id": "files.update", "arguments": {
                "path": "notes/version.txt", "content": "approved replacement",
                "expected_sha256": read["sha256"]}}, cookie)
        self.assertEqual(status, 201, task)
        status, ticket, _ = self.request(
            "POST", f"/api/v1/documents/tasks/{task['task_id']}/confirm", {}, cookie)
        self.assertEqual(status, 200)
        target = self.runtime.project_root / "notes" / "version.txt"
        target.write_text("external change", encoding="utf-8")
        status, _, _ = self.request(
            "POST", f"/api/v1/documents/tasks/{task['task_id']}/execute",
            {"confirmation_token": ticket["confirmation_token"]}, cookie)
        self.assertEqual(status, 400)
        self.assertEqual(target.read_text(encoding="utf-8"), "external change")

    def test_move_confirmation_is_bound_to_source_content_hash(self):
        cookie = self.login()
        self.grant(cookie, ["workspace.write"])
        self.create_and_execute(cookie, "files.write", {
            "path": "inbox/approved.txt", "content": "approved content"})
        status, task, _ = self.request(
            "POST", "/api/v1/documents/tasks",
            {"tool_id": "files.move", "arguments": {
                "source_path": "inbox/approved.txt", "destination_path": "archive/approved.txt"}},
            cookie)
        self.assertEqual(status, 201, task)
        status, ticket, _ = self.request(
            "POST", f"/api/v1/documents/tasks/{task['task_id']}/confirm", {}, cookie)
        self.assertEqual(status, 200)
        source = self.runtime.project_root / "inbox" / "approved.txt"
        source.write_text("changed after plan", encoding="utf-8")
        status, _, _ = self.request(
            "POST", f"/api/v1/documents/tasks/{task['task_id']}/execute",
            {"confirmation_token": ticket["confirmation_token"]}, cookie)
        self.assertEqual(status, 400)
        self.assertEqual(source.read_text(encoding="utf-8"), "changed after plan")
        self.assertFalse((self.runtime.project_root / "archive" / "approved.txt").exists())

    def test_api_rejects_overwrite_requests(self):
        cookie = self.login()
        self.grant(cookie, ["workspace.write"])
        self.create_and_execute(cookie, "files.write", {
            "path": "notes/existing.txt", "content": "original"})
        status, _, _ = self.request(
            "POST", "/api/v1/documents/tasks",
            {"tool_id": "files.write", "arguments": {
                "path": "notes/existing.txt", "content": "replacement",
                "allow_overwrite": True}}, cookie)
        self.assertEqual(status, 400)
        self.assertTrue(
            (self.runtime.project_root / "notes" / "existing.txt").read_bytes().startswith(b"DAG1"))
        read = self.create_and_execute(cookie, "files.read", {"path": "notes/existing.txt"})
        self.assertEqual(read["content"], "original")

    def test_write_requires_permission_and_exact_owner_confirmation(self):
        cookie = self.login()
        status, task, _ = self.request(
            "POST", "/api/v1/documents/tasks",
            {"tool_id": "files.write", "arguments": {"path": "x.txt", "content": "x"}}, cookie)
        self.assertEqual(status, 201)
        status, _, _ = self.request(
            "POST", f"/api/v1/documents/tasks/{task['task_id']}/confirm", {}, cookie)
        self.assertEqual(status, 403)

    def test_separate_permission_grants_accumulate_and_web_source_is_indexed(self):
        cookie = self.login()
        self.grant(cookie, ["workspace.read"])
        self.grant(cookie, ["documents.read"])
        self.grant(cookie, ["web.research"])
        captured = CapturedSource(
            source_id="web-test-1", url="https://example.org/guide",
            title="Example Guide", retrieved_at=123.0,
            content_type="text/html", size=42, sha256="a" * 64,
            text="A public research source for Delta.",
        )
        with patch("core.documents.api.WebResearchAdapter.fetch", return_value=captured):
            result = self.create_and_execute(cookie, "web.fetch", {
                "url": "https://example.org/guide"})
        self.assertEqual(result["source_id"], "web-test-1")
        with patch("core.documents.api.WebResearchAdapter.search",
                   return_value={"query": "Delta", "results": [
                       {"title": "Example Guide", "url": "https://example.org/guide"}
                   ]}):
            web_results = self.create_and_execute(cookie, "web.search", {"query": "Delta"})
        self.assertEqual(web_results["results"][0]["title"], "Example Guide")
        search = self.create_and_execute(cookie, "documents.search", {"query": "research source"})
        self.assertEqual(search["results"][0]["source_id"], "web-test-1")

    def test_separate_read_and_write_grants_accumulate(self):
        cookie = self.login()
        self.grant(cookie, ["workspace.read"])
        self.grant(cookie, ["workspace.write"])
        result = self.create_and_execute(cookie, "files.write", {
            "path": "notes/grants.txt", "content": "permissions accumulated"})
        self.assertEqual(result["size"], len("permissions accumulated"))
        read = self.create_and_execute(cookie, "files.read", {"path": "notes/grants.txt"})
        self.assertEqual(read["content"], "permissions accumulated")

    def test_two_phase_upload_is_permissioned_hash_bound_and_one_use(self):
        cookie = self.login()
        content = b"uploaded document text"
        digest = hashlib.sha256(content).hexdigest()
        metadata = {"path": "uploads/new.txt", "size": len(content), "sha256": digest}

        status, _, _ = self.request(
            "POST", "/api/v1/documents/uploads/prepare", metadata, cookie)
        self.assertEqual(status, 403)

        self.grant(cookie, ["workspace.write"])
        status, ticket, _ = self.request(
            "POST", "/api/v1/documents/uploads/prepare", metadata, cookie)
        self.assertEqual(status, 200, ticket)
        target = self.runtime.project_root / "uploads" / "new.txt"
        self.assertFalse(target.exists())

        payload = {
            **metadata, "content_base64": base64.b64encode(content).decode("ascii"),
            "confirmation_token": ticket["confirmation_token"],
        }
        status, result, _ = self.request(
            "POST", "/api/v1/documents/uploads/commit", payload, cookie)
        self.assertEqual(status, 201, result)
        self.assertTrue(target.read_bytes().startswith(b"DAG1"))
        read = self.create_and_execute(cookie, "files.read", {"path": "uploads/new.txt"})
        self.assertEqual(read["content"].encode("utf-8"), content)

        status, _, _ = self.request(
            "POST", "/api/v1/documents/uploads/commit", payload, cookie)
        self.assertEqual(status, 403)

    def test_upload_prepare_refuses_existing_targets(self):
        cookie = self.login()
        self.grant(cookie, ["workspace.write"])
        target = self.runtime.project_root / "already.txt"
        target.write_text("keep", encoding="utf-8")
        content = b"new data"
        metadata = {"path": "already.txt", "size": len(content),
                    "sha256": hashlib.sha256(content).hexdigest()}
        status, _, _ = self.request(
            "POST", "/api/v1/documents/uploads/prepare", metadata, cookie)
        self.assertEqual(status, 409)
        self.assertEqual(target.read_text(encoding="utf-8"), "keep")

    def test_upload_hash_mismatch_does_not_consume_confirmation(self):
        cookie = self.login()
        self.grant(cookie, ["workspace.write"])
        approved = b"approved"
        metadata = {"path": "uploads/hash.txt", "size": len(approved),
                    "sha256": hashlib.sha256(approved).hexdigest()}
        status, ticket, _ = self.request(
            "POST", "/api/v1/documents/uploads/prepare", metadata, cookie)
        self.assertEqual(status, 200)
        mismatch = {
            **metadata, "content_base64": base64.b64encode(b"tampered").decode("ascii"),
            "confirmation_token": ticket["confirmation_token"],
        }
        status, _, _ = self.request(
            "POST", "/api/v1/documents/uploads/commit", mismatch, cookie)
        self.assertEqual(status, 400)
        self.assertFalse((self.runtime.project_root / "uploads" / "hash.txt").exists())
        correct = {
            **metadata, "content_base64": base64.b64encode(approved).decode("ascii"),
            "confirmation_token": ticket["confirmation_token"],
        }
        status, _, _ = self.request(
            "POST", "/api/v1/documents/uploads/commit", correct, cookie)
        self.assertEqual(status, 201)

    def test_document_permission_grant_rejects_unknown_capability(self):
        cookie = self.login()
        status, _, _ = self.request(
            "POST", "/api/v1/documents/permissions/grant",
            {"capabilities": ["system.shell"], "expires_in_seconds": 300}, cookie)
        self.assertEqual(status, 400)

    def test_logout_drops_document_session_and_permission_grants(self):
        cookie = self.login()
        self.grant(cookie, ["workspace.read"])
        self.request("POST", "/api/v1/logout", {}, cookie)
        status, _, _ = self.request("GET", "/api/v1/documents/tools", cookie=cookie)
        self.assertEqual(status, 401)

        new_cookie = self.login()
        status, task, _ = self.request(
            "POST", "/api/v1/documents/tasks",
            {"tool_id": "files.read", "arguments": {"path": "anything.txt"}}, new_cookie)
        self.assertEqual(status, 201, task)
        status, _, _ = self.request(
            "POST", f"/api/v1/documents/tasks/{task['task_id']}/execute", {}, new_cookie)
        self.assertEqual(status, 403)


    def test_document_and_web_search_survive_application_restart(self):
        cookie = self.login()
        self.grant(cookie, ["workspace.write", "documents.read", "web.research"])
        self.create_and_execute(cookie, "files.write", {
            "path": "restart/notes.txt", "content": "durable document index after restart"})
        self.create_and_execute(cookie, "documents.ingest", {"path": "restart/notes.txt"})

        captured = CapturedSource(
            source_id="restart-web-source", url="https://example.org/restart",
            title="Restart Research Source", retrieved_at=456.0,
            content_type="text/html", size=64, sha256="b" * 64,
            text="durable captured web source after restart",
        )
        with patch("core.documents.api.WebResearchAdapter.fetch", return_value=captured):
            self.create_and_execute(cookie, "web.fetch", {"url": "https://example.org/restart"})

        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.server = create_application_server(self.runtime, self.runtime.identity, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

        new_cookie = self.login()
        self.grant(new_cookie, ["documents.read"])
        doc_results = self.create_and_execute(
            new_cookie, "documents.search", {"query": "durable document"})
        web_results = self.create_and_execute(
            new_cookie, "documents.search", {"query": "captured web source"})
        self.assertEqual(doc_results["results"][0]["source_id"],
                         hashlib.sha256(
                             ("restart/notes.txt\n" + hashlib.sha256(
                                 b"durable document index after restart").hexdigest()
                             ).encode("utf-8")
                         ).hexdigest())
        self.assertEqual(web_results["results"][0]["source_id"], "restart-web-source")
        self.assertEqual(web_results["results"][0]["url"], "https://example.org/restart")



if __name__ == "__main__":
    unittest.main()
