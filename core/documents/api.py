"""Authenticated task and permission API for Batch 7 document workflows."""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import os
from pathlib import Path
import time

from core.documents import (
    DocumentGenerator, DocumentIngestor, DocumentLibrary, DocumentSearchError,
    DocumentWorkspace, DocumentWorkspaceError, WebResearchAdapter, WebResearchError,
)
from core.documents.encrypted_library import EncryptedDocumentLibrary
from core.tools import (
    ConfirmationStore, PermissionPolicy, ToolConflictError, ToolError,
    ToolPermissionError, ToolRegistry, ToolRegistryError, ToolService, ToolSpec,
)


MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_UPLOAD_BASE64_CHARS = ((MAX_UPLOAD_BYTES + 2) // 3) * 4


class DocumentPermissionPolicy(PermissionPolicy):
    ALLOWED_CAPABILITIES = PermissionPolicy.ALLOWED_CAPABILITIES | frozenset({
        "documents.read", "documents.write", "web.research",
    })

    def grant(self, *, owner_id, actor_id, capabilities, expires_at,
              requester_id, session_validator):
        # Separate UI grant buttons add capabilities instead of silently
        # replacing the owner's still-active document permissions.
        with self._lock:
            existing = self._grants.get((owner_id, actor_id))
            if existing is not None and existing.expires_at > time.time():
                capabilities = set(capabilities) | set(existing.capabilities)
            return super().grant(
                owner_id=owner_id, actor_id=actor_id, capabilities=capabilities,
                expires_at=expires_at, requester_id=requester_id,
                session_validator=session_validator,
            )


def _update_validator(workspace_provider):
    def validate(values):
        result = _validate(("path", "content", "expected_sha256"))(values)
        expected = result["expected_sha256"]
        if (not isinstance(expected, str) or len(expected) != 64
                or any(char not in "0123456789abcdef" for char in expected)):
            raise ValueError("A lowercase SHA-256 value is required.")
        current = workspace_provider().read_bytes(result["path"])
        if not hmac.compare_digest(hashlib.sha256(current).hexdigest(), expected):
            raise DocumentWorkspaceError("File changed; read the latest version before updating.")
        return result
    return validate


def _move_validator(workspace_provider):
    def validate(values):
        result = _validate(("source_path", "destination_path"))(values)
        result["expected_sha256"] = hashlib.sha256(
            workspace_provider().read_bytes(result["source_path"])
        ).hexdigest()
        return result
    return validate


def _validate(required, optional=()):
    def validate(values):
        if not isinstance(values, dict) or set(values) - set(required) - set(optional):
            raise ValueError("Unexpected arguments.")
        if not set(required).issubset(values):
            raise ValueError("Required arguments are missing.")
        result = dict(values)
        for key in ("path", "source_path", "destination_path", "url", "query"):
            if key in result and (not isinstance(result[key], str)
                                  or (not result[key] and key != "path")
                                  or len(result[key]) > 2048):
                raise ValueError("Invalid path, URL or query.")
        if "content" in result and (
            not isinstance(result["content"], str)
            or len(result["content"].encode("utf-8")) > 256_000
        ):
            raise ValueError("Invalid or oversized content.")
        if "allow_overwrite" in result and type(result["allow_overwrite"]) is not bool:
            raise ValueError("allow_overwrite must be boolean.")
        if "recursive" in result and type(result["recursive"]) is not bool:
            raise ValueError("recursive must be boolean.")
        if "limit" in result and (type(result["limit"]) is not int or not 1 <= result["limit"] <= 20):
            raise ValueError("Invalid search limit.")
        if "max_files" in result and (
            type(result["max_files"]) is not int or not 1 <= result["max_files"] <= 5000
        ):
            raise ValueError("Invalid duplicate scan limit.")
        return result
    return validate


class DocumentsApi:
    """Keeps per-session task plans; all actions pass the Batch 6 task service."""

    def __init__(self, runtime, tools_api, workspace_root=None):
        self.runtime = runtime
        self.tools_api = tools_api
        if workspace_root is None:
            workspace_root = os.environ.get("DELTA_DOCUMENT_WORKSPACE")
            if workspace_root is None:
                workspace_root = getattr(
                    runtime, "project_root", Path(__file__).resolve().parents[2] / "workspace"
                )
        self.workspace = DocumentWorkspace(workspace_root)
        self.ingestor = DocumentIngestor(self.workspace)
        self.generator = DocumentGenerator(self.workspace)
        self.library = DocumentLibrary()
        self._library_session_id = None
        self.web = WebResearchAdapter()
        self.policy = DocumentPermissionPolicy()
        # Batch 7 has its own one-use tickets so logout can revoke them without
        # touching unrelated Batch 6 tool confirmations.
        self.confirmations = ConfirmationStore()
        self.audit = tools_api.environment.audit
        self.registry = self._build_registry()
        self._services = {}

    def _build_registry(self):
        registry = ToolRegistry()
        registry.register(ToolSpec(
            "files.list", "List owner workspace files", "workspace.read", False,
            _validate((), ("path", "recursive")),
            lambda a: {"entries": self.workspace.list(
                a.get("path", ""), recursive=a.get("recursive", False))},
        ))
        registry.register(ToolSpec(
            "files.read", "Read a bounded UTF-8 workspace file", "workspace.read", False,
            _validate(("path",)),
            self._read_file,
        ))
        registry.register(ToolSpec(
            "files.update", "Update an existing file only if its confirmed SHA-256 still matches",
            "workspace.write", True,
            _update_validator(lambda: self.workspace),
            lambda a: self.workspace.update_text(
                a["path"], a["content"], expected_sha256=a["expected_sha256"]),
        ))
        registry.register(ToolSpec(
            "files.write", "Create a new workspace file", "workspace.write", True,
            _validate(("path", "content")),
            lambda a: self.workspace.write_text(a["path"], a["content"]),
        ))
        registry.register(ToolSpec(
            "files.move", "Move a workspace file to organize folders without overwriting",
            "workspace.write", True,
            _move_validator(lambda: self.workspace),
            lambda a: self.workspace.move(
                a["source_path"], a["destination_path"],
                expected_sha256=a["expected_sha256"]),
        ))
        registry.register(ToolSpec(
            "files.duplicates.preview", "Preview same-content duplicate files without deleting",
            "workspace.read", False,
            _validate((), ("max_files",)),
            lambda a: self.workspace.duplicate_preview(max_files=a.get("max_files", 5000)),
        ))
        registry.register(ToolSpec(
            "documents.ingest", "Extract text from a supported owner document",
            "documents.read", False,
            _validate(("path",)),
            self._ingest,
        ))
        registry.register(ToolSpec(
            "documents.search", "Search ingested documents and captured web sources",
            "documents.read", False,
            _validate(("query",), ("limit",)),
            lambda a: {"results": self.library.search(a["query"], limit=a.get("limit", 10))},
        ))
        registry.register(ToolSpec(
            "documents.generate", "Create a bounded TXT, Markdown or DOCX document",
            "documents.write", True,
            _validate(("path", "content")),
            self._generate,
        ))
        registry.register(ToolSpec(
            "web.search", "Search public web results for research sources",
            "web.research", False,
            _validate(("query",), ("limit",)),
            lambda a: self.web.search(a["query"], limit=a.get("limit", 5)),
        ))
        registry.register(ToolSpec(
            "web.fetch", "Fetch and capture a public web page",
            "web.research", False,
            _validate(("url",)),
            self._fetch_source,
        ))
        registry.seal()
        return registry

    def _read_file(self, arguments):
        raw = self.workspace.read_bytes(arguments["path"])
        try:
            content = raw.decode("utf-8")
        except UnicodeError:
            raise DocumentWorkspaceError("File is not valid UTF-8 text.") from None
        return {
            "path": arguments["path"], "content": content,
            "sha256": hashlib.sha256(raw).hexdigest(),
        }

    def _ingest(self, arguments):
        document = self.ingestor.ingest(arguments["path"])
        indexed = self.library.add_document(document)
        return {
            **indexed, "path": document.path, "title": document.title,
            "media_type": document.media_type, "size": document.size,
            "sha256": document.sha256, "extracted_characters": len(document.text),
        }

    def _generate(self, arguments):
        return self.generator.generate(arguments["path"], arguments["content"])

    def _fetch_source(self, arguments):
        source = self.web.fetch(arguments["url"])
        self.library.add_source(
            source_id=source.source_id, title=source.title, text=source.text,
            url=source.url, captured_at=source.retrieved_at,
        )
        return {
            "source_id": source.source_id, "url": source.url, "title": source.title,
            "retrieved_at": source.retrieved_at, "content_type": source.content_type,
            "size": source.size, "sha256": source.sha256,
            "extracted_characters": len(source.text),
            "preview": source.text[:500],
        }

    def _ensure_library(self, session):
        session.require_valid()
        if self._library_session_id != session.session_id:
            legacy_path = self.workspace.root / "data" / "document-library.sqlite3"
            encrypted_path = self.workspace.root / "data" / "document-library.enc"
            # Bind workspace file encryption to the authenticated owner session.
            # Existing plaintext files are migrated atomically before tools can run.
            from core.documents.encrypted_workspace import EncryptedDocumentWorkspace
            encrypted_workspace = EncryptedDocumentWorkspace(
                self.workspace.root, sealer=session.sealer("documents")
            )
            self.workspace = encrypted_workspace
            self.ingestor = DocumentIngestor(self.workspace)
            self.generator = DocumentGenerator(self.workspace)
            self.library = EncryptedDocumentLibrary(
                storage_path=encrypted_path, owner_id=self.runtime.authenticator.owner_id,
                sealer=session.sealer("documents"), legacy_path=legacy_path,
            )
            self._library_session_id = session.session_id

    def export_profile_state(self):
        session = self.runtime.session
        if session is None:
            raise PermissionError("Authentication required.")
        self._ensure_library(session)
        return self.library.export_records()

    def restore_profile_state(self, records):
        session = self.runtime.session
        if session is None:
            raise PermissionError("Authentication required.")
        self._ensure_library(session)
        self.library.replace_records(records)

    def _service(self, token):
        if not isinstance(token, str) or not token:
            raise PermissionError("Authentication required.")
        session = self.runtime.session
        if session is None:
            raise PermissionError("Authentication required.")
        session.require_valid()
        self._ensure_library(session)
        service = self._services.get(token)
        if service is not None:
            service.session_validator()
            return service
        session = self.runtime.session
        if session is None:
            raise PermissionError("Authentication required.")
        session.require_valid()
        owner_id = self.runtime.authenticator.owner_id
        service = ToolService(
            owner_id=owner_id, actor_id=owner_id,
            session_validator=session.require_valid,
            registry=self.registry, policy=self.policy,
            confirmations=self.confirmations, audit=self.audit,
        )
        self._services[token] = service
        return service

    def drop_session(self, token):
        self._services.pop(token, None)
        # Permissions and confirmations are process-local and must not survive
        # an owner logout or token revocation.
        with self.policy._lock:
            self.policy._grants.clear()
        with self.confirmations._lock:
            self.confirmations._tickets.clear()

    def handle_get(self, path, token):
        if path != "/api/v1/documents/tools":
            return 404, {"error": "Endpoint not found."}
        try:
            return 200, {"tools": self._service(token).list_tools()}
        except PermissionError:
            return 401, {"error": "Authentication required."}
        except Exception:
            return 500, {"error": "Document tools unavailable."}

    def handle_post(self, path, body, token):
        try:
            service = self._service(token)
            if not isinstance(body, dict):
                return 400, {"error": "A JSON object request body is required."}
            owner_id = self.runtime.authenticator.owner_id

            if path == "/api/v1/documents/permissions/grant":
                capabilities = body.get("capabilities")
                ttl = body.get("expires_in_seconds", 900)
                if (not isinstance(capabilities, list) or not capabilities
                        or any(not isinstance(x, str) for x in capabilities)
                        or len(capabilities) > 8 or len(set(capabilities)) != len(capabilities)):
                    return 400, {"error": "A unique list of capabilities is required."}
                if type(ttl) is not int or not 60 <= ttl <= 3600:
                    return 400, {"error": "Permission expiry must be 60..3600 seconds."}
                service.audit.append(
                    "permissions_grant_authorized", owner_id=owner_id, actor_id=owner_id,
                    decision="owner_approved", status="requested",
                    capability=",".join(sorted(capabilities)),
                )
                service.policy.grant(
                    owner_id=owner_id, actor_id=owner_id, capabilities=set(capabilities),
                    expires_at=time.time() + ttl, requester_id=owner_id,
                    session_validator=service.session_validator,
                )
                return 200, {"granted": True, "capabilities": capabilities,
                             "expires_in_seconds": ttl}

            if path == "/api/v1/documents/permissions/revoke":
                service.audit.append(
                    "permissions_revoke_authorized", owner_id=owner_id, actor_id=owner_id,
                    decision="owner_approved", status="requested",
                )
                service.policy.revoke(
                    owner_id=owner_id, actor_id=owner_id, requester_id=owner_id,
                    session_validator=service.session_validator,
                )
                return 200, {"revoked": True}

            if path == "/api/v1/documents/uploads/prepare":
                file_path = body.get("path")
                size = body.get("size")
                digest = body.get("sha256")
                if (not isinstance(file_path, str) or not file_path or len(file_path) > 1024
                        or type(size) is not int or not 1 <= size <= MAX_UPLOAD_BYTES
                        or not isinstance(digest, str) or len(digest) != 64
                        or any(ch not in "0123456789abcdef" for ch in digest.casefold())):
                    return 400, {"error": "Invalid upload metadata or file exceeds 5 MiB."}
                try:
                    _relative, upload_target = self.workspace._resolve(file_path, allow_missing=True)
                    if upload_target.exists():
                        return 409, {"error": "Upload target already exists; overwrites are disabled."}
                except DocumentWorkspaceError:
                    return 400, {"error": "Upload path is outside the permitted workspace."}
                try:
                    service.policy.require(
                        owner_id=owner_id, actor_id=owner_id, capability="workspace.write",
                        session_validator=service.session_validator,
                    )
                    payload = {"action": "files.upload", "path": file_path,
                               "size": size, "sha256": digest.casefold()}
                    service.audit.append(
                        "upload_confirmation_requested", tool_id="files.upload",
                        owner_id=owner_id, actor_id=owner_id,
                        decision="awaiting_owner_confirmation", status="pending",
                        capability="workspace.write",
                    )
                    ticket = self.confirmations.issue(
                        owner_id=owner_id, actor_id=owner_id, payload=payload
                    )
                    return 200, {"confirmation_token": ticket,
                                 "expires_in_seconds": self.confirmations.ttl_seconds}
                except ToolPermissionError:
                    return 403, {"error": "File-write permission is not granted."}
                except ToolError:
                    return 429, {"error": "Upload confirmation capacity reached."}

            if path == "/api/v1/documents/uploads/commit":
                file_path = body.get("path")
                size = body.get("size")
                digest = body.get("sha256")
                encoded = body.get("content_base64")
                token_value = body.get("confirmation_token")
                if (not isinstance(file_path, str) or not file_path or len(file_path) > 1024
                        or type(size) is not int or not 1 <= size <= MAX_UPLOAD_BYTES
                        or not isinstance(digest, str) or len(digest) != 64
                        or not isinstance(encoded, str) or len(encoded) > MAX_UPLOAD_BASE64_CHARS
                        or not isinstance(token_value, str)):
                    return 400, {"error": "Invalid upload payload."}
                try:
                    raw = base64.b64decode(encoded, validate=True)
                except (ValueError, binascii.Error):
                    return 400, {"error": "Invalid base64 upload content."}
                if len(raw) != size or not hmac.compare_digest(
                    hashlib.sha256(raw).hexdigest(), digest.casefold()
                ):
                    return 400, {"error": "Uploaded file does not match the approved size and hash."}
                payload = {"action": "files.upload", "path": file_path,
                           "size": size, "sha256": digest.casefold()}
                try:
                    service.policy.require(
                        owner_id=owner_id, actor_id=owner_id, capability="workspace.write",
                        session_validator=service.session_validator,
                    )
                    self.confirmations.consume(
                        token_value, owner_id=owner_id, actor_id=owner_id, payload=payload
                    )
                except ToolPermissionError:
                    return 403, {"error": "Permission or upload confirmation denied."}
                service.audit.append(
                    "tool_started", tool_id="files.upload", owner_id=owner_id,
                    actor_id=owner_id, decision="allowed", status="started",
                    capability="workspace.write",
                )
                started = time.monotonic()
                try:
                    result = self.workspace.write_bytes(file_path, raw)
                    service.audit.append(
                        "tool_completed", tool_id="files.upload", owner_id=owner_id,
                        actor_id=owner_id, decision="allowed", status="completed",
                        capability="workspace.write",
                        duration_ms=int((time.monotonic() - started) * 1000),
                    )
                    return 201, {"uploaded": True, **result}
                except Exception:
                    try:
                        service.audit.append(
                            "tool_failed", tool_id="files.upload", owner_id=owner_id,
                            actor_id=owner_id, decision="allowed", status="failed",
                            capability="workspace.write", reason_code="upload_failed",
                            duration_ms=int((time.monotonic() - started) * 1000),
                        )
                    except Exception:
                        return 500, {"error": "Upload failed and audit persistence is unavailable."}
                    return 400, {"error": "Upload could not be written to the workspace."}

            if path == "/api/v1/documents/tasks":
                tool_id = body.get("tool_id")
                arguments = body.get("arguments", {})
                idempotency_key = body.get("idempotency_key")
                if not isinstance(tool_id, str) or not isinstance(arguments, dict):
                    return 400, {"error": "tool_id and object arguments are required."}
                try:
                    result = service.plan(tool_id, arguments, idempotency_key=idempotency_key)
                    return (200 if result.get("idempotent_replay") else 201), result
                except ToolRegistryError:
                    return 404, {"error": "Unknown document tool."}
                except ToolConflictError:
                    return 409, {"error": "Idempotency key conflicts with an earlier document task."}
                except ToolError:
                    return 429, {"error": "Document task capacity reached."}

            parts = path.strip("/").split("/")
            if len(parts) == 6 and parts[:4] == ["api", "v1", "documents", "tasks"]:
                task_id, action = parts[4], parts[5]
                if action == "confirm":
                    try:
                        return 200, service.request_confirmation(task_id)
                    except ToolPermissionError:
                        return 403, {"error": "Permission denied."}
                    except ToolError:
                        return 400, {"error": "Task cannot be confirmed."}
                if action == "execute":
                    try:
                        return 200, service.execute(task_id, body.get("confirmation_token"))
                    except ToolPermissionError:
                        return 403, {"error": "Permission or confirmation denied."}
                    except ToolError:
                        return 400, {"error": "Task execution failed or task is no longer available."}
            return 404, {"error": "Endpoint not found."}
        except PermissionError:
            return 401, {"error": "Authentication required."}
        except (ValueError, TypeError, DocumentSearchError):
            return 400, {"error": "Invalid document request."}
        except (DocumentWorkspaceError, WebResearchError):
            return 400, {"error": "Document operation rejected or unavailable."}
        except Exception:
            return 500, {"error": "Document operation failed."}
