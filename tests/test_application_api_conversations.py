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
PASSWORD = "conversation listing integration password 2026"


class ConversationListingApiTests(unittest.TestCase):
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
        self.server = create_application_server(self.runtime, self.identity, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"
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
        if authenticated and getattr(self, "cookie", None):
            headers["Cookie"] = self.cookie
        request = Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urlopen(request, timeout=15) as response:
                return response.status, json.load(response), response.headers
        except HTTPError as exc:
            return exc.code, json.load(exc), exc.headers

    def test_conversation_listing_requires_authentication(self):
        status, _, _ = self.request(
            "GET", "/api/v1/conversations", authenticated=False
        )
        self.assertEqual(status, 401)

    def test_owner_can_restore_and_reopen_conversation(self):
        messages = [
            {"role": "user", "content": "Remember this project context."},
            {"role": "assistant", "content": "I have the restored context."},
        ]
        status, restored, _ = self.request(
            "POST", "/api/v1/conversation/restore",
            {"conversation_id": "restored-conversation", "messages": messages},
        )
        self.assertEqual(status, 200, restored)
        self.assertTrue(restored["restored"])
        status, listing, _ = self.request("GET", "/api/v1/conversations")
        self.assertEqual(status, 200)
        self.assertEqual(listing["conversations"][0]["title"], "Remember this project context.")
        status, conversation, _ = self.request("GET", "/api/v1/conversation?id=restored-conversation")
        self.assertEqual(status, 200)
        self.assertEqual(conversation["messages"], messages)

    def test_conversation_restore_requires_authentication(self):
        status, _, _ = self.request(
            "POST", "/api/v1/conversation/restore",
            {"conversation_id": "private", "messages": []}, authenticated=False,
        )
        self.assertEqual(status, 401)
    def test_owner_can_list_conversations_when_empty(self):
        status, result, _ = self.request("GET", "/api/v1/conversations")
        self.assertEqual(status, 200)
        self.assertEqual(result, {"conversations": []})


if __name__ == "__main__":
    unittest.main()
