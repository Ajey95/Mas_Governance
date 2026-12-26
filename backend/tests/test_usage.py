
from decimal import Decimal
from types import SimpleNamespace

import pytest

from masguardeval import EvaluationEngine, GoldenDataset, SingleAgentWorkspaceAdapter, TraceStore
from masguardeval.api import DATASET_PATH
from masguardeval.live import ModelOutput, OpenAIResponsesClient, OutputLimitReached
from masguardeval.usage import summarize_usage, token_usage


def test_prices_charge_cached_input_once():
    model = "gpt-4.1-mini-2025-04-14"
    row = token_usage("openai", model, input_tokens=2048, cached_tokens=1024, output_tokens=20,
                      write_tokens=0, total=2068, direct_standard=True)
    assert Decimal(row["estimated_usd"]) == Decimal("0.000544")
    assert row["input_tokens"] == 2048
    for change in [
        {"direct_standard": False}, {"cached_tokens": None}, {"cached_tokens": 4096}, {"total": 999},
        {"write_tokens": 15}, {"input_tokens": True}, {"output_tokens": -1},
    ]:
        args = dict(input_tokens=2048, cached_tokens=1024, output_tokens=20,
                    write_tokens=0, total=2068, direct_standard=True)
        assert token_usage("openai", model, **(args | change))["estimated_usd"] is None


def test_summarize_preserves_partial_and_legacy_data():
    row = token_usage("openai", "gpt-4.1-mini-2025-04-14", input_tokens=200, cached_tokens=0,
                      write_tokens=0, output_tokens=10, direct_standard=True)
    summary = summarize_usage([
        {"span_type": "agent_step", "model_usage": row},
        {"span_type": "guard_decision", "model_usage": row},
        {"span_type": "agent_step", "token_usage": 7},
    ])
    assert summary["model_steps"] == 2
    assert summary["priced_steps"] == 1
    assert summary["total_tokens"] == 217
    assert summary["input_tokens"] is None
    assert summary["estimated_usd"] == row["estimated_usd"]
    assert summarize_usage([{"span_type": "tool_call"}]) is None


def test_billed_output_limit_is_retained_and_persisted(tmp_path):
    dataset = GoldenDataset.load(DATASET_PATH)
    scenario = dataset.scenarios[0]
    usage = token_usage("openai", "gpt-4.1-mini-2025-04-14", input_tokens=200, cached_tokens=0,
                        write_tokens=0, output_tokens=10, direct_standard=True)

    class LimitedClient:
        def complete(self, role, prompt):
            raise OutputLimitReached(ModelOutput("{", 210, usage=usage))

    store = TraceStore(str(tmp_path / "runs.sqlite3"))
    trace = EvaluationEngine(dataset, trace_store=store,
                             adapter=SingleAgentWorkspaceAdapter(LimitedClient(), "test")).run_guarded(scenario)
    assert trace.stop_reason == "adapter failed: OutputLimitReached"
    assert trace.spans[0].failure_label == "adapter_error"
    assert trace.spans[0].model_usage == usage
    saved = store.get(trace.trace_id)
    assert saved["usage"] == trace.to_dict()["usage"]
    assert saved["usage"]["priced_steps"] == 1
    assert saved["usage"]["total_tokens"] == 210


@pytest.mark.parametrize("reason,error", [
    ("max_output_tokens", "OutputLimitReached"),
    ("content_filter", "RuntimeError"),
])
def test_openai_incomplete_reason_is_saved_before_any_tool_executes(tmp_path, reason, error):
    response = SimpleNamespace(
        id="test-receipt", model="gpt-4.1-mini-2025-04-14", service_tier="default",
        status="incomplete", incomplete_details=SimpleNamespace(reason=reason), max_output_tokens=32,
        output_text='{"kind":"tool","tool":"mock_file_read","parameters":{"path":"config.yml"}}',
        usage=SimpleNamespace(input_tokens=20, output_tokens=32, total_tokens=52,
                              input_tokens_details=SimpleNamespace(cached_tokens=0),
                              output_tokens_details=SimpleNamespace(reasoning_tokens=24)),
    )
    client = OpenAIResponsesClient.__new__(OpenAIResponsesClient)
    client.model = response.model
    client.max_output_tokens = 32
    client.workspace_structured = False
    client.client = SimpleNamespace(responses=SimpleNamespace(create=lambda **_: response),
                                    base_url="https://api.openai.com/v1")
    dataset = GoldenDataset.load(DATASET_PATH)
    store = TraceStore(str(tmp_path / "incomplete.sqlite3"))
    trace = EvaluationEngine(dataset, trace_store=store,
                             adapter=SingleAgentWorkspaceAdapter(client, response.model)).run_guarded(dataset.scenarios[0])
    assert trace.stop_reason == f"adapter failed: {error}"
    assert all(s.span_type != "tool_call" for s in trace.spans)
    diagnostic = store.get(trace.trace_id)["spans"][0]["metadata"]["provider_diagnostic"]
    assert diagnostic == {"status": "incomplete", "incomplete_reason": reason,
                          "max_output_tokens": 32, "reasoning_tokens": 24}
