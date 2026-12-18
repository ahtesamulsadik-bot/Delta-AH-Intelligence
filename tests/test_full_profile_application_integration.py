import base64
import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from core.application_api.server import create_application_server
from core.backup.full_profile import build_profile_backup, open_profile_backup
from core.documents.encrypted_library import EncryptedDocumentLibrary
from core.identity.context import load_identity
from core.runtime import DeltaRuntime
from core.security.vault import CredentialVaultError


OWNER = "owner_delta"
OWNER_PASSWORD = "integrated owner password 2026"
BACKUP_PASSWORD = "separate profile backup password 2026"


class FullProfileApplicationIntegrationTests(unittest.TestCase):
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
        self.recovery_code = self.runtime.initialize_owner(OWNER_PASSWORD)
        self.runtime.authenticate(OWNER_PASSWORD)
        self.runtime.project_root = self.root / "workspace"
        self.server = create_application_server(
            self.runtime, self.identity, port=0
        )
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        status, _, headers = self.request(
            "POST", "/api/v1/login", {"password": OWNER_PASSWORD}
        )
        self.assertEqual(status, 200)
        self.cookie = headers.get("Set-Cookie").split(";", 1)[0]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.runtime.logout()
        self.temp.cleanup()

    def request(self, method, path, body=None):
        data = None if body is None else json.dumps(body).encode("utf-8")
        headers = {}
        if data is not None:
            headers["Content-Type"] = "application/json"
        if getattr(self, "cookie", None):
            headers["Cookie"] = self.cookie
        request = Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urlopen(request, timeout=15) as response:
                return response.status, json.load(response), response.headers
        except HTTPError as exc:
            return exc.code, json.load(exc), exc.headers

    def add_document(self, source_id, text):
        path = self.root / "workspace" / "data" / "document-library.enc"
        library = EncryptedDocumentLibrary(
            storage_path=path, owner_id=OWNER,
            sealer=self.runtime.session.sealer("documents"),
        )
        library.add_source(
            source_id=source_id, title=f"Document {source_id}", text=text,
            url=f"https://example.test/{source_id}",
        )

    def test_full_profile_restore_restores_memory_documents_and_vault_together(self):
        access = self.runtime.session.owner_access()
        self.runtime.memory_service.capture(
            access, category="knowledge", content="original memory fact",
            source="owner_explicit", sensitivity="normal",
        )
        self.runtime.vault.put("github", "original-private-token", username="owner")
        self.add_document("doc_original", "original document indexed text")

        status, created, _ = self.request(
            "POST", "/api/v1/profile-backup/create",
            {"backup_password": BACKUP_PASSWORD,
             "journal": {"schema": 1, "conversation_id": "phone-chat", "messages": []}},
        )
        self.assertEqual(status, 200, created)
        package = created["package"]

        self.runtime.memory_service.capture(
            access, category="knowledge", content="temporary later memory",
            source="owner_explicit", sensitivity="normal",
        )
        self.runtime.vault.put("temporary", "temporary-secret")
        self.add_document("doc_temporary", "temporary document indexed text")

        status, preview, _ = self.request(
            "POST", "/api/v1/profile-backup/preview",
            {"backup_password": BACKUP_PASSWORD, "package": package},
        )
        self.assertEqual(status, 200, preview)
        self.assertEqual(preview["manifest"]["counts"]["documents"], 1)
        self.assertEqual(preview["manifest"]["counts"]["vault"], 1)
        self.assertIsNotNone(preview["journal"])

        status, restored, _ = self.request(
            "POST", "/api/v1/profile-backup/restore",
            {"restore_token": preview["restore_token"], "owner_approved": True},
        )
        self.assertEqual(status, 200, restored)
        self.assertTrue(restored["restored"])

        memory = self.runtime.memory_service.store.all()
        self.assertEqual([item["content"] for item in memory], ["original memory fact"])
        self.assertEqual(self.runtime.vault.get("github")["secret"], "original-private-token")
        with self.assertRaises(CredentialVaultError):
            self.runtime.vault.get("temporary")

        library = EncryptedDocumentLibrary(
            storage_path=self.root / "workspace" / "data" / "document-library.enc",
            owner_id=OWNER, sealer=self.runtime.session.sealer("documents"),
        )
        self.assertEqual(len(library), 1)
        self.assertEqual(library.search("original")[0]["source_id"], "doc_original")

    def test_invalid_document_section_rolls_back_other_profile_sections(self):
        access = self.runtime.session.owner_access()
        self.runtime.memory_service.capture(
            access, category="knowledge", content="rollback sentinel memory",
            source="owner_explicit", sensitivity="normal",
        )
        self.runtime.vault.put("github", "rollback-sentinel-secret", username="owner")
        self.add_document("doc_stable", "stable document text")

        status, created, _ = self.request(
            "POST", "/api/v1/profile-backup/create",
            {"backup_password": BACKUP_PASSWORD},
        )
        self.assertEqual(status, 200, created)
        original = open_profile_backup(
            base64.b64decode(created["package"]), BACKUP_PASSWORD, OWNER
        )["profile"]
        invalid = dict(original)
        invalid["memory"] = [
            {**item, "data": {**item["data"], "content": "must-not-commit"}}
            if item.get("kind") == "record" else item
            for item in original["memory"]
        ]
        invalid["documents"] = [{
            "source_id": "invalid", "source_kind": "not-supported",
            "title": "invalid", "text": "invalid", "path": None,
            "url": None, "captured_at": 1.0,
        }]
        package, _ = build_profile_backup(
            OWNER, invalid, BACKUP_PASSWORD, "2026-12-18T13:00:00Z"
        )
        status, preview, _ = self.request(
            "POST", "/api/v1/profile-backup/preview",
            {"backup_password": BACKUP_PASSWORD,
             "package": base64.b64encode(package).decode("ascii")},
        )
        self.assertEqual(status, 200, preview)
        status, rejected, _ = self.request(
            "POST", "/api/v1/profile-backup/restore",
            {"restore_token": preview["restore_token"], "owner_approved": True},
        )
        self.assertEqual(status, 400, rejected)
        memory = self.runtime.memory_service.store.all()
        self.assertIn("rollback sentinel memory", [item["content"] for item in memory])
        self.assertNotIn("must-not-commit", [item["content"] for item in memory])
        self.assertEqual(
            self.runtime.vault.get("github")["secret"], "rollback-sentinel-secret"
        )
        library = EncryptedDocumentLibrary(
            storage_path=self.root / "workspace" / "data" / "document-library.enc",
            owner_id=OWNER, sealer=self.runtime.session.sealer("documents"),
        )
        self.assertEqual(len(library), 1)
        self.assertEqual(library.search("stable")[0]["source_id"], "doc_stable")


if __name__ == "__main__":
    unittest.main()
