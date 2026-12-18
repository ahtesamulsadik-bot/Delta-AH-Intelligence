"""Client-safe error normalization (schemas/model_gateway/error.schema.json)."""

from .provider import ProviderError


class InvalidRequestError(ValueError, TypeError):
    """Raised for invalid caller input. The message is safe to show."""


class ModelNotFoundError(InvalidRequestError):
    """Raised when the requested model is not served by this gateway."""


def error_body(code: str, message: str, request_id: str, retryable: bool = False):
    return {
        "error": {
            "code": code,
            "message": message,
            "request_id": request_id,
            "retryable": retryable,
        }
    }


def normalize_error(exc: BaseException, request_id: str):
    """Return ``(http_status, body)`` without leaking internal details."""
    if isinstance(exc, ModelNotFoundError):
        return 404, error_body("model_not_found", str(exc), request_id)
    if isinstance(exc, InvalidRequestError):
        return 400, error_body("invalid_request", str(exc), request_id)
    if isinstance(exc, ProviderError):
        return exc.http_status, error_body(
            exc.code, exc.public_message, request_id, exc.retryable
        )
    return 500, error_body("internal_error", "Internal gateway error.", request_id)
