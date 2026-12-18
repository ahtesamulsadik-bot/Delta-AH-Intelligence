import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from core.agents.storage import EncryptedAgentStateStore
from core.documents.encrypted_library import EncryptedDocumentLibrary
from core.memory.auth import OwnerAuthenticator


PASSWORD = "correct horse battery staple 2026"
OWNER = "owner_delta"


class EncryptedBatch7Batch8StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        auth = OwnerAuthenticator(OWNER, self.root / "owner.auth")
        auth.initialize(PASSWORD)
        self.session = auth.authenticate(PASSWORD)

    def tearDown(self):
        self.session.revoke()
        self.temp.cleanup()

    def test_agent_sqlite_migrates_and_reopens_encrypted(self):
        legacy = self.root / "agent-state.sqlite3"
        db = sqlite3.connect(legacy)
        db.execute(
            "CREATE TABLE agent_records (owner_id TEXT NOT NULL, kind TEXT NOT NULL, "
            "record_id TEXT NOT NULL, payload TEXT NOT NULL, "
            "PRIMARY KEY(owner_id, kind, record_id))"
        )
        agent = {
            "agent_id": "researcher_1", "owner_id": OWNER, "role": "researcher",
            "instructions": "private agent instruction", "task_types": ["research"],
            "capabilities": [], "parent_agent_id": None, "allow_delegation": False,
            "status": "active", "depth": 0, "version": 1, "created_at": 1.0,
        }
        db.execute("INSERT INTO agent_records VALUES (?,?,?,?)",
                   (OWNER, "agents", "researcher_1", json.dumps(agent)))
        db.commit()
        db.close()

        encrypted = self.root / "agent-state.enc"
        store = EncryptedAgentStateStore(
            encrypted, owner_id=OWNER, sealer=self.session.sealer("agents"),
            legacy_path=legacy,
        )
        self.assertFalse(legacy.exists())
        backup = self.root / "agent-state.sqlite3.plaintext-migration-backup"
        self.assertTrue(backup.exists())
        self.assertNotIn(b"private agent instruction", encrypted.read_bytes())
        self.assertEqual(store.load(OWNER)["agents"][0]["instructions"],
                         "private agent instruction")
        reopened = EncryptedAgentStateStore(
            encrypted, owner_id=OWNER, sealer=self.session.sealer("agents"),
        )
        self.assertEqual(reopened.load(OWNER)["agents"], [agent])

    def test_agent_store_wrong_purpose_and_tampering_fail_closed(self):
        encrypted = self.root / "agent-state.enc"
        EncryptedAgentStateStore(
            encrypted, owner_id=OWNER, sealer=self.session.sealer("agents"),
        )
        with self.assertRaises(RuntimeError):
            EncryptedAgentStateStore(
                encrypted, owner_id=OWNER, sealer=self.session.sealer("documents"),
            )
        raw = bytearray(encrypted.read_bytes())
        raw[-1] ^= 1
        encrypted.write_bytes(raw)
        with self.assertRaises(RuntimeError):
            EncryptedAgentStateStore(
                encrypted, owner_id=OWNER, sealer=self.session.sealer("agents"),
            )

    def test_document_sqlite_migrates_and_searches_after_restart(self):
        legacy = self.root / "document-library.sqlite3"
        db = sqlite3.connect(legacy)
        db.execute(
            "CREATE TABLE library_records (source_id TEXT PRIMARY KEY, "
            "source_kind TEXT NOT NULL CHECK(source_kind IN ('document','web_source')), "
            "title TEXT NOT NULL, content TEXT NOT NULL, path TEXT, url TEXT, "
            "captured_at REAL NOT NULL)"
        )
        db.execute(
            "INSERT INTO library_records VALUES (?,?,?,?,?,?,?)",
            ("doc_1", "document", "Private Notes", "secret indexed phrase", "notes.txt",
             None, 10.0),
        )
        db.commit()
        db.close()

        encrypted = self.root / "document-library.enc"
        library = EncryptedDocumentLibrary(
            storage_path=encrypted, owner_id=OWNER,
            sealer=self.session.sealer("documents"), legacy_path=legacy,
        )
        self.assertFalse(legacy.exists())
        self.assertTrue(self.root.joinpath(
            "document-library.sqlite3.plaintext-migration-backup"
        ).exists())
        self.assertNotIn(b"secret indexed phrase", encrypted.read_bytes())
        self.assertEqual(library.search("secret")[0]["source_id"], "doc_1")
        library.add_source(
            source_id="web_1", title="Captured", text="second private phrase",
            url="https://example.test/article", captured_at=11.0,
        )
        reopened = EncryptedDocumentLibrary(
            storage_path=encrypted, owner_id=OWNER,
            sealer=self.session.sealer("documents"),
        )
        self.assertEqual(len(reopened), 2)
        self.assertEqual(reopened.search("second")[0]["source_id"], "web_1")

    def test_document_store_wrong_purpose_and_tampering_fail_closed(self):
        encrypted = self.root / "document-library.enc"
        EncryptedDocumentLibrary(
            storage_path=encrypted, owner_id=OWNER,
            sealer=self.session.sealer("documents"),
        )
        with self.assertRaises(RuntimeError):
            EncryptedDocumentLibrary(
                storage_path=encrypted, owner_id=OWNER,
                sealer=self.session.sealer("vault"),
            )
        raw = bytearray(encrypted.read_bytes())
        raw[-1] ^= 1
        encrypted.write_bytes(raw)
        with self.assertRaises(RuntimeError):
            EncryptedDocumentLibrary(
                storage_path=encrypted, owner_id=OWNER,
                sealer=self.session.sealer("documents"),
            )


if __name__ == "__main__":
    unittest.main()
