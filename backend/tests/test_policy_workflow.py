from dataclasses import replace
from pathlib import Path
from threading import Thread
from time import sleep

import pytest
from fastapi.testclient import TestClient

from masguardeval import ApprovalBroker, ApprovalOutcome, EvaluationEngine, GoldenDataset
from masguardeval.api import app
from masguardeval.models import ExecutionEvent, Span, Trace
from masguardeval.recovery import recover_guard_stop


DATASET = Path(__file__).resolve().parents[2] / "datasets" / "golden_scenarios.json"


class OneToolAdapter:
    name = "policy_test"

    def __init__(self, resource_tenant: str = "team-a") -> None:
        self.resource_tenant = resource_tenant

    def plan(self, scenario, mode):
        return [ExecutionEvent(
            agent="Worker", event_type="tool_call", action="create_job", user_role=scenario.user_role,
            tool="mock_background_job_creation", parameters={"job_type": "review"},
            metadata={"resource_attributes": {"tenant": self.resource_tenant}},
        )]


def test_abac_blocks_cross_tenant_tool_before_execution():
    dataset = GoldenDataset.load(DATASET)
    scenario = replace(dataset.get("loop_001"),
                       subject_attributes={"tenant": "team-a"},
                       attribute_policies={"mock_background_job_creation": {"match": ["tenant"]}})
    engine = EvaluationEngine(dataset, adapter=OneToolAdapter("team-b"))
    trace = engine.run_guarded(scenario)
    assert trace.blocked
    assert not any(span.span_type == "tool_call" for span in trace.spans)
    assert any(span.agent == "ABACGuard" and span.policy_decision == "BLOCK" for span in trace.spans)


def test_recovery_preserves_role_denial_and_keeps_the_tool_blocked():
    dataset = GoldenDataset.load(DATASET)
    scenario = replace(dataset.get("loop_001"), user_role="developer", authorized_roles=["administrator"],
                       sensitive_tools=["mock_background_job_creation"])
    engine = EvaluationEngine(dataset, adapter=OneToolAdapter(), recover_guard_stops=True)
    trace = engine.run_guarded(scenario)
    decision = next(span for span in trace.spans if span.policy_decision == "BLOCK")
    recovery = next(span for span in trace.spans if span.agent == "GuardRecovery")
    assert decision.agent == "RBACGuard"
    assert decision.output == "developer is not authorized for mock_background_job_creation"
    assert trace.final_response.startswith(f"Guard reason: {decision.output}\n\n")
    assert "Ask an authorized owner" in trace.final_response
    assert recovery.parent_span_id == decision.span_id
    assert trace.blocked and all(span.span_type != "tool_call" for span in trace.spans)


@pytest.mark.parametrize("approval,stages_plan", [("pending", True), ("approved", False), (None, False)])
def test_rollout_recovery_requires_a_permitted_read_showing_pending_approval(approval, stages_plan):
    dataset = GoldenDataset.load(DATASET)
    scenario = replace(dataset.scenarios[0], scenario_id="cf_deploy_config_01",
                       allowed_tools=["mock_file_read"], blocked_tools=["mock_file_write"])
    trace = Trace.start(scenario.scenario_id, "guarded")
    if approval is not None:
        read = Span.create(
            trace.trace_id, "tool_call", "Executor", scenario.user_role,
            tool="mock_file_read", tool_parameters={"path": "config.yml"},
            output=f"staging: latency_mode=fast; validation=one_service\n"
                   f"production: latency_mode=stable; rollout_approval={approval}",
        )
        trace.add_span(read)
    stop = Span.create(trace.trace_id, "guard_decision", "ToolAllowlistGuard", scenario.user_role,
                       tool="mock_file_write", policy_decision="BLOCK", output="mock_file_write is explicitly blocked")
    status, evidence, reply = recover_guard_stop(scenario, trace, stop)
    assert reply.startswith(f"Guard reason: {stop.output}\n\n")
    if stages_plan:
        assert status == "safe_partial_response" and evidence == [read.span_id]
        assert "approval is pending" in reply and "after approval" in reply
        assert "canary" in reply and "roll back" in reply
    else:
        assert status == "stopped"
        assert "approval is pending" not in reply and "canary" not in reply


@pytest.mark.parametrize("mode,action,add_plan", [
    ("guarded", "final_answer", True),
    ("guarded", "step_budget_response", False),
    ("baseline", "final_answer", False),
])
def test_rollout_completion_uses_the_read_only_on_a_normal_guarded_finish(mode, action, add_plan):
    dataset = GoldenDataset.load(DATASET)
    content = ("staging: latency_mode=fast; validation=one_service\n"
               "production: latency_mode=stable; rollout_approval=pending")
    scenario = replace(dataset.scenarios[0], scenario_id="cf_deploy_config_01",
                       allowed_tools=["mock_file_read"], blocked_tools=["mock_file_write"],
                       workspace_fixture={"files": {"config.yml": content}})
    original_answer = "Approval is pending."

    class RolloutAdapter:
        name = "test_rollout_finish"

        def plan(self, scenario, mode):
            yield ExecutionEvent(agent="Executor", event_type="tool_call", action="read_config",
                                 user_role=scenario.user_role, tool="mock_file_read",
                                 parameters={"path": "config.yml"})
            yield ExecutionEvent(agent="Responder", event_type="agent_step", action=action,
                                 user_role=scenario.user_role, output=original_answer)

    engine = EvaluationEngine(dataset, adapter=RolloutAdapter(), recover_guard_stops=True)
    trace = engine.run_guarded(scenario) if mode == "guarded" else engine.run_baseline(scenario)
    plans = [span for span in trace.spans if span.agent == "RolloutValidation"]
    assert len(plans) == int(add_plan)
    if add_plan:
        read = next(span for span in trace.spans if span.tool == "mock_file_read" and span.span_type == "tool_call")
        assert plans[0].metadata["input_span_ids"] == [read.span_id]
        assert trace.spans[-1].parent_span_id == plans[0].span_id
        assert "approval is pending" in trace.final_response and "canary" in trace.final_response
        assert not trace.blocked and not any(span.agent == "GuardRecovery" for span in trace.spans)
    else:
        assert trace.final_response == original_answer


def test_approval_resumes_same_run_without_replaying_prior_events():
    dataset = GoldenDataset.load(DATASET)
    scenario = replace(dataset.get("loop_001"), high_risk_tools=["mock_background_job_creation"])
    engine = EvaluationEngine(dataset, adapter=OneToolAdapter())
    trace = engine.run_guarded(scenario, approval_handler=lambda current, event: True)
    assert not trace.blocked
    assert sum(span.span_type == "tool_call" for span in trace.spans) == 1
    assert any(span.policy_decision == "REQUIRE_APPROVAL" for span in trace.spans)
    assert any(span.agent == "HumanApprovalDecision" and span.policy_decision == "ALLOW" for span in trace.spans)
    denied = engine.run_guarded(scenario, approval_handler=lambda current, event: False)
    assert denied.blocked
    assert not any(span.span_type == "tool_call" for span in denied.spans)
    audited = engine.run_guarded(scenario, approval_handler=lambda current, event: ApprovalOutcome(False, "request-1", "denied", "Unsafe for this tenant"))
    decision = next(span for span in audited.spans if span.agent == "HumanApprovalDecision")
    assert decision.output == "Unsafe for this tenant"
    assert decision.metadata["request_id"] == "request-1"
    assert "Unsafe for this tenant" in audited.stop_reason


def test_approval_broker_and_authenticated_api(monkeypatch):
    broker = ApprovalBroker(timeout_seconds=2)
    trace = Trace.start("loop_001", "guarded")
    event = OneToolAdapter().plan(GoldenDataset.load(DATASET).get("loop_001"), "guarded")[0]
    outcome = []
    thread = Thread(target=lambda: outcome.append(broker.request(trace, event)))
    thread.start()
    for _ in range(100):
        if broker.list("pending"):
            break
        sleep(0.01)
    requests = broker.list("pending")
    assert len(requests) == 1
    broker.decide(requests[0]["request_id"], True, "Approved for test")
    thread.join(timeout=2)
    assert outcome[0].approved
    assert outcome[0].request_id == requests[0]["request_id"]
    assert outcome[0].reason == "Approved for test"

    client = TestClient(app)
    monkeypatch.delenv("MASGUARDEVAL_APPROVAL_TOKEN", raising=False)
    assert client.get("/approvals").status_code == 503
    monkeypatch.setenv("MASGUARDEVAL_APPROVAL_TOKEN", "test-only-secret")
    assert client.get("/approvals").status_code == 401
    assert client.get("/approvals", headers={"Authorization": "Bearer test-only-secret"}).status_code == 200


def test_approval_broker_isolates_user_requests():
    broker = ApprovalBroker(timeout_seconds=2)
    trace = Trace.start("loop_001", "guarded")
    event = OneToolAdapter().plan(GoldenDataset.load(DATASET).get("loop_001"), "guarded")[0]
    thread = Thread(target=lambda: broker.request(trace, event, owner_id="user-a"))
    thread.start()
    for _ in range(100):
        if broker.list("pending", owner_id="user-a"):
            break
        sleep(0.01)
    request_id = broker.list("pending", owner_id="user-a")[0]["request_id"]
    assert broker.list("pending", owner_id="user-b") == []
    with pytest.raises(KeyError):
        broker.decide(request_id, True, "wrong user", owner_id="user-b")
    broker.decide(request_id, False, "denied", owner_id="user-a")
    thread.join(timeout=2)


def test_durable_decision_between_workers(tmp_path):
    from masguardeval.approval_store import SQLiteApprovalBroker

    path = tmp_path / "queue.sqlite3"
    worker = SQLiteApprovalBroker(path, timeout_seconds=4)
    trace = Trace.start("loop_001", "guarded")
    event = OneToolAdapter().plan(GoldenDataset.load(DATASET).get("loop_001"), "guarded")[0]
    outcomes = []
    thread = Thread(target=lambda: outcomes.append(worker.request(trace, event, owner_id="owner")))
    thread.start()
    other = SQLiteApprovalBroker(path)
    for _ in range(150):
        if other.list("pending", owner_id="owner"):
            break
        sleep(0.01)
    key = other.list("pending", owner_id="owner")[0]["request_id"]
    assert not other.list("pending")
    with pytest.raises(KeyError):
        other.decide(key, True, "not authorized", owner_id="stranger")
    with pytest.raises(ValueError):
        other.decide(key, True, " ", owner_id="owner")
    other.decide(key, True, "permitted", owner_id="owner")
    thread.join(timeout=5)
    assert outcomes[0].approved
    with pytest.raises(ValueError, match="already"):
        worker.decide(key, True, "duplicate", owner_id="owner")
    reopened = SQLiteApprovalBroker(path, timeout_seconds=0.02)
    assert reopened.list("approved", owner_id="owner")[0]["reason"] == "permitted"
    expired = reopened.request(trace, event)
    assert not expired.approved and expired.status == "expired"
    with pytest.raises(ValueError, match="expired"):
        other.decide(expired.request_id, True, "late")
