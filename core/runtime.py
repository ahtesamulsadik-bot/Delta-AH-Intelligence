"""Authenticated application runtime joining owner, memory, identity and gateway."""
from __future__ import annotations

import os

from core.assistant_context import respond as respond_with_memory
from pathlib import Path

from core.security.vault import CredentialVault

from core.memory import (
    EncryptedFileMemoryStore,
    MemoryService,
    OwnerAuthenticator,
    OwnerSession,
)


class DeltaRuntime:
    """Small application boundary for authenticated persistent memory.

    Call initialize_owner() once, then authenticate() for each owner session.
    Keep this object inside the trusted application process; do not expose its
    store or sealer to untrusted plugins or agents.
    """

    def __init__(
        self, *, gateway, owner_id: str, credential_path, memory_path,
        identity, session_ttl_seconds: int = 1800,
    ):
        self.gateway = gateway
        self._default_gateway = gateway
        self.model_gateway_configured = False
        self.identity = identity
        self.authenticator = OwnerAuthenticator(
            owner_id, credential_path, session_ttl_seconds=session_ttl_seconds
        )
        self.memory_path = memory_path
        self.session: OwnerSession | None = None
        self.memory_service: MemoryService | None = None
        self.vault: CredentialVault | None = None

    def initialize_owner(self, password: str) -> str:
        return self.authenticator.initialize(password)

    def authenticate(self, password: str) -> None:
        self.logout()
        session = self.authenticator.authenticate(password)
        try:
            store = EncryptedFileMemoryStore(
                self.authenticator.owner_id, self.memory_path, session.sealer()
            )
            service = MemoryService(store, require_authenticated=True)
            vault = CredentialVault(
                Path(self.memory_path).expanduser().resolve().parent / "vault.enc",
                owner_id=self.authenticator.owner_id, sealer=session.sealer("vault"),
            )
        except Exception:
            session.revoke()
            raise
        self.session = session
        self.memory_service = service
        self.vault = vault
        if os.environ.get("DELTA_ANDROID_NATIVE_ONLY") == "1":
            # Android single-device builds never restore a remote endpoint or token.
            self.gateway = self._default_gateway
            self.model_gateway_configured = bool(
                getattr(self._default_gateway, "_delta_model_ready", False)
            )
        else:
            try:
                from core.model_gateway.remote import restore_remote_gateway
                restore_remote_gateway(self)
            except Exception:
                # A malformed or unavailable saved provider must not block owner login.
                self.gateway = self._default_gateway
                self.model_gateway_configured = False

    def logout(self) -> None:
        if self.session is not None:
            self.session.revoke()
        self.session = None
        self.memory_service = None
        self.vault = None
        self.gateway = self._default_gateway
        self.model_gateway_configured = bool(
            os.environ.get("DELTA_ANDROID_NATIVE_ONLY") == "1"
            and getattr(self._default_gateway, "_delta_model_ready", False)
        )

    async def respond(
        self, request_context, user_message: str, *, query=None, history=(),
    ):
        if self.session is None or self.memory_service is None:
            raise PermissionError("Owner authentication is required.")
        self.session.require_valid()
        if request_context.owner_id != self.authenticator.owner_id:
            raise PermissionError("Request belongs to a different owner.")
        return await respond_with_memory(
            self.gateway, request_context, self.memory_service, self.identity,
            self.session.owner_access(), user_message, query=query, history=history,
            personality_mode=request_context.personality_mode,
        )
