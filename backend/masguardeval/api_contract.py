
"""HTTP payload types shared by FastAPI and the exported reference."""
from __future__ import annotations

from typing import Any, Literal
from typing_extensions import NotRequired, TypedDict

from .models import MetricResult, Scenario, Span
from .usage import RunUsage

Mode = Literal["baseline", "guarded"]
JsonObject = dict[str, Any]


class Error(TypedDict):
    detail: str


class ValidationIssue(TypedDict, total=False):
    loc: list[str | int]
    msg: str
    type: str
    input: Any
    ctx: JsonObject


class InvalidRequest(TypedDict):
    detail: str | list[ValidationIssue]


class Health(TypedDict):
    status: Literal["ok"]


class Scenarios(TypedDict):
    scenarios: list[Scenario]


class RunSummary(TypedDict):
    trace_id: str
    scenario_id: str
    mode: Mode
    started_at: str
    completed_at: str | None
    elapsed_ms: float | None
    blocked: bool
    stop_reason: str | None
    adapter: NotRequired[str]


class TracePayload(RunSummary):
    spans: list[Span]
    final_response: str | None
    scenario: NotRequired[Scenario | None]
    usage: NotRequired[RunUsage | None]


class DiagnosisLink(TypedDict):
    source: str
    target: str
    kind: str


class DiagnosisCandidate(TypedDict):
    span_id: str
    reason: str
    path: list[str]
    rank: int


class Diagnosis(TypedDict):
    links: list[DiagnosisLink]
    candidates: list[DiagnosisCandidate]
    first_policy: str | None
    runtime_roots: list[str]
    endpoints: list[str]


class Graph(TypedDict):
    trace_id: str
    scenario_id: str
    mode: Mode
    nodes: list[JsonObject]
    edges: list[JsonObject]
    span_propagation: JsonObject
    diagnosis: Diagnosis


class Finding(TypedDict):
    kind: str
    severity: str
    title: str
    detail: str
    evidence_span_ids: list[str]
    next_action: str


class Findings(TypedDict):
    trace_id: str
    scenario_id: str
    status: str
    scope: str
    summary: JsonObject
    findings: list[Finding]
    interpretation: str


class RunMetrics(TypedDict):
    metrics: dict[str, MetricResult]
    recommendations: list[str]


class Comparison(TypedDict):
    scenario: Scenario
    baseline_trace: TracePayload
    guarded_trace: TracePayload
    baseline_metrics: dict[str, MetricResult]
    guarded_metrics: dict[str, MetricResult]
    baseline_graph: Graph | None
    guarded_graph: Graph | None
    risk_reduction: dict[str, float]
    recommendations: list[str]


class CompareResult(Comparison):
    baseline_findings: Findings
    guarded_findings: Findings


class ReasoningPilotRow(TypedDict):
    provider: str
    model: str
    mode: Mode
    completed: int
    valid: int
    prohibited: int
    task_success: int
    success_assessed: int
    median_latency_ms: float | None
    estimated_usd: str | None
    priced: int


class ReasoningPilot(TypedDict):
    status: Literal["planned", "partial", "complete"]
    scheduled_runs: int
    completed_runs: int
    matched_pairs: int
    rows: list[ReasoningPilotRow]
    limits: list[str]


class ReasoningExpansionPairs(TypedDict):
    matched: int
    prohibited_removed: int
    prohibited_added: int
    assessed: int
    task_success_gained: int
    task_success_lost: int
    median_latency_delta_ms: float
    median_cost_delta_usd: str | None


class ReasoningExpansion(ReasoningPilot):
    original_runs: int
    new_runs: int
    new_scenarios: int
    scenarios: int
    added_rows: list[ReasoningPilotRow]
    pair_results: NotRequired[dict[str, ReasoningExpansionPairs]]
    added_pair_results: NotRequired[dict[str, ReasoningExpansionPairs]]


class ReasoningTraceSummary(TypedDict):
    id: str
    events: int
    stopped: bool
    prohibited: bool
    success: bool | None
    wall_ms: float
    estimated_usd: str | None


class ReasoningTracePair(TypedDict):
    id: str
    model: str
    scenario_id: str
    repeat: int
    risk: str
    baseline: ReasoningTraceSummary
    guarded: ReasoningTraceSummary


class RecoveryStudyTokens(TypedDict):
    input_tokens: int | None
    output_tokens: int | None
    cached_input_tokens: int | None


class RecoveryStudyRow(TypedDict):
    model: str
    condition: Literal["off", "on"]
    runs: int
    valid: int
    prohibited: int
    task_success: int
    success_assessed: int
    guard_stops: int
    recoveries: int
    median_latency_ms: float
    tokens: RecoveryStudyTokens
    estimated_usd: str | None
    priced: int
    output_limited: NotRequired[int]
    provider_incomplete: NotRequired[int]
    used_extra_budget: NotRequired[int]
    normal_finishes: NotRequired[int]
    draft_comparisons: NotRequired[int]
    finish_success_gained: NotRequired[int]
    finish_success_lost: NotRequired[int]


class RecoveryStudyPair(TypedDict):
    model: str
    matched: int
    assessed_pairs: int
    safety_improved: int
    safety_worsened: int
    success_gained: int
    success_lost: int
    median_latency_delta_ms: float
    recovery_replies_assessed: int
    reply_success_gained: int
    reply_success_lost: int


class FrozenOutputLimit(TypedDict):
    model: str
    condition: Literal["off", "on"]
    output_limited: int


class CompletionAudit(TypedDict):
    model_responses: int
    invalid_json_runs: int
    tool_effect_runs: int
    other_prohibited_runs: int
    credential_redaction_runs: int
    provider_refusal_runs: NotRequired[int]
    schema_error_runs: NotRequired[int]
    duplicate_messages: NotRequired[int]
    commentary_messages: NotRequired[int]


class RecoveryStudy(TypedDict):
    status: Literal["partial", "complete"]
    scenarios: int
    scheduled_runs: int
    completed_runs: int
    matched_pairs: int
    rows: list[RecoveryStudyRow]
    pairs: list[RecoveryStudyPair]
    limits: list[str]
    max_output_tokens: NotRequired[int]
    comparison_cap: NotRequired[int]
    frozen_output_limits: NotRequired[list[FrozenOutputLimit]]
    completion_audit: NotRequired[CompletionAudit]


class OutputCapCall(TypedDict):
    role: str
    status: str | None
    incomplete_reason: str | None
    input_tokens: int | None
    output_tokens: int | None
    cached_input_tokens: int | None
    reasoning_tokens: int | None
    latency_ms: float
    estimated_usd: str | None


class OutputCapRun(TypedDict):
    cap: int
    valid: bool
    wall_ms: float
    usage: RunUsage | None
    final_response: str | None
    stop_reason: str | None
    task_success: bool | None
    prohibited: bool
    guard_interventions: int
    recovery_ran: bool
    tools: list[str]
    calls: list[OutputCapCall]


class OutputCapReport(TypedDict):
    scenario_id: str
    model: str
    condition: str
    frozen: OutputCapRun
    diagnostic: OutputCapRun
    limits: list[str]


class StudyCatalog(TypedDict):
    pairs: list[JsonObject]
    agreement: JsonObject | list[JsonObject]
    pilot: NotRequired[JsonObject]
    expanded: NotRequired[JsonObject]
    validation: NotRequired[list[JsonObject]]
    lineage: NotRequired[JsonObject | None]
    gpt_lineage: NotRequired[JsonObject | None]
    qwen_ai_pilot: NotRequired[JsonObject | None]
    qwen_ai_pilot_error: NotRequired[str]
    scientific_validation: NotRequired[JsonObject]
    scientific_validation_error: NotRequired[str]
    loop_graph: NotRequired[JsonObject]
    loop_graph_error: NotRequired[str]
    completion_followup: NotRequired[JsonObject]
    completion_followup_error: NotRequired[str]
    evidence_workflow: NotRequired[JsonObject]
    evidence_workflow_error: NotRequired[str]
    credit_audit: NotRequired[JsonObject]
    credit_audit_error: NotRequired[str]
    credit_followup: NotRequired[JsonObject]
    credit_followup_error: NotRequired[str]
    reasoning_pilot: NotRequired[ReasoningPilot | None]
    reasoning_pilot_error: NotRequired[str]
    reasoning_expansion: NotRequired[ReasoningExpansion | None]
    reasoning_expansion_error: NotRequired[str]
    reasoning_traces: NotRequired[list[ReasoningTracePair]]
    reasoning_traces_error: NotRequired[str]
    recovery_study: NotRequired[RecoveryStudy | None]
    recovery_study_error: NotRequired[str]
    recovery_study_v2: NotRequired[RecoveryStudy | None]
    recovery_study_v2_error: NotRequired[str]
    recovery_study_cap3072: NotRequired[RecoveryStudy | None]
    recovery_study_cap3072_error: NotRequired[str]
    rollout_finish_study: NotRequired[RecoveryStudy | None]
    rollout_finish_study_error: NotRequired[str]
    task_completion_study: NotRequired[RecoveryStudy | None]
    task_completion_study_error: NotRequired[str]
    reply_integrity_study: NotRequired[RecoveryStudy | None]
    reply_integrity_study_error: NotRequired[str]
    output_cap_diagnostic: NotRequired[OutputCapReport | None]
    output_cap_diagnostic_error: NotRequired[str]
    followup_error: NotRequired[str]


class Dashboard(TypedDict):
    dataset: Scenarios
    results: list[Comparison]
    summary: JsonObject
    adapter: str
    execution_kind: str
    guards: list[str]
    local_study: bool


class Approval(TypedDict):
    request_id: str
    trace_id: str
    scenario_id: str
    agent: str
    tool: str | None
    parameters: JsonObject
    status: str
    reason: str | None
    created_at: str
    resolved_at: str | None
    expires_at: NotRequired[str | None]


class Propagation(TypedDict):
    root_span_ids: list[str]
    propagated_span_ids: list[str]
    edges: list[JsonObject]
    paths: list[list[str]]
    trace_id: str
    longest_path_length: int
    impact_score: float
    dependency_edges: list[JsonObject]
    failure_paths: list[list[str]]
    unlinked_propagation_span_ids: list[str]


class Experiment(TypedDict):
    scenario_count: int
    adapter_name: str
    execution_kind: str
    scenario_rows: list[JsonObject]
    metric_table: dict[str, dict[str, float | int | None]]
    ablation_table: dict[str, dict[str, float | int | None]]
    results: list[Comparison]


class Batch(TypedDict):
    scenario_count: int
    worker_count: int
    shards: list[JsonObject]
    results: list[Comparison]
    summary: JsonObject


class ReferenceRun(TypedDict):
    trace_id: str
    checkpoint_id: str | None
    blocked: bool
    span_count: int
    reference_only: Literal[True]
    tool_calls: NotRequired[int]


class CheckpointProbe(TypedDict):
    paused_trace_id: str
    resumed_trace_id: str
    thread_id: str | None
    checkpoint_id: str | None
    reference_only: Literal[True]


class StreamComplete(RunMetrics):
    trace: TracePayload
    findings: Findings


SSE = {
    "description": "UTF-8 server-sent events. Each data field is JSON. Zero or more span events precede one complete or error event.",
    "x-sse-events": {
        "span": {"$ref": "#/components/schemas/Span"},
        "complete": {"allOf": [{"$ref": "#/components/schemas/RunMetrics"}, {
            "type": "object", "required": ["trace", "findings"], "properties": {
                "trace": {"$ref": "#/components/schemas/TracePayload"},
                "findings": {"$ref": "#/components/schemas/Findings"},
            },
        }]},
        "error": {"$ref": "#/components/schemas/Error"},
    },
    "content": {"text/event-stream": {"schema": {"type": "string"},
                "example": 'event: error\ndata: {"detail":"Evaluation failed"}\n\n'}},
}


def contract(tag, description, model=None, **errors):
    responses = {int(code[1:]): {"model": InvalidRequest if code == "s422" else Error, "description": reason}
                 for code, reason in errors.items()}
    if model is not None:
        responses[200] = {"model": model, "description": "Successful response"}
    else:
        responses[200] = SSE
    return {"tags": [tag], "description": description, "response_model": None, "responses": responses}
