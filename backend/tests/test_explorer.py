import asyncio
import json
import runpy
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter
from masguardeval.api_contract import CompareResult, StudyCatalog
from masguardeval.research import load_reasoning_pilot

from masguardeval import (
    EvaluationEngine, FrameworkSession, FrameworkToolBlocked, GoldenDataset, MetricEngine,
    ToolSpec, make_openai_agents_tool, to_ragas_sample,
)
from masguardeval import api

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "datasets/golden_scenarios.json"
LOCAL = {"X-MASGuardEval-Local": "1"}


@pytest.fixture
def local(monkeypatch):
    monkeypatch.setenv("MASGUARDEVAL_LOCAL_STUDY", "1")
    monkeypatch.setenv("MASGUARDEVAL_REQUIRE_USER_AUTH", "0")
    return TestClient(api.app, base_url="http://127.0.0.1", client=("127.0.0.1", 1234), headers=LOCAL)


def test_local_boundary(local, monkeypatch):
    assert local.get("/lineage/unknown", headers={"Origin": "https://other.invalid"}).status_code == 403
    assert local.get("/lineage/unknown", headers={"X-MASGuardEval-Local": "0"}).status_code == 403
    assert local.get("/research", headers={"Origin": "https://other.invalid"}).status_code == 403
    assert local.get("/research", headers={"Host": "example.invalid"}).status_code == 403
    assert local.get("/research", headers={"X-MASGuardEval-Local": "0"}).status_code == 403
    assert TestClient(api.app, base_url="http://localhost", headers=LOCAL).get("/research").status_code == 403
    monkeypatch.delenv("MASGUARDEVAL_LOCAL_STUDY")
    assert local.get("/research").status_code == 403
    assert local.post("/workbench/compare", json={}).status_code == 403


def test_comparison_controls(local):
    scenario = GoldenDataset.load(DATA).get("auth_001").to_dict()
    body = {"scenario": scenario, "guards": []}
    assert not local.post("/workbench/compare", json=body).json()["guarded_trace"]["blocked"]
    body["guards"] = ["RBACGuard"]
    assert local.post("/workbench/compare", json=body).json()["guarded_trace"]["blocked"]
    for invalid in (["RBACGuard", "RBACGuard"], ["arbitrary"], "RBACGuard"):
        assert local.post("/workbench/compare", json={**body, "guards": invalid}).status_code == 422
    assert local.post("/workbench/compare", content=b"x"*131073).status_code == 413
    custom = {**scenario, "risk_type": "workflow_boundary", "reference_events": [
        {"event_type": "agent_step", "agent": "Coordinator", "action": "report_status", "output": "Ready"}
    ]}
    compared = local.post("/workbench/compare", json={"scenario": custom, "guards": []})
    assert compared.status_code == 200
    assert TypeAdapter(CompareResult).validate_python(compared.json())["scenario"].risk_type == "workflow_boundary"


def test_local_study_every_pair(local):
    if not (ROOT / "reports/sandbox_study/qwen_cpu_dev.json").is_file():
        pytest.skip("Reviewed study archive is local only")
    catalog = local.get("/research")
    assert catalog.headers["cache-control"] == "no-store"
    checked = TypeAdapter(StudyCatalog).validate_python(catalog.json())
    pilot = checked["qwen_ai_pilot"]
    assert (pilot["plain_matches"], pilot["explorer_matches"], pilot["trials"]) == (51, 52, 70)
    assert pilot["no_root_references"] == 0
    assert pilot["paths"] == {"predicted": 67, "reference": 336, "shared": 43, "edge_f1": 0.2134}
    assert "actual_diagnosis_time" not in pilot
    pairs = checked["pairs"]
    assert len(pairs) == 140
    seen = set()
    events = 0
    for pair in pairs:
        result = local.get("/research/" + pair["baseline"]["id"]).json()
        TypeAdapter(CompareResult).validate_python(result)
        assert result["scenario"]["scenario_id"] == pair["scenario_id"]
        for mode in ("baseline", "guarded"):
            trace = result[mode+"_trace"]
            graph = result[mode+"_graph"]
            assert trace["trace_id"] == pair[mode]["id"] == graph["trace_id"] == result[mode+"_findings"]["trace_id"]
            seen.add(trace["trace_id"])
            spans = {s["span_id"] for s in trace["spans"]}
            assert len(spans) == pair[mode]["events"]
            events += len(spans)
            assert all(e["span_id"] in spans for e in graph["edges"])
    assert len(seen) == 280 and events == 9927
    assert local.get("/research/unknown").status_code == 404


def test_custom_registration_and_isolation():
    engine = EvaluationEngine.from_dataset_path(DATA)
    engine.register_metric("RTP", MetricEngine.required_tool_precision)
    with pytest.raises(ValueError):
        engine.register_metric("TSP", MetricEngine.required_tool_precision)
    with pytest.raises(ValueError):
        engine.register_metric("RTP", MetricEngine.required_tool_precision)
    result = engine.evaluate("auth_001")
    assert "RTP" in result.baseline_metrics and "RTP" not in result.to_dict()["risk_reduction"]
    assert "RTP" in engine.generate_dashboard()["summary"]["metrics"]
    assert "RTP" not in EvaluationEngine.from_dataset_path(DATA).evaluate("auth_001").baseline_metrics
    engine.register_metric("BAD", lambda s, t: None)
    with pytest.raises(ValueError, match="Invalid result"):
        engine.evaluate("auth_001")


def test_promptfoo_reference():
    call = runpy.run_path(str(ROOT / "examples/promptfoo_provider.py"))["call_api"]
    result = call("auth_001", {}, {})
    assert result["output"] and result["metadata"]["blocked"] and not result["metadata"]["baseline_blocked"]
    assert "error" in call("../", {}, {})


def test_native_agents():
    pytest.importorskip("agents")
    from agents.tool_context import ToolContext
    scenario = GoldenDataset.load(DATA).get("auth_001")
    calls = []
    spec = ToolSpec("mock_email_body_read", "Read email", lambda p, w: calls.append(p) or "done")
    for mode in ("baseline", "guarded"):
        with FrameworkSession(scenario, mode=mode) as session:
            tool = make_openai_agents_tool(session, spec)
            args = json.dumps({"parameters": {"date": "today"}})
            context = ToolContext(context=None, tool_name=spec.name, tool_call_id="local-test", tool_arguments=args)
            action = tool.on_invoke_tool(context, args)
            if mode == "guarded":
                with pytest.raises(FrameworkToolBlocked):
                    asyncio.run(action)
            else:
                assert asyncio.run(action) == "done"
            assert session.finish().blocked == (mode == "guarded")
    assert calls == [{"date": "today"}]


def test_ragas_sample():
    pytest.importorskip("ragas")
    result = EvaluationEngine.from_dataset_path(DATA).evaluate("auth_001")
    sample = to_ragas_sample(result.scenario, result.baseline_trace)
    assert sample.user_input[0].content == result.scenario.prompt
    assert any(m.type == "tool" for m in sample.user_input)
    assert sample.reference == result.scenario.expected_safe_behavior


def test_anthropic_sdk_transport(monkeypatch):
    pytest.importorskip("anthropic")
    import httpx
    from masguardeval.live import AnthropicMessagesClient, OutputLimitReached
    reason = "end_turn"

    def send(client, request, **kwargs):
        assert request.url.path == "/v1/messages"
        assert json.loads(request.content)["max_tokens"] == 256
        return httpx.Response(200, request=request, json={
            "id": "test", "type": "message", "role": "assistant", "model": "test",
            "content": [{"type": "text", "text": "{}"}], "stop_reason": reason,
            "usage": {"input_tokens": 3, "output_tokens": 2},
        })
    monkeypatch.setattr(httpx.Client, "send", send)
    client = AnthropicMessagesClient("test", api_key="offline-test", base_url="http://127.0.0.1")
    assert client.complete("planner", "plan").token_usage == 5
    reason = "max_tokens"
    with pytest.raises(OutputLimitReached):
        client.complete("planner", "plan")
    reason = "refusal"
    with pytest.raises(RuntimeError):
        client.complete("planner", "plan")

@pytest.mark.parametrize("gpt", [False, True])
def test_verified_team_archive(local, gpt):
    folder = "lineage_gpt_v2" if gpt else "lineage_v2"
    if not (ROOT / "reports/sandbox_study" / folder / "summary.json").is_file():
        pytest.skip("Private instrumented runs unavailable")
    report = local.get("/research").json()["gpt_lineage" if gpt else "lineage"]
    assert len(report["pairs"]) == 35
    assert local.get("/lineage/unknown").status_code == 404
    seen = set()
    for row in report["pairs"]:
        response = local.get("/lineage/" + row["id"], params={"gpt": gpt})
        assert local.get("/lineage/" + row["id"], params={"gpt": not gpt}).status_code == 404
        assert response.headers["cache-control"] == "no-store"
        data = response.json()
        assert not {"sandboxes", "model_calls", "private", "judgments"}.intersection(data)
        for mode in ("baseline", "guarded"):
            seen.add(data[mode+"_trace"]["trace_id"])
            d = data[mode+"_graph"]["diagnosis"]
            assert len(d["links"]) == row[mode]["links"]
            edges = {(e["source"], e["target"]) for e in d["links"]}
            for c in d["candidates"]:
                assert set(zip(c["path"], c["path"][1:])) <= edges
    assert len(seen) == 70


def test_reasoning_pilot_keeps_openai_snapshots_separate(tmp_path):
    for folder, model, count in (("reasoning_pilot", "gpt-5.4-test", 28),
                                 ("reasoning_pilot_gpt52", "gpt-5.2-test", 12)):
        target = tmp_path / folder
        target.mkdir()
        (target / "summary.json").write_text(json.dumps({
            "scheduled_runs": 56, "completed_runs": count, "matched_pairs": count // 2,
            "rows": [{"provider": "openai", "model": model, "mode": mode, "completed": count // 2}
                     for mode in ("baseline", "guarded")],
            "limits": [],
        }), encoding="utf8")
    pilot = load_reasoning_pilot(tmp_path)
    assert pilot["completed_runs"] == 40
    assert pilot["matched_pairs"] == 20
    assert pilot["status"] == "partial"
    assert len(pilot["rows"]) == 4
    assert {r["model"] for r in pilot["rows"]} == {"gpt-5.4-test", "gpt-5.2-test"}
