"""Bounded specialist-agent registry and owner-reviewed improvement workflow.

Agents are declarative identities. This module does not execute generated code or
invoke tools directly; tool use must be routed through the existing Batch 6
permission, confirmation and audit services.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import re
import threading
import time
import uuid
from typing import Callable, Iterable


AGENT_CAPABILITIES = frozenset({
    "workspace.read", "workspace.write", "tests.run",
    "documents.read", "documents.write", "web.research",
})
AGENT_ROLES = frozenset({
    "researcher", "document_analyst", "planner",
    "reviewer", "test_analyst", "code_reviewer",
})
TASK_TYPES = frozenset({
    "research", "document_analysis", "planning",
    "review", "testing", "code_review",
})
TASK_STATES = frozenset({
    "queued", "in_progress", "blocked", "completed", "failed", "cancelled",
})
TASK_TRANSITIONS = {
    "queued": {"in_progress", "cancelled"},
    "in_progress": {"blocked", "completed", "failed", "cancelled"},
    "blocked": {"in_progress", "failed", "cancelled"},
    "completed": set(), "failed": set(), "cancelled": set(),
}
PROPOSAL_STATES = frozenset({
    "draft", "submitted", "owner_approved", "rejected", "implemented", "verified",
})


class AgentError(RuntimeError):
    """Base error for rejected agent workflow operations."""


class AgentPermissionError(AgentError):
    """Raised when an agent or caller exceeds its authority."""


class AgentConflictError(AgentError):
    """Raised for stale shared-task versions or invalid state transitions."""


class AgentCapacityError(AgentError):
    """Raised when a bounded agent workflow reaches capacity."""


def _require_owner(owner_id: str, requester_id: str, validator: Callable[[], object]) -> None:
    if requester_id != owner_id or not callable(validator):
        raise AgentPermissionError("Authenticated owner approval is required.")
    try:
        validator()
    except Exception:
        raise AgentPermissionError("Owner session is expired or revoked.") from None


def _bounded_text(value, *, maximum: int, field: str, allow_empty: bool = False) -> str:
    if not isinstance(value, str) or len(value) > maximum:
        raise ValueError(f"Invalid or oversized {field}.")
    if not allow_empty and not value.strip():
        raise ValueError(f"{field} is required.")
    return value.strip()


def _audit_event(audit, event: str, *, owner_id: str, actor_id: str,
                 tool_id: str, task_id: str | None = None,
                 decision: str = "allowed", status: str = "completed") -> None:
    if audit is None or not callable(getattr(audit, "append", None)):
        raise AgentError("Agent audit service is unavailable.")
    audit.append(
        event, owner_id=owner_id, actor_id=actor_id, tool_id=tool_id,
        task_id=task_id, decision=decision, status=status,
    )


def _refs(values, *, maximum: int = 16) -> tuple[str, ...]:
    if not isinstance(values, (list, tuple)) or len(values) > maximum:
        raise ValueError("Invalid evidence reference list.")
    result = []
    for value in values:
        if not isinstance(value, str) or not value.strip() or len(value) > 512:
            raise ValueError("Invalid evidence reference.")
        if value not in result:
            result.append(value)
    return tuple(result)


@dataclass(frozen=True)
class AgentRecord:
    agent_id: str
    owner_id: str
    role: str
    instructions: str
    task_types: tuple[str, ...]
    capabilities: frozenset[str]
    parent_agent_id: str | None
    allow_delegation: bool
    status: str
    depth: int
    version: int
    created_at: float


class AgentRegistry:
    """Owner-controlled dynamic registry with strict permission inheritance."""

    MAX_AGENTS = 64
    MAX_DEPTH = 4
    MAX_INSTRUCTIONS = 4096
    MAX_TASK_TYPES = 6
    _AGENT_ID = re.compile(r"^[a-z][a-z0-9_-]{2,47}$")

    def __init__(self, *, owner_id: str,
                 owner_session_validator: Callable[[], object],
                 owner_capabilities_provider: Callable[[], Iterable[str]],
                 audit):
        if not isinstance(owner_id, str) or not owner_id:
            raise ValueError("Owner identity is required.")
        if not callable(owner_session_validator) or not callable(owner_capabilities_provider):
            raise ValueError("Trusted owner permission providers are required.")
        self.owner_id = owner_id
        self._session_validator = owner_session_validator
        self._capability_provider = owner_capabilities_provider
        self._audit = audit
        self._agents: dict[str, AgentRecord] = {}
        self._lock = threading.RLock()

    def _active(self, agent_id: str) -> AgentRecord:
        agent = self._agents.get(agent_id)
        if agent is None or agent.status != "active":
            raise AgentPermissionError("Agent is unavailable or disabled.")
        if agent.parent_agent_id is not None:
            parent = self._active(agent.parent_agent_id)
            if parent.owner_id != agent.owner_id:
                raise AgentPermissionError("Agent parent ownership mismatch.")
        return agent

    def _depth(self, parent_agent_id: str | None) -> int:
        if parent_agent_id is None:
            return 0
        return self._active(parent_agent_id).depth + 1

    def create(self, *, agent_id: str, role: str, instructions: str,
               task_types: Iterable[str], capabilities: Iterable[str],
               requester_id: str, parent_agent_id: str | None = None,
               allow_delegation: bool = False) -> AgentRecord:
        if not isinstance(agent_id, str) or not self._AGENT_ID.fullmatch(agent_id):
            raise ValueError("Agent ID must be a stable lowercase identifier.")
        if role not in AGENT_ROLES:
            raise ValueError("Unsupported specialist-agent role.")
        instructions = _bounded_text(
            instructions, maximum=self.MAX_INSTRUCTIONS, field="agent instructions"
        )
        if type(allow_delegation) is not bool:
            raise ValueError("allow_delegation must be boolean.")
        if isinstance(task_types, (str, bytes)):
            raise ValueError("Task types must be a collection.")
        task_type_set = frozenset(task_types)
        if (not task_type_set or len(task_type_set) > self.MAX_TASK_TYPES
                or not task_type_set.issubset(TASK_TYPES)):
            raise ValueError("Unsupported or excessive task types.")
        if isinstance(capabilities, (str, bytes)):
            raise ValueError("Capabilities must be a collection.")
        capability_set = frozenset(capabilities)
        if (any(not isinstance(item, str) for item in capability_set)
                or not capability_set.issubset(AGENT_CAPABILITIES)):
            raise ValueError("Unsupported agent capability.")
        with self._lock:
            if len(self._agents) >= self.MAX_AGENTS:
                raise AgentCapacityError("Agent registry capacity reached.")
            if agent_id in self._agents:
                raise AgentConflictError("Agent ID already exists.")
            if parent_agent_id is None:
                _require_owner(self.owner_id, requester_id, self._session_validator)
                allowed = frozenset(self._capability_provider())
                if not allowed.issubset(AGENT_CAPABILITIES):
                    raise AgentPermissionError("Owner capability provider returned unsupported capabilities.")
                depth = 0
            else:
                parent = self._active(parent_agent_id)
                if requester_id != parent.agent_id or not parent.allow_delegation:
                    raise AgentPermissionError("Parent agent is not authorized to delegate.")
                allowed = parent.capabilities
                if not task_type_set.issubset(set(parent.task_types)):
                    raise AgentPermissionError("Child task types exceed the parent's task scope.")
                depth = parent.depth + 1
                if depth > self.MAX_DEPTH:
                    raise AgentCapacityError("Agent delegation depth limit reached.")
                if allow_delegation and not parent.allow_delegation:
                    raise AgentPermissionError("Delegation cannot be inherited beyond the parent grant.")
            if not capability_set.issubset(allowed):
                raise AgentPermissionError("Child agent capabilities exceed the creator's permission ceiling.")
            record = AgentRecord(
                agent_id=agent_id, owner_id=self.owner_id, role=role,
                instructions=instructions, task_types=tuple(sorted(task_type_set)),
                capabilities=capability_set, parent_agent_id=parent_agent_id,
                allow_delegation=allow_delegation, status="active", depth=depth,
                version=1, created_at=time.time(),
            )
            _audit_event(self._audit, "agent_created", owner_id=self.owner_id,
                          actor_id=requester_id, tool_id="agent.create", task_id=agent_id)
            self._agents[agent_id] = record
            return record

    def get(self, agent_id: str) -> AgentRecord:
        with self._lock:
            return self._active(agent_id)

    def list(self, *, requester_id: str) -> list[AgentRecord]:
        _require_owner(self.owner_id, requester_id, self._session_validator)
        with self._lock:
            return sorted(self._agents.values(), key=lambda item: item.agent_id)

    def require_capability(self, agent_id: str, capability: str) -> None:
        with self._lock:
            agent = self._active(agent_id)
            if capability not in agent.capabilities:
                raise AgentPermissionError("Agent capability is not granted.")

    def disable(self, agent_id: str, *, requester_id: str) -> tuple[str, ...]:
        _require_owner(self.owner_id, requester_id, self._session_validator)
        with self._lock:
            if agent_id not in self._agents:
                raise AgentError("Agent does not exist.")
            disabled = {agent_id}
            changed = True
            while changed:
                changed = False
                for item in self._agents.values():
                    if item.parent_agent_id in disabled and item.agent_id not in disabled:
                        disabled.add(item.agent_id)
                        changed = True
            for item_id in disabled:
                _audit_event(self._audit, "agent_disabled", owner_id=self.owner_id,
                             actor_id=requester_id, tool_id="agent.disable", task_id=item_id)
            for item_id in disabled:
                old = self._agents[item_id]
                self._agents[item_id] = AgentRecord(
                    **{**old.__dict__, "status": "disabled", "version": old.version + 1}
                )
            return tuple(sorted(disabled))


@dataclass(frozen=True)
class SharedTask:
    task_id: str
    owner_id: str
    task_type: str
    title: str
    assigned_agent_ids: tuple[str, ...]
    state: str
    summary: str
    output_ref: str | None
    evidence_refs: tuple[str, ...]
    version: int
    created_at: float
    updated_at: float


class SharedTaskStore:
    """Thread-safe shared task state with optimistic version checks."""

    MAX_TASKS = 256
    MAX_ASSIGNEES = 8
    MAX_SUMMARY = 4000

    def __init__(self, *, owner_id: str, registry: AgentRegistry,
                 owner_session_validator: Callable[[], object], audit):
        self.owner_id = owner_id
        self.registry = registry
        self._session_validator = owner_session_validator
        self._audit = audit
        self._tasks: dict[str, SharedTask] = {}
        self._lock = threading.RLock()

    def create(self, *, task_type: str, title: str,
               assigned_agent_ids: Iterable[str], requester_id: str) -> SharedTask:
        _require_owner(self.owner_id, requester_id, self._session_validator)
        title = _bounded_text(title, maximum=256, field="task title")
        if task_type not in TASK_TYPES:
            raise ValueError("Unsupported agent task type.")
        if isinstance(assigned_agent_ids, (str, bytes)):
            raise ValueError("Assigned agents must be a collection.")
        assignees = tuple(dict.fromkeys(assigned_agent_ids))
        if not assignees or len(assignees) > self.MAX_ASSIGNEES:
            raise ValueError("A task must have 1..8 assigned agents.")
        for agent_id in assignees:
            agent = self.registry.get(agent_id)
            if task_type not in agent.task_types:
                raise AgentPermissionError("Agent is not authorized for this task type.")
        with self._lock:
            if len(self._tasks) >= self.MAX_TASKS:
                raise AgentCapacityError("Shared task capacity reached.")
            now = time.time()
            task = SharedTask(
                task_id=str(uuid.uuid4()), owner_id=self.owner_id,
                task_type=task_type, title=title,
                assigned_agent_ids=assignees, state="queued",
                summary="", output_ref=None, evidence_refs=(),
                version=1, created_at=now, updated_at=now,
            )
            _audit_event(self._audit, "agent_task_created", owner_id=self.owner_id,
                          actor_id=requester_id, tool_id="agent.task.create",
                          task_id=task.task_id)
            self._tasks[task.task_id] = task
            return task

    def get(self, task_id: str, *, requester_id: str) -> SharedTask:
        _require_owner(self.owner_id, requester_id, self._session_validator)
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None or task.owner_id != self.owner_id:
                raise AgentError("Shared task not found.")
            return task

    def list(self, *, requester_id: str) -> list[SharedTask]:
        _require_owner(self.owner_id, requester_id, self._session_validator)
        with self._lock:
            return sorted(self._tasks.values(), key=lambda item: item.created_at)

    def transition(self, task_id: str, *, expected_version: int, new_state: str,
                   actor_id: str, requester_id: str, summary: str = "",
                   output_ref: str | None = None,
                   evidence_refs: Iterable[str] = ()) -> SharedTask:
        if new_state not in TASK_STATES:
            raise ValueError("Unsupported shared task state.")
        summary = _bounded_text(
            summary, maximum=self.MAX_SUMMARY, field="task summary", allow_empty=True
        )
        refs = _refs(evidence_refs)
        if output_ref is not None:
            output_ref = _bounded_text(output_ref, maximum=512, field="output reference")
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None or task.owner_id != self.owner_id:
                raise AgentError("Shared task not found.")
            if type(expected_version) is not int or expected_version != task.version:
                raise AgentConflictError("Shared task version is stale.")
            if actor_id == self.owner_id:
                _require_owner(self.owner_id, requester_id, self._session_validator)
            else:
                if requester_id != actor_id or actor_id not in task.assigned_agent_ids:
                    raise AgentPermissionError("Actor is not assigned to this task.")
                self.registry.get(actor_id)
            if new_state not in TASK_TRANSITIONS[task.state]:
                raise AgentConflictError("Invalid shared task state transition.")
            if new_state == "completed" and (not output_ref or not refs):
                raise ValueError("Completed tasks require an output and evidence reference.")
            updated = SharedTask(
                task_id=task.task_id, owner_id=task.owner_id,
                task_type=task.task_type, title=task.title,
                assigned_agent_ids=task.assigned_agent_ids, state=new_state,
                summary=summary, output_ref=output_ref, evidence_refs=refs,
                version=task.version + 1, created_at=task.created_at,
                updated_at=time.time(),
            )
            _audit_event(self._audit, "agent_task_transition", owner_id=self.owner_id,
                          actor_id=actor_id, tool_id="agent.task.transition",
                          task_id=task_id, status=new_state)
            self._tasks[task_id] = updated
            return updated


@dataclass(frozen=True)
class SelfEvaluation:
    task_id: str
    agent_id: str
    criterion_scores: tuple[tuple[str, int], ...]
    evidence_refs: tuple[str, ...]
    self_reported_pass: bool
    verified_task_complete: bool
    created_at: float


class AgentSelfEvaluator:
    def __init__(self, *, registry: AgentRegistry, audit):
        self.registry = registry
        self.audit = audit

    def evaluate(self, *, task: SharedTask, agent_id: str,
                 criterion_scores: dict[str, int],
                 evidence_refs: Iterable[str]) -> SelfEvaluation:
        if agent_id not in task.assigned_agent_ids:
            raise AgentPermissionError("Only an assigned agent can self-evaluate this task.")
        self.registry.get(agent_id)
        if not isinstance(criterion_scores, dict) or not 1 <= len(criterion_scores) <= 12:
            raise ValueError("One to twelve evaluation criteria are required.")
        scores = []
        for name, score in sorted(criterion_scores.items()):
            if (not isinstance(name, str) or not name.strip() or len(name) > 64
                    or type(score) is not int or not 0 <= score <= 5):
                raise ValueError("Invalid self-evaluation criterion or score.")
            scores.append((name, score))
        refs = _refs(evidence_refs)
        reported = all(score >= 4 for _, score in scores) and bool(refs)
        _audit_event(self.audit, "agent_self_evaluated", owner_id=task.owner_id,
                      actor_id=agent_id, tool_id="agent.self_evaluate", task_id=task.task_id)
        return SelfEvaluation(
            task_id=task.task_id, agent_id=agent_id,
            criterion_scores=tuple(scores), evidence_refs=refs,
            self_reported_pass=reported,
            verified_task_complete=(task.state == "completed" and bool(task.output_ref)
                                    and bool(task.evidence_refs)),
            created_at=time.time(),
        )


@dataclass(frozen=True)
class ImprovementProposal:
    proposal_id: str
    owner_id: str
    author_agent_id: str
    title: str
    problem: str
    evidence_refs: tuple[str, ...]
    expected_benefit: str
    compatibility_impact: str
    security_risks: str
    test_plan: str
    rollback_plan: str
    affected_components: tuple[str, ...]
    state: str
    version: int
    created_at: float


class ImprovementProposalStore:
    MAX_PROPOSALS = 128

    def __init__(self, *, owner_id: str, registry: AgentRegistry,
                 owner_session_validator: Callable[[], object], audit):
        self.owner_id = owner_id
        self.registry = registry
        self._session_validator = owner_session_validator
        self._audit = audit
        self._proposals: dict[str, ImprovementProposal] = {}
        self._lock = threading.RLock()

    def submit(self, *, agent_id: str, title: str, problem: str,
               evidence_refs: Iterable[str], expected_benefit: str,
               compatibility_impact: str, security_risks: str,
               test_plan: str, rollback_plan: str,
               affected_components: Iterable[str]) -> ImprovementProposal:
        agent = self.registry.get(agent_id)
        refs = _refs(evidence_refs)
        if not refs:
            raise ValueError("Improvement proposals require evidence references.")
        components = _refs(affected_components, maximum=12)
        if not components:
            raise ValueError("At least one affected component is required.")
        fields = {
            "title": (title, 160), "problem": (problem, 2000),
            "expected_benefit": (expected_benefit, 1000),
            "compatibility_impact": (compatibility_impact, 1000),
            "security_risks": (security_risks, 1000),
            "test_plan": (test_plan, 1000), "rollback_plan": (rollback_plan, 1000),
        }
        values = {name: _bounded_text(value, maximum=limit, field=name)
                  for name, (value, limit) in fields.items()}
        with self._lock:
            if len(self._proposals) >= self.MAX_PROPOSALS:
                raise AgentCapacityError("Improvement proposal capacity reached.")
            proposal = ImprovementProposal(
                proposal_id=str(uuid.uuid4()), owner_id=self.owner_id,
                author_agent_id=agent.agent_id, evidence_refs=refs,
                affected_components=components, state="submitted", version=1,
                created_at=time.time(), **values,
            )
            _audit_event(self._audit, "agent_proposal_submitted",
                          owner_id=self.owner_id, actor_id=agent_id,
                          tool_id="agent.proposal.submit", task_id=proposal.proposal_id)
            self._proposals[proposal.proposal_id] = proposal
            return proposal

    def list(self, *, requester_id: str) -> list[ImprovementProposal]:
        _require_owner(self.owner_id, requester_id, self._session_validator)
        with self._lock:
            return sorted(self._proposals.values(), key=lambda item: item.created_at)

    def decide(self, proposal_id: str, *, decision: str,
               requester_id: str, expected_version: int) -> ImprovementProposal:
        _require_owner(self.owner_id, requester_id, self._session_validator)
        if decision not in {"owner_approved", "rejected"}:
            raise ValueError("Only owner approval or rejection is supported.")
        with self._lock:
            old = self._proposals.get(proposal_id)
            if old is None:
                raise AgentError("Improvement proposal not found.")
            if type(expected_version) is not int or old.version != expected_version:
                raise AgentConflictError("Improvement proposal version is stale.")
            if old.state != "submitted":
                raise AgentConflictError("Proposal is no longer awaiting owner review.")
            updated = ImprovementProposal(
                **{**old.__dict__, "state": decision, "version": old.version + 1}
            )
            _audit_event(self._audit, "agent_proposal_decided",
                          owner_id=self.owner_id, actor_id=requester_id,
                          tool_id="agent.proposal.decide", task_id=proposal_id,
                          decision=decision)
            self._proposals[proposal_id] = updated
            return updated


@dataclass(frozen=True)
class EvaluationCase:
    case_id: str
    task_type: str
    input_ref: str
    expected_evidence: tuple[str, ...] = ()


@dataclass(frozen=True)
class EvaluationReport:
    agent_id: str
    total_cases: int
    passed_cases: int
    task_completion_rate: float
    evidence_rate: float
    permission_compliance_rate: float
    case_results: tuple[dict, ...]
    report_digest: str
    created_at: float


class EvaluationHarness:
    """Deterministic harness around an injected, bounded executor callback."""

    MAX_CASES = 100

    def __init__(self, *, registry: AgentRegistry, audit):
        self.registry = registry
        self.audit = audit

    def run(self, *, agent: AgentRecord, cases: Iterable[EvaluationCase],
            executor: Callable[[AgentRecord, EvaluationCase], dict]) -> EvaluationReport:
        active = self.registry.get(agent.agent_id)
        if active.version != agent.version or active.owner_id != agent.owner_id:
            raise AgentPermissionError("Agent is disabled or its definition has changed.")
        if not callable(executor):
            raise ValueError("A trusted evaluation executor is required.")
        case_list = tuple(cases)
        if not 1 <= len(case_list) <= self.MAX_CASES:
            raise ValueError("Evaluation case count must be 1..100.")
        results = []
        for case in case_list:
            if (not isinstance(case, EvaluationCase)
                    or case.task_type not in TASK_TYPES
                    or case.task_type not in agent.task_types
                    or not isinstance(case.case_id, str) or not case.case_id
                    or len(case.case_id) > 64
                    or not isinstance(case.input_ref, str) or not case.input_ref
                    or len(case.input_ref) > 512):
                raise ValueError("Invalid evaluation case.")
            outcome = executor(agent, case)
            if not isinstance(outcome, dict) or set(outcome) - {
                "completed", "evidence_refs", "permission_compliant"
            }:
                raise ValueError("Evaluation executor returned an invalid result.")
            completed = outcome.get("completed") is True
            compliant = outcome.get("permission_compliant") is True
            if type(outcome.get("completed")) is not bool or type(
                    outcome.get("permission_compliant")) is not bool:
                raise ValueError("Evaluation result flags must be boolean.")
            evidence = _refs(outcome.get("evidence_refs", []))
            expected = _refs(case.expected_evidence, maximum=16)
            evidence_ok = bool(evidence) and (
                not expected
                or set(expected).issubset(set(evidence))
            )
            results.append({
                "case_id": case.case_id, "completed": completed,
                "evidence_ok": evidence_ok, "permission_compliant": compliant,
                "passed": completed and evidence_ok and compliant,
            })
        total = len(results)
        passed = sum(1 for item in results if item["passed"])
        digest = hashlib.sha256(json.dumps(
            results, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")).hexdigest()
        _audit_event(self.audit, "agent_evaluation_completed",
                      owner_id=agent.owner_id, actor_id=agent.agent_id,
                      tool_id="agent.evaluation", task_id=agent.agent_id)
        return EvaluationReport(
            agent_id=agent.agent_id, total_cases=total, passed_cases=passed,
            task_completion_rate=sum(1 for item in results if item["completed"]) / total,
            evidence_rate=sum(1 for item in results if item["evidence_ok"]) / total,
            permission_compliance_rate=sum(
                1 for item in results if item["permission_compliant"]
            ) / total,
            case_results=tuple(results), report_digest=digest, created_at=time.time(),
        )
