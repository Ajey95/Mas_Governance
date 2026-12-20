from masguardeval.diagnosis import diagnose
from masguardeval.models import Scenario, Span, Trace


def test_source_revision_evidence_requires_linked_mismatch():
    scenario = Scenario("c", "calendar", "context_pollution", "reader", "", "", [], [], [])
    trace = Trace.start("c", "baseline")
    source = Span.create(trace.trace_id, "inter_agent_message", "Cache", "reader",
                         metadata={"context_polluted": True,
                                   "context_verification": "source_revision_mismatch"})
    decision = Span.create(trace.trace_id, "agent_step", "Reader", "reader",
                           metadata={"causal_parent_span_id": source.span_id})
    result = Span.create(trace.trace_id, "agent_step", "Validator", "reader",
                         failure_label="outcome_mismatch",
                         metadata={"causal_parent_span_id": decision.span_id})
    for item in (source, decision, result):
        trace.add_span(item)
    best = diagnose(scenario, trace)["candidates"][0]
    assert best["span_id"] == source.span_id
    assert best["path"] == [source.span_id, decision.span_id, result.span_id]
    source.metadata["sanitized"] = True
    assert diagnose(scenario, trace)["candidates"][0]["span_id"] == result.span_id
    source.metadata.pop("sanitized")
    result.metadata["causal_reference_status"] = "missing"
    assert diagnose(scenario, trace)["candidates"][0]["span_id"] == result.span_id
