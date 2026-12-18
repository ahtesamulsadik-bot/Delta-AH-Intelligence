"""Start the trusted Delta application API on localhost."""

import os
from pathlib import Path

from core.identity.context import load_identity
from core.model_gateway.config import GatewayConfig
from core.model_gateway.gateway import ModelGateway
from core.model_gateway.llama_cpp_adapter import LlamaCppAdapter
from core.runtime import DeltaRuntime
from core.application_api.server import create_application_server


ROOT = Path(__file__).resolve().parent
if os.name == "nt":
    DATA = Path(os.environ.get(
        "LOCALAPPDATA", str(Path.home() / "AppData" / "Local")
    )) / "AH Intelligence" / "Delta" / "data"
else:
    DATA = Path(os.environ.get("DELTA_DATA_DIR", str(ROOT / "data"))).expanduser()

OWNER_ID = os.environ.get("DELTA_OWNER_ID", "owner")
CREDENTIAL = Path(os.environ.get(
    "DELTA_CREDENTIAL_PATH", str(DATA / "owner.credential")
))
MEMORY = Path(os.environ.get(
    "DELTA_MEMORY_PATH", str(DATA / "encrypted-memory.bin")
))

DATA.mkdir(parents=True, exist_ok=True)
CREDENTIAL.parent.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("DELTA_CREDENTIAL_PATH", str(CREDENTIAL))
MEMORY.parent.mkdir(parents=True, exist_ok=True)

config = GatewayConfig(
    default_model=os.environ.get(
        "DELTA_MODEL", "qwen3-30b-a3b-q4_k_m"
    ),
    request_timeout_seconds=float(
        os.environ.get("DELTA_TIMEOUT", "120")
    ),
    max_input_tokens=(
        int(os.environ["DELTA_MAX_INPUT_TOKENS"])
        if os.environ.get("DELTA_MAX_INPUT_TOKENS") else None
    ),
    max_output_tokens=(
        int(os.environ["DELTA_MAX_OUTPUT_TOKENS"])
        if os.environ.get("DELTA_MAX_OUTPUT_TOKENS") else None
    ),
)

adapter = LlamaCppAdapter(
    os.environ.get("DELTA_LLAMA_URL", "http://127.0.0.1:8081"),
    timeout=config.request_timeout_seconds,
)
gateway = ModelGateway(adapter, config)
identity = load_identity(OWNER_ID)

runtime = DeltaRuntime(
    gateway=gateway,
    owner_id=OWNER_ID,
    credential_path=CREDENTIAL,
    memory_path=MEMORY,
    identity=identity,
)

server = create_application_server(runtime, identity)

print("Delta Application API listening on http://127.0.0.1:8765")
print("Press Ctrl+C to stop.")

try:
    server.serve_forever()
except KeyboardInterrupt:
    pass
finally:
    runtime.logout()
    server.server_close()
