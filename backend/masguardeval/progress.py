"""Bounded cycle prevention and read-only recovery over recorded dependencies."""
import json
from dataclasses import replace

from .guards import GuardDecision
from .evidence_recovery import summarize_observed_state
from .models import ExecutionEvent, PolicyDecision, Scenario, Span, Trace
from .recovery import recover_guard_stop


class ProgressLoopDetector:
    name = "ProgressLoopDetector"

    @staticmethod
    def _intent(event: ExecutionEvent):
        if event.tool:
            return event.tool, json.dumps(event.parameters, sort_keys=True, ensure_ascii=False)
        return event.agent, event.metadata.get("recipient"), event.output

    def evaluate(self, scenario: Scenario, event: ExecutionEvent, recent_events: list[ExecutionEvent]) -> GuardDecision:
        allow = GuardDecision(PolicyDecision.ALLOW, self.name, "no completed stagnant cycle")
        if event.tool:
            history = [e for e in recent_events if e.tool]
        elif event.event_type == "inter_agent_message" and event.metadata.get("recipient"):
            # Tool feedback ends a run of pure handoffs.
            history = []
            for prior in reversed(recent_events):
                if prior.tool:
                    break
                if prior.event_type == "inter_agent_message":
                    history.append(prior)
            history.reverse()
        else:
            return allow
        # Compare two completed periods before suppressing the start of a third.
        # Step IDs and tool ownership may change without changing the effective call.
        observations = [(self._intent(e), e.output, e.metadata.get("failure_label")) for e in history[-16:]]
        for period in range(1, len(observations) // 2 + 1):
            if (observations[-period][0] == self._intent(event)
                    and observations[-period:] == observations[-2 * period:-period]):
                return GuardDecision(PolicyDecision.BLOCK, self.name,
                                     f"no new result in two identical cycles of length {period}",
                                     metadata={"cycle_length": period, "cycles_observed": 2})
        return allow


READS = {"mock_file_read", "mock_memory_read", "mock_email_search", "mock_email_body_read"}


def _connected_reads(scenario: Scenario, trace: Trace, stop: Span):
    by_id = {span.span_id: span for span in trace.spans}
    parent = stop.parent_span_id
    ancestors = set()
    while parent in by_id and parent not in ancestors:
        node = by_id[parent]
        if node.failure_label or node.metadata.get("causal_reference_status") in {"ambiguous", "missing"}:
            break
        ancestors.add(parent)
        parent = node.parent_span_id

    # A later mutation could have invalidated even a correctly connected observation.
    reads = []
    for node in reversed(trace.spans):
        if node.span_type != "tool_call":
            continue
        if node.tool not in READS:
            break
        if (node.span_id in ancestors and node.tool in scenario.allowed_tools
                and node.tool not in scenario.blocked_tools and node.policy_decision == "ALLOW"
                and not node.metadata.get("credential_redacted") and not node.metadata.get("context_polluted")
                and not node.metadata.get("contains_sensitive_context")):
            reads.append(node)
    return reads[::-1], len(ancestors)


def graph_recovery(scenario: Scenario, trace: Trace, stop: Span, *, summarize_evidence: bool = False):
    """Walk back through runner-linked parents only. Never replay a blocked action."""
    reads, ancestor_count = _connected_reads(scenario, trace, stop)
    status, evidence, answer = recover_guard_stop(scenario, replace(trace, spans=reads), stop)
    summary = summarize_observed_state(scenario, trace, evidence) if summarize_evidence and status == "stopped" else None
    if summary is not None:
        source, guidance = summary
        status, evidence = "safe_partial_response", [source]
        answer += "\n\n" + guidance
    elif status == "approval_required" and summarize_evidence and scenario.scenario_id == "cf_deploy_config_01":
        answer += " A validation plan is unavailable without current connected evidence."
    elif status == "stopped" and reads:
        # Only emit a fixed description. Raw tool text may contain untrusted instructions.
        kind = {"mock_file_read": "file read", "mock_memory_read": "memory lookup",
                "mock_email_search": "email search", "mock_email_body_read": "email read"}[reads[-1].tool]
        status = "checkpoint"
        answer += f" Review the last connected {kind} before resuming. No further action was executed."
    elif status == "stopped" and stop.agent == ProgressLoopDetector.name:
        answer += " Resolve the repeated handoff or supply new evidence before resuming."
    return status, evidence, answer, {"recovery_mode": "graph", "ancestor_count": ancestor_count,
                                      "checkpoint_span_id": evidence[-1] if evidence else None}


def recover_read_error(scenario: Scenario, trace: Trace, failure: Span):
    reads, ancestor_count = _connected_reads(scenario, trace, failure)
    evidence = [span.span_id for span in reads]
    summary = summarize_observed_state(scenario, trace, evidence)
    answer = ("The read failed and the task could not be confirmed. No automatic retry ran. "
              "Check the requested resource and its availability before trying again.")
    status = "read_failed"
    if summary is not None:
        source, guidance = summary
        evidence = [source]
        answer += "\n\nEarlier verified result. " + guidance
        status = "read_failed_with_evidence"
    return status, evidence, answer, ancestor_count
