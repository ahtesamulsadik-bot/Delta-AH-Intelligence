"""Bounded searchable document index with optional durable SQLite storage."""
from __future__ import annotations

from dataclasses import dataclass
import re
import sqlite3
import os
from pathlib import Path
import time

from core.file_security import PrivatePathError, secure_private_path


MAX_INDEXED_CHARS = 1_000_000
MAX_QUERY_CHARS = 512
MAX_RESULTS = 20
MAX_INDEXED_RECORDS = 2000
MAX_TOTAL_CHARS = 20_000_000


class DocumentSearchError(ValueError):
    """Raised for invalid, unavailable or over-limit document search requests."""


@dataclass(frozen=True)
class LibraryRecord:
    source_id: str
    source_kind: str
    title: str
    text: str
    path: str | None = None
    url: str | None = None
    captured_at: float = 0.0


def _terms(value: str) -> list[str]:
    return [term.casefold() for term in re.findall(r"[^\\W_]+", value, flags=re.UNICODE)]


def _snippet(text: str, terms: set[str], limit: int = 240) -> str:
    normalized = re.sub(r"\\s+", " ", text).strip()
    if len(normalized) <= limit:
        return normalized
    lowered = normalized.casefold()
    positions = [lowered.find(term) for term in terms if lowered.find(term) >= 0]
    start = max(0, (min(positions) if positions else 0) - limit // 4)
    end = min(len(normalized), start + limit)
    excerpt = normalized[start:end]
    if start:
        excerpt = "…" + excerpt
    if end < len(normalized):
        excerpt += "…"
    return excerpt


class DocumentLibrary:
    """Bounded index. When storage_path is set, records survive process restarts.

    The SQLite directory and database are restricted to the local owner account.
    Batch 9 remains responsible for portable encrypted-container protection.
    """

    def __init__(self, *, max_records: int = MAX_INDEXED_RECORDS,
                 max_total_chars: int = MAX_TOTAL_CHARS,
                 storage_path: str | Path | None = None):
        if type(max_records) is not int or not 1 <= max_records <= MAX_INDEXED_RECORDS:
            raise ValueError("Invalid document library capacity.")
        if type(max_total_chars) is not int or not 1 <= max_total_chars <= 50_000_000:
            raise ValueError("Invalid document library text budget.")
        self.max_records = max_records
        self.max_total_chars = max_total_chars
        self._total_chars = 0
        self._records: dict[str, LibraryRecord] = {}
        self._storage_path = Path(storage_path).expanduser() if storage_path is not None else None
        self._db: sqlite3.Connection | None = None
        if self._storage_path is not None:
            self._open_storage()

    def _open_storage(self) -> None:
        path = self._storage_path
        assert path is not None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.parent.is_symlink() or path.is_symlink():
                raise DocumentSearchError("Document library storage must not use symbolic links.")
            secure_private_path(path.parent, directory=True)
            if not path.exists():
                descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.close(descriptor)
            secure_private_path(path)
            connection = sqlite3.connect(str(path), timeout=5, isolation_level=None)
            connection.execute("PRAGMA journal_mode=DELETE")
            connection.execute("PRAGMA synchronous=FULL")
            connection.execute("PRAGMA trusted_schema=OFF")
            connection.execute(
                """CREATE TABLE IF NOT EXISTS library_records (
                    source_id TEXT PRIMARY KEY,
                    source_kind TEXT NOT NULL CHECK(source_kind IN ('document','web_source')),
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    path TEXT,
                    url TEXT,
                    captured_at REAL NOT NULL
                )"""
            )
            check = connection.execute("PRAGMA quick_check").fetchone()
            if not check or check[0] != "ok":
                raise DocumentSearchError("Document library database integrity check failed.")
            rows = connection.execute(
                "SELECT source_id, source_kind, title, content, path, url, captured_at "
                "FROM library_records ORDER BY source_id"
            ).fetchall()
            if len(rows) > self.max_records:
                raise DocumentSearchError("Stored document library exceeds its record limit.")
            total = 0
            loaded = {}
            for row in rows:
                record = LibraryRecord(*row)
                if (not record.source_id or len(record.source_id) > 128
                        or record.source_kind not in {"document", "web_source"}
                        or len(record.title) > 256 or len(record.text) > MAX_INDEXED_CHARS
                        or (record.path is not None and len(record.path) > 1024)
                        or (record.url is not None and len(record.url) > 2048)):
                    raise DocumentSearchError("Stored document library contains invalid metadata.")
                total += len(record.text)
                if total > self.max_total_chars:
                    raise DocumentSearchError("Stored document library exceeds its text budget.")
                loaded[record.source_id] = record
            self._records = loaded
            self._total_chars = total
            connection.close()
            secure_private_path(path)
        except DocumentSearchError:
            try:
                connection.close()
            except (NameError, sqlite3.Error):
                pass
            raise
        except (OSError, sqlite3.Error, PrivatePathError, ValueError):
            try:
                connection.close()
            except (NameError, sqlite3.Error):
                pass
            raise DocumentSearchError("Private document library storage is unavailable.") from None

    def close(self) -> None:
        """No persistent SQLite handle is kept open between operations."""
        return None

    def add_document(self, document) -> dict:
        required = ("source_id", "title", "text", "path")
        if any(not isinstance(getattr(document, key, None), str) for key in required):
            raise DocumentSearchError("Invalid ingested document.")
        record = LibraryRecord(
            source_id=document.source_id,
            source_kind="document",
            title=document.title[:256],
            text=document.text[:MAX_INDEXED_CHARS],
            path=document.path[:1024],
            captured_at=time.time(),
        )
        self._put(record)
        return {"source_id": record.source_id, "source_kind": record.source_kind}

    def add_source(
        self, *, source_id: str, title: str, text: str, url: str,
        captured_at: float | None = None,
    ) -> dict:
        if not all(isinstance(value, str) and value for value in (source_id, title, text, url)):
            raise DocumentSearchError("Invalid captured source.")
        if len(source_id) > 128 or len(title) > 256 or len(url) > 2048:
            raise DocumentSearchError("Captured source metadata exceeds limits.")
        if len(text) > MAX_INDEXED_CHARS:
            raise DocumentSearchError("Captured source text exceeds the limit.")
        record = LibraryRecord(
            source_id=source_id, source_kind="web_source", title=title,
            text=text, url=url, captured_at=captured_at or time.time(),
        )
        self._put(record)
        return {"source_id": source_id, "source_kind": "web_source"}

    def _put(self, record: LibraryRecord) -> None:
        previous = self._records.get(record.source_id)
        if previous is None and len(self._records) >= self.max_records:
            raise DocumentSearchError("Document library capacity reached.")
        next_total = self._total_chars - (len(previous.text) if previous else 0) + len(record.text)
        if next_total > self.max_total_chars:
            raise DocumentSearchError("Document library text budget reached.")
        if self._storage_path is not None:
            connection = None
            try:
                connection = sqlite3.connect(str(self._storage_path), timeout=5, isolation_level=None)
                connection.execute("PRAGMA synchronous=FULL")
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(
                    "INSERT INTO library_records "
                    "(source_id,source_kind,title,content,path,url,captured_at) "
                    "VALUES (?,?,?,?,?,?,?) ON CONFLICT(source_id) DO UPDATE SET "
                    "source_kind=excluded.source_kind,title=excluded.title,"
                    "content=excluded.content,path=excluded.path,url=excluded.url,"
                    "captured_at=excluded.captured_at",
                    (record.source_id, record.source_kind, record.title, record.text,
                     record.path, record.url, record.captured_at),
                )
                connection.execute("COMMIT")
                secure_private_path(self._storage_path)
            except (sqlite3.Error, PrivatePathError, OSError):
                if connection is not None:
                    try:
                        connection.execute("ROLLBACK")
                    except sqlite3.Error:
                        pass
                raise DocumentSearchError("Document library record could not be persisted.") from None
            finally:
                if connection is not None:
                    connection.close()
        self._records[record.source_id] = record
        self._total_chars = next_total

    def search(self, query: str, *, limit: int = 10) -> list[dict]:
        if not isinstance(query, str) or not query.strip() or len(query) > MAX_QUERY_CHARS:
            raise DocumentSearchError("Search query is empty or exceeds the limit.")
        if type(limit) is not int or not 1 <= limit <= MAX_RESULTS:
            raise DocumentSearchError("Invalid search result limit.")
        query_terms = set(_terms(query))
        if not query_terms:
            raise DocumentSearchError("Search query contains no searchable terms.")
        results = []
        for record in self._records.values():
            title_terms = set(_terms(record.title))
            content_terms = _terms(record.text)
            counts = {}
            for term in content_terms:
                if term in query_terms:
                    counts[term] = counts.get(term, 0) + 1
            matched = set(counts) | (title_terms & query_terms)
            if not matched:
                continue
            score = sum(min(counts.get(term, 0), 8) for term in matched)
            score += 3 * len(title_terms & query_terms)
            results.append({
                "source_id": record.source_id,
                "source_kind": record.source_kind,
                "title": record.title,
                "path": record.path,
                "url": record.url,
                "captured_at": record.captured_at,
                "score": score,
                "snippet": _snippet(record.text, query_terms),
            })
        results.sort(key=lambda item: (-item["score"], item["title"].casefold(), item["source_id"]))
        return results[:limit]

    def __len__(self) -> int:
        return len(self._records)
