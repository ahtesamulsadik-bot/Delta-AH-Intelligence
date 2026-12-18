"""Owner-private, transactional SQLite persistence for Batch 8 state."""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import sqlite3

from core.file_security import secure_private_path
from core.security.encrypted_file import EncryptedJsonFile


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



class EncryptedAgentStateStore:
    """Authenticated encrypted JSON persistence with verified one-time SQLite migration."""

    MAX_RECORDS = AgentStateStore.MAX_RECORDS
    MAX_RECORD_BYTES = AgentStateStore.MAX_RECORD_BYTES

    def __init__(self, path, *, owner_id: str, sealer, legacy_path=None):
        self.owner_id = owner_id
        self.path = Path(path).expanduser()
        self.legacy_path = Path(legacy_path).expanduser() if legacy_path else None
        self._file = EncryptedJsonFile(
            self.path, owner_id=owner_id, format_name="delta-agent-state",
            sealer=sealer, max_bytes=64 * 1024 * 1024,
        )
        if self.path.exists():
            self.load(owner_id)
            return
        payload = None
        if self.legacy_path is not None and self.legacy_path.exists():
            try:
                legacy = AgentStateStore(self.legacy_path)
                payload = legacy.load(owner_id)
            except Exception:
                raise AgentStateError(
                    "Legacy agent state could not be safely migrated; source was preserved."
                ) from None
        if payload is None:
            payload = {"agents": [], "tasks": [], "proposals": []}
        self._save_payload(payload)
        verified = self._file.load()
        if verified is None or any(verified.get(key) != payload.get(key)
                                   for key in ("agents", "tasks", "proposals")):
            raise AgentStateError(
                "Encrypted agent-state migration verification failed; source was preserved."
            )
        if self.legacy_path is not None and self.legacy_path.exists():
            backup = self.legacy_path.with_name(
                self.legacy_path.name + ".plaintext-migration-backup"
            )
            if backup.exists():
                raise AgentStateError(
                    "A prior plaintext migration backup exists; refusing to overwrite it."
                )
            try:
                self.legacy_path.rename(backup)
            except OSError:
                raise AgentStateError(
                    "Encrypted state verified, but legacy plaintext could not be isolated."
                ) from None

    def _validate_payload(self, payload):
        if not isinstance(payload, dict):
            raise AgentStateError("Encrypted agent state has an invalid shape.")
        result = {}
        for kind, id_field in (("agents", "agent_id"), ("tasks", "task_id"),
                               ("proposals", "proposal_id")):
            records = payload.get(kind)
            if not isinstance(records, list) or len(records) > self.MAX_RECORDS:
                raise AgentStateError("Encrypted agent state record limit exceeded.")
            checked = []
            seen = set()
            for record in records:
                if not isinstance(record, dict) or record.get("owner_id") != self.owner_id:
                    raise AgentStateError("Encrypted agent state ownership mismatch.")
                record_id = record.get(id_field)
                if not isinstance(record_id, str) or not record_id or len(record_id) > 128:
                    raise AgentStateError("Encrypted agent state identifier is invalid.")
                if record_id in seen:
                    raise AgentStateError("Encrypted agent state contains duplicate identifiers.")
                raw = json.dumps(record, sort_keys=True, separators=(",", ":"),
                                 ensure_ascii=False, allow_nan=False)
                if len(raw.encode("utf-8")) > self.MAX_RECORD_BYTES:
                    raise AgentStateError("Encrypted agent state record is oversized.")
                checked.append(record)
                seen.add(record_id)
            result[kind] = checked
        return result

    def _save_payload(self, payload):
        checked = self._validate_payload(payload)
        self._file.save({"owner_id": self.owner_id, **checked})

    def load(self, owner_id):
        if owner_id != self.owner_id:
            raise AgentStateError("Encrypted agent state ownership mismatch.")
        try:
            payload = self._file.load()
            if payload is None:
                raise AgentStateError("Encrypted agent state is missing.")
            return self._validate_payload(payload)
        except AgentStateError:
            raise
        except Exception:
            raise AgentStateError("Encrypted agent state could not be authenticated.") from None

    def replace_all(self, owner_id, *, agents, tasks, proposals):
        if owner_id != self.owner_id:
            raise AgentStateError("Encrypted agent state ownership mismatch.")
        self._save_payload({"agents": agents, "tasks": tasks, "proposals": proposals})
