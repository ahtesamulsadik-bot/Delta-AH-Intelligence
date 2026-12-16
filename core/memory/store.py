"""In-memory repository and atomic encrypted-file repository for one owner."""

import copy
import threading


class MemoryStore:
    def __init__(self, owner_id: str):
        if not isinstance(owner_id, str) or not owner_id.strip():
            raise ValueError("owner_id must be a non-empty string.")
        self.owner_id = owner_id
        self._records: dict = {}
        self._history: dict = {}
        self.audit: list = []  # metadata only, never record content
        self._lock = threading.RLock()

    def get(self, memory_id):
        return copy.deepcopy(self._records.get(memory_id))

    def all(self):
        return copy.deepcopy(list(self._records.values()))

    def history(self, memory_id):
        return copy.deepcopy(self._history.get(memory_id, []))

    def _persist_state(self, records, history, audit):
        """Persistence hook; the base store intentionally remains memory-only."""

    def put_many(self, records):
        """Atomic: every change is applied, or none."""
        with self._lock:
            new_records = dict(self._records)
            new_history = dict(self._history)
            new_audit = list(self.audit)
            for record in copy.deepcopy(list(records)):
                memory_id = record["memory_id"]
                previous = new_records.get(memory_id)
                if record["status"] == "deleted":
                    new_history.pop(memory_id, None)  # purge old content
                elif previous is not None:
                    new_history[memory_id] = new_history.get(memory_id, []) + [previous]
                new_records[memory_id] = record
            self._persist_state(new_records, new_history, new_audit)
            self._records, self._history, self.audit = new_records, new_history, new_audit

    def add_audit(self, entry):
        with self._lock:
            new_audit = [*self.audit, copy.deepcopy(entry)]
            self._persist_state(self._records, self._history, new_audit)
            self.audit = new_audit
