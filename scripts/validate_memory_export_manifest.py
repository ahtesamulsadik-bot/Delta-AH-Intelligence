import json
import re
import sys
from datetime import datetime
from pathlib import Path

SCHEMA_PATH = (
    Path(__file__).resolve().parents[1]
    / "schemas/memory/memory-export-manifest.schema.json"
)

REQUIRED = {
    "format", "format_version", "schema_version", "export_id",
    "exported_at", "owner_id", "record_count", "records_path",
    "records_sha256", "encryption"
}


def validate_manifest(data):
    errors = []

    if not isinstance(data, dict):
        return ["Manifest must be a JSON object."]

    missing = REQUIRED - data.keys()
    extra = data.keys() - REQUIRED

    if missing:
        errors.append("Missing fields: " + ", ".join(sorted(missing)))
    if extra:
        errors.append("Unexpected fields: " + ", ".join(sorted(extra)))

    if data.get("format") != "delta-memory-export":
        errors.append("Unsupported export format.")

    for field in ("format_version", "schema_version", "export_id", "owner_id"):
        if field in data:
            value = data[field]
            if not isinstance(value, str) or not value.strip():
                errors.append(f"{field} must be a non-empty string.")

    if "exported_at" in data:
        value = data["exported_at"]
        try:
            if not isinstance(value, str):
                raise ValueError
            datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            errors.append("exported_at must be a valid ISO date-time.")

    if "record_count" in data:
        value = data["record_count"]
        if type(value) is not int or value < 0:
            errors.append("record_count must be an integer >= 0.")

    if "records_path" in data:
        value = data["records_path"]
        if not isinstance(value, str) or not value.strip():
            errors.append("records_path must be a non-empty relative path.")
        else:
            path = Path(value)
            if path.is_absolute() or ".." in path.parts:
                errors.append("records_path must not escape the package.")

    if "records_sha256" in data:
        value = data["records_sha256"]
        if not isinstance(value, str) or not re.fullmatch(
            r"[a-fA-F0-9]{64}", value
        ):
            errors.append("records_sha256 must contain 64 hexadecimal characters.")

    if "encryption" in data:
        encryption = data["encryption"]
        if not isinstance(encryption, dict):
            errors.append("encryption must be an object.")
        else:
            if set(encryption) != {"encrypted", "algorithm"}:
                errors.append("Invalid encryption metadata fields.")
            if encryption.get("encrypted") is not True:
                errors.append("Unencrypted exports are not permitted.")
            algorithm = encryption.get("algorithm")
            if not isinstance(algorithm, str) or not algorithm.strip():
                errors.append("Encryption algorithm must be specified.")

    return errors


def main():
    if len(sys.argv) != 2:
        print("Usage: python scripts/validate_memory_export_manifest.py FILE.json")
        return 2

    path = Path(sys.argv[1])
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"File not found: {path}")
        return 2
    except json.JSONDecodeError as exc:
        print(f"Invalid JSON: {exc}")
        return 2

    errors = validate_manifest(data)
    if errors:
        print("EXPORT MANIFEST: INVALID")
        for error in errors:
            print(f"- {error}")
        return 1

    print("EXPORT MANIFEST: VALID")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
