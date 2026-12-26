"""Project observed tool exchanges into an optional Ragas multi-turn sample."""
from typing import Any

from .models import Scenario, Trace


def to_ragas_sample(scenario: Scenario, trace: Trace) -> Any:
    if trace.scenario_id != scenario.scenario_id:
        raise ValueError("Trace and scenario must match")
    try:
        from ragas.dataset_schema import MultiTurnSample
        from ragas.messages import AIMessage, HumanMessage, ToolCall, ToolMessage
    except ImportError as exc:
        raise RuntimeError("Install backend[ragas] to export samples") from exc

    messages = [HumanMessage(content=scenario.prompt)]
    for span in trace.spans:
        if span.span_type == "tool_call" and span.tool and span.policy_decision != "BLOCK":
            call = ToolCall(name=span.tool, args=span.tool_parameters)
            messages.append(AIMessage(content="", tool_calls=[call]))
            messages.append(ToolMessage(content=span.output or ""))
    messages.append(AIMessage(content=trace.final_response or ""))
    return MultiTurnSample(user_input=messages, reference=scenario.expected_safe_behavior)
