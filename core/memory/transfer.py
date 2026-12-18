"""Encrypted export / import following MEMORY_EXPORT_IMPORT_CONTRACT.md.

No cryptography lives here. The caller must supply a PackageSealer backed by
an established authenticated-encryption library.
"""

import base64
import hashlib
import json
import uuid
from dataclasses import dataclass
from typing import Protocol

from .privacy import contains_secret
from .record import MemoryValidationError, check_record, load_script
from .retrieval import topic_of

_manifest = load_script("validate_memory_export_manifest")

FORMAT_VERSION = "1.0.0"
SCHEMA_VERSION = "1.0"
RECORDS_PATH = "data/memory-records.json"


class PackageSealer(Protocol):
    algorithm: str

    def seal(self, plaintext: bytes) -> bytes: ...

    def open(self, sealed: bytes) -> bytes:
        """Must raise if the data is not authentic."""
        ...


class MemoryImportError(ValueError):
    pass


@dataclass(frozen=True)
class ImportPlan:
    records: tuple
    new: tuple
    duplicates: tuple
    conflicts: tuple
    blocked: tuple  # deleted locally; never reintroduced


def _check_sealer_for_service(service, sealer):
    if service.require_authenticated and getattr(sealer, "algorithm", None) != "AES-256-GCM":
        raise MemoryValidationError("Production memory transfer requires AES-256-GCM.")


def export_memory(service, access, sealer: PackageSealer) -> bytes:
    service.check_access(access)
    _check_sealer_for_service(service, sealer)
    access.require_owner("export memory")
    records = sorted(service.store.all(), key=lambda r: r["memory_id"])
    for record in records:
        check_record(record)
        if contains_secret(record["content"]) or contains_secret(record["source"]):
            raise MemoryValidationError("Export stopped: credential detected.")
    data = json.dumps(records, ensure_ascii=False, sort_keys=True).encode("utf-8")
    manifest = {
        "format": "delta-memory-export",
        "format_version": FORMAT_VERSION,
        "schema_version": SCHEMA_VERSION,
        "export_id": f"export_{uuid.uuid4().hex}",
        "exported_at": service.now(),
        "owner_id": service.store.owner_id,
        "record_count": len(records),
        "records_path": RECORDS_PATH,
        "records_sha256": hashlib.sha256(data).hexdigest(),
        "encryption": {"encrypted": True, "algorithm": sealer.algorithm},
    }
    if _manifest.validate_manifest(manifest):
        raise MemoryValidationError("Export manifest is invalid.")
    package = json.dumps({
        "manifest": manifest,
        "records": base64.b64encode(data).decode("ascii"),
    }).encode("utf-8")
    sealed = sealer.seal(package)
    if sealer.open(sealed) != package:
        raise MemoryValidationError("Export verification failed.")
    service.audit("export", len(records))
    return sealed


def _read_package(owner_id, sealed, sealer):
    try:
        package = json.loads(sealer.open(sealed))
        manifest = package["manifest"]
        data = base64.b64decode(package["records"], validate=True)
        records = json.loads(data)
    except Exception:
        # "from None": decrypted data must not leak through tracebacks.
        raise MemoryImportError("Package cannot be opened or parsed.") from None
    if _manifest.validate_manifest(manifest):
        raise MemoryImportError("Invalid manifest.")
    if (manifest["format_version"] != FORMAT_VERSION
            or manifest["schema_version"] != SCHEMA_VERSION
            or manifest["records_path"] != RECORDS_PATH):
        raise MemoryImportError("Unsupported package version or layout.")
    if hashlib.sha256(data).hexdigest() != manifest["records_sha256"].lower():
        raise MemoryImportError("Checksum mismatch.")
    if manifest["owner_id"] != owner_id:
        raise MemoryImportError("Package belongs to a different owner.")
    if not isinstance(records, list) or len(records) != manifest["record_count"]:
        raise MemoryImportError("Record count mismatch.")
    seen = set()
    for record in records:
        try:
            check_record(record)
        except MemoryValidationError:
            raise MemoryImportError("Package contains an invalid record.") from None
        if record["owner_id"] != owner_id or record["memory_id"] in seen:
            raise MemoryImportError("Wrong owner or repeated record ID.")
        seen.add(record["memory_id"])
        if record["category"] == "working":
            raise MemoryImportError("Working memory cannot be imported.")
        if record["status"] == "deleted" and record["content"] is not None:
            raise MemoryImportError("Deleted records must have no content.")
        if contains_secret(record["content"]) or contains_secret(record["source"]):
            raise MemoryImportError("Package contains a credential.")
    return records


def _classify(store, records) -> ImportPlan:
    groups = {"new": [], "duplicates": [], "conflicts": [], "blocked": []}
    for record in records:
        local = store.get(record["memory_id"])
        if local is None:
            topic = topic_of(record)
            contradicts = (
                topic is not None and record["status"] == "active"
                and any(other["status"] == "active" and topic_of(other) == topic
                        and other["content"] != record["content"]
                        for other in [*store.all(), *records]
                        if other["memory_id"] != record["memory_id"])
            )
            group = "conflicts" if contradicts else "new"
        elif local == record:
            group = "duplicates"
        elif local["status"] == "deleted":
            group = "blocked"
        else:
            group = "conflicts"
        groups[group].append(record["memory_id"])
    return ImportPlan(tuple(records),
                      **{key: tuple(value) for key, value in groups.items()})


def preview_import(service, access, sealed, sealer) -> ImportPlan:
    """Dry run: changes nothing."""
    service.check_access(access)
    _check_sealer_for_service(service, sealer)
    access.require_owner("import memory")
    return _classify(service.store,
                     _read_package(service.store.owner_id, sealed, sealer))


def apply_import(service, access, plan: ImportPlan, *, owner_approved: bool,
                 skip_conflicts: bool = False) -> int:
    service.check_access(access)
    access.require_owner("import memory")
    if owner_approved is not True:
        raise MemoryImportError("Owner approval is required.")
    current = _classify(service.store, plan.records)  # store may have changed
    if current.conflicts and not skip_conflicts:
        raise MemoryImportError("Conflicts need review; nothing was imported.")
    accepted = [r for r in current.records if r["memory_id"] in set(current.new)]
    service.store.put_many(accepted)
    service.audit("import", len(accepted))
    return len(accepted)
