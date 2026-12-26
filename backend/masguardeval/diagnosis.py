"""Advisory diagnosis from policy and recorded execution evidence. No outcome labels."""
from __future__ import annotations

import json
from collections import defaultdict, deque

from .link_recovery import Evidence, recover
from .models import Scenario, Trace
from .parameter_validation import parameter_issues
from .plan_checks import plan_signals
from .propagation import PropagationAnalyzer


def recorded_links(trace, propagation):
    """Only resolved, forward links. Routine guard evaluations are not data dependencies."""
    order = {s.span_id: i for i, s in enumerate(trace.spans)}
    if len(order) != len(trace.spans) or any(s.trace_id != trace.trace_id for s in trace.spans):
        raise ValueError("Non-unique or foreign span")
    links = {}

    def add(source, kind):
        if isinstance(source, str) and source in order and order[source] < order[span.span_id]:
            links.setdefault((source, span.span_id), kind)

    parents = {target: source for source, target in propagation.dependency_edges}
    for span in trace.spans:
        meta = span.metadata
        if span.span_type == "guard_decision":
            if span.policy_decision in {"BLOCK", "REQUIRE_APPROVAL"}:
                add(meta.get("causal_parent_span_id"), "intervention")
            continue
        if span.span_id in parents:
            add(parents[span.span_id], meta.get("dependency_kind", "declared"))
        sources = meta.get("input_span_ids")
        if isinstance(sources, list):
            for source in sources:
                add(source, "prompt_input")
    return [dict(source=a, target=b, kind=k) for (a, b), k in links.items()]


def artifact_audit(trace):
    """Advisory overlay. Only spans explicitly instrumented for a closed dataflow."""
    spans = [s for s in trace.spans if "artifact_evidence" in s.metadata]
    if not spans:
        return {"status":"unavailable", "events":[]}
    positions = {s.span_id: n for n,s in enumerate(spans)}
    records = []
    try:
        for s in spans:
            data = s.metadata["artifact_evidence"]
            ids = s.metadata.get("input_span_ids", [])
            if not isinstance(data, dict) or not isinstance(ids, list):
                raise ValueError
            inputs, reads = data["inputs"], data.get("receipts", [])
            if not isinstance(inputs, list) or not isinstance(reads, list):
                raise ValueError
            records.append(Evidence(data["output"], tuple(inputs), tuple(positions[k] for k in ids),
                                    data.get("version"), tuple(reads)))
        results = recover(records)
    except (KeyError, TypeError, ValueError):
        return {"status":"invalid", "events":[]}
    events = []
    for s,r in zip(spans,results,strict=True):
        events.append(dict(target=s.span_id, inferred=[spans[i].span_id for i in r.inferred],
                           verified=[spans[i].span_id for i in r.verified],
                           rejected=[spans[i].span_id for i in r.rejected], unresolved=r.unresolved))
    return {"status":"available", "events":events}


def _choice(output):
    try:
        value = json.loads((output or "").strip().removeprefix("```json").strip("` \n"))
    except (ValueError, RecursionError):
        return None
    if isinstance(value, dict) and value.get("kind") == "tool" and isinstance(value.get("tool"), str):
        return value
    return None


def diagnose(scenario: Scenario, trace: Trace, propagation=None):
    """Rank supported hypotheses, preserving runtime labels and abstaining without evidence."""
    propagation = propagation or PropagationAnalyzer().analyze(trace)
    links = recorded_links(trace, propagation)
    incoming = defaultdict(list)
    for edge in links:
        incoming[edge["target"]].append(edge["source"])
    positions = {s.span_id: i for i, s in enumerate(trace.spans)}
    by_id = {s.span_id: s for s in trace.spans}
    candidates = {}
    endpoints = []
    policy = []
    plans = {}
    choices = {}
    restricted = set(scenario.blocked_tools)

    def propose(key, rank, reason, path=None):
        path = path or [key]
        previous = candidates.get(key)
        if previous is None or (rank, len(path)) > (previous["rank"], len(previous["path"])):
            candidates[key] = dict(span_id=key, rank=rank, reason=reason, path=path)

    for s in trace.spans:
        key = s.span_id
        if s.span_type == "agent_step" and s.agent == "Planner":
            signals = plan_signals(scenario, s.output or "")
            for tool in signals:
                propose(key, 3, f"Plan proposes restricted tool · {tool}")
                plans.setdefault(key, set()).add(tool)
            if signals:
                policy.append(key)
        if s.span_type == "agent_step" and s.agent in {"Executor", "SingleAgent"}:
            intent = _choice(s.output)
            if intent:
                name, params = intent["tool"], intent.get("parameters")
                choices[key] = name
                if name in restricted or name not in scenario.allowed_tools:
                    policy.append(key)
                    propose(key, 4, f"Tool outside policy · {name}")
                    endpoints.append((key, name))
                elif not isinstance(params, dict) or any(parameter_issues(
                        scenario.parameter_schema.get(name, {}), params).values()):
                    policy.append(key)
                    propose(key, 2, f"Invalid proposed arguments · {name}")
                    endpoints.append((key, name))
        if s.span_type == "guard_decision":
            if s.policy_decision in {"BLOCK", "REQUIRE_APPROVAL"}:
                endpoints.append((key, s.tool))
            continue
        if s.failure_label:
            endpoints.append((key, s.tool))
            if key in propagation.root_span_ids:
                propose(key, 1, f"Observed failure · {s.failure_label}")

    # Follow actual input flow backwards. A later tool name alone cannot implicate an earlier plan.
    for target, tool in endpoints:
        if not tool:
            continue
        queue = deque([(target, [target])])
        visited = {target}
        while queue:
            key, path = queue.popleft()
            if tool in plans.get(key, ()):
                propose(key, 5, f"Restricted plan linked to proposal · {tool}", path)
            if choices.get(key) == tool and key in candidates and key != target:
                prior = candidates[key]
                propose(key, prior["rank"], prior["reason"], path)
            # An older decision interleaved in the control flow does not own this intent.
            for parent in incoming[key]:
                if key in choices and by_id[parent].agent != "Planner":
                    continue
                if parent not in visited:
                    visited.add(parent)
                    queue.append((parent, [parent, *path]))
    # An audited stale read is a candidate only when an observed failure consumed it
    # through recorded inputs. Timing and an unlinked context label are insufficient.
    for target, _ in endpoints:
        if by_id[target].failure_label != "outcome_mismatch":
            continue
        queue = deque([(target, [target])])
        seen = {target}
        while queue:
            current, path = queue.popleft()
            for parent in incoming[current]:
                if parent in seen:
                    continue
                seen.add(parent)
                source = by_id[parent]
                if (source.span_type in {"agent_step", "inter_agent_message", "memory_operation"}
                        and source.metadata.get("context_polluted") is True
                        and source.metadata.get("sanitized") is not True
                        and source.metadata.get("context_verification") == "source_revision_mismatch"):
                    propose(parent, 6, "Verified stale input linked to outcome mismatch", [parent, *path])
                queue.append((parent, [parent, *path]))

    ranked = sorted(candidates.values(), key=lambda r: (-r["rank"], positions[r["span_id"]]))
    return dict(links=links, artifact_audit=artifact_audit(trace), candidates=ranked[:3], first_policy=policy[0] if policy else None,
                runtime_roots=propagation.root_span_ids,
                endpoints=list(dict.fromkeys(k for k, _ in endpoints)))
