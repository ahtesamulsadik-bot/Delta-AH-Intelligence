"""Provider-neutral interface for Delta model inference."""

from typing import Any, Mapping, Protocol, runtime_checkable


@runtime_checkable
class ProviderAdapter(Protocol):
    """
    Common interface for model runtime adapters.

    Implementations translate Delta gateway requests into the
    protocol required by a particular model runtime.

    Runtime-specific URLs, ports, GPU settings and payload formats
    must remain inside the concrete adapter implementation.
    """

    async def generate(
        self,
        request: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        """Generate a response using the configured model provider."""
        ...

    async def health(self) -> Mapping[str, Any]:
        """Return provider availability and capability information."""
        ...


class ProviderError(Exception):
    """Base exception for model provider failures."""


class ProviderUnavailableError(ProviderError):
    """Raised when the configured provider cannot be reached."""


class ProviderTimeoutError(ProviderError):
    """Raised when a provider operation exceeds its allowed time."""


class ProviderResponseError(ProviderError):
    """Raised when a provider returns an unusable response."""
