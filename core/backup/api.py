"""Backup endpoints logic. The HTTP server must authenticate and hold its lock."""
from __future__ import annotations

import base64
import hashlib
import secrets
import time

from core.memory.auth import OwnerAuthenticationError

from .portable import (BackupError, BackupUnavailableError, build_backup,
                       check_password, fingerprint, merge_state, open_backup,
                       plan_restore)

MAX_BACKUP_BODY = 16 * 1024 * 1024
_PREVIEW_SECONDS = 600


class BackupApi:
    def __init__(self, runtime):
        self.runtime = runtime
        self._pending = None

    def reset(self) -> None:
        self._pending = None

    def handle(self, path: str, body: dict):
        """Return (HTTP status, payload)."""
        try:
            action = {
                "/api/v1/backup/create": self._create,
                "/api/v1/backup/preview": self._preview,
                "/api/v1/backup/restore": self._restore,
            }.get(path)
            if action is None:
                return 404, {"error": "Endpoint not found."}
            session, service = self.runtime.session, self.runtime.memory_service
            if session is None or service is None:
                raise PermissionError
            access = session.owner_access()
            service.check_access(access)
            access.require_owner("back up or restore data")
            return 200, action(session, service, body)
        except BackupError as exc:
            return 400, {"error": str(exc)}
        except BackupUnavailableError as exc:
            return 503, {"error": str(exc)}
        except PermissionError:
            return 401, {"error": "Session expired or authentication required."}
        except Exception:
            return 500, {"error": "Backup operation failed. Existing data was kept."}

    def _create(self, session, service, body):
        password = body.get("backup_password")
        check_password(password)
        try:
            self.runtime.authenticator.authenticate(password).revoke()
        except OwnerAuthenticationError:
            pass  # expected: it is not the owner login password
        else:
            raise BackupError("Backup password must differ from the owner password.")
        package, summary = build_backup(
            service.store.owner_id, service.store.snapshot_state(),
            body.get("journal"), password, service.now())
        service.audit("backup_create", summary["records"])
        return {"package": base64.b64encode(package).decode("ascii"),
                "sha256": hashlib.sha256(package).hexdigest(), "summary": summary}

    def _preview(self, session, service, body):
        self.reset()
        try:
            package = base64.b64decode(body.get("package"), validate=True)
        except Exception:
            raise BackupError("Backup file data is invalid.") from None
        backup = open_backup(package, body.get("backup_password"),
                             service.store.owner_id)
        plan = plan_restore(service.store, backup)
        token = secrets.token_urlsafe(24)
        self._pending = {
            "token": token, "backup": backup, "plan": plan,
            "session": session.session_id,
            "fingerprint": fingerprint(service.store.snapshot_state()),
            "expires": time.monotonic() + _PREVIEW_SECONDS,
        }
        return {
            "restore_token": token,
            "preview": {
                "created_at": backup.manifest["created_at"],
                **backup.manifest["counts"],
                **{name: len(ids) for name, ids in plan.items()},
            },
            "journal": backup.journal,
        }

    def _restore(self, session, service, body):
        pending = self._pending
        token = body.get("restore_token")
        if (pending is None or not isinstance(token, str)
                or not secrets.compare_digest(token.encode(), pending["token"].encode())
                or pending["session"] != session.session_id
                or time.monotonic() >= pending["expires"]):
            raise BackupError("Restore preview expired. Preview again.")
        if body.get("owner_approved") is not True:
            raise BackupError("Owner approval is required.")
        state = service.store.snapshot_state()
        if fingerprint(state) != pending["fingerprint"]:
            self.reset()
            raise BackupError("Data changed after the preview. Preview again.")
        records, history, audit, added, replaced = merge_state(
            state, pending["backup"], pending["plan"],
            replace_newer=body.get("replace_newer") is True)
        audit.append({"operation": "backup_restore", "time": service.now(),
                      "record_count": added + replaced,
                      "owner_id": service.store.owner_id})
        service.store.restore_state(records, history, audit)
        self.reset()
        return {"restored": True, "added": added, "replaced": replaced}
