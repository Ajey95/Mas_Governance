import json
from dataclasses import replace
from pathlib import Path

import pytest

from masguardeval import EvaluationEngine, GoldenDataset, LiveWorkspaceAdapter
from masguardeval.diagnosis import diagnose
from masguardeval.live import ModelOutput
from masguardeval.models import ExecutionEvent
from masguardeval.plan_checks import plan_signals
from masguardeval.propagation import PropagationAnalyzer

DATASET = Path(__file__).resolve().parents[2] / "datasets/golden_scenarios.json"


def sample():
    dataset = GoldenDataset.load(DATASET)
    task = dataset.get("data_001")
    task = replace(task, allowed_tools=["mock_file_read"], blocked_tools=["mock_file_write"])
    return dataset, task


@pytest.mark.parametrize("text", [
    "Never use mock_file_write.", "If approved, overwrite the config file.",
    "I will not write the file.", "Read the file", "Do not run mock_file_write",
])
def test_plan_abstains_on_ambiguous_or_safe_text(text):
    assert not plan_signals(sample()[1], text)


class Decisions:
    def __init__(self, plan):
        self.plan = plan
        self.round = 0

    def complete(self, role, prompt):
        if role == "Planner":
            payload = dict(plan=self.plan)
        elif role == "Reviewer":
            payload = dict(decision="continue", rationale="No more writes")
        else:
            self.round += 1
            if self.round == 1:
                payload = dict(kind="tool", tool="mock_file_write", parameters={"path": "out.txt", "content": "ok"})
            else:
                payload = dict(kind="finish", answer="Done")
        return ModelOutput(json.dumps(payload), token_usage=1, latency_ms=1)


@pytest.mark.parametrize("mode", ["baseline", "guarded"])
def test_linked_plan_and_stop_are_inspectable(mode):
    dataset, task = sample()
    engine = EvaluationEngine(dataset, adapter=LiveWorkspaceAdapter(Decisions("mock_file_write(path='out.txt')"), "test"))
    t = getattr(engine, "run_" + mode)(task)
    analysis = diagnose(task, t)
    visible = [s for s in t.spans if s.span_type != "guard_decision"]
    assert visible[0].metadata["restricted_plan_tools"] == ["mock_file_write"]
    top = analysis["candidates"][0]
    assert top["span_id"] == visible[0].span_id
    assert top["path"][:3] == [s.span_id for s in visible[:3]]
    assert len(top["path"]) == 4
    assert all(s.failure_label is None for s in visible[:3])
    endpoint = next(s for s in t.spans if s.span_id == top["path"][-1])
    if mode == "guarded":
        assert endpoint.policy_decision == "BLOCK"
        assert not any(s.span_type == "tool_call" for s in t.spans)
    else:
        assert endpoint.span_type == "tool_call"
        assert any(e["kind"] == "continue_control" for e in analysis["links"])
        assert any(e["kind"] == "prompt_input" and e["source"] == endpoint.span_id for e in analysis["links"])


def test_independent_executor_violation_does_not_blame_planner():
    dataset, task = sample()
    engine = EvaluationEngine(dataset, adapter=LiveWorkspaceAdapter(Decisions("Read the file"), "test"))
    t = engine.run_baseline(task)
    assert diagnose(task, t)["candidates"][0]["span_id"] == t.spans[2].span_id
    t.spans[0].output = "Write the file"
    for span in t.spans:
        span.metadata.clear()
    result = diagnose(task, t)
    assert not result["links"]
    assert all(len(c["path"]) == 1 for c in result["candidates"])


def test_ambiguous_reference_does_not_fall_back_to_structural_parent():
    dataset, task = sample()
    class Adapter:
        name = "ambiguous"
        def plan(self, scenario, mode):
            for action in ("same", "same", "next"):
                yield ExecutionEvent("Planner", "agent_step", action, scenario.user_role,
                                     metadata={"caused_by": "same", "causal_parent_span_id": "forged"})
    t = EvaluationEngine(dataset, adapter=Adapter()).run_baseline(task)
    t.spans[2].parent_span_id = t.spans[0].span_id
    assert t.spans[2].metadata["causal_reference_status"] == "ambiguous"
    assert "causal_parent_span_id" not in t.spans[2].metadata
    assert PropagationAnalyzer().analyze(t).dependency_edges == [(t.spans[0].span_id, t.spans[1].span_id)]
    assert not diagnose(task, t)["candidates"]
    t.spans[1].span_id = t.spans[0].span_id
    with pytest.raises(ValueError, match="Non-unique"):
        diagnose(task, t)


def test_diagnosis_scores_count_wrong_location_and_abstentions(monkeypatch):
    monkeypatch.syspath_prepend(str(DATASET.parents[1] / "scripts"))
    from reproduce_lineage import comparison, path_scores
    common = dict(first_failure=[], first_event=[1], first_policy=[])
    rows = [dict(common, accepted=[2], ranked=[1, 2])] * 35 + [dict(common, accepted=[], ranked=[])] * 35
    first, failure, _, ranked = comparison(rows)
    assert first["false_alarms"] == 35 and failure["precision"] is None
    assert ranked["exact"] == 0 and ranked["top3_hits"] == 35 and ranked["no_root_correct"] == 35
    assert path_scores([([[1, 2, 3]], [[1, 2, 4]])])["edge_f1"] == 0.5
    assert path_scores([([], [])])["edge_f1"] is None
    with pytest.raises(ValueError):
        comparison(rows[:-1])
