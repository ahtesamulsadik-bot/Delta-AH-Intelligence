"""Owner-private, transactional SQLite persistence for Batch 8 state."""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import sqlite3

from core.file_security import secure_private_path


class AgentStateError(RuntimeError):
    """Raised when agent state cannot be safely loaded or persisted."""


class AgentStateStore:
    MAX_RECORDS = 512
    MAX_RECORD_BYTES = 64_000

    def __init__(self, path):
        supplied = Path(path).expanduser()
        if supplied.is_symlink():
            raise AgentStateError("Agent state database cannot be a symlink.")
        self.path = supplied.resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            secure_private_path(self.path.parent, directory=True)
            if self.path.exists():
                secure_private_path(self.path)
            with self._database() as db:
                db.execute(
                    "CREATE TABLE IF NOT EXISTS agent_records ("
                    "owner_id TEXT NOT NULL, kind TEXT NOT NULL, record_id TEXT NOT NULL, "
                    "payload TEXT NOT NULL, PRIMARY KEY(owner_id, kind, record_id))"
                )
                result = db.execute("PRAGMA integrity_check").fetchone()
                if not result or result[0] != "ok":
                    raise AgentStateError("Agent state database integrity check failed.")
            secure_private_path(self.path)
        except AgentStateError:
            raise
        except Exception:
            raise AgentStateError("Agent state database is unavailable or corrupt.") from None

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.execute("PRAGMA journal_mode=DELETE")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("PRAGMA busy_timeout=5000")
        return db

    @contextmanager
    def _database(self):
        db = self._connect()
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def load(self, owner_id):
        try:
            with self._database() as db:
                rows = db.execute(
                    "SELECT kind, record_id, payload FROM agent_records "
                    "WHERE owner_id=? ORDER BY kind, record_id", (owner_id,)
                ).fetchall()
            if len(rows) > self.MAX_RECORDS:
                raise AgentStateError("Agent state record limit exceeded.")
            result = {"agents": [], "tasks": [], "proposals": []}
            for kind, record_id, payload in rows:
                if kind not in result or not isinstance(payload, str) or len(payload.encode()) > self.MAX_RECORD_BYTES:
                    raise AgentStateError("Invalid agent state record.")
                item = json.loads(payload)
                if not isinstance(item, dict) or item.get("owner_id") != owner_id:
                    raise AgentStateError("Agent state ownership mismatch.")
                if item.get({"agents": "agent_id", "tasks": "task_id",
                             "proposals": "proposal_id"}[kind]) != record_id:
                    raise AgentStateError("Agent state identity mismatch.")
                result[kind].append(item)
            return result
        except AgentStateError:
            raise
        except Exception:
            raise AgentStateError("Agent state could not be read safely.") from None

    def replace_all(self, owner_id, *, agents, tasks, proposals):
        groups = (("agents", agents, "agent_id"),
                  ("tasks", tasks, "task_id"),
                  ("proposals", proposals, "proposal_id"))
        rows = []
        for kind, records, id_field in groups:
            if len(records) > self.MAX_RECORDS:
                raise AgentStateError("Agent state record limit exceeded.")
            for record in records:
                if not isinstance(record, dict) or record.get("owner_id") != owner_id:
                    raise AgentStateError("Invalid agent state ownership.")
                record_id = record.get(id_field)
                if not isinstance(record_id, str) or not record_id or len(record_id) > 128:
                    raise AgentStateError("Invalid agent state identifier.")
                payload = json.dumps(
                    record, sort_keys=True, separators=(",", ":"),
                    ensure_ascii=False, allow_nan=False,
                )
                if len(payload.encode("utf-8")) > self.MAX_RECORD_BYTES:
                    raise AgentStateError("Agent state record is oversized.")
                rows.append((owner_id, kind, record_id, payload))
        try:
            with self._database() as db:
                db.execute("BEGIN IMMEDIATE")
                db.execute("DELETE FROM agent_records WHERE owner_id=?", (owner_id,))
                db.executemany(
                    "INSERT INTO agent_records(owner_id, kind, record_id, payload) "
                    "VALUES (?, ?, ?, ?)", rows,
                )
                db.commit()
            secure_private_path(self.path)
        except Exception:
            raise AgentStateError("Agent state transaction failed.") from None
