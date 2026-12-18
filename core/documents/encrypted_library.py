"""Encrypted durable document index with verified legacy SQLite migration."""
from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
import sqlite3

from core.security.encrypted_file import EncryptedJsonFile
from .library import DocumentLibrary, DocumentSearchError, LibraryRecord


class EncryptedDocumentLibrary(DocumentLibrary):
    """Document index encrypted at rest; legacy SQLite is isolated after verification."""

    def __init__(self, *, storage_path, owner_id: str, sealer, legacy_path=None,
                 max_records=2000, max_total_chars=20_000_000):
        super().__init__(max_records=max_records, max_total_chars=max_total_chars)
        self.owner_id = owner_id
        self._encrypted_file = EncryptedJsonFile(
            storage_path, owner_id=owner_id, format_name="delta-document-library",
            sealer=sealer, max_bytes=64 * 1024 * 1024,
        )
        self._legacy_path = Path(legacy_path).expanduser() if legacy_path else None
        loaded = self._encrypted_file.load()
        if loaded is not None:
            self._load_records(loaded.get("records"))
            return

        records = []
        if self._legacy_path is not None and self._legacy_path.exists():
            try:
                legacy = DocumentLibrary(
                    max_records=max_records, max_total_chars=max_total_chars,
                    storage_path=self._legacy_path,
                )
                records = [asdict(item) for item in legacy._records.values()]
            except Exception:
                raise DocumentSearchError(
                    "Legacy document index could not be read safely; source was preserved."
                ) from None
        self._encrypted_file.save({"owner_id": owner_id, "records": records})
        verified = self._encrypted_file.load()
        if verified is None or verified.get("records") != records:
            raise DocumentSearchError(
                "Encrypted document-index migration verification failed; source was preserved."
            )
        self._load_records(verified.get("records"))
        if self._legacy_path is not None and self._legacy_path.exists():
            backup = self._legacy_path.with_name(
                self._legacy_path.name + ".plaintext-migration-backup"
            )
            if backup.exists():
                raise DocumentSearchError(
                    "A prior plaintext migration backup exists; refusing to overwrite it."
                )
            try:
                self._legacy_path.rename(backup)
            except OSError:
                raise DocumentSearchError(
                    "Encrypted index verified, but legacy plaintext could not be isolated."
                ) from None

    def _load_records(self, records):
        if not isinstance(records, list) or len(records) > self.max_records:
            raise DocumentSearchError("Encrypted document index is invalid or oversized.")
        loaded = {}
        total = 0
        for item in records:
            if not isinstance(item, dict):
                raise DocumentSearchError("Encrypted document index contains an invalid record.")
            try:
                record = LibraryRecord(**item)
            except (TypeError, ValueError):
                raise DocumentSearchError("Encrypted document index record is invalid.") from None
            if (not isinstance(record.source_id, str) or not record.source_id
                    or len(record.source_id) > 128
                    or record.source_kind not in {"document", "web_source"}
                    or not isinstance(record.title, str) or len(record.title) > 256
                    or not isinstance(record.text, str) or len(record.text) > 1_000_000
                    or (record.path is not None and
                        (not isinstance(record.path, str) or len(record.path) > 1024))
                    or (record.url is not None and
                        (not isinstance(record.url, str) or len(record.url) > 2048))
                    or type(record.captured_at) not in (int, float)
                    or record.source_id in loaded):
                raise DocumentSearchError("Encrypted document index record is invalid.")
            total += len(record.text)
            if total > self.max_total_chars:
                raise DocumentSearchError("Encrypted document index exceeds its text budget.")
            loaded[record.source_id] = record
        self._records = loaded
        self._total_chars = total

    def _put(self, record: LibraryRecord) -> None:
        previous = self._records.get(record.source_id)
        if previous is None and len(self._records) >= self.max_records:
            raise DocumentSearchError("Document library capacity reached.")
        next_total = self._total_chars - (len(previous.text) if previous else 0) + len(record.text)
        if next_total > self.max_total_chars:
            raise DocumentSearchError("Document library text budget reached.")
        updated = dict(self._records)
        updated[record.source_id] = record
        payload = [asdict(item) for item in sorted(
            updated.values(), key=lambda item: item.source_id
        )]
        try:
            self._encrypted_file.save({"owner_id": self.owner_id, "records": payload})
        except Exception:
            raise DocumentSearchError("Encrypted document index could not be persisted.") from None
        self._records = updated
        self._total_chars = next_total


    def export_records(self):
        return [asdict(item) for item in sorted(
            self._records.values(), key=lambda item: item.source_id
        )]

    def replace_records(self, records):
        candidate = object.__new__(EncryptedDocumentLibrary)
        candidate.max_records = self.max_records
        candidate.max_total_chars = self.max_total_chars
        candidate._load_records(records)
        payload = [asdict(item) for item in sorted(
            candidate._records.values(), key=lambda item: item.source_id
        )]
        try:
            self._encrypted_file.save({"owner_id": self.owner_id, "records": payload})
        except Exception:
            raise DocumentSearchError("Encrypted document index could not be restored.") from None
        self._records = candidate._records
        self._total_chars = candidate._total_chars
