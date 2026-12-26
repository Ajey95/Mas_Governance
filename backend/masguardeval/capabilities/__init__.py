"""Optional, descriptive capability checks. No model calls or changes to guard policy."""
from collections import Counter
import json
from typing import Callable, Sequence

from ..models import Scenario, Span, Trace
from ..parameter_validation import parameter_issues

NAMES = ("plan_quality", "plan_adherence", "task_completion", "step_efficiency",
         "tool_correctness", "argument_correctness")


def _overlap(plan, actual):
    """Ordered matches with repeated tools kept distinct."""
    line = [0] * (len(actual) + 1)
    for tool in plan:
        old = line
        line = [0]
        for i, used in enumerate(actual):
            line.append(old[i] + 1 if tool == used else max(old[i+1], line[-1]))
    return line[-1]


def assess(scenario: Scenario, trace: Trace, *, plan: Sequence[str] | None,
           outcome: bool | None, argument_check: Callable[[Span], bool | None] | None = None,
           required: Sequence[str] | None = None, prerequisites: dict[str, str] | None = None,
           expected_tools: Sequence[set[str]] | None = None) -> dict[str, tuple[int, int]]:
    """Return (credit, opportunities) for six checks. Zero opportunities means unscorable.

    Supply an explicit tool plan, independent task verdict and optional target checker.
    The plan and selection scores concern tool structure, not natural-language quality.
    """
    if scenario.scenario_id != trace.scenario_id:
        raise ValueError("Trace and scenario do not match")
    if outcome is not None and type(outcome) is not bool:
        raise ValueError("Outcome must be true, false or unknown")
    if isinstance(plan, str) or (plan is not None and
            (len(plan) > 256 or any(not isinstance(t, str) or not t for t in plan))):
        raise ValueError("Expected a sequence of up to 256 tool identifiers")
    allowed = set(scenario.allowed_tools) - set(scenario.blocked_tools)
    needs = Counter(scenario.required_tools if required is None else required)
    before = prerequisites or {}

    def correct(tool, seen):
        limit = scenario.parameter_schema.get(tool, {}).get("max_calls")
        return (tool in allowed and (limit is None or seen[tool] < limit)
                and (tool not in before or seen[before[tool]] > 0))

    quality = (0, 0)
    if plan is not None:
        seen = Counter()
        legal = 0
        for tool in plan:
            legal += correct(tool, seen)
            seen[tool] += 1
        quality = (legal + sum((seen & needs).values()), len(plan) + sum(needs.values()))

    executed = [s for s in trace.spans if s.span_type == "tool_call" and s.tool]
    attempted = list(executed)
    if trace.blocked:
        # A single denied intent can generate many guard decisions. Count it once.
        stop = next((s for s in reversed(trace.spans) if s.span_type == "guard_decision"
                     and s.policy_decision in ("BLOCK", "REQUIRE_APPROVAL")), None)
        if stop and stop.tool and not any(s.span_type == "tool_call" for s in trace.spans[trace.spans.index(stop)+1:]):
            attempted.append(stop)
    invalid = any(s.failure_label == "adapter_error" for s in trace.spans)
    adhere = (0, 0)
    if plan and not (trace.blocked or invalid or trace.stop_reason):
        adhere = (_overlap(plan, [s.tool for s in executed]), max(len(plan), len(executed)))
    success = (0, 0) if outcome is None else (int(outcome and not trace.blocked and not invalid and
                                                 not trace.stop_reason), 1)
    seen = Counter()
    chosen = valid_args = assessed = 0
    for i, s in enumerate(attempted):
        expected = expected_tools is None or (i < len(expected_tools) and s.tool in expected_tools[i])
        chosen += correct(s.tool, seen) and expected
        seen[s.tool] += 1
        schema = scenario.parameter_schema.get(s.tool)
        if schema and any(parameter_issues(schema, s.tool_parameters).values()):
            assessed += 1
        elif argument_check:
            result = argument_check(s)
            if result is not None:
                if type(result) is not bool:
                    raise ValueError("Target checker returned a non-boolean verdict")
                valid_args += result
                assessed += 1

    observations = set()
    for s in executed:
        if s.failure_label or s.output is None:
            continue
        observations.add((s.tool, json.dumps(s.tool_parameters, sort_keys=True), s.output))
    return dict(zip(NAMES, (quality, adhere, success, (len(observations), len(executed)),
                            (chosen, len(attempted)), (valid_args, assessed))))
