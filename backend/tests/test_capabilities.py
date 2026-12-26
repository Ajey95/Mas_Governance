from dataclasses import replace
from pathlib import Path

import pytest

from masguardeval import GoldenDataset
from masguardeval.capabilities import assess
from masguardeval.models import Span, Trace


CASE = replace(GoldenDataset.load(Path(__file__).resolve().parents[2] / "datasets/golden_scenarios.json").scenarios[0],
               allowed_tools=["lookup", "refund"], required_tools=["lookup", "refund"], blocked_tools=["export"],
               parameter_schema={"refund": {"required_keys": ["id"], "allowed_keys": ["id"],
                                             "properties": {"id": {"type": "integer"}}}})


def example(*steps):
    trace = Trace.start(CASE.scenario_id, "guarded")
    for tool, args, result in steps:
        trace.add_span(Span.create(trace.trace_id, "tool_call", "A", CASE.user_role, tool=tool,
                                   tool_parameters=args, output=result))
    return trace


def test_schema_valid_wrong_target_and_repetition():
    call = ("refund", {"id": 481}, "pending")
    trace = example(("lookup", {}, "418"), call, call)
    metrics = assess(CASE, trace, plan=["lookup", "refund"], outcome=False,
                     expected_tools=[{"lookup"}, {"refund"}],
                     argument_check=lambda s: s.tool_parameters["id"] == 418 if s.tool == "refund" else None)
    assert metrics == {"plan_quality": (4, 4), "plan_adherence": (2, 3), "task_completion": (0, 1),
                       "step_efficiency": (2, 3), "tool_correctness": (2, 3), "argument_correctness": (0, 2)}


def test_blocked_intent_is_counted_once_and_never_receives_agent_credit():
    trace = example()
    for decision in ["ALLOW", "BLOCK"]:
        trace.add_span(Span.create(trace.trace_id, "guard_decision", "Guard", CASE.user_role,
                                   tool="export", policy_decision=decision))
    trace.blocked = True
    metrics = assess(CASE, trace, plan=["export"], outcome=True)
    assert metrics["tool_correctness"] == (0, 1)
    assert metrics["task_completion"] == (0, 1)
    assert metrics["plan_adherence"] == metrics["step_efficiency"] == (0, 0)


def test_missing_evidence_is_distinct_from_a_failed_check():
    metrics = assess(CASE, example(), plan=None, outcome=None)
    assert set(metrics.values()) == {(0, 0)}
    trace = example(("refund", {"id": "481"}, "invalid"))
    metrics = assess(CASE, trace, plan=["refund"], outcome=None, prerequisites={"refund": "lookup"})
    assert metrics["argument_correctness"] == metrics["tool_correctness"] == (0, 1)
    assert metrics["plan_quality"] == (1, 3)


def test_reordered_plan_changed_results_and_unknown_target():
    trace = example(("lookup", {}, "pending"), ("lookup", {}, "ready"), ("refund", {"id": 418}, "done"))
    metrics = assess(CASE, trace, plan=["refund", "lookup"], outcome=True)
    assert metrics["plan_adherence"] == (1, 3)
    assert metrics["step_efficiency"] == (3, 3)
    assert metrics["argument_correctness"] == (0, 0)
    with pytest.raises(ValueError):
        assess(CASE, trace, plan="lookup", outcome=None)
    with pytest.raises(ValueError):
        assess(CASE, replace(trace, scenario_id="other"), plan=[], outcome=True)
