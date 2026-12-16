"""Runtime-independent context for Delta model requests."""

from dataclasses import dataclass, field
from typing import Any, Mapping


@dataclass(frozen=True)
class RequestContext:
    request_id: str
    conversation_id: str
    owner_id: str
    generation_options: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        for name in ("request_id", "conversation_id", "owner_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")

        object.__setattr__(
            self,
            "generation_options",
            dict(self.generation_options),
        )
