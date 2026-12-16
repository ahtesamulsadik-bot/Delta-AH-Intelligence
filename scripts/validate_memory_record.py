import json
import sys
from datetime import datetime
from pathlib import Path

SCHEMA_PATH = (
    Path(__file__).resolve().parents[1]
    / "schemas/memory/memory-record.schema.json"
)

REQUIRED = {
    "memory_id", "owner_id", "category", "content",
    "created_at", "updated_at", "source", "version",
    "status", "sensitivity"
}

CATEGORIES = {
    "conversation",
    "long_term_personal",
    "working",
    "knowledge"
}

STATUSES = {"active", "archived", "deleted"}


def validate_record(record):
    errors = []

    if not isinstance(record, dict):
        return ["Record must be a JSON object."]

    missing = REQUIRED - record.keys()
    extra = record.keys() - REQUIRED

    if missing:
        errors.append("Missing fields: " + ", ".join(sorted(missing)))

    if extra:
        errors.append("Unexpected fields: " + ", ".join(sorted(extra)))

    for field in ("memory_id", "owner_id", "sensitivity"):
        if field in record:
            value = record[field]
            if not isinstance(value, str) or not value.strip():
                errors.append(f"{field} must be a non-empty string.")

    if "category" in record:
        if record["category"] not in CATEGORIES:
            errors.append("Invalid memory category.")

    if "status" in record:
        if record["status"] not in STATUSES:
            errors.append("Invalid memory status.")

    if "version" in record:
        value = record["version"]
        if type(value) is not int or value < 1:
            errors.append("version must be an integer >= 1.")

    if "source" in record:
        value = record["source"]
        if not (
            (isinstance(value, str) and value.strip())
            or isinstance(value, dict)
        ):
            errors.append("source must be a non-empty string or object.")

    for field in ("created_at", "updated_at"):
        if field in record:
            value = record[field]
            if not isinstance(value, str):
                errors.append(f"{field} must be an ISO date-time string.")
                continue
            try:
                datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError:
                errors.append(f"{field} is not a valid ISO date-time.")

    return errors


def main():
    if len(sys.argv) != 2:
        print("Usage: python scripts/validate_memory_record.py FILE.json")
        return 2

    path = Path(sys.argv[1])

    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"File not found: {path}")
        return 2
    except json.JSONDecodeError as exc:
        print(f"Invalid JSON: {exc}")
        return 2

    errors = validate_record(record)

    if errors:
        print("MEMORY RECORD: INVALID")
        for error in errors:
            print(f"- {error}")
        return 1

    print("MEMORY RECORD: VALID")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
