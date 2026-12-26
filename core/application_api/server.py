"""Authenticated localhost application API shared by Delta clients."""

import asyncio
import hmac
import json
import os
import secrets
import threading
import uuid
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from core.backup import BackupApi, MAX_BACKUP_BODY
from core.language_router import SUPPORTED_RESPONSE_LANGUAGES
from core.tools_api import ToolsApi
from core.documents.api import DocumentsApi
from core.agents.api import AgentsApi
from core.learning import extract_candidates, process_candidates, process_review_decision
from core.model_gateway.provider import ContextLengthExceededError


MAX_BODY = 200_000
MAX_DOCUMENT_UPLOAD_BODY = 7 * 1024 * 1024
SESSION_SECONDS = 1800


def create_application_server(runtime, identity, host="127.0.0.1", port=8765, local_client_token=None):
    sessions = {}
    lock = threading.RLock()
    tools_api = ToolsApi(runtime)
    documents_api = DocumentsApi(runtime, tools_api)
    agents_api = AgentsApi(runtime, tools_api, documents_api)
    conversations = {}

    def export_full_profile(android_journal=None):
        session = runtime.session
        if session is None:
            raise PermissionError("Authentication required.")
        session.require_valid()
        agents = agents_api.export_profile_state()
        documents = documents_api.export_profile_state()
        records, history, audit = runtime.memory_service.store.snapshot_state()
        memory = (
            [{"kind": "record", "data": item} for item in records]
            + [{"kind": "history", "memory_id": key, "versions": value}
               for key, value in history.items()]
            + [{"kind": "audit", "data": item} for item in audit]
        )
        chat = {"messages": [
            {"conversation_id": conversation_id, **message}
            for conversation_id, messages in conversations.items()
            for message in messages
        ]}
        return {
            "memory": memory, "documents": documents,
            "agents": agents["agents"], "tasks": agents["tasks"],
            "proposals": agents["proposals"],
            "vault": runtime.vault.export_entries() if runtime.vault else [],
            "chat": {**chat, "android_journal": android_journal},
        }

    def restore_full_profile(profile):
        session = runtime.session
        if session is None:
            raise PermissionError("Authentication required.")
        session.require_valid()
        memory_records, history, audit = [], {}, []
        for item in profile["memory"]:
            kind = item.get("kind")
            if kind == "record":
                memory_records.append(item["data"])
            elif kind == "history":
                history[item["memory_id"]] = item["versions"]
            elif kind == "audit":
                audit.append(item["data"])
            else:
                raise ValueError("Unknown memory profile record.")
        if runtime.vault is None:
            raise PermissionError("Vault is locked.")
        old_memory = runtime.memory_service.store.snapshot_state()
        old_agents = agents_api.export_profile_state()
        old_documents = documents_api.export_profile_state()
        old_vault = runtime.vault.export_entries()
        old_conversations = {key: [dict(msg) for msg in value]
                             for key, value in conversations.items()}
        try:
            runtime.memory_service.store.restore_state(memory_records, history, audit)
            agents_api.restore_profile_state({
                "agents": profile["agents"], "tasks": profile["tasks"],
                "proposals": profile["proposals"],
            })
            documents_api.restore_profile_state(profile["documents"])
            runtime.vault.replace_entries(profile["vault"])
            conversations.clear()
            for message in profile["chat"]["messages"]:
                conversation_id = message.get("conversation_id")
                role, content = message.get("role"), message.get("content")
                if (not isinstance(conversation_id, str) or not conversation_id
                        or role not in ("user", "assistant")
                        or not isinstance(content, str)):
                    raise ValueError("Chat backup message is invalid.")
                conversations.setdefault(conversation_id, []).append(
                    {"role": role, "content": content}
                )
        except Exception:
            runtime.memory_service.store.restore_state(*old_memory)
            agents_api.restore_profile_state(old_agents)
            documents_api.restore_profile_state(old_documents)
            runtime.vault.replace_entries(old_vault)
            conversations.clear()
            conversations.update(old_conversations)
            raise

    backups = BackupApi(
        runtime, profile_provider=export_full_profile,
        profile_restorer=restore_full_profile,
    )

    def get_conversation(conversation_id):
        return [dict(item) for item in conversations.get(conversation_id, [])]

    def save_exchange(conversation_id, user_text, assistant_text):
        history = conversations.setdefault(conversation_id, [])
        history.extend([
            {"role": "user", "content": user_text},
            {"role": "assistant", "content": assistant_text},
        ])
        del history[:-200]

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, status, payload, extra_headers=()):
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for key, value in extra_headers:
                self.send_header(key, value)
            self.end_headers()
            try:
                self.wfile.write(data)
            except OSError:
                pass

        def fail(self, status, message):
            self.reply(status, {"error": message})

        def read_json(self, limit=MAX_BODY):
            try:
                length = int(self.headers.get("Content-Length", ""))
                if not 0 < length <= limit:
                    raise ValueError
                data = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(data, dict):
                    raise ValueError
                return data
            except (ValueError, UnicodeError, RecursionError):
                raise ValueError("Invalid or oversized JSON request.") from None

        def local_client_allowed(self):
            if local_client_token is None:
                return True
            supplied = self.headers.get("X-Delta-Local-Token", "")
            return isinstance(supplied, str) and hmac.compare_digest(
                supplied, local_client_token
            )

        def host_allowed(self):
            supplied = self.headers.get("Host", "").lower()
            active_port = self.server.server_port
            allowed = {
                f"127.0.0.1:{active_port}",
                f"localhost:{active_port}",
                f"[::1]:{active_port}",
            }
            return supplied in allowed

        def origin_allowed(self):
            origin = self.headers.get("Origin")
            # Native Android requests normally have no Origin header.
            if origin is None:
                return True

            configured = os.environ.get("DELTA_ALLOWED_ORIGINS", "")
            if configured.strip():
                allowed = {
                    item.strip().rstrip("/")
                    for item in configured.split(",")
                    if item.strip()
                }
            else:
                active_port = self.server.server_port
                allowed = {
                    f"http://127.0.0.1:{active_port}",
                    f"http://localhost:{active_port}",
                }

            return origin.rstrip("/") in allowed

        def request_path(self):
            return urlsplit(self.path).path

        def cookie_token(self):
            cookie = SimpleCookie()
            try:
                cookie.load(self.headers.get("Cookie", ""))
                item = cookie.get("delta_session")
                return item.value if item else None
            except Exception:
                return None

        def request_credentials(self):
            authorization = self.headers.get("Authorization")
            if authorization is not None:
                if not authorization.startswith("Bearer "):
                    return None, None
                token = authorization[7:].strip()
                return (token, "android") if token else (None, None)

            token = self.cookie_token()
            return (token, "web") if token else (None, None)

        def request_token(self):
            token, _client = self.request_credentials()
            return token

        def authenticated(self):
            token, client = self.request_credentials()
            if not token or not client:
                return False

            with lock:
                if sessions.get(token) != client:
                    return False
                if runtime.session is None:
                    for old_token in list(sessions):
                        tools_api.drop_session(old_token)
                        documents_api.drop_session(old_token)
                    sessions.clear()
                    return False
                try:
                    runtime.session.require_valid()
                    return True
                except Exception:
                    for old_token in list(sessions):
                        tools_api.drop_session(old_token)
                        documents_api.drop_session(old_token)
                    sessions.clear()
                    runtime.logout()
                    return False

        def cookie_header(self, token):
            return (
                "Set-Cookie",
                f"delta_session={token}; Path=/; HttpOnly; "
                f"SameSite=Strict; Max-Age={SESSION_SECONDS}"
            )

        def clear_cookie(self):
            return (
                "Set-Cookie",
                "delta_session=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"
            )

        def do_GET(self):
            if not self.local_client_allowed():
                self.fail(403, "Local application client rejected.")
                return
            if not self.host_allowed():
                self.fail(403, "Request host rejected.")
                return

            path = self.request_path()

            if path == "/api/v1/health":
                self.reply(200, {"status": "available"})
                return

            if path == "/api/v1/model/status":
                gateway = getattr(runtime, "gateway", None)
                if gateway is None or not getattr(runtime, "model_gateway_configured", False):
                    self.reply(200, {
                        "status": "unavailable", "reason": "not_configured",
                        "model": None,
                    })
                    return
                try:
                    readiness = asyncio.run(gateway.readiness())
                    status = readiness.get("status", "error")
                    capabilities = (
                        asyncio.run(gateway.capabilities()) if status == "ready" else {}
                    )
                    self.reply(200, {
                        "status": status,
                        "reason": readiness.get("reason"),
                        "model": capabilities.get("model"),
                    })
                except Exception:
                    self.reply(200, {"status": "error", "model": None})
                return

            if path == "/api/v1/session":
                self.reply(200, {"authenticated": self.authenticated()})
                return

            if path == "/api/v1/conversations":
                if not self.authenticated():
                    self.fail(401, "Authentication required.")
                    return
                with lock:
                    items = []
                    for conversation_id, messages in reversed(list(conversations.items())):
                        user_messages = [item for item in messages if item.get("role") == "user"]
                        if not user_messages:
                            continue
                        first = user_messages[0].get("content", "")
                        latest = messages[-1].get("content", "") if messages else ""
                        items.append({
                            "conversation_id": conversation_id,
                            "title": first[:120],
                            "preview": latest[:240],
                            "message_count": len(messages),
                        })
                self.reply(200, {"conversations": items})
                return

            if path == "/api/v1/conversation":
                if not self.authenticated():
                    self.fail(401, "Authentication required.")
                    return
                conversation_id = urlsplit(self.path).query
                from urllib.parse import parse_qs
                conversation_id = parse_qs(conversation_id).get("id", [""])[0]
                if not 1 <= len(conversation_id) <= 128:
                    self.fail(400, "Invalid conversation ID.")
                    return
                with lock:
                    messages = get_conversation(conversation_id)
                self.reply(200, {
                    "conversation_id": conversation_id,
                    "messages": messages,
                })
                return

            if path == "/api/v1/learning/review":
                if not self.authenticated():
                    self.fail(401, "Authentication required.")
                    return
                access = runtime.session.owner_access()
                queue = []
                for record in runtime.memory_service.store.all():
                    source = record.get("source")
                    if (record.get("status") == "active" and isinstance(source, dict)
                            and source.get("type") == "learning_review_queue"
                            and access.can_read(record)):
                        queue.append(record)
                self.reply(200, {"items": queue})
                return
            if path == "/api/v1/identity":
                if not self.authenticated():
                    self.fail(401, "Authentication required.")
                    return
                try:
                    data = runtime.identity.to_dict()
                    data.pop("owner_id", None)
                    self.reply(200, {"identity": data})
                except Exception:
                    self.fail(500, "Identity unavailable.")
                return

            if path.startswith("/api/v1/agents"):
                if not self.authenticated():
                    self.fail(401, "Authentication required.")
                    return
                status, payload = agents_api.handle_get(path)
                self.reply(status, payload)
                return

            if path == "/api/v1/tools":
                if not self.authenticated():
                    self.fail(401, "Authentication required.")
                    return
                status, payload = tools_api.handle_get(path, self.request_token())
                self.reply(status, payload)
                return

            if path == "/api/v1/documents/tools":
                if not self.authenticated():
                    self.fail(401, "Authentication required.")
                    return
                status, payload = documents_api.handle_get(path, self.request_token())
                self.reply(status, payload)
                return

            # Serve only the fixed, local PWA asset allowlist.
            assets = {
                "/": ("index.html", "text/html; charset=utf-8"),
                "/index.html": ("index.html", "text/html; charset=utf-8"),
                "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                "/style.css": ("style.css", "text/css; charset=utf-8"),
                "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
                "/sw.js": ("sw.js", "text/javascript; charset=utf-8"),
            }
            asset = assets.get(path)
            if asset:
                from pathlib import Path
                file_path = Path(__file__).resolve().parents[2] / "web" / asset[0]
                try:
                    data = file_path.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", asset[1])
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.end_headers()
                    self.wfile.write(data)
                except OSError:
                    self.fail(404, "Web asset unavailable.")
                return

            self.fail(404, "Endpoint not found.")

        def do_POST(self):
            path = self.request_path()

            if not self.local_client_allowed():
                self.fail(403, "Local application client rejected.")
                return

            if not self.host_allowed():
                self.fail(403, "Request host rejected.")
                return

            if not self.origin_allowed():
                self.fail(403, "Request origin rejected.")
                return

            # Authenticate before accepting tool or backup request bodies.
            is_backup = (path.startswith("/api/v1/backup/") or
                         path.startswith("/api/v1/profile-backup/"))
            is_tools = path.startswith("/api/v1/tools")
            is_documents = path.startswith("/api/v1/documents/")
            is_agents = path.startswith("/api/v1/agents")
            is_security = path.startswith("/api/v1/security/")
            requires_session = (
                is_backup or is_tools or is_documents or is_agents
                or (is_security and path != "/api/v1/security/password/recover")
                or path == "/api/v1/model/configure"
            )
            if requires_session and not self.authenticated():
                self.fail(401, "Authentication required.")
                return

            try:
                body_limit = (
                    MAX_BACKUP_BODY if is_backup
                    else MAX_DOCUMENT_UPLOAD_BODY
                    if path == "/api/v1/documents/uploads/commit"
                    else MAX_BODY
                )
                body = self.read_json(body_limit)
            except ValueError as exc:
                self.fail(400, str(exc))
                return

            if path == "/api/v1/model/configure":
                if os.environ.get("DELTA_ANDROID_NATIVE_ONLY") == "1":
                    self.fail(403, "Remote model endpoints are disabled in the Symphony single-device edition.")
                    return
                try:
                    from core.model_gateway.remote import configure_remote_gateway
                    result = configure_remote_gateway(
                        runtime,
                        endpoint=body.get("endpoint"),
                        model=body.get("model"),
                        token=body.get("token"),
                    )
                    self.reply(200, result)
                except (TypeError, ValueError):
                    self.fail(400, "Invalid model connection. Use an HTTPS gateway or an authenticated private IPv4 LAN llama.cpp URL, with a valid bearer token.")
                return

            if path == "/api/v1/learning/review/decision":
                if not self.authenticated():
                    self.fail(401, "Authentication required.")
                    return
                try:
                    result = process_review_decision(
                        runtime.memory_service, runtime.session.owner_access(),
                        body.get("memory_id"), body.get("decision"),
                    )
                    self.reply(200, result)
                except (ValueError, LookupError, PermissionError):
                    self.fail(400, "Learning review item could not be processed.")
                except Exception:
                    self.fail(500, "Learning review processing failed safely.")
                return

            if path == "/api/v1/security/password/recover":
                recovery_code = body.get("recovery_code")
                new_password = body.get("new_password")
                try:
                    with lock:
                        runtime.authenticator.recover_password(recovery_code, new_password)
                        for old_token in list(sessions):
                            tools_api.drop_session(old_token)
                            documents_api.drop_session(old_token)
                        sessions.clear()
                        backups.reset()
                        runtime.logout()
                    self.reply(200, {"recovered": True})
                except Exception:
                    self.fail(400, "Password recovery failed. Check the recovery code.")
                return

            if path == "/api/v1/security/password/rotate":
                current_password = body.get("current_password")
                new_password = body.get("new_password")
                try:
                    with lock:
                        recovery_code = runtime.authenticator.change_password(
                            current_password, new_password
                        )
                        for old_token in list(sessions):
                            tools_api.drop_session(old_token)
                            documents_api.drop_session(old_token)
                        sessions.clear()
                        backups.reset()
                        runtime.logout()
                    payload = {"rotated": True}
                    if recovery_code is not None:
                        payload["recovery_code"] = recovery_code
                    self.reply(200, payload)
                except Exception:
                    self.fail(400, "Password rotation failed. Existing data was kept.")
                return

            if is_tools:
                status, payload = tools_api.handle_post(path, body, self.request_token())
                self.reply(status, payload)
                return

            if is_documents:
                status, payload = documents_api.handle_post(path, body, self.request_token())
                self.reply(status, payload)
                return

            if is_agents:
                status, payload = agents_api.handle_post(path, body)
                self.reply(status, payload)
                return

            if path == "/api/v1/setup":
                credential = os.environ["DELTA_CREDENTIAL_PATH"]
                if os.path.exists(credential):
                    self.fail(409, "Owner is already initialized.")
                    return
                password = body.get("password")
                if not isinstance(password, str) or len(password) < 12:
                    self.fail(400, "Password must contain at least 12 characters.")
                    return
                try:
                    with lock:
                        recovery_code = runtime.initialize_owner(password)
                    self.reply(201, {
                        "initialized": True, "recovery_code": recovery_code,
                    })
                except Exception:
                    self.fail(409, "Owner initialization failed.")
                return

            if path == "/api/v1/login":
                password = body.get("password")
                client = body.get("client", "web")
                if not isinstance(password, str) or not password:
                    self.fail(400, "Password is required.")
                    return
                if client not in ("web", "android"):
                    self.fail(400, "Unsupported client.")
                    return
                try:
                    with lock:
                        active = runtime.session
                        session_valid = False
                        if active is not None:
                            try:
                                active.require_valid()
                                session_valid = True
                            except Exception:
                                session_valid = False

                        if session_valid:
                            # Verify the password without revoking the shared
                            # runtime session used by the other client.
                            temporary = runtime.authenticator.authenticate(password)
                            temporary.revoke()
                        else:
                            for old_token in list(sessions):
                                tools_api.drop_session(old_token)
                                documents_api.drop_session(old_token)
                            sessions.clear()
                            runtime.authenticate(password)

                        token = secrets.token_urlsafe(32)
                        sessions[token] = client
                    payload = {"authenticated": True}
                    headers = ()
                    if client == "android":
                        payload["access_token"] = token
                    else:
                        headers = (self.cookie_header(token),)
                    self.reply(200, payload, headers)
                except Exception:
                    self.fail(401, "Authentication failed.")
                return

            if path == "/api/v1/logout":
                token, client = self.request_credentials()
                with lock:
                    if token and sessions.get(token) == client:
                        sessions.pop(token, None)
                        tools_api.drop_session(token)
                        documents_api.drop_session(token)
                        if not sessions:
                            backups.reset()
                            runtime.logout()
                self.reply(
                    200, {"authenticated": False},
                    (self.clear_cookie(),),
                )
                return

            if is_backup:
                with lock:
                    status, payload = backups.handle(path, body)
                self.reply(status, payload)
                return

            if path == "/api/v1/conversation/restore":
                if not self.authenticated():
                    self.fail(401, "Authentication required.")
                    return
                conversation_id = body.get("conversation_id")
                messages = body.get("messages")
                if not isinstance(conversation_id, str) or not 1 <= len(conversation_id) <= 128:
                    self.fail(400, "Invalid conversation ID.")
                    return
                if not isinstance(messages, list) or len(messages) > 200:
                    self.fail(400, "Invalid conversation history.")
                    return
                restored = []
                total_chars = 0
                for item in messages:
                    if not isinstance(item, dict):
                        self.fail(400, "Invalid conversation message.")
                        return
                    role, content = item.get("role"), item.get("content")
                    if role not in ("user", "assistant") or not isinstance(content, str) or len(content) > 100_000:
                        self.fail(400, "Invalid conversation message.")
                        return
                    total_chars += len(content)
                    if total_chars > 180_000:
                        self.fail(413, "Conversation history is too large.")
                        return
                    restored.append({"role": role, "content": content})
                with lock:
                    conversations[conversation_id] = restored
                self.reply(200, {"restored": True, "conversation_id": conversation_id, "message_count": len(restored)})
                return
            if path == "/api/v1/chat":
                if not self.authenticated():
                    self.fail(401, "Authentication required.")
                    return

                message = body.get("message")
                if (
                    not isinstance(message, str)
                    or not message.strip()
                    or len(message) > 100_000
                ):
                    self.fail(400, "Invalid message.")
                    return

                response_language = body.get("response_language", "auto")
                if response_language not in SUPPORTED_RESPONSE_LANGUAGES:
                    self.fail(400, "Unsupported response language.")
                    return

                temperature = body.get("temperature", 0.7)
                max_tokens = body.get("max_tokens", 64 if os.environ.get("DELTA_ANDROID_NATIVE_ONLY") == "1" else 512)
                personality_mode = body.get("personality_mode", "default")

                if not isinstance(personality_mode, str) or personality_mode not in (
                    "default", "friendly", "professional", "concise"
                ):
                    self.fail(400, "Invalid personality mode.")
                    return

                if (
                    type(temperature) not in (int, float)
                    or not 0 <= temperature <= 2
                    or type(max_tokens) is not int
                    or not 1 <= max_tokens <= 8192
                ):
                    self.fail(400, "Invalid generation options.")
                    return

                if os.environ.get("DELTA_ANDROID_NATIVE_ONLY") == "1":
                    max_tokens = min(max_tokens, 64)

                request_id = str(uuid.uuid4())
                conversation_id = body.get("conversation_id")
                if not isinstance(conversation_id, str):
                    conversation_id = str(uuid.uuid4())
                if not 1 <= len(conversation_id) <= 128:
                    self.fail(400, "Invalid conversation ID.")
                    return

                from core.model_gateway.request_context import RequestContext

                context = RequestContext(
                    request_id,
                    conversation_id,
                    runtime.authenticator.owner_id,
                    {
                        "temperature": temperature,
                        "max_tokens": max_tokens,
                    },
                    personality_mode,
                    response_language,
                )

                try:
                    with lock:
                        history = get_conversation(conversation_id)
                        result = asyncio.run(
                            runtime.respond(context, message, history=history)
                        )
                        save_exchange(conversation_id, message, result.content)
                    learning_summary = {"stored": 0, "review_required": 0, "rejected": 0}
                    try:
                        candidates = asyncio.run(extract_candidates(runtime.gateway, context, message, result.content))
                        with lock:
                            learning_summary = process_candidates(runtime.memory_service, runtime.session.owner_access(), candidates, conversation_id)
                    except Exception:
                        pass  # Learning failure must not fail a successful chat response.
                    self.reply(200, {
                        "conversation_id": conversation_id,
                        "request_id": request_id,
                        "message": {"role": "assistant", "content": result.content},
                        "model": result.model,
                        "stats": (getattr(result, "metadata", None) or {}).get("stats", ""),
                        "learning": learning_summary,
                    })
                except ContextLengthExceededError:
                    self.fail(400, "This conversation exceeds the local model context limit. Start a new chat or shorten the conversation.")
                except PermissionError:
                    self.fail(401, "Session expired or authentication required.")
                except Exception as exc:
                    # Expose exception *types only* so native failures can be
                    # diagnosed from the Android UI without leaking prompts,
                    # credentials, filesystem paths, or raw exception text.
                    chain = []
                    current = exc
                    seen = set()
                    while current is not None and id(current) not in seen and len(chain) < 4:
                        seen.add(id(current))
                        name = type(current).__name__
                        if name.isidentifier():
                            chain.append(name)
                        current = current.__cause__ or current.__context__
                    diagnostic = " -> ".join(chain) or "UnknownError"
                    # Only expose the structured, numeric-only JNI diagnostic emitted by
                    # DeltaNative. Never return arbitrary exception text or prompt content.
                    native_detail = ""
                    current = exc
                    while current is not None:
                        if type(current).__name__ == "NativePromptEvaluationException":
                            import re
                            candidate = str(current)
                            match = re.search(
                                r"(?:^|: )((?:prompt|generation) (?:decode failed: status=-?\d+ offset=\d+ count=\d+ n_ctx=\d+ n_batch=\d+|batch allocation failed: offset=\d+ count=\d+ n_ctx=\d+ n_batch=\d+|decode unavailable: context_missing=(?:true|false) token_count=\d+|decode unavailable: invalid_batch_limit=-?\d+) prompt_tokens=\d+)$",
                                candidate,
                            )
                            if match:
                                native_detail = match.group(1)
                            break
                        current = current.__cause__ or current.__context__
                    suffix = f" (native: {native_detail})" if native_detail else ""
                    self.fail(502, f"Model request failed [{diagnostic}]{suffix}.")
                return

            self.fail(404, "Endpoint not found.")

        def do_OPTIONS(self):
            self.fail(405, "CORS preflight is not supported.")

    class Server(ThreadingHTTPServer):
        daemon_threads = True
        allow_reuse_address = True

    return Server((host, port), Handler)
