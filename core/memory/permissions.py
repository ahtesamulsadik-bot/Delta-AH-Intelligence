"""Explicit memory access grants.

The trusted caller builds MemoryAccess after authenticating the actor.
This module does not authenticate anyone.
"""

from dataclasses import dataclass, field
from typing import Callable

from .privacy import SENSITIVITY_LEVELS, sensitivity_level
from .record import CATEGORIES


class MemoryPermissionError(PermissionError):
    pass


@dataclass(frozen=True)
class MemoryAccess:
    owner_id: str
    actor_id: str
    is_owner: bool = False
    read_categories: frozenset = frozenset()
    write_categories: frozenset = frozenset()
    max_sensitivity: str = "normal"
    can_read_identity: bool = False
    _session_validator: Callable[[], None] | None = field(default=None, repr=False, compare=False)

    def __post_init__(self):
        for name in ("owner_id", "actor_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")
        for name in ("read_categories", "write_categories"):
            values = frozenset(getattr(self, name))
            if values - CATEGORIES:
                raise ValueError(f"{name} contains an unknown category.")
            object.__setattr__(self, name, values)
        if self.max_sensitivity not in SENSITIVITY_LEVELS:
            raise ValueError("Unknown max_sensitivity.")

    @classmethod
    def owner(cls, owner_id: str) -> "MemoryAccess":
        return cls(owner_id, owner_id, True, CATEGORIES, CATEGORIES,
                   "sensitive", True)

    def assert_authenticated(self) -> None:
        if self._session_validator is None:
            raise MemoryPermissionError("An authenticated owner session is required.")
        try:
            self._session_validator()
        except Exception:
            raise MemoryPermissionError("Owner session is expired or revoked.") from None

    def can_read(self, record) -> bool:
        return (
            record["owner_id"] == self.owner_id
            and record["category"] in self.read_categories
            and sensitivity_level(record["sensitivity"])
            <= SENSITIVITY_LEVELS[self.max_sensitivity]
        )

    def require_owner(self, action: str) -> None:
        if not self.is_owner:
            raise MemoryPermissionError(f"Only the owner may {action}.")
