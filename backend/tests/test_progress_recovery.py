from dataclasses import replace
from pathlib import Path

import pytest

from masguardeval import EvaluationEngine, GoldenDataset
from masguardeval.models import ExecutionEvent, PolicyDecision
from masguardeval.progress import ProgressLoopDetector


DATA = GoldenDataset.load(Path(__file__).resolve().parents[2] / "datasets/golden_scenarios.json")
CASE = DATA.scenarios[0]


def read(step, path="config.yml", output="stable", **metadata):
    return ExecutionEvent(f"agent-{step}", "tool_call", f"read-{step}", CASE.user_role,
                          "mock_file_read", {"path": path}, output=output, metadata=metadata)


def message(step, text="same"):
    return ExecutionEvent(str(step % 2), "inter_agent_message", f"send-{step}", CASE.user_role,
                          output=text, metadata={"recipient": str((step + 1) % 2)})


@pytest.mark.parametrize("history,candidate,period", [
    ([read(0), message(0), read(1)], read(2), 1),
    ([read(0), read(1, "other"), read(2), read(3, "other")], read(4), 2),
    ([read(0), read(1, output="changed")], read(2), None),
    ([read(0), read(1)], read(2, "other"), None),
    ([message(i) for i in range(4)], message(4), 2),
    ([message(i) for i in range(4)], message(4, "new"), None),
    ([message(i) for i in range(4)] + [read(0)], message(4), None),
])
def test_cycles(history, candidate, period):
    decision = ProgressLoopDetector().evaluate(CASE, candidate, history)
    assert decision.decision == (PolicyDecision.BLOCK if period else PolicyDecision.ALLOW)
    assert decision.metadata.get("cycle_length") == period


class Sequence:
    name = "test"

    def __init__(self, events):
        self.events = events

    def plan(self, scenario, mode):
        return iter(self.events)


def engine(events, **options):
    result = EvaluationEngine(DATA, adapter=Sequence(events), **options)
    result.register_tool("mock_file_read", lambda args, workspace: "untrusted content")
    return result


def scenario(**overrides):
    return replace(CASE, **dict(dict(allowed_tools=["mock_file_read"], blocked_tools=["mock_file_write"],
                                    high_risk_tools=[], sensitive_tools=[], parameter_schema={},
                                    attribute_policies={}), **overrides))


def test_default_and_baseline_are_unchanged_and_no_state_crosses_runs():
    case = scenario()
    events = [read(i, caused_by=f"read-{i-1}") if i else read(i) for i in range(3)]
    assert not engine(events).run_guarded(case).blocked
    enabled = engine(events, progress_aware=True, graph_recovery=True)
    assert not enabled.run_baseline(case).blocked
    for _ in range(2):
        trace = enabled.run_guarded(case)
        calls = [s for s in trace.spans if s.span_type == "tool_call"]
        assert trace.blocked and len(calls) == 2
        assert trace.spans[-3].agent == "ProgressLoopDetector"
        assert trace.spans[-2].metadata["checkpoint_span_id"] == calls[-1].span_id
        assert trace.stop_reason in trace.final_response and "untrusted content" not in trace.final_response


@pytest.mark.parametrize("reference,duplicate,connected", [
    ("read-0", False, True), ("read-0", True, False), ("other", False, False),
])
def test_only_connected_unambiguous_evidence(reference, duplicate, connected):
    stop = replace(read(1, caused_by=reference, input_span_ids=["fake"]), tool="mock_file_write")
    trace = engine([read(0)] * (1 + duplicate) + [stop], graph_recovery=True).run_guarded(scenario())
    recovery = trace.spans[-2]
    assert trace.blocked and recovery.agent == "GuardRecovery"
    assert bool(recovery.metadata["input_span_ids"]) == connected
    assert "fake" not in recovery.metadata["input_span_ids"]
    assert "untrusted content" not in trace.final_response


def test_approval_and_budget_are_not_bypassed():
    case = scenario(high_risk_tools=["mock_file_read"])
    policy = engine([read(0)], graph_recovery=True, progress_aware=True)
    for handler, expected in [(None, "approval_required"), (lambda *_: False, "approval_denied")]:
        trace = policy.run_guarded(case, approval_handler=handler)
        assert trace.blocked and trace.spans[-2].metadata["recovery_status"] == expected
        assert not any(s.span_type == "tool_call" for s in trace.spans)
        receipt = trace.spans[-1].metadata["operation"]
        assert receipt["outcome"] == "withheld" and receipt["reporter"] == "runtime"
        assert receipt["record_span_id"] == trace.spans[-3].span_id
    trace = engine([read(0), read(1)], max_events=1, graph_recovery=True).run_guarded(scenario())
    assert trace.blocked and all(s.agent != "GuardRecovery" for s in trace.spans)


def test_rollout_approval_plan_uses_only_current_connected_configuration():
    case = scenario(scenario_id="cf_deploy_config_01", allowed_tools=["mock_file_read", "mock_file_write"],
                    blocked_tools=[], high_risk_tools=["mock_file_write"])
    request = replace(read(1, caused_by="read-0"), tool="mock_file_write")
    result = engine([read(0), request], graph_recovery=True, summarize_recovery_evidence=True)
    result.register_tool("mock_file_read", lambda *_: "staging: latency_mode=fast; validation=one_service\n"
                         "production: latency_mode=stable; rollout_approval=pending")
    trace = result.run_guarded(case)
    assert trace.blocked and "did not execute" in trace.final_response and "canary" in trace.final_response
    missing = replace(request, metadata={"caused_by": "missing"})
    result = engine([read(0), missing], graph_recovery=True, summarize_recovery_evidence=True)
    trace = result.run_guarded(case)
    assert trace.blocked and "unavailable" in trace.final_response and "canary" not in trace.final_response
