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

    Optional methods, used by the gateway only when present:
    ``list_models()``, ``capabilities()`` and ``count_tokens(messages)``.
    Each returns None when the runtime cannot answer.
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
    """Base exception for model provider failures.

    ``code``, ``retryable`` and ``public_message`` are safe to show to clients.
    ``safe_to_retry`` is True only when the runtime certainly never received
    the request, so an automatic retry cannot duplicate a generation.
    """

    code = "internal_error"
    http_status = 502
    retryable = False
    public_message = "The model provider failed."

    def __init__(self, message: str = "", *, safe_to_retry: bool = False):
        super().__init__(message or self.public_message)
        self.safe_to_retry = safe_to_retry


class ProviderAuthenticationError(ProviderError):
    """Raised when an authenticated remote gateway rejects its credential."""

    code = "unauthorized"
    http_status = 401
    public_message = "Remote model gateway authentication failed."


class ProviderUnavailableError(ProviderError):
    """Raised when the configured provider cannot be reached."""

    code = "runtime_unavailable"
    http_status = 503
    retryable = True
    public_message = "The inference runtime is unavailable."


class ProviderTimeoutError(ProviderError):
    """Raised when a provider operation exceeds its allowed time."""

    code = "request_timeout"
    http_status = 504
    # The runtime may still be generating, so an immediate resend is unsafe.
    retryable = False
    public_message = "The model request timed out."


class ProviderResponseError(ProviderError):
    """Raised when a provider returns an unusable response."""

    public_message = "The inference runtime returned an unusable response."


class ProviderUnsupportedError(ProviderResponseError):
    """Raised when the runtime does not offer an endpoint."""


class ProviderRequestError(ProviderError):
    """Raised when the runtime rejects the request."""

    code = "invalid_request"
    http_status = 400
    public_message = "The inference runtime rejected the request."


class ContextLengthExceededError(ProviderError):
    code = "context_length_exceeded"
    http_status = 400
    public_message = "The request exceeds the model context limit."
