import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from core.application_api.server import create_application_server
from core.identity.context import load_identity
from core.runtime import DeltaRuntime


OWNER = "owner_delta"
PASSWORD = "learning review integration password 2026"


class LearningReviewApiIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.identity = load_identity(OWNER)
        self.runtime = DeltaRuntime(
            gateway=object(), owner_id=OWNER,
            credential_path=self.root / "data" / "owner.auth",
            memory_path=self.root / "data" / "memory.enc",
            identity=self.identity,
        )
        self.runtime.initialize_owner(PASSWORD)
        self.runtime.authenticate(PASSWORD)
        self.runtime.project_root = self.root / "workspace"
        self.server = create_application_server(self.runtime, self.identity, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.cookie = None
        status, _, headers = self.request("POST", "/api/v1/login", {"password": PASSWORD})
        self.assertEqual(status, 200)
        self.cookie = headers.get("Set-Cookie").split(";", 1)[0]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.runtime.logout()
        self.temp.cleanup()

    def request(self, method, path, body=None, *, authenticated=True):
        data = None if body is None else json.dumps(body).encode("utf-8")
        headers = {}
        if data is not None:
            headers["Content-Type"] = "application/json"
        if authenticated and self.cookie:
            headers["Cookie"] = self.cookie
        request = Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urlopen(request, timeout=15) as response:
                return response.status, json.load(response), response.headers
        except HTTPError as exc:
            return exc.code, json.load(exc), exc.headers

    def create_review_item(self):
        access = self.runtime.session.owner_access()
        record, _ = self.runtime.memory_service.capture(
            access,
            category="knowledge",
            content={
                "proposed_category": "conversation",
                "content": "The owner prefers Bangla responses.",
                "confidence": 0.98,
                "evidence": "Please answer in Bangla.",
            },
            source={"type": "learning_review_queue", "conversation_id": "review-test"},
            sensitivity="private",
        )
        return record

    def test_owner_can_list_and_approve_review_item(self):
        queued = self.create_review_item()
        status, result, _ = self.request("GET", "/api/v1/learning/review")
        self.assertEqual(status, 200)
        self.assertEqual([item["memory_id"] for item in result["items"]], [queued["memory_id"]])

        status, decision, _ = self.request(
            "POST", "/api/v1/learning/review/decision",
            {"memory_id": queued["memory_id"], "decision": "approve"},
        )
        self.assertEqual(status, 200, decision)
        self.assertTrue(decision["processed"])
        records = self.runtime.memory_service.store.all()
        approved = [
            item for item in records
            if isinstance(item.get("source"), dict)
            and item["source"].get("type") == "owner_approved"
        ]
        self.assertEqual(len(approved), 1)
        self.assertEqual(approved[0]["content"], "The owner prefers Bangla responses.")
        self.assertEqual(approved[0]["source"]["review_queue_id"], queued["memory_id"])
        status, remaining, _ = self.request("GET", "/api/v1/learning/review")
        self.assertEqual(status, 200)
        self.assertEqual(remaining["items"], [])

    def test_owner_can_reject_review_item_without_persisting_proposal(self):
        queued = self.create_review_item()
        status, result, _ = self.request(
            "POST", "/api/v1/learning/review/decision",
            {"memory_id": queued["memory_id"], "decision": "reject"},
        )
        self.assertEqual(status, 200, result)
        self.assertEqual(result["decision"], "reject")
        records = self.runtime.memory_service.store.all()
        self.assertFalse(any(
            isinstance(item.get("source"), dict)
            and item["source"].get("type") == "owner_approved"
            for item in records
        ))
        self.assertEqual(
            next(item for item in records if item["memory_id"] == queued["memory_id"])["status"],
            "deleted",
        )

    def test_review_routes_require_authenticated_session(self):
        status, _, _ = self.request("GET", "/api/v1/learning/review", authenticated=False)
        self.assertEqual(status, 401)
        status, _, _ = self.request(
            "POST", "/api/v1/learning/review/decision",
            {"memory_id": "mem_missing", "decision": "approve"},
            authenticated=False,
        )
        self.assertEqual(status, 401)


if __name__ == "__main__":
    unittest.main()
