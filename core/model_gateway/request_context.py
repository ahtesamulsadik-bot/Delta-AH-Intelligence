"""Runtime-independent context for Delta model requests."""

from dataclasses import dataclass, field
from typing import Any, Mapping


@dataclass(frozen=True)
class RequestContext:
    request_id: str
    conversation_id: str
    owner_id: str
    generation_options: Mapping[str, Any] = field(default_factory=dict)
    personality_mode: str = "default"
    response_language: str = "auto"

    def __post_init__(self):
        if self.personality_mode not in ("default", "friendly", "professional", "concise"):
            raise ValueError("Unsupported personality mode.")
        if not isinstance(self.response_language, str) or self.response_language not in (
            "auto", "bn", "en", "banglish", "bn-BD", "en-US"
        ):
            raise ValueError("Unsupported response language.")
        for name in ("request_id", "conversation_id", "owner_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")

        object.__setattr__(
            self,
            "generation_options",
            dict(self.generation_options),
        )
