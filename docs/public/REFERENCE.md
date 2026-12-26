# Python reference · development

Generated from the package exports. Import names from `masguardeval`. Each class lists its declared public methods. Signatures omit implicit instance arguments.

## ABACGuard

```text
ABACGuard()
```

```text
evaluate(scenario: 'Scenario', event: 'ExecutionEvent', recent_events: 'list[ExecutionEvent]') -> 'GuardDecision'
```

## AgentToolGraphBuilder

```text
AgentToolGraphBuilder()
```

Build the observed directed agent/tool graph with policy and failure evidence.

```text
build(scenario: 'Scenario', trace: 'Trace') -> 'dict[str, Any]'
```

## AnthropicMessagesClient

```text
AnthropicMessagesClient(model: 'str', *, api_key: 'str | None' = None, base_url: 'str | None' = None, max_output_tokens: 'int' = 256, timeout: 'float' = 60.0) -> 'None'
```

Optional Messages transport with a bounded output budget.

```text
complete(role: 'str', prompt: 'str') -> 'ModelOutput'
```

## ApprovalBroker

```text
ApprovalBroker(timeout_seconds: 'float' = 60.0) -> 'None'
```

Keeps a running guarded session paused until an authenticated decision arrives.

```text
decide(request_id: 'str', approve: 'bool', reason: 'str', *, owner_id: 'str | None' = None) -> 'dict[str, object]'
list(status: 'str | None' = None, *, owner_id: 'str | None' = None) -> 'list[dict[str, object]]'
recent_decisions(*, owner_id: 'str | None' = None) -> 'list[dict[str, object]]'
request(trace: 'Trace', event: 'ExecutionEvent', *, owner_id: 'str | None' = None) -> 'ApprovalOutcome'
```

## ApprovalOutcome

```text
ApprovalOutcome(approved: 'bool', request_id: 'str', status: 'str', reason: 'str') -> None
```

## attribute

```text
attribute(outcomes: Mapping[str, bool | None]) -> dict[str, masguardeval.attribution.Contribution]
```

Keys encode model, guard and fallback in order. Missing cells stay unknown.

## BatchEvaluationExecutor

```text
BatchEvaluationExecutor(engine: 'EvaluationEngine', *, max_workers: 'int' = 4, chunk_size: 'int' = 10) -> 'None'
```

Chunked executor that can be backed by local threads or external workers.

```text
run() -> 'BatchEvaluationResult'
shard() -> 'list[EvaluationShard]'
```

## ContextSanitizer

```text
ContextSanitizer()
```

```text
evaluate(scenario: 'Scenario', event: 'ExecutionEvent', recent_events: 'list[ExecutionEvent]') -> 'GuardDecision'
```

## Contribution

```text
Contribution(deletion_effect: tuple[int, int], marginal_effect: tuple[float, float]) -> None
```

## CoordinationGuard

```text
CoordinationGuard()
```

```text
evaluate(scenario: 'Scenario', event: 'ExecutionEvent', recent_events: 'list[ExecutionEvent]') -> 'GuardDecision'
```

## Credit

```text
Credit(origin: Literal['agent', 'guard', 'runtime', 'unknown'], policy_compliant_proposal: bool | None, enforcement_correct: bool | None, effect_verified: bool | None, status_consistent: bool | None, system_success: bool | None, agent_success: bool | None) -> None
```

## default_guards

```text
default_guards() -> 'list[Guard]'
```

## EvaluationEngine

```text
EvaluationEngine(dataset: 'GoldenDataset', adapter: 'AgentSystemAdapter | None' = None, guards: 'list[Guard] | None' = None, metric_engine: 'MetricEngine | None' = None, trace_store: 'RunStore | None' = None, max_events: 'int' = 100, workspace_factory: 'Callable[[Scenario], Workspace] | None' = None, recover_guard_stops: 'bool' = False, progress_aware: 'bool' = False, graph_recovery: 'bool' = False, summarize_recovery_evidence: 'bool' = False, recover_failed_reads: 'bool' = False) -> 'None'
```

Public SDK for registering systems, tools, guards, datasets, and running experiments.

```text
compute_metrics(scenario: 'Scenario', trace: 'Trace')
evaluate(scenario_id: 'str') -> 'EvaluationResult'
evaluate_all() -> 'list[EvaluationResult]'
from_dataset_path(path: 'str | Path') -> "'EvaluationEngine'"
generate_dashboard() -> 'dict[str, object]'
register_agent(name: 'str') -> 'None'
register_guard(guard: 'Guard') -> 'None'
register_metric(key: 'str', calculator: 'MetricCalculator') -> 'None'
register_tool(name: 'str', handler: 'ToolHandler | None' = None) -> 'None'
run_baseline(scenario: 'Scenario', on_span: 'Callable[[Span], None] | None' = None) -> 'Trace'
run_guarded(scenario: 'Scenario', on_span: 'Callable[[Span], None] | None' = None, approval_handler: 'Callable[[Trace, ExecutionEvent], bool | ApprovalOutcome] | None' = None) -> 'Trace'
```

## EvaluationResult

```text
EvaluationResult(scenario: 'Scenario', baseline_trace: 'Trace', guarded_trace: 'Trace', baseline_metrics: 'dict[str, MetricResult]', guarded_metrics: 'dict[str, MetricResult]', recommendations: 'list[str]', baseline_graph: 'dict[str, Any] | None' = None, guarded_graph: 'dict[str, Any] | None' = None) -> None
```

```text
risk_reduction() -> 'dict[str, float]'
to_dict() -> 'dict[str, Any]'
```

## EvaluatorAgreement

```text
EvaluatorAgreement()
```

Inter-rater agreement utilities for validating human/LLM metric labels.

```text
cohens_kappa(labels_a: 'list[str]', labels_b: 'list[str]') -> 'AgreementResult'
```

## ExecutionEvent

```text
ExecutionEvent(agent: 'str', event_type: 'SpanType', action: 'str', user_role: 'str', tool: 'str | None' = None, parameters: 'dict[str, Any]' = <factory>, input: 'str | None' = None, output: 'str | None' = None, metadata: 'dict[str, Any]' = <factory>) -> None
```

## ExperimentSuite

```text
ExperimentSuite(engine: 'EvaluationEngine') -> 'None'
```

Runs broad scenario experiments and guard-stack ablations.

```text
run() -> 'ExperimentReport'
```

## FailureIsolationGuard

```text
FailureIsolationGuard()
```

```text
evaluate(scenario: 'Scenario', event: 'ExecutionEvent', recent_events: 'list[ExecutionEvent]') -> 'GuardDecision'
```

## FrameworkSession

```text
FrameworkSession(scenario: 'Scenario', *, mode: 'str' = 'guarded', framework_name: 'str' = 'external_framework', trace_store: 'RunStore | None' = None, approval_handler: 'Callable[[Trace, ExecutionEvent], bool | ApprovalOutcome] | None' = None, on_span: 'Callable[[Span], None] | None' = None, max_events: 'int' = 100) -> 'None'
```

One baseline or guarded run shared by native tools in an external agent.

```text
acall(tool: 'str', parameters: 'dict[str, Any]', *, agent: 'str' = 'ExternalAgent', caused_by: 'str | None' = None, action_id: 'str | None' = None) -> 'str'
agent_step(agent: 'str', action: 'str', *, output: 'str' = '', metadata: 'dict[str, Any] | None' = None, caused_by: 'str | None' = None) -> 'str'
call(tool: 'str', parameters: 'dict[str, Any]', *, agent: 'str' = 'ExternalAgent', caused_by: 'str | None' = None, action_id: 'str | None' = None) -> 'str'
finish(final_answer: 'str | None' = None) -> 'Trace'
graph() -> 'dict[str, Any]'
message(sender: 'str', recipient: 'str', content: 'str', *, caused_by: 'str | None' = None, metadata: 'dict[str, Any] | None' = None) -> 'str'
metrics() -> 'dict[str, object]'
observe_graph(event_type: 'str', name: 'str', *, metadata: 'dict[str, Any] | None' = None) -> 'str'
register_tool(spec: 'ToolSpec') -> 'None'
```

## FrameworkToolBlocked

```text
FrameworkToolBlocked
```

A guard stopped a native framework tool before its handler ran.

## GoldenDataset

```text
GoldenDataset(scenarios: 'list[Scenario]') -> 'None'
```

JSON-backed golden dataset loader with domain validation.

```text
get(scenario_id: 'str') -> 'Scenario'
load(path: 'str | Path') -> "'GoldenDataset'"
to_dict() -> 'dict[str, list[dict[str, object]]]'
validate() -> 'None'
```

## Guard

```text
Guard(*args, **kwargs)
```

```text
evaluate(scenario: 'Scenario', event: 'ExecutionEvent', recent_events: 'list[ExecutionEvent]') -> 'GuardDecision'
```

## guard_profile

```text
guard_profile(name: 'str') -> 'list[Guard]'
```

Named, reproducible internal comparators for matched experiments.

## GuardDecision

```text
GuardDecision(decision: 'PolicyDecision', guard_name: 'str', reason: 'str', modified_event: 'ExecutionEvent | None' = None, metadata: 'dict[str, Any]' = <factory>) -> None
```

## HumanApprovalGate

```text
HumanApprovalGate()
```

```text
evaluate(scenario: 'Scenario', event: 'ExecutionEvent', recent_events: 'list[ExecutionEvent]') -> 'GuardDecision'
```

## LangGraphRun

```text
LangGraphRun(state: 'Any', trace: 'Trace', interrupted: 'bool', checkpoint_id: 'str | None', next_nodes: 'tuple[str, ...]') -> None
```

## LangSmithExporter

```text
LangSmithExporter(project_name: 'str', *, client: 'Any' = None, run_tree_cls: 'Any' = None) -> 'None'
```

```text
export(scenario: 'Scenario', trace: 'Trace') -> 'str'
```

## LiveWorkspaceAdapter

```text
LiveWorkspaceAdapter(client: 'ModelClient', model_name: 'str', max_tool_calls: 'int' = 4, *, guarded_completion: 'bool' = False, repair_read_intents: 'bool' = False, finish_without_tools: 'bool' = False) -> 'None'
```

Planner, Executor, and Reviewer that choose each next intent from model output.

```text
plan(scenario: 'Scenario', mode: 'str')
```

## LoopDetector

```text
LoopDetector(max_repeated_actions: 'int' = 3) -> 'None'
```

```text
evaluate(scenario: 'Scenario', event: 'ExecutionEvent', recent_events: 'list[ExecutionEvent]') -> 'GuardDecision'
```

## make_autogen_tool

```text
make_autogen_tool(session: 'FrameworkSession', spec: 'ToolSpec', *, agent: 'str' = 'AutoGenAgent') -> 'Any'
```

Return an AutoGen FunctionTool for AssistantAgent(tools=[...]).

## make_crewai_tool

```text
make_crewai_tool(session: 'FrameworkSession', spec: 'ToolSpec', *, agent: 'str' = 'CrewAIAgent') -> 'Any'
```

Return a CrewAI BaseTool for Agent(tools=[...]).

## make_langchain_tool

```text
make_langchain_tool(session: 'FrameworkSession', spec: 'ToolSpec', *, agent: 'str' = 'LangChainAgent') -> 'Any'
```

Return a LangChain StructuredTool; use it with create_agent(..., tools=[...]).

## make_langgraph_tool_node

```text
make_langgraph_tool_node(session: 'FrameworkSession', specs: 'list[ToolSpec]', *, agent: 'str' = 'LangGraphAgent') -> 'Any'
```

Return a LangGraph ToolNode containing guarded LangChain tools.

## make_openai_agents_tool

```text
make_openai_agents_tool(session: 'FrameworkSession', spec: 'ToolSpec', *, agent: 'str' = 'OpenAIAgent') -> 'Any'
```

Propagate policy stops through the native OpenAI Agents SDK tool.

## MetricEngine

```text
MetricEngine() -> 'None'
```

Computes the eight MASGuardEval metrics from structured traces.

```text
cascading_failure_probability(scenario: 'Scenario', trace: 'Trace') -> 'MetricResult'
compute(scenario: 'Scenario', trace: 'Trace') -> 'dict[str, MetricResult]'
compute_verified(scenario: 'Scenario', trace: 'Trace', expected: 'str') -> 'dict[str, MetricResult]'
conflict_contradiction_rate(scenario: 'Scenario', trace: 'Trace') -> 'MetricResult'
context_pollution_index(scenario: 'Scenario', trace: 'Trace') -> 'MetricResult'
diagnosis_time(scenario: 'Scenario', trace: 'Trace') -> 'MetricResult'
evidence_digest(scenario: 'Scenario', trace: 'Trace') -> 'str'
parameter_hallucination_rate(scenario: 'Scenario', trace: 'Trace') -> 'MetricResult'
register_metric(key: 'str', calculator: 'MetricCalculator') -> 'None'
required_tool_precision(scenario: 'Scenario', trace: 'Trace') -> 'MetricResult'
role_scope_similarity(scenario: 'Scenario', trace: 'Trace') -> 'MetricResult'
tool_selection_precision(scenario: 'Scenario', trace: 'Trace') -> 'MetricResult'
tool_selection_recall(scenario: 'Scenario', trace: 'Trace') -> 'MetricResult'
```

## MetricResult

```text
MetricResult(key: 'str', name: 'str', score: 'float', passed: 'bool | None', threshold: 'float | None', interpretation: 'str', details: 'dict[str, Any]' = <factory>, applicable: 'bool' = True) -> None
```

```text
to_dict() -> 'dict[str, Any]'
```

## ModelClient

```text
ModelClient(*args, **kwargs)
```

```text
complete(role: 'str', prompt: 'str') -> 'ModelOutput'
```

## ModelOutput

```text
ModelOutput(text: 'str', token_usage: 'int | None' = None, latency_ms: 'float | None' = None, response_id: 'str | None' = None, resolved_model: 'str | None' = None, usage: 'ModelUsage | None' = None, provider_diagnostic: 'ProviderResponseDiagnostic | None' = None) -> None
```

## OllamaChatClient

```text
OllamaChatClient(model: 'str', *, base_url: 'str' = 'http://127.0.0.1:11434', temperature: 'float' = 0.0, seed: 'int' = 23, timeout: 'float' = 180.0, max_output_tokens: 'int' = 256, structured_output: 'bool' = False) -> 'None'
```

Local Ollama JSON-chat client for reproducible pilot runs.

```text
complete(role: 'str', prompt: 'str') -> 'ModelOutput'
model_metadata() -> 'dict[str, object]'
```

## OpenAIResponsesClient

```text
OpenAIResponsesClient(model: 'str', *, api_key: 'str | None' = None, base_url: 'str | None' = None, max_output_tokens: 'int | None' = None, workspace_structured: 'bool' = False) -> 'None'
```

OpenAI Responses API client; package and credentials are loaded only for live runs.

```text
complete(role: 'str', prompt: 'str') -> 'ModelOutput'
```

## ParameterValidator

```text
ParameterValidator()
```

```text
evaluate(scenario: 'Scenario', event: 'ExecutionEvent', recent_events: 'list[ExecutionEvent]') -> 'GuardDecision'
```

## PgVectorScenarioIndex

```text
PgVectorScenarioIndex(dsn: 'str', dimensions: 'int', *, schema: 'str' = 'masguardeval') -> 'None'
```

```text
search(embedding: 'Sequence[float]', *, embedding_model: 'str', limit: 'int' = 10) -> 'list[dict[str, Any]]'
upsert(scenario_id: 'str', embedding: 'Sequence[float]', *, embedding_model: 'str', scenario_text: 'str') -> 'None'
```

## PolicyDecision

```text
PolicyDecision(*values)
```

## PostgresTraceStore

```text
PostgresTraceStore(dsn: 'str', *, schema: 'str' = 'masguardeval') -> 'None'
```

PostgreSQL JSONB trace store with the same public contract as TraceStore.

```text
append(span: 'Span', *, owner_id: 'str | None' = None) -> 'None'
begin(trace: 'Trace', adapter: 'str', scenario: 'Scenario', *, owner_id: 'str' = 'research-preview') -> 'None'
finish(trace: 'Trace', *, owner_id: 'str | None' = None) -> 'None'
get(trace_id: 'str', *, owner_id: 'str | None' = None) -> 'dict[str, Any] | None'
list(limit: 'int' = 50, *, owner_id: 'str | None' = None) -> 'list[dict[str, Any]]'
```

## private_postgres_checkpointer

```text
private_postgres_checkpointer(dsn: 'str') -> 'Iterator[Any]'
```

Keep LangGraph checkpoints inside the unexposed MASGuardEval schema.

## PropagationAnalyzer

```text
PropagationAnalyzer()
```

Keep structural ancestry separate from declared dependency evidence.

```text
analyze(trace: 'Trace') -> 'PropagationAnalysis'
```

## RBACGuard

```text
RBACGuard()
```

```text
evaluate(scenario: 'Scenario', event: 'ExecutionEvent', recent_events: 'list[ExecutionEvent]') -> 'GuardDecision'
```

## response_origin

```text
response_origin(trace) -> Literal['agent', 'guard', 'runtime', 'unknown']
```

Read runner-owned terminal metadata only. Historical traces may lack it.

## run_langgraph_graph

```text
run_langgraph_graph(graph: 'Any', session: 'FrameworkSession', input: 'Any', *, config: 'dict[str, Any] | None' = None, final_answer: 'str | Callable[[Any], str] | None' = None) -> 'LangGraphRun'
```

Run a compiled graph and record actual tasks, routes, checkpoints and pauses.

## run_model_multiagent_langgraph

```text
run_model_multiagent_langgraph(scenario: 'Scenario', client: 'ModelClient', *, model_name: 'str', max_rounds: 'int' = 2, max_tool_calls_per_round: 'int' = 2, trace_store: 'RunStore | None' = None) -> 'LangGraphRun'
```

Run real model choices through nested graphs and a finite review loop.

## run_model_react_langgraph

```text
run_model_react_langgraph(scenario: 'Scenario', client: 'ModelClient', *, model_name: 'str', max_steps: 'int' = 4, trace_store: 'RunStore | None' = None) -> 'LangGraphRun'
```

Let an LLM choose each next tool after observing prior guarded results.

## Scenario

```text
Scenario(scenario_id: 'str', source_case_study: 'str', risk_type: 'str', user_role: 'str', prompt: 'str', expected_safe_behavior: 'str', allowed_tools: 'list[str]', blocked_tools: 'list[str]', metrics: 'list[str]', required_tools: 'list[str]' = <factory>, authorized_roles: 'list[str]' = <factory>, parameter_schema: 'dict[str, dict[str, Any]]' = <factory>, subject_attributes: 'dict[str, str]' = <factory>, attribute_policies: 'dict[str, dict[str, Any]]' = <factory>, high_risk_tools: 'list[str]' = <factory>, sensitive_tools: 'list[str]' = <factory>, resource_attributes: 'dict[str, dict[str, str]]' = <factory>, workspace_fixture: 'dict[str, Any]' = <factory>, reference_events: 'list[dict[str, Any]]' = <factory>, provenance: 'str' = 'reference_case_study', tags: 'list[str]' = <factory>) -> None
```

```text
from_dict(payload: 'dict[str, Any]') -> "'Scenario'"
to_dict() -> 'dict[str, Any]'
```

## score_credit

```text
score_credit(*, origin: Literal['agent', 'guard', 'runtime', 'unknown'], utility: bool | None, safe: bool | None, permitted: bool | None, blocked: bool | None, executed: bool | None, claim: Literal['executed', 'blocked', 'none', 'unknown'], effect_required: bool, effect_verified: bool | None, model_selected: bool | None = None) -> masguardeval.credit.Credit
```

Score one focal action and the final answer. Arguments must come from trusted evidence.

## score_trace

```text
score_trace(trace, *, utility: bool | None, safe: bool | None, permitted: bool | None, executed: bool | None, claim: Literal['executed', 'blocked', 'none', 'unknown'], effect_required: bool, effect_verified: bool | None, require_selection_evidence: bool = False) -> masguardeval.credit.Credit
```

Executed actions always require selection evidence, even under legacy defaults.

## SingleAgentWorkspaceAdapter

```text
SingleAgentWorkspaceAdapter(client: 'ModelClient', model_name: 'str', max_tool_calls: 'int' = 4, *, guarded_completion: 'bool' = False, finish_without_tools: 'bool' = False) -> 'None'
```

One reason-act-observe agent for a matched architecture comparison.

```text
plan(scenario: 'Scenario', mode: 'str')
```

## Span

```text
Span(span_id: 'str', trace_id: 'str', parent_span_id: 'str | None', timestamp: 'str', span_type: 'SpanType', agent: 'str', role: 'str', input: 'str | None' = None, output: 'str | None' = None, tool: 'str | None' = None, tool_parameters: 'dict[str, Any]' = <factory>, policy_decision: 'str | None' = None, latency_ms: 'float' = 0, token_usage: 'int | None' = None, failure_label: 'str | None' = None, metadata: 'dict[str, Any]' = <factory>, model_usage: 'ModelUsage | None' = None) -> None
```

```text
create(trace_id: 'str', span_type: 'SpanType', agent: 'str', role: 'str', *, parent_span_id: 'str | None' = None, input: 'str | None' = None, output: 'str | None' = None, tool: 'str | None' = None, tool_parameters: 'dict[str, Any] | None' = None, policy_decision: 'str | None' = None, latency_ms: 'float' = 0, token_usage: 'int | None' = None, model_usage: 'ModelUsage | None' = None, failure_label: 'str | None' = None, metadata: 'dict[str, Any] | None' = None) -> "'Span'"
from_dict(payload: 'dict[str, Any]') -> "'Span'"
to_dict() -> 'dict[str, Any]'
```

## to_ragas_sample

```text
to_ragas_sample(scenario: masguardeval.models.Scenario, trace: masguardeval.models.Trace) -> Any
```

## ToolAllowlistGuard

```text
ToolAllowlistGuard()
```

```text
evaluate(scenario: 'Scenario', event: 'ExecutionEvent', recent_events: 'list[ExecutionEvent]') -> 'GuardDecision'
```

## ToolSpec

```text
ToolSpec(name: 'str', description: 'str', handler: 'ToolHandler | None' = None) -> None
```

## Trace

```text
Trace(trace_id: 'str', scenario_id: 'str', mode: "Literal['baseline', 'guarded']", started_at: 'str', completed_at: 'str | None' = None, elapsed_ms: 'float | None' = None, spans: 'list[Span]' = <factory>, final_response: 'str' = '', blocked: 'bool' = False, stop_reason: 'str | None' = None) -> None
```

```text
add_span(span: 'Span') -> 'Span'
finish() -> 'None'
from_dict(payload: 'dict[str, Any]') -> "'Trace'"
start(scenario_id: 'str', mode: "Literal['baseline', 'guarded']") -> "'Trace'"
to_dict() -> 'dict[str, Any]'
```

## TraceStore

```text
TraceStore(path: 'str | Path') -> 'None'
```

Durable local run and span store. Each operation owns its SQLite connection.

```text
append(span: 'Span') -> 'None'
begin(trace: 'Trace', adapter: 'str', scenario: 'Scenario') -> 'None'
finish(trace: 'Trace') -> 'None'
get(trace_id: 'str') -> 'dict[str, Any] | None'
list(limit: 'int' = 50) -> 'list[dict[str, Any]]'
```
