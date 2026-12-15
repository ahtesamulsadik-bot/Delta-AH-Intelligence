import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "config" / "delta.identity.json"

def validate():
    errors = []

    try:
        data = json.loads(MANIFEST.read_text())
    except Exception as exc:
        print(f"JSON ERROR: {exc}")
        return False

    required = ["manifest_version", "project", "identity",
                "model", "security", "systems", "roadmap"]

    for key in required:
        if key not in data:
            errors.append(f"Missing required section: {key}")

    systems = data.get("systems", [])
    roadmap = data.get("roadmap", [])

    if len(systems) != 20:
        errors.append(f"Expected 20 systems, found {len(systems)}")

    if len(roadmap) != 10:
        errors.append(f"Expected 10 batches, found {len(roadmap)}")

    system_ids = [x.get("id") for x in systems]
    if sorted(system_ids) != list(range(1, 21)):
        errors.append("System IDs must be unique and numbered 1-20")

    batch_ids = [x.get("batch") for x in roadmap]
    if sorted(batch_ids) != list(range(1, 11)):
        errors.append("Batch IDs must be unique and numbered 1-10")

    if data.get("project", {}).get("name") != "Delta":
        errors.append("Invalid project identity")

    if data.get("model", {}).get("primary_candidate") != "Qwen3-30B-A3B":
        errors.append("Unexpected primary model candidate")

    for batch in roadmap:
        if not batch.get("name") or not batch.get("status"):
            errors.append(f"Incomplete batch entry: {batch}")

    if errors:
        print("DELTA MANIFEST VALIDATION: FAILED")
        for error in errors:
            print(" -", error)
        return False

    print("=== DELTA MANIFEST VALIDATION ===")
    print("JSON structure: PASS")
    print("Project identity: PASS")
    print("20 systems: PASS")
    print("10 roadmap batches: PASS")
    print("Unique IDs: PASS")
    print("Required sections: PASS")
    print("RESULT: ALL CHECKS PASSED")
    return True

if __name__ == "__main__":
    sys.exit(0 if validate() else 1)
