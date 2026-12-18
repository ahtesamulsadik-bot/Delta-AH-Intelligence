"""Normalized response contract for Delta model providers."""

from dataclasses import dataclass, field
from typing import Any, Mapping


@dataclass(frozen=True)
class GatewayResponse:
    request_id: str
    conversation_id: str
    model: str
    content: str
    finish_reason: str
    usage: Mapping[str, Any] = field(default_factory=dict)
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        for name in (
            "request_id",
            "conversation_id",
            "model",
            "content",
            "finish_reason",
        ):
            if not isinstance(getattr(self, name), str):
                raise TypeError(f"{name} must be a string.")
