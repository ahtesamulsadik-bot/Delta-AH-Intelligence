"""Owner-authenticated API for Batch 8 agent administration."""
from __future__ import annotations

from dataclasses import asdict, is_dataclass
from pathlib import Path
import threading
import time

from core.agents.workflow import AgentRecord, SharedTask, ImprovementProposal
from core.agents.storage import AgentStateError, EncryptedAgentStateStore
from core.tools import ToolError, ToolPermissionError, ToolRegistryError

from core.agents import (
    AgentCapabilityProvider, AgentRegistry, AgentToolAuthorization, AgentToolServiceAdapter,
    AgentError, AgentPermissionError, AgentConflictError, AgentCapacityError,
    SharedTaskStore, ImprovementProposalStore,
)


def _json_safe(value):
    if is_dataclass(value):
        return _json_safe(asdict(value))
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (set, frozenset, tuple, list)):
        return [_json_safe(item) for item in value]
    return value


class AgentsApi:
    """Owner-authenticated management boundary with durable shared workflow state."""

    def __init__(self, runtime, tools_api, documents_api):
        self.runtime = runtime
        self.tools_api = tools_api
        self.documents_api = documents_api
        self.owner_id = runtime.authenticator.owner_id
        self.audit = tools_api.environment.audit
        self._lock = threading.RLock()
        self._legacy_state_path = Path(runtime.memory_path).expanduser().resolve().parent / "agent-state.sqlite3"
        self._encrypted_state_path = self._legacy_state_path.with_name("agent-state.enc")
        self.state_store = None
        self._state_session_id = None

        def validate_session():
            session = self.runtime.session
            if session is None:
                raise PermissionError("Authentication required.")
            session.require_valid()
            self._ensure_state_store(session)

        self._validate_session = validate_session
        provider = AgentCapabilityProvider(
            owner_id=self.owner_id, actor_id=self.owner_id,
            session_validator=validate_session,
            workspace_policy=tools_api.environment.policy,
            documents_policy=documents_api.policy,
        )
        self.registry = AgentRegistry(
            owner_id=self.owner_id,
            owner_session_validator=validate_session,
            owner_capabilities_provider=provider,
            audit=self.audit,
        )
        self.tasks = SharedTaskStore(
            owner_id=self.owner_id, registry=self.registry,
            owner_session_validator=validate_session, audit=self.audit,
        )
        self.proposals = ImprovementProposalStore(
            owner_id=self.owner_id, registry=self.registry,
            owner_session_validator=validate_session, audit=self.audit,
        )
        self.authorization = AgentToolAuthorization(
            registry=self.registry,
            workspace_policy=tools_api.environment.policy,
            documents_policy=documents_api.policy,
            owner_id=self.owner_id, session_validator=validate_session,
        )
        self._tool_adapters = {}

    def _ensure_state_store(self, session):
        with self._lock:
            if self.state_store is not None and self._state_session_id == session.session_id:
                return
            store = EncryptedAgentStateStore(
                self._encrypted_state_path, owner_id=self.owner_id,
                sealer=session.sealer("agents"),
                legacy_path=self._legacy_state_path,
            )
            self.state_store = store
            self._load_state()
            self._state_session_id = session.session_id

    def _tool_adapter(self, agent_id, source):
        key = (agent_id, source)
        with self._lock:
            adapter = self._tool_adapters.get(key)
            if adapter is not None:
                return adapter
            if source == "workspace":
                registry = self.tools_api.environment.registry
                policy = self.tools_api.environment.policy
                confirmations = self.tools_api.environment.confirmations
            elif source == "documents":
                registry = self.documents_api.registry
                policy = self.documents_api.policy
                confirmations = self.documents_api.confirmations
            else:
                raise ValueError("Unsupported agent tool service.")
            adapter = AgentToolServiceAdapter(
                authorization=self.authorization, owner_id=self.owner_id,
                session_validator=self._validate_session, registry=registry,
                policy=policy, confirmations=confirmations, audit=self.audit,
            )
            self._tool_adapters[key] = adapter
            return adapter

    def _load_state(self):
        state = self.state_store.load(self.owner_id)
        try:
            agents = []
            for item in state["agents"]:
                value = dict(item)
                value["task_types"] = tuple(value["task_types"])
                value["capabilities"] = frozenset(value["capabilities"])
                agents.append(AgentRecord(**value))
            tasks = []
            for item in state["tasks"]:
                value = dict(item)
                value["assigned_agent_ids"] = tuple(value["assigned_agent_ids"])
                value["evidence_refs"] = tuple(value["evidence_refs"])
                tasks.append(SharedTask(**value))
            proposals = []
            for item in state["proposals"]:
                value = dict(item)
                value["evidence_refs"] = tuple(value["evidence_refs"])
                value["affected_components"] = tuple(value["affected_components"])
                proposals.append(ImprovementProposal(**value))
            if (len({x.agent_id for x in agents}) != len(agents)
                    or len({x.task_id for x in tasks}) != len(tasks)
                    or len({x.proposal_id for x in proposals}) != len(proposals)):
                raise ValueError("Duplicate state identifiers.")
            agent_ids = {x.agent_id for x in agents}
            if any(x.parent_agent_id is not None and x.parent_agent_id not in agent_ids
                   for x in agents):
                raise ValueError("Agent parent reference is missing.")
            if any(not set(x.assigned_agent_ids).issubset(agent_ids) for x in tasks):
                raise ValueError("Task agent reference is missing.")
            if any(x.author_agent_id not in agent_ids for x in proposals):
                raise ValueError("Proposal agent reference is missing.")
            self.registry._agents = {x.agent_id: x for x in agents}
            self.tasks._tasks = {x.task_id: x for x in tasks}
            self.proposals._proposals = {x.proposal_id: x for x in proposals}
        except Exception:
            raise AgentStateError("Persisted agent state failed schema validation.") from None

    def _snapshot(self):
        return (dict(self.registry._agents), dict(self.tasks._tasks),
                dict(self.proposals._proposals))

    def _restore(self, snapshot):
        self.registry._agents, self.tasks._tasks, self.proposals._proposals = snapshot

    def _persist(self):
        self.state_store.replace_all(
            self.owner_id,
            agents=[_json_safe(x) for x in self.registry._agents.values()],
            tasks=[_json_safe(x) for x in self.tasks._tasks.values()],
            proposals=[_json_safe(x) for x in self.proposals._proposals.values()],
        )

    def _mutate(self, operation):
        with self._lock:
            snapshot = self._snapshot()
            try:
                result = operation()
                self._persist()
                return result
            except Exception:
                self._restore(snapshot)
                raise

    def export_profile_state(self):
        self._validate_session()
        with self._lock:
            return {
                "agents": [_json_safe(x) for x in self.registry._agents.values()],
                "tasks": [_json_safe(x) for x in self.tasks._tasks.values()],
                "proposals": [_json_safe(x) for x in self.proposals._proposals.values()],
            }

    def restore_profile_state(self, state):
        self._validate_session()
        if not isinstance(state, dict) or set(state) != {"agents", "tasks", "proposals"}:
            raise AgentStateError("Imported agent profile is invalid.")
        with self._lock:
            old = self._snapshot()
            try:
                self.state_store.replace_all(
                    self.owner_id, agents=state["agents"],
                    tasks=state["tasks"], proposals=state["proposals"],
                )
                self._load_state()
            except Exception:
                self._restore(old)
                raise

    def handle_get(self, path):
        try:
            self._validate_session()
            if path == "/api/v1/agents":
                return 200, {"agents": _json_safe(self.registry.list(requester_id=self.owner_id))}
            if path == "/api/v1/agents/proposals":
                return 200, {"proposals": _json_safe(self.proposals.list(requester_id=self.owner_id))}
            if path == "/api/v1/agents/tasks":
                return 200, {"tasks": _json_safe(self.tasks.list(requester_id=self.owner_id))}
            parts = path.strip("/").split("/")
            if len(parts) == 5 and parts[:4] == ["api", "v1", "agents", "tasks"]:
                task = self.tasks.get(parts[4], requester_id=self.owner_id)
                return 200, {"task": _json_safe(task)}
            return 404, {"error": "Endpoint not found."}
        except PermissionError:
            return 401, {"error": "Authentication required."}
        except Exception:
            return 500, {"error": "Agent registry unavailable."}

    def handle_post(self, path, body):
        try:
            self._validate_session()
            if not isinstance(body, dict):
                return 400, {"error": "A JSON object request body is required."}

            if path == "/api/v1/agents":
                record = self._mutate(lambda: self.registry.create(
                    agent_id=body.get("agent_id"),
                    role=body.get("role"),
                    instructions=body.get("instructions"),
                    task_types=body.get("task_types"),
                    capabilities=body.get("capabilities", []),
                    requester_id=self.owner_id,
                    allow_delegation=body.get("allow_delegation", False),
                ))
                return 201, {"agent": _json_safe(record)}

            parts = path.strip("/").split("/")
            if (len(parts) == 7 and parts[:3] == ["api", "v1", "agents"]
                    and parts[4] == "tools" and parts[6] == "tasks"):
                agent_id, source = parts[3], parts[5]
                tool_id = body.get("tool_id")
                arguments = body.get("arguments", {})
                if not isinstance(tool_id, str) or not isinstance(arguments, dict):
                    return 400, {"error": "tool_id and object arguments are required."}
                adapter = self._tool_adapter(agent_id, source)
                task = adapter.plan(
                    agent_id=agent_id, tool_id=tool_id, arguments=arguments,
                    idempotency_key=body.get("idempotency_key"),
                )
                return 201, {"tool_task": task}

            if (len(parts) == 9 and parts[:3] == ["api", "v1", "agents"]
                    and parts[4] == "tools" and parts[6] == "tasks"):
                agent_id, source, task_id, action = parts[3], parts[5], parts[7], parts[8]
                adapter = self._tool_adapter(agent_id, source)
                if action == "confirm":
                    result = adapter.request_confirmation(
                        agent_id=agent_id, task_id=task_id, requester_id=self.owner_id
                    )
                    return 200, result
                if action == "execute":
                    result = adapter.execute(
                        agent_id=agent_id, task_id=task_id,
                        requester_id=self.owner_id,
                        confirmation_token=body.get("confirmation_token"),
                    )
                    return 200, result

            if len(parts) == 6 and parts[:3] == ["api", "v1", "agents"]:
                agent_id, section, action = parts[3], parts[4], parts[5]
                if section == "permissions" and action == "grant":
                    capabilities = body.get("capabilities")
                    ttl = body.get("expires_in_seconds", 900)
                    if type(ttl) is not int or not 60 <= ttl <= 3600:
                        return 400, {"error": "Permission expiry must be 60..3600 seconds."}
                    if (not isinstance(capabilities, (list, tuple, set, frozenset))
                            or not capabilities
                            or any(not isinstance(item, str) for item in capabilities)):
                        return 400, {"error": "A non-empty capability-name collection is required."}
                    self.audit.append(
                        "agent_permissions_grant_authorized", owner_id=self.owner_id,
                        actor_id=self.owner_id, tool_id="agent.permissions.grant",
                        task_id=agent_id, decision="owner_approved", status="requested",
                        capability=",".join(sorted(capabilities)),
                    )
                    self.authorization.grant(
                        agent_id=agent_id, capabilities=capabilities,
                        expires_at=time.time() + ttl, requester_id=self.owner_id,
                    )
                    return 200, {"granted": True, "agent_id": agent_id,
                                 "capabilities": sorted(capabilities), "expires_in_seconds": ttl}
                if section == "permissions" and action == "revoke":
                    self.audit.append(
                        "agent_permissions_revoke_authorized", owner_id=self.owner_id,
                        actor_id=self.owner_id, tool_id="agent.permissions.revoke",
                        task_id=agent_id, decision="owner_approved", status="requested",
                    )
                    self.authorization.revoke(
                        agent_id=agent_id, requester_id=self.owner_id
                    )
                    return 200, {"revoked": True, "agent_id": agent_id}
                if section == "lifecycle" and action == "disable":
                    disabled = self._mutate(
                        lambda: self.registry.disable(agent_id, requester_id=self.owner_id)
                    )
                    return 200, {"disabled_agent_ids": list(disabled)}

            if path == "/api/v1/agents/tasks":
                task = self._mutate(lambda: self.tasks.create(
                    task_type=body.get("task_type"),
                    title=body.get("title"),
                    assigned_agent_ids=body.get("assigned_agent_ids"),
                    requester_id=self.owner_id,
                ))
                return 201, {"task": _json_safe(task)}

            if path == "/api/v1/agents/proposals/submit":
                proposal = self._mutate(lambda: self.proposals.submit(
                    agent_id=body.get("agent_id"),
                    title=body.get("title"),
                    problem=body.get("problem"),
                    evidence_refs=body.get("evidence_refs", []),
                    expected_benefit=body.get("expected_benefit"),
                    compatibility_impact=body.get("compatibility_impact"),
                    security_risks=body.get("security_risks"),
                    test_plan=body.get("test_plan"),
                    rollback_plan=body.get("rollback_plan"),
                    affected_components=body.get("affected_components", []),
                ))
                return 201, {"proposal": _json_safe(proposal)}

            if path == "/api/v1/agents/proposals/decision":
                proposal_id = body.get("proposal_id")
                proposal = self._mutate(lambda: self.proposals.decide(
                    proposal_id, decision=body.get("decision"),
                    requester_id=self.owner_id,
                    expected_version=body.get("expected_version"),
                ))
                return 200, {"proposal": _json_safe(proposal)}

            if len(parts) == 6 and parts[:4] == ["api", "v1", "agents", "tasks"]:
                task_id, action = parts[4], parts[5]
                if action == "transition":
                    task = self._mutate(lambda: self.tasks.transition(
                        task_id, expected_version=body.get("expected_version"),
                        new_state=body.get("new_state"),
                        actor_id=self.owner_id, requester_id=self.owner_id,
                        summary=body.get("summary", ""),
                        output_ref=body.get("output_ref"),
                        evidence_refs=body.get("evidence_refs", []),
                    ))
                    return 200, {"task": _json_safe(task)}

            return 404, {"error": "Endpoint not found."}
        except ToolPermissionError:
            return 403, {"error": "Tool permission or owner confirmation denied."}
        except ToolRegistryError:
            return 404, {"error": "Unknown registered tool."}
        except ToolError:
            return 400, {"error": "Agent tool task failed or task is no longer available."}
        except PermissionError:
            return 401, {"error": "Authentication required."}
        except AgentConflictError:
            return 409, {"error": "Agent, task or proposal version conflict."}
        except AgentPermissionError:
            return 403, {"error": "Agent permission denied."}
        except AgentCapacityError:
            return 429, {"error": "Agent workflow capacity reached."}
        except (AgentError, ValueError, TypeError):
            return 400, {"error": "Invalid agent workflow request."}
        except Exception:
            return 500, {"error": "Agent operation failed."}
