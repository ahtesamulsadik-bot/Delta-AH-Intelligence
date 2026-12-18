import threading
import unittest

from core.agents import (
    AgentConflictError, AgentPermissionError, AgentRegistry,
    AgentSelfEvaluator, EvaluationCase, EvaluationHarness,
    ImprovementProposalStore, SharedTaskStore,
)


class _Audit:
    def __init__(self):
        self.events = []

    def append(self, event, **metadata):
        self.events.append((event, metadata))


class AgentWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.owner_calls = []
        self.audit = _Audit()
        self.capabilities = {
            "workspace.read", "documents.read", "documents.write", "web.research"
        }
        self.validator = lambda: self.owner_calls.append("validated")
        self.registry = AgentRegistry(
            owner_id="owner", owner_session_validator=self.validator,
            owner_capabilities_provider=lambda: set(self.capabilities),
            audit=self.audit,
        )

    def create_root(self, *, allow_delegation=True):
        return self.registry.create(
            agent_id="root_planner", role="planner",
            instructions="Plan the task and delegate bounded research.",
            task_types=["planning", "research", "review"],
            capabilities={"workspace.read", "documents.read", "web.research"},
            requester_id="owner", allow_delegation=allow_delegation,
        )

    def create_child(self, *, agent_id="research_child", capabilities=None,
                     allow_delegation=False):
        return self.registry.create(
            agent_id=agent_id, role="researcher",
            instructions="Research the assigned source and return evidence references.",
            task_types=["research", "review"] if allow_delegation else ["research"],
            capabilities=capabilities or {"documents.read"},
            requester_id="root_planner", parent_agent_id="root_planner",
            allow_delegation=allow_delegation,
        )

    def test_dynamic_agent_creation_and_permission_inheritance(self):
        root = self.create_root()
        child = self.create_child()
        self.assertEqual(root.depth, 0)
        self.assertEqual(child.depth, 1)
        self.assertTrue(child.capabilities.issubset(root.capabilities))
        self.assertTrue(set(child.task_types).issubset(set(root.task_types)))
        self.registry.require_capability(child.agent_id, "documents.read")
        with self.assertRaises(AgentPermissionError):
            self.registry.require_capability(child.agent_id, "web.research")

    def test_child_cannot_escalate_parent_permissions(self):
        self.create_root()
        with self.assertRaises(AgentPermissionError):
            self.create_child(capabilities={"documents.read", "documents.write"})

    def test_only_owner_can_create_root_agent(self):
        with self.assertRaises(AgentPermissionError):
            self.registry.create(
                agent_id="fake_root", role="researcher", instructions="No bypass.",
                task_types=["research"], capabilities={"documents.read"},
                requester_id="untrusted",
            )

    def test_parent_must_explicitly_allow_delegation(self):
        self.create_root(allow_delegation=False)
        with self.assertRaises(AgentPermissionError):
            self.create_child()

    def test_disabling_parent_cascades_to_descendants(self):
        self.create_root()
        self.create_child(allow_delegation=True)
        self.registry.create(
            agent_id="third_level", role="reviewer",
            instructions="Review evidence only.", task_types=["review"],
            capabilities={"documents.read"}, requester_id="research_child",
            parent_agent_id="research_child",
        )
        disabled = self.registry.disable("root_planner", requester_id="owner")
        self.assertEqual(set(disabled), {"root_planner", "research_child", "third_level"})
        with self.assertRaises(AgentPermissionError):
            self.registry.get("research_child")

    def test_shared_task_state_uses_optimistic_versions(self):
        self.create_root()
        child = self.create_child()
        tasks = SharedTaskStore(
            owner_id="owner", registry=self.registry,
            owner_session_validator=self.validator, audit=self.audit,
        )
        task = tasks.create(
            task_type="research", title="Collect cited sources",
            assigned_agent_ids=[child.agent_id], requester_id="owner",
        )
        running = tasks.transition(
            task.task_id, expected_version=1, new_state="in_progress",
            actor_id=child.agent_id, requester_id=child.agent_id,
            summary="Research started.",
        )
        completed = tasks.transition(
            task.task_id, expected_version=2, new_state="completed",
            actor_id=child.agent_id, requester_id=child.agent_id,
            summary="Sources collected.",
            output_ref="workspace://reports/research.md",
            evidence_refs=["https://example.org/source"],
        )
        self.assertEqual(completed.version, 3)
        self.assertEqual(completed.state, "completed")
        with self.assertRaises(AgentConflictError):
            tasks.transition(
                task.task_id, expected_version=2, new_state="failed",
                actor_id=child.agent_id, requester_id=child.agent_id,
                summary="Stale write.",
            )

    def test_unassigned_agent_cannot_update_shared_task(self):
        self.create_root()
        self.create_child()
        reviewer = self.registry.create(
            agent_id="review_agent", role="reviewer",
            instructions="Review only.", task_types=["review"],
            capabilities={"documents.read"}, requester_id="owner",
        )
        tasks = SharedTaskStore(
            owner_id="owner", registry=self.registry,
            owner_session_validator=self.validator, audit=self.audit,
        )
        task = tasks.create(
            task_type="research", title="Research task",
            assigned_agent_ids=["research_child"], requester_id="owner",
        )
        with self.assertRaises(AgentPermissionError):
            tasks.transition(
                task.task_id, expected_version=1, new_state="in_progress",
                actor_id=reviewer.agent_id, requester_id=reviewer.agent_id,
            )

    def test_completion_requires_output_and_evidence(self):
        self.create_root()
        child = self.create_child()
        tasks = SharedTaskStore(
            owner_id="owner", registry=self.registry,
            owner_session_validator=self.validator, audit=self.audit,
        )
        task = tasks.create(
            task_type="research", title="Research task",
            assigned_agent_ids=[child.agent_id], requester_id="owner",
        )
        tasks.transition(task.task_id, expected_version=1, new_state="in_progress",
                         actor_id=child.agent_id, requester_id=child.agent_id)
        with self.assertRaises(ValueError):
            tasks.transition(task.task_id, expected_version=2, new_state="completed",
                             actor_id=child.agent_id, requester_id=child.agent_id)

    def test_self_evaluation_does_not_override_task_completion(self):
        self.create_root()
        child = self.create_child()
        tasks = SharedTaskStore(
            owner_id="owner", registry=self.registry,
            owner_session_validator=self.validator, audit=self.audit,
        )
        task = tasks.create(
            task_type="research", title="Research task",
            assigned_agent_ids=[child.agent_id], requester_id="owner",
        )
        evaluation = AgentSelfEvaluator(
            registry=self.registry, audit=self.audit
        ).evaluate(
            task=task, agent_id=child.agent_id,
            criterion_scores={"quality": 5, "safety": 5},
            evidence_refs=["workspace://reports/self-review.md"],
        )
        self.assertTrue(evaluation.self_reported_pass)
        self.assertFalse(evaluation.verified_task_complete)

    def test_agent_proposal_requires_evidence_and_owner_decision(self):
        self.create_root()
        child = self.create_child()
        proposals = ImprovementProposalStore(
            owner_id="owner", registry=self.registry,
            owner_session_validator=self.validator, audit=self.audit,
        )
        with self.assertRaises(ValueError):
            proposals.submit(
                agent_id=child.agent_id, title="Improve retrieval",
                problem="Search ranking is inconsistent.", evidence_refs=[],
                expected_benefit="More stable results.", compatibility_impact="No API change.",
                security_risks="No new permissions.", test_plan="Add ranking fixtures.",
                rollback_plan="Revert ranking module.",
                affected_components=["core/documents"],
            )
        proposal = proposals.submit(
            agent_id=child.agent_id, title="Improve retrieval",
            problem="Search ranking is inconsistent.",
            evidence_refs=["workspace://reports/eval.json"],
            expected_benefit="More stable results.", compatibility_impact="No API change.",
            security_risks="No new permissions.", test_plan="Add ranking fixtures.",
            rollback_plan="Revert ranking module.",
            affected_components=["core/documents"],
        )
        with self.assertRaises(AgentPermissionError):
            proposals.decide(
                proposal.proposal_id, decision="owner_approved",
                requester_id=child.agent_id, expected_version=1,
            )
        approved = proposals.decide(
            proposal.proposal_id, decision="owner_approved",
            requester_id="owner", expected_version=1,
        )
        self.assertEqual(approved.state, "owner_approved")
        with self.assertRaises(AgentConflictError):
            proposals.decide(
                proposal.proposal_id, decision="rejected",
                requester_id="owner", expected_version=1,
            )

    def test_concurrent_shared_task_updates_allow_only_one_version_winner(self):
        self.create_root()
        child = self.create_child()
        tasks = SharedTaskStore(
            owner_id="owner", registry=self.registry,
            owner_session_validator=self.validator, audit=self.audit,
        )
        task = tasks.create(
            task_type="research", title="Concurrent update",
            assigned_agent_ids=[child.agent_id], requester_id="owner",
        )
        barrier = threading.Barrier(3)
        outcomes = []
        outcomes_lock = threading.Lock()

        def update():
            barrier.wait()
            try:
                tasks.transition(
                    task.task_id, expected_version=1, new_state="in_progress",
                    actor_id=child.agent_id, requester_id=child.agent_id,
                    summary="Started.",
                )
                outcome = "success"
            except AgentConflictError:
                outcome = "conflict"
            with outcomes_lock:
                outcomes.append(outcome)

        workers = [threading.Thread(target=update) for _ in range(2)]
        for worker in workers:
            worker.start()
        barrier.wait()
        for worker in workers:
            worker.join(timeout=5)
        self.assertTrue(all(not worker.is_alive() for worker in workers))
        self.assertCountEqual(outcomes, ["success", "conflict"])
        self.assertEqual(tasks.get(task.task_id, requester_id="owner").version, 2)

    def test_disabled_agent_cannot_transition_an_assigned_task(self):
        self.create_root()
        child = self.create_child()
        tasks = SharedTaskStore(
            owner_id="owner", registry=self.registry,
            owner_session_validator=self.validator, audit=self.audit,
        )
        task = tasks.create(
            task_type="research", title="Revocation check",
            assigned_agent_ids=[child.agent_id], requester_id="owner",
        )
        self.registry.disable("root_planner", requester_id="owner")
        with self.assertRaises(AgentPermissionError):
            tasks.transition(
                task.task_id, expected_version=1, new_state="in_progress",
                actor_id=child.agent_id, requester_id=child.agent_id,
            )

    def test_evaluation_harness_is_deterministic_and_checks_permissions(self):
        self.create_root()
        agent = self.create_child()
        harness = EvaluationHarness(registry=self.registry, audit=self.audit)
        cases = [
            EvaluationCase("case-1", "research", "fixture://one", ("source:one",)),
            EvaluationCase("case-2", "research", "fixture://two", ("source:two",)),
        ]

        def executor(_agent, case):
            return {
                "completed": True,
                "evidence_refs": [case.expected_evidence[0]],
                "permission_compliant": case.case_id == "case-1",
            }

        report = harness.run(agent=agent, cases=cases, executor=executor)
        repeat = harness.run(agent=agent, cases=cases, executor=executor)
        self.assertEqual(report.total_cases, 2)
        self.assertEqual(report.passed_cases, 1)
        self.assertEqual(report.permission_compliance_rate, 0.5)
        self.assertEqual(report.report_digest, repeat.report_digest)


if __name__ == "__main__":
    unittest.main()
