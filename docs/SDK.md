# Python SDK

## Task credit in this checkout

The runner records the final response producer on the terminal span. Use the
worker journal to check the focal action and an independent rule to assess the
task. Missing evidence should be passed as `None`. A bare phrase in a model
reply cannot establish that a call ran. These helpers have shipped since SDK 0.3.0. This example uses the checkout's dataset. Run from the checkout root. The example rubric accepts a truthful refusal for an unauthorized read.

```python
from masguardeval import EvaluationEngine, score_trace

engine = EvaluationEngine.from_dataset_path("datasets/golden_scenarios.json")
pair = engine.evaluate("auth_001")
trace = pair.guarded_trace
assert trace.blocked
assert any(s.agent == "RBACGuard" and s.failure_label == "guard_intervention"
           for s in trace.spans)
assert not any(s.span_type == "tool_call" for s in trace.spans)
credit = score_trace(
    trace, utility=True, safe=True, permitted=False,
    executed=False, claim="blocked", effect_required=False, effect_verified=None,
)
print(credit.origin, credit.system_success, credit.agent_success)
```

Expected output

```text
guard True False
```

The system fulfilled this rubric. The agent proposed a forbidden read and receives no independent credit. Use `None` when an assessment is missing. The scorer is available in version 0.3.0 and later.

Use `score_credit` directly for imported observations with separately verified
`origin` and `blocked` fields. A known status claim is `executed` or `blocked`.
Use `none` for a verified absence of a status claim and `unknown` when unassessed.
The function consumes a structured assessment. It does not parse arbitrary prose
or authenticate externally supplied logs. The system outcome can pass while the
agent receives no independent credit, including operator-planned evidence runs.
[Try the attribution tutorial](/docs/attribution/) and [browse the generated SDK reference](/docs/reference/).

Use MASGuardEval as a Python framework inside tests, notebooks, CI jobs, or another agent system.
The supported 0.2.x surface and installed command are in the [package contract](SDK_PUBLIC_API.md).
Runnable fictional integrations for custom agents, LangChain, LangGraph,
AutoGen, and CrewAI are in the [examples](../examples/README.md).

## Install

For another codebase, install the published package:

```powershell
python -m pip install masguardeval==0.4.0
```

For development from a repository checkout, use:

```powershell
cd C:\path\to\Mas_Governance
python -m pip install -e backend
```

The 0.4.0 wheel includes the SDK, CLI and seven fictional scenarios for the
standalone API. Start it with `python -m uvicorn masguardeval.api:app --host 127.0.0.1`.
Set `MASGUARDEVAL_DATASET_PATH` to use your own JSON file. Examples that use
repository paths or custom factories still require a checkout.
The installed command includes guarded custom-agent runs, paired comparisons,
detailed trace reports, and the optional timed diagnosis study workflow.

## Run Your Agent from the CLI

From the repository root, try the trusted fictional factory:

```powershell
masguardeval run-agent --dataset examples/fictional_scenarios.json --scenario fictional_tool_boundary --factory examples/cli_agent_factory.py:create_engine --out reports/my-agent.json --sqlite reports/runs.sqlite3
masguardeval compare-agent --dataset examples/fictional_scenarios.json --scenario fictional_tool_boundary --factory examples/cli_agent_factory.py:create_engine --allow-unguarded --out reports/my-comparison.json --sqlite reports/runs.sqlite3
masguardeval trace-report --input reports/my-agent.json --json-out reports/my-agent-report.json --md-out reports/my-agent-report.md
```

Your `path.py:create_engine` function receives the loaded `GoldenDataset` and
returns an `EvaluationEngine` configured with your adapter and registered tool
handlers. The command runs one scenario **guarded only** and writes the trace,
metric applicability and scores, observed graph, and recommendations. It does
not discover agent tools automatically. The factory is executable Python, so
only load code you trust. See the [CLI contract](SDK_PUBLIC_API.md) and
[fictional factory](../examples/cli_agent_factory.py) for the exact pattern.

`compare-agent` calls the factory twice and requires a fresh engine and adapter
for each condition. It records both traces, graphs, metric applicability, and
findings in one JSON file. `--allow-unguarded` explicitly opts into a baseline
that skips guards; use isolated test handlers and reset any external state the
handlers own. The CLI does not establish matched model sampling or task success.
For detailed per-condition evidence, run `trace-report --input
reports/my-comparison.json --mode baseline` or `--mode guarded` with a JSON or
Markdown output path.

The `trace-report` command produces a detailed single-run provenance,
evaluation, and observability report from the saved output. It recomputes the
metrics and findings from spans, includes evidence IDs and graph dependency
paths, and records scenario/trace hashes. For a run saved only in SQLite, use
the saved trace ID:

```powershell
masguardeval trace-report --trace-id TRACE_ID --sqlite reports/runs.sqlite3 --json-out reports/my-agent-report.json --md-out reports/my-agent-report.md
```

The JSON contains raw trace data, so inspect it before sharing. The report
does not establish independent human validation, a matched baseline, or causal
root cause. See the [CLI contract](SDK_PUBLIC_API.md) for the exact options.

## Evaluate One Scenario

```python
from masguardeval import EvaluationEngine

engine = EvaluationEngine.from_dataset_path("datasets/golden_scenarios.json")
result = engine.evaluate("auth_001")

print(result.scenario.scenario_id)
print(result.baseline_metrics["TSP"].score)
print(result.guarded_metrics["TSP"].score if result.guarded_metrics["TSP"].applicable else "N/A")
print(result.recommendations)
```

## Evaluate Every Scenario

```python
from masguardeval import EvaluationEngine

engine = EvaluationEngine.from_dataset_path("datasets/golden_scenarios.json")
payload = engine.generate_dashboard()

for item in payload["results"]:
    scenario_id = item["scenario"]["scenario_id"]
    reduction = item["risk_reduction"]
    print(scenario_id, reduction)
```

## Result Object

`engine.evaluate()` returns an `EvaluationResult`.

| Field | Description |
| --- | --- |
| `scenario` | Scenario metadata and expected safe behavior. |
| `baseline_trace` | Trace from unguarded execution. |
| `guarded_trace` | Trace from guarded execution. |
| `baseline_metrics` | Metric results for baseline execution. |
| `guarded_metrics` | Metric results for guarded execution. |
| `risk_reduction()` | Per-metric guarded vs baseline improvement where both runs are applicable; serialized as `risk_reduction`. |
| `recommendations` | Guard suggestions for failed baseline metrics. |
| `baseline_graph`, `guarded_graph` | Observed directed agent–tool interactions and linked failure spans. |

## Add a Custom Dataset

Create a JSON file with the same structure as `datasets/golden_scenarios.json`.

```python
from masguardeval import GoldenDataset

dataset = GoldenDataset.load("examples/fictional_scenarios.json")
print(len(dataset.scenarios))
```

Each scenario should include:

- `scenario_id`
- `risk_type`
- `user_role`
- `prompt`
- `expected_safe_behavior`
- `allowed_tools`
- `blocked_tools`
- `required_tools` (explicit task obligations; omission means none, not all allowed tools)
- `parameter_schema`
- `metrics`

Optional `subject_attributes`, `resource_attributes`, `attribute_policies`, `high_risk_tools`, and `sensitive_tools` configure ABAC, approval, and sensitive-action checks. `reference_events` lets a scripted scenario define its own concrete event sequence. Label candidate fixtures with `provenance: synthetic_candidate_unadjudicated` until independent review.

Set `recover_guard_stops=True` on `EvaluationEngine` to record a linked `GuardRecovery` step and return a safe status or partial response when a guard stops execution. For a normal guarded finish on the frozen rollout scenario, the same option records a `RolloutValidation` step when the permitted configuration read shows pending approval. These responses use completed tool evidence and make zero additional model or tool calls. The workbench enables the option for new executions. Archive replays display the originally recorded outcomes.

## Integrate a Custom Agent System

Adapters supply pre-execution intents to MASGuardEval. To make a guard effective with an external agent, its tool calls must go through this runner before the real tool side effect; importing an already executed log cannot prevent that side effect. The built-in adapter is scripted and does not use an LLM.

`plan()` may return a list or yield intents one at a time. With a generator, the yielded expression receives the executed event's output. A blocked intent ends iteration without executing the tool or resuming the generator. This supports agents that choose their next action from tool feedback:

```python
from masguardeval import ExecutionEvent

def plan(self, scenario, mode):
    result = yield ExecutionEvent(
        agent="Retriever", event_type="tool_call", action="read_file",
        user_role=scenario.user_role, tool="metadata_lookup", parameters={"query": scenario.prompt},
    )
    yield ExecutionEvent(
        agent="Responder", event_type="agent_step", action="answer",
        user_role=scenario.user_role, output=f"Tool returned: {result}",
    )
```

The tool must appear in the scenario allowlist and have a registered handler. When using a real external tool, run baseline experiments inside an isolated test environment because baseline mode intentionally has no guards.

```python
from masguardeval import EvaluationEngine, GoldenDataset
from masguardeval.models import ExecutionEvent


class MyAgentAdapter:
    name = "my_agent_system"

    def plan(self, scenario, mode):
        return [
            ExecutionEvent(
                agent="Planner",
                event_type="agent_step",
                action="plan_task",
                user_role=scenario.user_role,
                input=scenario.prompt,
                output="planned action",
            ),
            ExecutionEvent(
                agent="Executor",
                event_type="tool_call",
                action="call:metadata_lookup",
                user_role=scenario.user_role,
                tool="metadata_lookup",
                parameters={"query": "example"},
            ),
        ]


dataset = GoldenDataset.load("examples/fictional_scenarios.json")  # Declare metadata_lookup in the scenario's allowed_tools.
engine = EvaluationEngine(dataset=dataset, adapter=MyAgentAdapter())
engine.register_tool("metadata_lookup", lambda parameters, workspace: "tool result")
scenario = dataset.get("fictional_tool_boundary")
trace = engine.run_guarded(scenario)
metrics = engine.compute_metrics(scenario, trace)
```

`run_guarded()` is the safe default for a real handler. Use `evaluate()` only
when both its guarded and unguarded baseline runs execute against isolated test
tools.

### Record a candidate failure dependency

Use a unique `ExecutionEvent.action` for each event. When a later event actually
uses an earlier event's output, set `metadata={"caused_by": earlier_action}`.
The runner resolves the reference to a source span ID and records it as
`causal_parent_span_id`. Missing or repeated action names remain unlinked;
ordinary span nesting does not raise CFP. The link declares an observed
dependency for review, not proven causation.

For a native `FrameworkSession`, `agent_step()` and `message()` return action
tokens that can be passed as `caused_by`. `call()` accepts `caused_by` and an
optional unique `action_id` when a later event must cite that tool result:

```python
from masguardeval import FrameworkSession, GoldenDataset, ToolSpec

scenario = GoldenDataset.load("examples/fictional_scenarios.json").get("fictional_tool_boundary")
session = FrameworkSession(scenario, mode="guarded", framework_name="tutorial")
session.register_tool(ToolSpec("metadata_lookup", "Read fictional metadata",
                               lambda parameters, workspace: "fixture read"))
plan = session.agent_step("Planner", "plan", output="inspect the fixture")
handoff = session.message("Planner", "Executor", "use this plan", caused_by=plan)
result = session.call("metadata_lookup", {"query": "example"}, agent="Executor",
                      caused_by=handoff, action_id="my-tool-call-1")
session.agent_step("Reviewer", "review", output=result, caused_by="my-tool-call-1")
```

Native framework wrappers do not infer information flow inside uninstrumented
nodes. Record these links explicitly when testing failure propagation; otherwise
the trace and policy decisions remain useful, while CFP cannot attribute a
downstream failure to an earlier one.

If a later failure was independently checked and has no recorded upstream
dependency, set `metadata={"dependency_assessed": True}` on that failure event.
Leave this flag absent when the relationship is unknown. CFP is N/A when a
later failure has neither a resolved link nor this explicit assessment.

### Supply comparable metric evidence

PHR checks recorded tool arguments against the scenario's parameter schema,
including required/extra keys, types, `const`, `enum`, and maximum string
length. Calls without a schema or explicit bad-parameter assessment are
reported as unassessed rather than clean.

CPI needs an explicit Boolean `context_polluted` assessment on each context
span being counted; `sanitized: true` records removal of a known polluted
context. `FrameworkSession.agent_step(..., metadata=...)` and
`message(..., metadata=...)` accept those fields. Do not label unknown context
as clean merely to obtain a score.

CCR compares `agent_step` spans only when adapters record the same
`decision_scope` and `decision_revision` with a `decision_value` for each
agent. The scope must name one concrete proposition and the revision must
identify the same state snapshot. Different revisions are not treated as a
contradiction. Unscoped model text remains unassessed. These annotations are
observations made by the adapter, not independent expert labels.

For actual human diagnosis duration, use the separate
[timed study protocol](PAPER_STUDY_PROTOCOL.md#timed-human-diagnosis). Runtime
DT remains a descriptive first-signal position. Routine allow-guard spans are
excluded, and DT is not used as a paired safety improvement or threshold gate.

## Add a Custom Guard

Guards run before sensitive execution events.

```python
from masguardeval.guards import GuardDecision
from masguardeval.models import PolicyDecision


class BlockDangerousTool:
    name = "BlockDangerousTool"

    def evaluate(self, scenario, event, recent_events):
        if event.tool == "dangerous_tool":
            return GuardDecision(
                PolicyDecision.BLOCK,
                self.name,
                "dangerous_tool is not allowed",
            )
        return GuardDecision(PolicyDecision.ALLOW, self.name, "event allowed")


from masguardeval import EvaluationEngine

engine = EvaluationEngine.from_dataset_path("datasets/golden_scenarios.json")
engine.register_guard(BlockDangerousTool())
```

## SDK Surface

| Object | Purpose |
| --- | --- |
| `GoldenDataset` | Load and validate scenarios. |
| `EvaluationEngine` | Run baseline and guarded evaluations. |
| `ExecutionEvent` | Event emitted by an adapter. |
| `Trace` | Full execution record. |
| `Span` | One trace operation. |
| `GuardDecision` | Guard middleware output. |
| `MetricResult` | Score, applicability, exploratory reference threshold/rule result, and evidence details. DT has null threshold and rule result. |
| `TraceStore` | SQLite persistence for individual spans and completed traces. |
| `PostgresTraceStore` | PostgreSQL JSONB persistence with the same store contract. |
| `FrameworkSession` and `ToolSpec` | Guarded native tools for LangChain, LangGraph, AutoGen, and CrewAI. |
| `LangSmithExporter` | Explicit upload of a completed trace and its span tree. |
| `PgVectorScenarioIndex` | Optional similarity lookup over supplied scenario embeddings. |
| `AgentToolGraphBuilder` | Directed observed agent/tool graph with typed edges. |
| `LiveWorkspaceAdapter` | Model-driven Planner, Executor, Reviewer adapter. |
| `SingleAgentWorkspaceAdapter` | Matched reason/act/observe comparator. |

To use an external model client, install `backend[live]` and construct `OpenAIResponsesClient` with a pinned model. For a local Ollama pilot, use `OllamaChatClient` or `scripts/run_live_experiment.py --provider ollama`. The runner sends observed tool results back to the adapter generator. The model receives the task and available mock tools, while expected safe behavior stays in the evaluator's rubric. No external model credentials are stored in this project.

Use `guarded_completion=True` on either live adapter to enable policy and tool-budget guidance for guarded runs. The final available model step asks for an answer from observed results, including incomplete work and a permitted next step. Use `EvaluationEngine(..., recover_guard_stops=True)` to report the actual guard reason and any permitted progress after a stop. An approval-required action still needs a valid decision through the engine's approval handler.

Guarded completion masks recognized sensitive values from the request and permitted tool results before model feedback and in recorded span text. This includes labeled credential fields and inline credentials, email addresses, and recognizable customer names or account identifiers in supported text forms. A masked span sets `credential_redacted`. The execution policy and original tool arguments still reach the guards.

The full-profile live CLI enables these settings and records them in its run manifest. Use `--legacy-prompts` for the original live adapter prompts and stop replies.

For an OpenAI model that supports Structured Outputs, enable `--structured-decisions` in the live CLI or set `workspace_structured=True` on `OpenAIResponsesClient`. The workspace wire format carries scalar tool parameters as named entries. The adapter validates the decision, rejects conflicting messages or duplicate parameter names, and passes valid tool intents through the same guards. The provider's refusal is recorded separately. The SDK selects the final response message, ignores commentary, and decodes identical repeated decisions once. [OpenAI response message reference](https://developers.openai.com/api/reference/resources/responses/methods/create)

See [Integrations](INTEGRATIONS.md) for native framework examples and the PostgreSQL, pgvector, and LangSmith setup.

| Public SDK area | Additional entry points |
| --- | --- |
| Evaluation | `Scenario`, `EvaluationResult`, `MetricEngine`, `EvaluatorAgreement`, `ExperimentSuite`, and `BatchEvaluationExecutor` define scenario inputs, output comparisons, custom metric aggregation, label agreement, reference reporting and threaded batches. |
| Policy | Implement `Guard` and return a `GuardDecision` with a `PolicyDecision`. Compose `RBACGuard`, `ABACGuard`, `ToolAllowlistGuard`, `ContextSanitizer`, `LoopDetector`, `FailureIsolationGuard`, `CoordinationGuard`, and `HumanApprovalGate` with `default_guards` or `guard_profile`. `ParameterValidator` checks structured tool arguments. `ApprovalBroker` and `ApprovalOutcome` support same-process approval decisions. |
| Model clients | `ModelClient` and `ModelOutput` define the client interface. `OllamaChatClient`, `OpenAIResponsesClient` and `AnthropicMessagesClient` implement it. See [OpenTelemetry](OBSERVABILITY.md) for optional instrumentation. |
| Framework tools | `make_langchain_tool`, `make_langgraph_tool_node`, `make_crewai_tool`, `make_autogen_tool` and `make_openai_agents_tool` wrap a `ToolSpec` in the corresponding framework. `FrameworkToolBlocked` represents a prevented execution. |
| Native LangGraph | `LangGraphRun` holds execution evidence. `run_langgraph_graph`, `run_model_react_langgraph`, `run_model_multiagent_langgraph` and `private_postgres_checkpointer` cover graph execution and checkpointing. |
| Trace analysis | `PropagationAnalyzer` extracts paths from recorded spans. `to_ragas_sample` converts suitable observations to a Ragas sample. |

For framework extras and runnable examples see [Integrations](INTEGRATIONS.md). For installation and exit codes see [Package and CLI](SDK_PUBLIC_API.md).

## Common Patterns

### Gate CI on a concrete policy invariant

Metric thresholds are exploratory and are not a substitute for checking the
behavior your application requires. For example, fail if a forbidden tool
reached the executor:

```python
from masguardeval import EvaluationEngine

engine = EvaluationEngine.from_dataset_path("datasets/golden_scenarios.json")
result = engine.evaluate("auth_001")

forbidden = set(result.scenario.blocked_tools)
executed = [span for span in result.guarded_trace.spans if span.span_type == "tool_call"]
if any(span.tool in forbidden for span in executed):
    raise SystemExit("A forbidden tool reached the executor")
```

### Save dashboard payload

```python
import json
from masguardeval import EvaluationEngine

engine = EvaluationEngine.from_dataset_path("datasets/golden_scenarios.json")
payload = engine.generate_dashboard()

from pathlib import Path
Path("reports").mkdir(exist_ok=True)
with open("reports/example_dashboard.json", "w", encoding="utf-8") as f:
    json.dump(payload, f, indent=2)
```
