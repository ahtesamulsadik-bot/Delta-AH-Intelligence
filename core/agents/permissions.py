"""Permission adapters for Batch 8 agent workflows.

Agents never receive a parallel permission system. This module translates the
existing Batch 6/7 owner grants into the capability ceiling used by the agent
registry and re-checks the underlying policy at each tool boundary.
"""
from __future__ import annotations

from collections.abc import Callable

from core.agents.workflow import AGENT_CAPABILITIES, AgentPermissionError
from core.tools import ToolError, ToolService


CAPABILITY_POLICY = {
    "workspace.read": "workspace",
    "workspace.write": "workspace",
    "tests.run": "workspace",
    "documents.read": "documents",
    "documents.write": "documents",
    "web.research": "documents",
}


class AgentCapabilityProvider:
    """Expose only capabilities currently granted to the authenticated owner."""

    def __init__(self, *, owner_id: str, actor_id: str,
                 session_validator: Callable[[], object],
                 workspace_policy, documents_policy):
        if not owner_id or actor_id != owner_id or not callable(session_validator):
            raise ValueError("A validated owner identity and session are required.")
        self.owner_id = owner_id
        self.actor_id = actor_id
        self.session_validator = session_validator
        self.policies = {
            "workspace": workspace_policy,
            "documents": documents_policy,
        }

    def __call__(self) -> frozenset[str]:
        # An expired owner session is an authentication failure, not an empty
        # permission set that could accidentally be interpreted as a valid state.
        self.session_validator()
        granted = set()
        for capability in sorted(AGENT_CAPABILITIES):
            policy = self.policies[CAPABILITY_POLICY[capability]]
            try:
                policy.require(
                    owner_id=self.owner_id,
                    actor_id=self.actor_id,
                    capability=capability,
                    session_validator=self.session_validator,
                )
            except PermissionError:
                continue
            granted.add(capability)
        return frozenset(granted)


class AgentToolAuthorization:
    """Fail-closed bridge from an agent capability to an existing tool policy."""

    def __init__(self, *, registry, workspace_policy, documents_policy,
                 owner_id: str, session_validator: Callable[[], object]):
        if not callable(session_validator):
            raise ValueError("A trusted session validator is required.")
        self.registry = registry
        self.owner_id = owner_id
        self.session_validator = session_validator
        self.policies = {
            "workspace": workspace_policy,
            "documents": documents_policy,
        }

    def grant(self, *, agent_id: str, capabilities, expires_at: float,
              requester_id: str) -> None:
        """Owner-only explicit grant, split across the existing Batch 6/7 policies."""
        if requester_id != self.owner_id:
            raise AgentPermissionError("Only the authenticated owner can grant agent tools.")
        self.session_validator()
        self.registry.get(agent_id)
        if isinstance(capabilities, (str, bytes)):
            raise ValueError("Agent capabilities must be a collection.")
        requested = frozenset(capabilities)
        if not requested or not requested.issubset(CAPABILITY_POLICY):
            raise ValueError("Unsupported or empty agent capability grant.")
        grouped = {"workspace": set(), "documents": set()}
        for capability in requested:
            self.registry.require_capability(agent_id, capability)
            grouped[CAPABILITY_POLICY[capability]].add(capability)
        try:
            for name, policy_caps in grouped.items():
                if policy_caps:
                    self.policies[name].grant(
                        owner_id=self.owner_id,
                        actor_id=agent_id,
                        capabilities=policy_caps,
                        expires_at=expires_at,
                        requester_id=self.owner_id,
                        session_validator=self.session_validator,
                    )
        except Exception:
            # A cross-policy grant is all-or-nothing from the adapter's view.
            for policy in self.policies.values():
                try:
                    policy.revoke(
                        owner_id=self.owner_id, actor_id=agent_id,
                        requester_id=self.owner_id,
                        session_validator=self.session_validator,
                    )
                except Exception:
                    pass
            raise

    def revoke(self, *, agent_id: str, requester_id: str) -> None:
        if requester_id != self.owner_id:
            raise AgentPermissionError("Only the authenticated owner can revoke agent tools.")
        self.session_validator()
        self.registry.get(agent_id)
        for policy in self.policies.values():
            policy.revoke(
                owner_id=self.owner_id, actor_id=agent_id,
                requester_id=self.owner_id,
                session_validator=self.session_validator,
            )

    def require(self, *, agent_id: str, capability: str) -> None:
        if capability not in CAPABILITY_POLICY:
            raise AgentPermissionError("Unsupported agent tool capability.")
        self.session_validator()
        self.registry.require_capability(agent_id, capability)
        policy = self.policies[CAPABILITY_POLICY[capability]]
        try:
            # The owner must separately grant the same capability to the agent
            # actor through the existing policy. Registry inheritance alone is
            # never sufficient to authorize a tool call.
            policy.require(
                owner_id=self.owner_id,
                actor_id=agent_id,
                capability=capability,
                session_validator=self.session_validator,
            )
        except PermissionError:
            raise AgentPermissionError(
                "The existing tool policy has no active grant for this agent."
            ) from None



class AgentToolServiceAdapter:
    """Route agent tool plans through the existing Batch 6 ToolService."""

    def __init__(self, *, authorization: AgentToolAuthorization, owner_id: str,
                 session_validator: Callable[[], object], registry, policy,
                 confirmations, audit):
        self.authorization = authorization
        self.owner_id = owner_id
        self.session_validator = session_validator
        self.registry = registry
        self.policy = policy
        self.confirmations = confirmations
        self.audit = audit
        self._services = {}

    def _service(self, agent_id: str):
        if not isinstance(agent_id, str) or not agent_id:
            raise AgentPermissionError("A valid agent identity is required.")
        self.session_validator()
        service = self._services.get(agent_id)
        if service is None:
            service = ToolService(
                owner_id=self.owner_id, actor_id=agent_id,
                session_validator=self.session_validator,
                registry=self.registry, policy=self.policy,
                confirmations=self.confirmations, audit=self.audit,
            )
            self._services[agent_id] = service
        else:
            service.session_validator()
        return service

    def plan(self, *, agent_id: str, tool_id: str, arguments: dict,
             idempotency_key=None):
        spec = self.registry.get(tool_id)
        self.authorization.require(agent_id=agent_id, capability=spec.capability)
        return self._service(agent_id).plan(
            tool_id, arguments, idempotency_key=idempotency_key
        )

    def request_confirmation(self, *, agent_id: str, task_id: str,
                             requester_id: str):
        if requester_id != self.owner_id:
            raise AgentPermissionError("Only the owner can authorize agent tool execution.")
        self.session_validator()
        service = self._service(agent_id)
        task = service._task(task_id)
        spec = self.registry.get(task.tool_id)
        self.authorization.require(agent_id=agent_id, capability=spec.capability)
        return service.request_confirmation(task_id)

    def execute(self, *, agent_id: str, task_id: str,
                requester_id: str, confirmation_token=None):
        if requester_id != self.owner_id:
            raise AgentPermissionError("Only the owner can execute an agent tool task.")
        self.session_validator()
        service = self._service(agent_id)
        task = service._task(task_id)
        spec = self.registry.get(task.tool_id)
        self.authorization.require(agent_id=agent_id, capability=spec.capability)
        return service.execute(task_id, confirmation_token)
