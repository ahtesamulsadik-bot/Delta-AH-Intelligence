"""Permission-aware memory lifecycle."""

import uuid
from datetime import datetime, timezone

from .permissions import MemoryAccess, MemoryPermissionError
from .privacy import SENSITIVITY_LEVELS, contains_secret
from .record import MemoryValidationError, check_record
from .retrieval import MemoryQuery, retrieve, source_type, topic_of
from .store import MemoryStore

OWNER_SOURCES = frozenset({"owner_explicit", "owner_approved"})


class MemoryNotFoundError(LookupError):
    pass


class MemoryConflictError(RuntimeError):
    pass


def tombstone(record, now: str) -> dict:
    """Content-free marker so deleted memory cannot be restored by import."""
    return {
        **record,
        "content": None,
        "source": "owner_deletion",
        "status": "deleted",
        "updated_at": now,
        "version": record["version"] + 1,
    }


class MemoryService:
    def __init__(self, store: MemoryStore, clock=None, id_factory=None, *,
                 require_authenticated: bool = True):
        self.store = store
        self.require_authenticated = require_authenticated
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._new_id = id_factory or (lambda: f"mem_{uuid.uuid4().hex}")

    def now(self) -> str:
        return self._clock().isoformat()

    def check_access(self, access: MemoryAccess) -> None:
        if not isinstance(access, MemoryAccess) or access.owner_id != self.store.owner_id:
            raise MemoryPermissionError("Access belongs to a different owner.")
        if self.require_authenticated:
            access.assert_authenticated()

    def audit(self, operation: str, count: int) -> None:
        self.store.add_audit({
            "operation": operation, "time": self.now(),
            "record_count": count, "owner_id": self.store.owner_id,
        })

    def _approved(self, access, approval) -> bool:
        if access.is_owner:
            return True
        if not (approval and approval.is_owner
                and approval.owner_id == access.owner_id):
            return False
        if self.require_authenticated:
            try:
                approval.assert_authenticated()
            except MemoryPermissionError:
                return False
        return True

    def _check_write(self, access, record, approval) -> None:
        self.check_access(access)
        if record["category"] == "working":
            raise MemoryValidationError(
                "Working memory is temporary and cannot be persisted.")
        if record["category"] not in access.write_categories:
            raise MemoryPermissionError("No write permission for this category.")
        level = SENSITIVITY_LEVELS.get(record["sensitivity"])
        if level is None:
            raise MemoryValidationError("Unknown sensitivity label.")
        if level > SENSITIVITY_LEVELS[access.max_sensitivity]:
            raise MemoryPermissionError("Sensitivity exceeds this actor's limit.")
        kind = source_type(record["source"])
        if not kind:
            raise MemoryValidationError("source needs a type.")
        high_impact = (record["category"] == "long_term_personal"
                       or record["sensitivity"] == "sensitive"
                       or kind in OWNER_SOURCES)
        if high_impact and not self._approved(access, approval):
            raise MemoryPermissionError("Owner approval is required.")
        if contains_secret(record["content"]) or contains_secret(record["source"]):
            raise MemoryValidationError("Credentials cannot be stored in memory.")

    def _superseded(self, access, record):
        """Active records that the new one contradicts.

        Only an explicit owner instruction may supersede them; they are
        archived (not merged, not erased) and returned to the caller.
        """
        topic = topic_of(record)
        if topic is None or record["status"] != "active":
            return []
        conflicts = [
            old for old in self.store.all()
            if old["memory_id"] != record["memory_id"]
            and old["status"] == "active"
            and topic_of(old) == topic
            and old["content"] != record["content"]
        ]
        if conflicts and not (
            access.is_owner and source_type(record["source"]) == "owner_explicit"
        ):
            raise MemoryConflictError("Conflicts with memory on the same topic.")
        return [
            {**old, "status": "archived", "updated_at": record["updated_at"],
             "version": old["version"] + 1}
            for old in conflicts
        ]

    def capture(self, access, *, category, content, source,
                sensitivity="private", approval=None):
        """Returns (new_record, superseded_records)."""
        now = self.now()
        record = {
            "memory_id": self._new_id(), "owner_id": access.owner_id,
            "category": category, "content": content, "created_at": now,
            "updated_at": now, "source": source, "version": 1,
            "status": "active", "sensitivity": sensitivity,
        }
        check_record(record)
        self._check_write(access, record, approval)
        if self.store.get(record["memory_id"]) is not None:
            raise MemoryConflictError("memory_id already exists.")
        superseded = self._superseded(access, record)
        self.store.put_many([*superseded, record])
        return self.store.get(record["memory_id"]), superseded

    def get(self, access, memory_id):
        self.check_access(access)
        record = self.store.get(memory_id)
        if (record is None or record["status"] == "deleted"
                or not access.can_read(record)):
            raise MemoryNotFoundError("Memory not found.")
        return record

    def search(self, access, query: MemoryQuery):
        self.check_access(access)
        return retrieve(self.store.all(), query, access)

    def history(self, access, memory_id):
        self.check_access(access)
        access.require_owner("read memory history")
        return self.store.history(memory_id)

    def update(self, access, memory_id, *, expected_version, source=None,
               content=None, sensitivity=None, status=None, approval=None):
        """Change a record. Returns (record, superseded_records)."""
        old = self.get(access, memory_id)
        if not self._approved(access, approval):
            raise MemoryPermissionError("Owner approval is required.")
        if expected_version != old["version"]:
            raise MemoryConflictError("Record changed since it was read.")
        if status not in (None, "active", "archived"):
            raise MemoryValidationError("Use delete() to delete memory.")
        record = {
            **old,
            "content": old["content"] if content is None else content,
            "sensitivity": sensitivity or old["sensitivity"],
            "status": status or old["status"],
            "source": old["source"] if source is None else source,
            "updated_at": self.now(),
            "version": old["version"] + 1,
        }
        if content is not None and source is None:
            raise MemoryValidationError("A content change needs its source.")
        check_record(record)
        self._check_write(access, record, approval)
        superseded = self._superseded(access, record)
        self.store.put_many([*superseded, record])
        return self.store.get(memory_id), superseded

    def archive(self, access, memory_id, *, expected_version,
                approval=None):
        return self.update(access, memory_id, expected_version=expected_version,
                           status="archived", approval=approval)[0]

    def delete(self, access, memory_id) -> None:
        self.check_access(access)
        access.require_owner("delete memory")
        record = self.store.get(memory_id)
        if record is None or record["status"] == "deleted":
            raise MemoryNotFoundError("Memory not found.")
        self.store.put_many([tombstone(record, self.now())])
        self.audit("delete", 1)
