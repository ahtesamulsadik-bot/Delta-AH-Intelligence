"""Deterministic lexical memory retrieval (no embeddings, no model)."""

import copy
import unicodedata
from dataclasses import dataclass, field

from .permissions import MemoryAccess
from .record import CATEGORIES, parse_time

# A deleted record is never retrievable.
RETRIEVABLE_STATUSES = frozenset({"active", "archived"})

SOURCE_RELIABILITY = {
    "owner_explicit": 3,
    "owner_approved": 2,
    "document": 1,
}


def source_type(source) -> str:
    if isinstance(source, str):
        return source
    value = source.get("type")
    return value if isinstance(value, str) else ""


def topic_of(record) -> str | None:
    content = record.get("content")
    if isinstance(content, dict) and isinstance(content.get("topic"), str):
        return content["topic"].strip().casefold() or None
    return None


def tokenize(text: str) -> list[str]:
    # Keep combining marks (category M) so Bangla words stay whole.
    normalized = unicodedata.normalize("NFC", text).casefold()
    cleaned = "".join(
        char if unicodedata.category(char)[0] in "LMN" else " "
        for char in normalized
    )
    return cleaned.split()


def searchable_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, dict):
        return " ".join(searchable_text(item) for item in content.values())
    if isinstance(content, list):
        return " ".join(searchable_text(item) for item in content)
    return "" if content is None else str(content)


@dataclass(frozen=True)
class MemoryQuery:
    text: str = ""
    categories: frozenset = CATEGORIES
    statuses: frozenset = frozenset({"active"})
    max_sensitivity: str = "private"
    limit: int = 5
    # Topics the owner's current instruction overrides.
    overridden_topics: frozenset = field(default_factory=frozenset)

    def __post_init__(self):
        from .privacy import SENSITIVITY_LEVELS

        if not isinstance(self.text, str):
            raise ValueError("text must be a string.")
        for name, allowed in (("categories", CATEGORIES),
                              ("statuses", RETRIEVABLE_STATUSES)):
            values = frozenset(getattr(self, name))
            if values - allowed:
                raise ValueError(f"Unsupported value in {name}.")
            object.__setattr__(self, name, values)
        if self.max_sensitivity not in SENSITIVITY_LEVELS:
            raise ValueError("Unknown max_sensitivity.")
        if type(self.limit) is not int or not 1 <= self.limit <= 100:
            raise ValueError("limit must be an integer from 1 to 100.")
        object.__setattr__(
            self, "overridden_topics",
            frozenset(t.strip().casefold() for t in self.overridden_topics),
        )


@dataclass(frozen=True)
class RetrievalResult:
    record: dict  # full copy, so provenance is preserved
    score: float


def relevance(query_text: str, record) -> float:
    """0..1 token coverage, plus 1 when the whole phrase appears."""
    wanted = set(tokenize(query_text))
    if not wanted:
        return 0.0
    tokens = tokenize(searchable_text(record["content"]))
    score = len(wanted & set(tokens)) / len(wanted)
    phrase = " ".join(tokenize(query_text))
    if f" {phrase} " in f" {' '.join(tokens)} ":
        score += 1.0
    return score


def retrieve(records, query: MemoryQuery, access: MemoryAccess):
    """Filter by permission first, then rank.

    Order: relevance, source reliability, recency, memory_id.
    """
    from .privacy import SENSITIVITY_LEVELS, sensitivity_level

    ceiling = SENSITIVITY_LEVELS[query.max_sensitivity]
    has_text = bool(tokenize(query.text))
    scored = []
    for record in records:
        if not access.can_read(record):
            continue
        if record["category"] not in query.categories:
            continue
        if record["status"] not in query.statuses:
            continue
        if sensitivity_level(record["sensitivity"]) > ceiling:
            continue
        if topic_of(record) in query.overridden_topics:
            continue
        score = relevance(query.text, record) if has_text else 0.0
        if has_text and score == 0:
            continue
        scored.append((record, score))

    scored.sort(key=lambda item: item[0]["memory_id"])
    scored.sort(
        key=lambda item: (
            item[1],
            SOURCE_RELIABILITY.get(source_type(item[0]["source"]), 0),
            parse_time(item[0]["updated_at"]),
        ),
        reverse=True,
    )
    return [
        RetrievalResult(copy.deepcopy(record), round(score, 4))
        for record, score in scored[: query.limit]
    ]
