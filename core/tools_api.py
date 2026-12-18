"""Authenticated application API adapter for Batch 6 tool workflows."""
from __future__ import annotations

from pathlib import Path
import time

from core.tools import (
    ToolConflictError, ToolError, ToolPermissionError, ToolRegistryError, ToolService,
    WorkspaceError, TestRunnerError, build_tool_environment,
)


class ToolsApi:
    """Keeps per-session task state and a process-local permission environment."""
    ALLOWED_TESTS = {
        "tests.test_tools_security",
        "tests.test_gateway_schemas",
        "tests.test_language_router",
        "tests.test_identity_context",
        "tests.test_manifest_validator",
        "tests.test_memory_record",
        "tests.test_memory_retrieval",
        "tests.test_model_gateway",
        "tests.test_memory_security",
        "tests.test_memory_lifecycle",
        "tests.test_memory_session_security",
        "tests.test_memory_export_manifest",
    }

    def __init__(self, runtime, workspace_root=None):
        self.runtime = runtime
        data_root = Path(runtime.memory_path).expanduser().resolve().parent
        project_root = Path(getattr(runtime, "project_root",
                                    Path(__file__).resolve().parents[1])).expanduser()
        self.environment = build_tool_environment(
            workspace_root if workspace_root is not None else project_root,
            data_root / "audit" / "tool-audit.jsonl",
            self.ALLOWED_TESTS,
        )
        self._services = {}

    def drop_session(self, token):
        self._services.pop(token, None)

    def _service(self, token):
        if not isinstance(token, str) or not token:
            raise PermissionError("Authentication required.")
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
            owner_id=owner_id,
            actor_id=owner_id,
            session_validator=session.require_valid,
            registry=self.environment.registry,
            policy=self.environment.policy,
            confirmations=self.environment.confirmations,
            audit=self.environment.audit,
        )
        self._services[token] = service
        return service

    def handle_get(self, path, token):
        if path != "/api/v1/tools":
            return 404, {"error": "Endpoint not found."}
        try:
            return 200, {"tools": self._service(token).list_tools()}
        except PermissionError:
            return 401, {"error": "Authentication required."}
        except Exception:
            return 500, {"error": "Tool registry unavailable."}

    def handle_post(self, path, body, token):
        try:
            service = self._service(token)
            if not isinstance(body, dict):
                return 400, {"error": "A JSON object request body is required."}
            owner_id = self.runtime.authenticator.owner_id

            if path == "/api/v1/tools/permissions/grant":
                actor_id = body.get("actor_id", owner_id)
                capabilities = body.get("capabilities")
                ttl = body.get("expires_in_seconds", 900)
                if actor_id != owner_id:
                    return 403, {"error": "Only the authenticated owner actor is enabled in this batch."}
                if (not isinstance(capabilities, list) or not capabilities
                        or any(not isinstance(x, str) for x in capabilities)
                        or len(capabilities) > 8 or len(set(capabilities)) != len(capabilities)):
                    return 400, {"error": "A unique list of capabilities is required."}
                if type(ttl) is not int or not 60 <= ttl <= 3600:
                    return 400, {"error": "Permission expiry must be 60..3600 seconds."}
                service.policy.grant(
                    owner_id=owner_id, actor_id=actor_id, capabilities=set(capabilities),
                    expires_at=time.time() + ttl, requester_id=owner_id,
                    session_validator=service.session_validator,
                )
                service.audit.append(
                    "permissions_granted", owner_id=owner_id, actor_id=actor_id,
                    decision="owner_approved", status="active",
                    capability=",".join(sorted(capabilities)),
                )
                return 200, {"granted": True, "actor_id": actor_id,
                             "capabilities": capabilities, "expires_in_seconds": ttl}

            if path == "/api/v1/tools/permissions/revoke":
                actor_id = body.get("actor_id", owner_id)
                if actor_id != owner_id:
                    return 403, {"error": "Only the authenticated owner actor is enabled in this batch."}
                service.policy.revoke(
                    owner_id=owner_id, actor_id=actor_id, requester_id=owner_id,
                    session_validator=service.session_validator,
                )
                service.audit.append(
                    "permissions_revoked", owner_id=owner_id, actor_id=actor_id,
                    decision="owner_revoked", status="revoked",
                )
                return 200, {"revoked": True, "actor_id": actor_id}

            if path == "/api/v1/tools/tasks":
                tool_id = body.get("tool_id")
                arguments = body.get("arguments", {})
                idempotency_key = body.get("idempotency_key")
                if not isinstance(tool_id, str) or not isinstance(arguments, dict):
                    return 400, {"error": "tool_id and object arguments are required."}
                try:
                    result = service.plan(tool_id, arguments, idempotency_key=idempotency_key)
                    return (200 if result.get("idempotent_replay") else 201), result
                except ToolRegistryError:
                    return 404, {"error": "Unknown tool."}
                except ToolConflictError:
                    return 409, {"error": "Idempotency key conflicts with an earlier request."}
                except ToolError:
                    return 429, {"error": "Task capacity reached; finish pending work before retrying."}
                except (ValueError, TypeError):
                    return 400, {"error": "Invalid tool arguments or idempotency key."}

            parts = path.strip("/").split("/")
            if len(parts) == 6 and parts[:4] == ["api", "v1", "tools", "tasks"]:
                task_id, action = parts[4], parts[5]
                if action == "confirm":
                    try:
                        return 200, service.request_confirmation(task_id)
                    except ToolPermissionError:
                        return 403, {"error": "Permission denied."}
                    except ToolError:
                        return 400, {"error": "Task cannot be confirmed."}
                if action == "execute":
                    confirmation = body.get("confirmation_token")
                    try:
                        return 200, service.execute(task_id, confirmation)
                    except ToolPermissionError:
                        return 403, {"error": "Permission or confirmation denied."}
                    except ToolError:
                        return 400, {"error": "Task execution failed or task is no longer available."}
            return 404, {"error": "Endpoint not found."}
        except PermissionError:
            return 401, {"error": "Authentication required."}
        except (ValueError, TypeError):
            return 400, {"error": "Invalid tool request."}
        except Exception:
            return 500, {"error": "Tool operation failed."}
