"""Bridge to the existing memory record validator (single source of truth)."""

import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


def load_script(name: str):
    spec = importlib.util.spec_from_file_location(
        f"delta_script_{name}", _SCRIPTS / f"{name}.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_validator = load_script("validate_memory_record")

CATEGORIES = frozenset(_validator.CATEGORIES)
STATUSES = frozenset(_validator.STATUSES)


class MemoryValidationError(ValueError):
    """Messages must never include memory content."""


def check_record(record) -> None:
    errors = _validator.validate_record(record)
    if errors:
        raise MemoryValidationError("Invalid memory record: " + " ".join(errors))
    try:
        json.dumps(record, allow_nan=False)
    except (TypeError, ValueError):
        raise MemoryValidationError("Memory record must be JSON serializable.") from None


def parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
