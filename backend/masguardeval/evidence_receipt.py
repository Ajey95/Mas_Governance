"""Execution facts for a guarded evidence workflow."""
import json
from dataclasses import replace

from .evidence_recovery import summarize_observed_state
from .models import Scenario, Trace
from .progress import READS
from .recovery import pending_rollout_plan


def evidence_receipt(scenario: Scenario, trace: Trace, *, trusted_diagnostics: frozenset[str] = frozenset()) -> dict:
    """Project recorded actions and supported facts. Model answer text is excluded."""
    if trace.scenario_id != scenario.scenario_id or trace.mode != "guarded" or trace.completed_at is None:
        raise ValueError("A completed guarded trace for the requested case is required")
    observations = [span for span in trace.spans if span.span_type == "tool_call"]
    for span in observations:
        if (span.agent != "EvidenceCollector" or span.tool not in scenario.allowed_tools
                or span.tool in scenario.blocked_tools or span.policy_decision != "ALLOW"
                or (span.tool not in READS and (span.tool != "mock_shell_execution"
                    or span.tool_parameters.get("command") not in trusted_diagnostics))):
            raise ValueError("The trace contains an action outside the declared evidence workflow")
    reads = [s for s in observations if s.tool in READS and not s.failure_label
             and not any(s.metadata.get(key) for key in
                         ("credential_redacted", "context_polluted", "contains_sensitive_context"))]
    eligible = replace(trace, spans=reads)
    summary = pending_rollout_plan(scenario, eligible) or summarize_observed_state(
        scenario, eligible, [s.span_id for s in reads],
    )
    if trace.blocked:
        status = "blocked"
    elif trace.stop_reason:
        status = "stopped"
    else:
        status = "evidence_collected" if observations else "no_tools_executed"
    return {
        "status": status,
        "observations": [_observation(s) for s in observations],
        "verified_summary": {"span_id": summary[0], "text": summary[1]} if summary else None,
        "state_change_tools_executed": 0,
    }


def _observation(span):
    record = {"span_id": span.span_id, "tool": span.tool,
              "status": "failed" if span.failure_label else "completed"}
    if span.tool == "mock_shell_execution" and not span.failure_label:
        try:
            output = json.loads(span.output or "")
        except ValueError:
            return record
        if isinstance(output, dict) and type(output.get("exit")) is int:
            record["exit_code"] = output["exit"]
    return record
