"""Runtime-independent Delta model gateway configuration."""

from dataclasses import dataclass


@dataclass(frozen=True)
class GatewayConfig:
    default_model: str
    request_timeout_seconds: float = 120.0
    max_retries: int = 1
    max_input_tokens: int | None = None
    max_output_tokens: int | None = None

    def __post_init__(self):
        if not self.default_model.strip():
            raise ValueError("default_model cannot be empty.")
        if self.request_timeout_seconds <= 0:
            raise ValueError("request timeout must be positive.")
        if self.max_retries < 0:
            raise ValueError("max_retries cannot be negative.")
        for name in ("max_input_tokens", "max_output_tokens"):
            value = getattr(self, name)
            if value is not None and value < 1:
                raise ValueError(f"{name} must be positive or None.")
