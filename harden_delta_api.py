from pathlib import Path

p = Path("core/application_api/server.py")
s = p.read_text()

def replace_once(old, new, label):
    global s
    count = s.count(old)
    if count != 1:
        raise SystemExit(f"STOP: {label}: expected 1 match, found {count}")
    s = s.replace(old, new, 1)

replace_once(
'''        def origin_allowed(self):
            origin = self.headers.get("Origin")
            if not origin:
                return True
            parsed = urlsplit(origin)
            allowed_hosts = {
                "127.0.0.1", "localhost", "[::1]"
            }
            host = parsed.hostname
            return (
                parsed.scheme in ("http", "https")
                and host in allowed_hosts
            )
''',
'''        def host_allowed(self):
            supplied = self.headers.get("Host", "").lower()
            allowed = {
                f"127.0.0.1:{port}",
                f"localhost:{port}",
                f"[::1]:{port}",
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
                allowed = {
                    f"http://127.0.0.1:{port}",
                    f"http://localhost:{port}",
                }

            return origin.rstrip("/") in allowed
''',
"origin validation"
)

replace_once(
'''        def request_token(self):
            authorization = self.headers.get("Authorization", "")
            if authorization.startswith("Bearer "):
                token = authorization[7:].strip()
                return token if token else None
            return self.cookie_token()

        def authenticated(self):
            token = self.request_token()
            if not token:
                return False
            with lock:
                if token not in sessions:
                    return False
                try:
                    runtime.session.require_valid()
                    return True
                except Exception:
                    sessions.clear()
                    runtime.logout()
                    return False
''',
'''        def request_credentials(self):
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
                    sessions.clear()
                    return False
                try:
                    runtime.session.require_valid()
                    return True
                except Exception:
                    sessions.clear()
                    runtime.logout()
                    return False
''',
"client-bound authentication"
)

replace_once(
'''        def do_GET(self):
            path = self.request_path()
''',
'''        def do_GET(self):
            if not self.host_allowed():
                self.fail(403, "Request host rejected.")
                return

            path = self.request_path()
''',
"GET host validation"
)

replace_once(
'''        def do_POST(self):
            path = self.request_path()

            if not self.origin_allowed():
''',
'''        def do_POST(self):
            path = self.request_path()

            if not self.host_allowed():
                self.fail(403, "Request host rejected.")
                return

            if not self.origin_allowed():
''',
"POST host validation"
)

replace_once(
'''            if path == "/api/v1/logout":
                token = self.request_token()
                with lock:
                    if token:
                        sessions.pop(token, None)
                    runtime.logout()
                self.reply(
''',
'''            if path == "/api/v1/logout":
                token, client = self.request_credentials()
                with lock:
                    if token and sessions.get(token) == client:
                        sessions.clear()
                        runtime.logout()
                self.reply(
''',
"logout authorization"
)

p.write_text(s)
print("API SECURITY PATCH APPLIED")
