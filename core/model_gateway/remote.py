"""Owner-configured HTTPS connection to a remote Delta Model Gateway."""

from .config import GatewayConfig
from .gateway import ModelGateway
from .llama_cpp_adapter import LlamaCppAdapter


def configure_remote_gateway(runtime, *, endpoint: str, model: str, token: str):
    """Validate and install an authenticated remote gateway in memory only."""
    if not isinstance(endpoint, str) or not endpoint.strip():
        raise ValueError("A remote HTTPS gateway endpoint is required.")
    if not isinstance(model, str) or not 1 <= len(model.strip()) <= 128:
        raise ValueError("Model name must contain 1-128 characters.")
    if not isinstance(token, str) or not 32 <= len(token) <= 512:
        raise ValueError("Gateway token must contain 32-512 characters.")

    config = GatewayConfig(default_model=model.strip(), request_timeout_seconds=120.0)
    adapter = LlamaCppAdapter(
        endpoint.strip(), timeout=config.request_timeout_seconds, bearer_token=token
    )
    runtime.gateway = ModelGateway(adapter, config)
    runtime.model_gateway_configured = True
    return {"configured": True, "model": config.default_model}

