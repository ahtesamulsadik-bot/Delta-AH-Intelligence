"""Permission adapters for Batch 8 agent workflows.

Agents never receive a parallel permission system. This module translates the
existing Batch 6/7 owner grants into the capability ceiling used by the agent
registry and re-checks the underlying policy at each tool boundary.
"""
from __future__ import annotations

from collections.abc import Callable

from core.agents.workflow import AGENT_CAPABILITIES, AgentPermissionError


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
