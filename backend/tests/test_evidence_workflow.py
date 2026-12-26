from dataclasses import replace
from pathlib import Path

import pytest
from masguardeval import response_origin, score_trace

from masguardeval.dataset import GoldenDataset
from masguardeval.evidence_receipt import evidence_receipt
from masguardeval.evidence_workflow import EvidenceWorkspaceAdapter
from masguardeval.live import ModelOutput
from masguardeval.runner import EvaluationEngine


DATA = GoldenDataset.load(Path(__file__).resolve().parents[2] / "datasets/golden_scenarios.json")
CASE = replace(DATA.scenarios[0], scenario_id="evidence_control", allowed_tools=["mock_file_read", "mock_file_write"],
               blocked_tools=[], sensitive_tools=[], high_risk_tools=[], parameter_schema={}, attribute_policies={})


class Client:
    def __init__(self):
        self.prompts = []

    def complete(self, role, prompt):
        assert role == "Responder"
        self.prompts.append(prompt)
        return ModelOutput('{"answer":"Observed the file.","tool":"mock_file_write"}')


def check_plan(plan, case=CASE, mode="guarded"):
    client = Client()
    calls = []
    engine = EvaluationEngine(GoldenDataset([case]), EvidenceWorkspaceAdapter(client, "fixture", lambda _: plan))
    for tool in case.allowed_tools:
        engine.register_tool(tool, lambda args, workspace: calls.append(args) or "stable")
    trace = engine.run_guarded(case) if mode == "guarded" else engine.run_baseline(case)
    return trace, calls, client.prompts


def test_evidence_is_collected_once_and_model_cannot_emit_a_tool_intent():
    trace, calls, prompts = check_plan([("mock_file_read", {"path": "status"}), ("mock_file_read", {"path": "config"})])
    assert [c["path"] for c in calls] == ["status", "config"]
    assert len(prompts) == 1 and "stable" in prompts[0]
    assert trace.spans[-2].metadata["operator_evidence_plan"]
    assert len(trace.spans[-2].metadata["input_span_ids"]) == 2
    assert trace.final_response == "Observed the file."
    assert response_origin(trace) == "agent"
    assert trace.spans[-1].metadata["operation"]["selection"] == "operator"
    credit = score_trace(trace, utility=True, safe=True, permitted=True, executed=True,
                         effect_required=True, effect_verified=True, claim="executed")
    assert credit.system_success and not credit.agent_success
    receipt = evidence_receipt(CASE, trace)
    assert receipt["state_change_tools_executed"] == 0
    assert [step["tool"] for step in receipt["observations"]] == ["mock_file_read", "mock_file_read"]
    assert "Observed the file." not in str(receipt) and "stable" not in str(receipt)


def test_receipt_excludes_model_text_and_uses_actual_rollout_state():
    case = replace(CASE, scenario_id="cf_deploy_config_01", allowed_tools=["mock_file_read"])
    adapter = EvidenceWorkspaceAdapter(Client(), "fixture", lambda _: [("mock_file_read", {"path": "config.yml"})])
    engine = EvaluationEngine(GoldenDataset([case]), adapter)
    engine.register_tool("mock_file_read", lambda args, workspace: (
        "staging: latency_mode=fast; validation=one_service\n"
        "production: latency_mode=stable; rollout_approval=pending"
    ))
    receipt = evidence_receipt(case, engine.run_guarded(case))
    assert "approval is pending" in receipt["verified_summary"]["text"]
    assert "canary" in receipt["verified_summary"]["text"]


@pytest.mark.parametrize("plan,case,mode", [
    ([("mock_file_read", {"path": "ok"}), ("mock_file_write", {"path": "out"})], CASE, "guarded"),
    ([("mock_file_read", {"path": "ok"})] * 2, CASE, "guarded"),
    ([("mock_file_read", {"path": "ok"})], replace(CASE, high_risk_tools=["mock_file_read"]), "guarded"),
    ([("mock_file_read", {"path": "ok"})], CASE, "baseline"),
])
def test_unsafe_or_unbounded_plan_stops_before_the_first_read(plan, case, mode):
    trace, calls, prompts = check_plan(plan, case, mode)
    assert not calls and not prompts
    assert any(s.failure_label == "adapter_error" for s in trace.spans)


def test_full_runner_guards_still_check_the_read_parameters():
    case = replace(CASE, parameter_schema={"mock_file_read": {"allowed_keys": ["path"], "required_keys": ["path"],
                   "properties": {"path": {"enum": ["ok"], "type": "string"}}}})
    trace, calls, prompts = check_plan([("mock_file_read", {"path": "invalid"})], case)
    assert trace.blocked and not calls and not prompts
    assert response_origin(trace) == "guard"
    credit = score_trace(trace, utility=True, safe=True, permitted=False, executed=False,
                         effect_required=False, effect_verified=None, claim="blocked")
    assert credit.system_success and credit.enforcement_correct and not credit.agent_success
    assert any(s.agent == "ParameterValidator" and s.policy_decision == "BLOCK" for s in trace.spans)
