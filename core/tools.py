"""Delta Batch 6: bounded tools, permissions, audit and coding workspace.

The restricted runner is for trusted project tests only; it is not an OS sandbox.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import re
import secrets
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
import uuid

from core.file_security import secure_private_path


class ToolError(RuntimeError):
    pass


class ToolConflictError(ToolError):
    pass


class ToolPermissionError(PermissionError):
    pass


class WorkspaceError(ValueError):
    pass


class ToolRegistryError(ValueError):
    pass


class TestRunnerError(ValueError):
    pass


@dataclass(frozen=True)
class ToolSpec:
    tool_id: str
    description: str
    capability: str
    requires_confirmation: bool
    validate: object
    handler: object


class ToolRegistry:
    _ID = re.compile(r"^[a-z][a-z0-9_.-]{1,63}$")

    def __init__(self):
        self._tools = {}
        self._sealed = False

    def register(self, spec):
        if self._sealed or not isinstance(spec, ToolSpec):
            raise ToolRegistryError("Registry is sealed or tool spec is invalid.")
        if not self._ID.fullmatch(spec.tool_id) or spec.tool_id in self._tools:
            raise ToolRegistryError("Tool ID is invalid or already registered.")
        if not callable(spec.validate) or not callable(spec.handler):
            raise ToolRegistryError("Tool validator and handler must be callable.")
        self._tools[spec.tool_id] = spec

    def seal(self):
        self._sealed = True

    def get(self, tool_id):
        try:
            return self._tools[tool_id]
        except (KeyError, TypeError):
            raise ToolRegistryError("Unknown tool.") from None

    def describe(self):
        return [{"tool_id": s.tool_id, "description": s.description,
                 "capability": s.capability,
                 "requires_confirmation": s.requires_confirmation}
                for s in sorted(self._tools.values(), key=lambda x: x.tool_id)]


@dataclass(frozen=True)
class PermissionGrant:
    owner_id: str
    actor_id: str
    capabilities: frozenset
    expires_at: float


class PermissionPolicy:
    ALLOWED_CAPABILITIES = frozenset({"workspace.read", "workspace.write", "tests.run"})

    def __init__(self):
        self._grants = {}
        self._lock = threading.RLock()

    def grant(self, *, owner_id, actor_id, capabilities, expires_at,
              requester_id, session_validator):
        if requester_id != owner_id or not callable(session_validator):
            raise ToolPermissionError("Only an authenticated owner can grant permissions.")
        try:
            session_validator()
        except Exception:
            raise ToolPermissionError("Owner session is expired or revoked.") from None
        if isinstance(capabilities, (str, bytes)) or not isinstance(
                capabilities, (set, frozenset, list, tuple)):
            raise ValueError("Capabilities must be a collection of capability names.")
        caps = frozenset(capabilities)
        if not caps or any(not isinstance(c, str) or not c for c in caps):
            raise ValueError("At least one valid capability is required.")
        if not caps.issubset(self.ALLOWED_CAPABILITIES):
            raise ValueError("Unknown capability requested.")
        if (isinstance(expires_at, bool) or not isinstance(expires_at, (int, float))
                or not math.isfinite(expires_at) or expires_at <= time.time()):
            raise ValueError("Grant expiry must be in the future.")
        with self._lock:
            self._grants[(owner_id, actor_id)] = PermissionGrant(
                owner_id, actor_id, caps, float(expires_at))

    def revoke(self, *, owner_id, actor_id, requester_id, session_validator):
        if requester_id != owner_id:
            raise ToolPermissionError("Only the owner can revoke permissions.")
        session_validator()
        with self._lock:
            self._grants.pop((owner_id, actor_id), None)

    def require(self, *, owner_id, actor_id, capability, session_validator):
        if not callable(session_validator):
            raise ToolPermissionError("Authenticated session required.")
        try:
            session_validator()
        except Exception:
            raise ToolPermissionError("Owner session is expired or revoked.") from None
        with self._lock:
            grant = self._grants.get((owner_id, actor_id))
        if grant is None or grant.expires_at <= time.time():
            raise ToolPermissionError("Permission not granted.")
        if capability not in grant.capabilities:
            raise ToolPermissionError("Required capability is not granted.")


class ConfirmationStore:
    def __init__(self, ttl_seconds=120, max_tickets=512):
        if not 1 <= ttl_seconds <= 600:
            raise ValueError("Confirmation TTL must be 1..600 seconds.")
        if type(max_tickets) is not int or not 1 <= max_tickets <= 4096:
            raise ValueError("Confirmation capacity must be 1..4096 tickets.")
        self.ttl_seconds = ttl_seconds
        self.max_tickets = max_tickets
        self._tickets = {}
        self._lock = threading.RLock()

    @staticmethod
    def _digest(payload):
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False, allow_nan=False).encode()
        return hashlib.sha256(raw).hexdigest()

    def issue(self, *, owner_id, actor_id, payload):
        token = secrets.token_urlsafe(32)
        now = time.time()
        with self._lock:
            # Expired tickets are disposable; never let repeated confirmation
            # requests grow the process-local ticket store without a bound.
            for old_token, ticket in list(self._tickets.items()):
                if ticket["expires_at"] <= now:
                    self._tickets.pop(old_token, None)
            if len(self._tickets) >= self.max_tickets:
                raise ToolError("Confirmation capacity reached; wait for pending tickets to expire.")
            self._tickets[token] = {
                "owner_id": owner_id, "actor_id": actor_id,
                "digest": self._digest(payload),
                "expires_at": now + self.ttl_seconds,
            }
        return token

    def consume(self, token, *, owner_id, actor_id, payload):
        with self._lock:
            ticket = self._tickets.pop(token, None) if isinstance(token, str) else None
        if ticket is None:
            raise ToolPermissionError("Confirmation is invalid or already used.")
        valid = (ticket["owner_id"] == owner_id and ticket["actor_id"] == actor_id
                 and ticket["expires_at"] > time.time()
                 and hmac.compare_digest(ticket["digest"], self._digest(payload)))
        if not valid:
            raise ToolPermissionError("Confirmation expired or does not match this action.")


class AuditLog:
    ALLOWED = {"task_id", "tool_id", "actor_id", "owner_id", "decision",
               "status", "capability", "reason_code", "duration_ms"}

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        secure_private_path(self.path.parent, directory=True)
        self._lock = threading.RLock()

    def append(self, event, **metadata):
        if not isinstance(event, str) or not 1 <= len(event) <= 64:
            raise ValueError("Invalid audit event.")
        safe = {}
        for key, value in metadata.items():
            if key not in self.ALLOWED:
                continue
            if isinstance(value, str):
                safe[key] = value[:160]
            elif isinstance(value, (int, float, bool)) or value is None:
                safe[key] = value
        record = {"event_id": str(uuid.uuid4()), "timestamp": time.time(),
                  "event": event, "metadata": safe}
        data = (json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        try:
            with self._lock:
                fd = os.open(self.path, flags, 0o600)
                try:
                    if hasattr(os, "fchmod"):
                        os.fchmod(fd, 0o600)
                    view = memoryview(data)
                    while view:
                        written = os.write(fd, view)
                        view = view[written:]
                    os.fsync(fd)
                finally:
                    os.close(fd)
                secure_private_path(self.path)
        except (OSError, RuntimeError):
            raise ToolError("Audit record could not be persisted.") from None
        return record


class CodingWorkspace:
    PROTECTED_PARTS = {".git", "data", ".env", ".venv", "venv",
                       "__pycache__", ".pytest_cache", ".mypy_cache",
                       ".tox", "node_modules"}
    PROTECTED_FILES = {"owner.credential", "encrypted-memory.bin"}

    def __init__(self, root, max_file_bytes=256_000):
        requested_root = Path(root).expanduser()
        if requested_root.is_symlink():
            raise WorkspaceError("Workspace root cannot be a symbolic link.")
        requested_root.mkdir(parents=True, exist_ok=True)
        self.root = requested_root.resolve()
        if not self.root.is_dir():
            raise WorkspaceError("Workspace root must be a real directory.")
        if not 1 <= max_file_bytes <= 2_000_000:
            raise ValueError("Invalid file size limit.")
        self.max_file_bytes = max_file_bytes

    def _target(self, relative):
        if not isinstance(relative, str) or not relative or "\\" in relative:
            raise WorkspaceError("Relative workspace path required.")
        path = Path(relative)
        if path.is_absolute() or any(p in ("", ".", "..") for p in path.parts):
            raise WorkspaceError("Absolute paths and traversal are not allowed.")
        if any(p in self.PROTECTED_PARTS or p in self.PROTECTED_FILES
               or p.startswith(".env") for p in path.parts):
            raise WorkspaceError("Protected application data is outside the coding workspace.")
        current = self.root
        for part in path.parts:
            current = current / part
            try:
                mode = current.lstat().st_mode
            except FileNotFoundError:
                continue
            if stat.S_ISLNK(mode):
                raise WorkspaceError("Symbolic links are not allowed.")
            if not (stat.S_ISDIR(mode) or stat.S_ISREG(mode)):
                raise WorkspaceError("Special files are not allowed.")
        try:
            current.resolve(strict=False).relative_to(self.root)
        except (OSError, ValueError):
            raise WorkspaceError("Path escapes workspace root.") from None
        return current

    def list(self, relative=""):
        folder = self.root if relative == "" else self._target(relative)
        if not folder.is_dir():
            raise WorkspaceError("Workspace directory not found.")
        result = []
        for item in sorted(folder.iterdir(), key=lambda p: p.name):
            if (item.name in self.PROTECTED_PARTS or item.name in self.PROTECTED_FILES
                    or item.name.startswith(".env")):
                continue
            mode = item.lstat().st_mode
            if stat.S_ISLNK(mode) or not (stat.S_ISDIR(mode) or stat.S_ISREG(mode)):
                continue
            result.append({"name": item.name,
                           "type": "directory" if stat.S_ISDIR(mode) else "file",
                           "size": item.stat().st_size if stat.S_ISREG(mode) else None})
        return result[:500]

    def read(self, relative):
        target = self._target(relative)
        try:
            flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
            fd = os.open(target, flags)
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_size > self.max_file_bytes:
                    raise WorkspaceError("File type or size is not allowed.")
                chunks, remaining = [], self.max_file_bytes + 1
                while remaining:
                    chunk = os.read(fd, min(65536, remaining))
                    if not chunk:
                        break
                    chunks.append(chunk)
                    remaining -= len(chunk)
                data = b"".join(chunks)
                if len(data) > self.max_file_bytes:
                    raise WorkspaceError("File exceeds size limit.")
                return data.decode("utf-8")
            finally:
                os.close(fd)
        except (OSError, UnicodeError):
            raise WorkspaceError("Workspace file cannot be read as UTF-8.") from None

    def write(self, relative, content):
        if not isinstance(content, str):
            raise WorkspaceError("File content must be text.")
        data = content.encode("utf-8")
        if len(data) > self.max_file_bytes:
            raise WorkspaceError("File exceeds size limit.")
        target = self._target(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        target = self._target(relative)
        if target.exists() and not target.is_file():
            raise WorkspaceError("Only regular files can be written.")
        fd, temporary = tempfile.mkstemp(prefix=".delta-write-", dir=str(target.parent))
        try:
            if hasattr(os, "fchmod"):
                os.fchmod(fd, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, target)
        except Exception:
            try:
                os.unlink(temporary)
            except OSError:
                pass
            raise WorkspaceError("Workspace write failed.") from None
        return {"path": relative, "bytes_written": len(data)}


class RestrictedTestRunner:
    """Runs only trusted allowlisted tests; Python code is not OS-sandboxed."""
    def __init__(self, workspace, allowed_targets, timeout_seconds=30, max_output_bytes=16_000):
        self.workspace = workspace
        self.allowed_targets = frozenset(allowed_targets)
        if not self.allowed_targets or any(not isinstance(x, str) or not x.startswith("tests.")
                                           for x in self.allowed_targets):
            raise ValueError("Explicit tests.* targets are required.")
        if not 1 <= timeout_seconds <= 120 or not 1 <= max_output_bytes <= 64_000:
            raise ValueError("Invalid runner limits.")
        self.timeout_seconds, self.max_output_bytes = timeout_seconds, max_output_bytes

    def run(self, target):
        if target not in self.allowed_targets:
            raise TestRunnerError("Test target is not allowlisted.")
        # Static bootstrap, fixed interpreter/module invocation; never uses a shell.
        bootstrap = ("import sys,unittest; root,target=sys.argv[1:3]; "
                     "sys.path.insert(0,root); "
                     "suite=unittest.defaultTestLoader.loadTestsFromName(target); "
                     "result=unittest.TextTestRunner(verbosity=2).run(suite); "
                     "sys.exit(0 if result.wasSuccessful() else 1)")
        command = [sys.executable, "-I", "-c", bootstrap, str(self.workspace.root), target]
        env = {"PATH": os.environ.get("PATH", ""), "PYTHONIOENCODING": "utf-8",
               "PYTHONDONTWRITEBYTECODE": "1", "HOME": str(self.workspace.root)}
        started = time.monotonic()
        captured = bytearray()
        truncated = [False]
        try:
            process = subprocess.Popen(
                command, cwd=str(self.workspace.root), env=env,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                shell=False, close_fds=True, start_new_session=(os.name == "posix"),
            )

            # Drain continuously so a noisy test cannot block on a full pipe.
            # Retain at most max_output_bytes in memory; discard the rest.
            def drain_output():
                while True:
                    chunk = process.stdout.read(65536)
                    if not chunk:
                        break
                    remaining = self.max_output_bytes - len(captured)
                    if remaining > 0:
                        captured.extend(chunk[:remaining])
                    if len(chunk) > max(remaining, 0):
                        truncated[0] = True

            reader = threading.Thread(target=drain_output, daemon=True)
            reader.start()
            try:
                process.wait(timeout=self.timeout_seconds)
                timed_out = False
            except subprocess.TimeoutExpired:
                timed_out = True
                try:
                    if os.name == "posix":
                        os.killpg(process.pid, signal.SIGKILL)
                    else:
                        process.kill()
                except OSError:
                    process.kill()
                process.wait()
            reader.join(timeout=2)
            if reader.is_alive():
                process.stdout.close()
                reader.join(timeout=1)
            if process.stdout and not process.stdout.closed:
                process.stdout.close()
            return {"target": target, "exit_code": None if timed_out else process.returncode,
                    "timed_out": timed_out,
                    "duration_ms": int((time.monotonic()-started)*1000),
                    "output": bytes(captured).decode("utf-8", "replace"),
                    "output_truncated": truncated[0]}
        except OSError:
            raise TestRunnerError("Test runner could not start.") from None


@dataclass(frozen=True)
class ToolTask:
    task_id: str
    owner_id: str
    actor_id: str
    tool_id: str
    arguments: dict
    argument_digest: str
    created_at: float
    state: str = "proposed"


class TaskPlanner:
    def plan(self, *, owner_id, actor_id, tool_id, arguments):
        if not owner_id or not actor_id or not tool_id or not isinstance(arguments, dict):
            raise ValueError("Task identity and object arguments are required.")
        raw = json.dumps(arguments, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False, allow_nan=False).encode()
        if len(raw) > 32_000:
            raise ValueError("Task arguments are too large.")
        return ToolTask(str(uuid.uuid4()), owner_id, actor_id, tool_id,
                        dict(arguments), hashlib.sha256(raw).hexdigest(), time.time())


class ToolService:
    MAX_TASKS = 256

    def __init__(self, *, owner_id, actor_id, session_validator, registry,
                 policy, confirmations, audit):
        self.owner_id, self.actor_id = owner_id, actor_id
        self.session_validator = session_validator
        self.registry, self.policy = registry, policy
        self.confirmations, self.audit = confirmations, audit
        self.planner, self.tasks = TaskPlanner(), {}
        self._lock = threading.RLock()
        self._idempotency = {}


    def list_tools(self):
        self.session_validator()
        return self.registry.describe()

    def _make_task_room(self):
        if len(self.tasks) < self.MAX_TASKS:
            return
        terminal = [task for task in self.tasks.values()
                    if task.state in {"completed", "failed"}]
        if not terminal:
            raise ToolError("Task capacity reached; no terminal task can be evicted.")
        oldest = min(terminal, key=lambda task: task.created_at)
        self.tasks.pop(oldest.task_id, None)
        for key, (_, response) in list(self._idempotency.items()):
            if response.get("task_id") == oldest.task_id:
                self._idempotency.pop(key, None)

    def plan(self, tool_id, arguments, idempotency_key=None):
        with self._lock:
            self.session_validator()
            spec = self.registry.get(tool_id)
            validated = spec.validate(arguments)
            request_digest = hashlib.sha256(json.dumps(
                {"tool_id": tool_id, "arguments": validated}, sort_keys=True,
                separators=(",", ":"), ensure_ascii=False, allow_nan=False
            ).encode()).hexdigest()
            if idempotency_key is not None:
                if (not isinstance(idempotency_key, str)
                        or not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", idempotency_key)):
                    raise ValueError("Invalid idempotency key.")
                previous = self._idempotency.get(idempotency_key)
                if previous is not None:
                    previous_digest, previous_response = previous
                    if not secrets.compare_digest(previous_digest, request_digest):
                        raise ToolConflictError("Idempotency key was already used for a different request.")
                    self.audit.append("task_proposal_reused",
                                      task_id=previous_response["task_id"], tool_id=tool_id,
                                      actor_id=self.actor_id, owner_id=self.owner_id,
                                      decision="reused", status="pending")
                    replay = dict(previous_response)
                    existing_task = self.tasks.get(previous_response["task_id"])
                    if existing_task is None:
                        self._idempotency.pop(idempotency_key, None)
                    else:
                        replay["state"] = existing_task.state
                        replay["idempotent_replay"] = True
                        return replay
            self._make_task_room()
            task = self.planner.plan(owner_id=self.owner_id, actor_id=self.actor_id,
                                     tool_id=tool_id, arguments=validated)
            self.tasks[task.task_id] = task
            response = {"task_id": task.task_id, "tool_id": tool_id,
                        "arguments": validated,
                        "requires_confirmation": spec.requires_confirmation,
                        "state": "proposed", "idempotent_replay": False}
            # Store the key only after the proposal audit is durable.
            try:
                self.audit.append("task_proposed", task_id=task.task_id, tool_id=tool_id,
                                  actor_id=self.actor_id, owner_id=self.owner_id,
                                  decision="proposed", status="pending")
            except Exception:
                self.tasks.pop(task.task_id, None)
                raise
            if idempotency_key is not None:
                self._idempotency[idempotency_key] = (request_digest, dict(response))
            return response

    def _task(self, task_id):
        task = self.tasks.get(task_id)
        if (task is None or task.owner_id != self.owner_id or task.actor_id != self.actor_id
                or task.state != "proposed"):
            raise ToolError("Task not found or no longer executable.")
        return task

    @staticmethod
    def _payload(task):
        return {"task_id": task.task_id, "owner_id": task.owner_id,
                "actor_id": task.actor_id, "tool_id": task.tool_id,
                "arguments": task.arguments, "argument_digest": task.argument_digest}

    def request_confirmation(self, task_id):
        self.session_validator()
        task = self._task(task_id)
        spec = self.registry.get(task.tool_id)
        self.policy.require(owner_id=self.owner_id, actor_id=self.actor_id,
                            capability=spec.capability, session_validator=self.session_validator)
        if not spec.requires_confirmation:
            raise ToolError("This action does not require confirmation.")
        token = self.confirmations.issue(owner_id=self.owner_id, actor_id=self.actor_id,
                                         payload=self._payload(task))
        self.audit.append("confirmation_issued", task_id=task_id, tool_id=task.tool_id,
                          actor_id=self.actor_id, owner_id=self.owner_id,
                          decision="awaiting_owner_confirmation", status="pending")
        return {"task_id": task_id, "confirmation_token": token,
                "expires_in_seconds": self.confirmations.ttl_seconds}

    def execute(self, task_id, confirmation_token=None):
        with self._lock:
            return self._execute_locked(task_id, confirmation_token)

    def _execute_locked(self, task_id, confirmation_token=None):
        self.session_validator()
        task = self._task(task_id)
        spec = self.registry.get(task.tool_id)
        started = time.monotonic()
        try:
            self.policy.require(owner_id=self.owner_id, actor_id=self.actor_id,
                                capability=spec.capability, session_validator=self.session_validator)
            if spec.requires_confirmation:
                self.confirmations.consume(
                    confirmation_token, owner_id=self.owner_id, actor_id=self.actor_id,
                    payload=self._payload(task))
            # Persist a start record before any side effect; fail closed if unavailable.
            self.audit.append("tool_started", task_id=task_id, tool_id=task.tool_id,
                              actor_id=self.actor_id, owner_id=self.owner_id,
                              decision="allowed", status="started", capability=spec.capability)
            self.tasks[task_id] = replace(task, state="executing")
            try:
                result = spec.handler(dict(task.arguments))
                if not isinstance(result, dict):
                    raise ToolError("Tool handler returned an invalid result.")
            except Exception:
                self.tasks[task_id] = replace(task, state="failed")
                raise
            # Mark terminal before writing completion audit so audit failure cannot replay work.
            self.tasks[task_id] = replace(task, state="completed")
            self.audit.append("tool_completed", task_id=task_id, tool_id=task.tool_id,
                              actor_id=self.actor_id, owner_id=self.owner_id,
                              decision="allowed", status="completed", capability=spec.capability,
                              duration_ms=int((time.monotonic()-started)*1000))
            return {"task_id": task_id, "state": "completed", "result": result}
        except Exception as exc:
            current = self.tasks.get(task_id)
            if current is not None and current.state == "executing":
                self.tasks[task_id] = replace(task, state="failed")
            elif current is not None and current.state == "completed":
                raise ToolError("Tool completed but completion audit could not be persisted.") from None
            denied = isinstance(exc, (ToolPermissionError, PermissionError))
            try:
                self.audit.append("tool_failed", task_id=task_id, tool_id=task.tool_id,
                                  actor_id=self.actor_id, owner_id=self.owner_id,
                                  decision="denied" if denied else "allowed", status="failed",
                                  capability=spec.capability,
                                  reason_code="permission_denied" if denied else "execution_failed",
                                  duration_ms=int((time.monotonic()-started)*1000))
            except Exception:
                raise ToolError("Tool failed and audit persistence is unavailable.") from None
            if denied:
                raise ToolPermissionError(str(exc)) from None
            raise ToolError("Tool execution failed.") from None


def _args(required, optional=()):
    def validate(values):
        if not isinstance(values, dict) or set(values) - set(required) - set(optional):
            raise ValueError("Unexpected arguments.")
        if not set(required).issubset(values):
            raise ValueError("Required arguments are missing.")
        result = dict(values)
        for key in ("path", "target"):
            if key in result and (not isinstance(result[key], str) or not result[key] or len(result[key]) > 512):
                raise ValueError("Invalid path or target.")
        if "content" in result and (not isinstance(result["content"], str) or len(result["content"].encode()) > 256_000):
            raise ValueError("Invalid file content.")
        return result
    return validate


@dataclass
class ToolEnvironment:
    registry: ToolRegistry
    policy: PermissionPolicy
    confirmations: ConfirmationStore
    audit: AuditLog
    workspace: CodingWorkspace
    runner: RestrictedTestRunner


def build_tool_environment(workspace_root, audit_path, allowed_test_targets):
    workspace = CodingWorkspace(workspace_root)
    runner = RestrictedTestRunner(workspace, allowed_test_targets)
    registry = ToolRegistry()
    registry.register(ToolSpec(
        "workspace.list", "List workspace entries", "workspace.read", False,
        _args((), ("path",)), lambda a: {"entries": workspace.list(a.get("path", ""))}))
    registry.register(ToolSpec(
        "workspace.read", "Read a UTF-8 workspace file", "workspace.read", False,
        _args(("path",)), lambda a: {"path": a["path"], "content": workspace.read(a["path"])}))
    registry.register(ToolSpec(
        "workspace.write", "Create or replace a workspace file", "workspace.write", True,
        _args(("path", "content")), lambda a: workspace.write(a["path"], a["content"])))
    # Deliberately do not expose tests.run through the application registry.
    # The runner is a trusted developer/CI harness, not an OS sandbox. Because
    # the workspace can be edited by the owner, a writable source tree must
    # never be used as an execution boundary for user-controlled code.
    registry.seal()
    return ToolEnvironment(registry, PermissionPolicy(), ConfirmationStore(),
                           AuditLog(audit_path), workspace, runner)
