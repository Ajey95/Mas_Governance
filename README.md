# MASGuardEval

The software source, examples, website, dashboard, and usage guides are
available under the [MIT License](LICENSE). The paper, study datasets,
reviewer records, and experimental reports are outside that license.

See the [release history](CHANGELOG.md) and [contribution guide](CONTRIBUTING.md)
for release scope and local development checks. See the [HTTP API](docs/API.md) and [OpenTelemetry](docs/OBSERVABILITY.md) guides for integration and operational tracing.

MASGuardEval is a research **reference implementation** for tracing and testing guard decisions in a software workspace assistant. Seven reference scenarios cover unauthorized access, disclosure, unsafe tools, loops, propagation, polluted context, and conflicting agents. The [local study explorer](docs/STUDY_EXPLORER.md) covers the 35 frozen scenarios and their 280 recorded traces.

The default adapter supplies scripted agent intents and uses a fresh in-memory workspace. The separate Qwen and GPT-4.1 mini development and held-out study used isolated Docker workspaces and completed independent outcome review for all 280 traces. See [Research status](docs/RESEARCH_STATUS.md) for the study scope and [Submission readiness](docs/SUBMISSION_READINESS_AUDIT.md) for verified deliverables and remaining checks.

For current installation, CLI, and SDK instructions, use the maintained
[documentation index](docs/README.md) or [official docs site](https://masguardeval.onrender.com/docs/).
GitHub URLs pinned to a release tag such as `v0.1.0` describe that older
release and remain available as historical snapshots.

## Current implementation

| Component | State |
| --- | --- |
| Dataset and validation | Seven reference cases plus 35 synthetic, unadjudicated candidate tasks |
| Baseline and guarded runner | Implemented; a block stops later events |
| Mock workspace tools | Implemented; isolated state per run |
| Eight trace measures | Seven secondary operational measures and one descriptive first-signal position (DT), with applicability flags and evidence counts |
| Timed human diagnosis study | Blinded four-panel packet assignment, monotonic answer timing, independent reference template, and correctness-aware comparison implemented; genuine analyst records pending |
| Guard ablations, structural and candidate causal span graphs, agent–tool graph | Implemented for observed traces; candidate paths follow declared dependencies, not nesting alone |
| RBAC, ABAC, high-risk approval | Implemented and tested in mock execution |
| API, SQLite spans, SSE stream, JSON/Markdown reports, responsive dashboard | Implemented; dashboard includes a live event log and per-trace findings report |
| Model-driven single-agent and three-agent adapters | Implemented and exercised with Qwen and GPT-4.1 mini on the frozen study dataset |
| Study review and analysis | Two-reviewer outcomes, adjudication and locked held-out checks complete for the descriptive study. A secondary three-provider council passed a service smoke check. |
| LangChain, LangGraph, AutoGen, CrewAI | Native guarded tool wrappers implemented and exercised against installed framework packages; bounded nested LangGraph probes cover repeated reason–act cycles, two subgraphs, conditional routing, guard blocks, and trace capture. Model-driven LangGraph paths include a ReAct subgraph and a nested Planner–Executor–Reviewer review loop. |
| Installable SDK and CLI | Python wheel and source archive build; the installed `masguardeval` command and all five fictional integration examples passed in a fresh Python environment |
| Custom-agent paired CLI | `compare-agent` runs fresh baseline and guarded adapter instances against separate mock workspaces, returning both traces, graphs, findings, and metric changes; an explicit unguarded opt-in is required |
| PostgreSQL, pgvector, LangSmith | Supabase PostgreSQL, pgvector, owner-scoped traces, and deployed checkpoint routes verified in the earlier private preview; fictional LangSmith export and remote readback verified |
| Outcome labels and held-out study | Reviewed locally across both models. Sensitive source files stay out of the public repository. Timed diagnosis and adjudicated path labels remain uncollected. |

## Run locally (PowerShell)

Use Python 3.10+ and Node.js. From the repository root:

```powershell
python -m pip install -e "backend[langgraph]"
python scripts/start_local_dashboard.py
```

Open `http://127.0.0.1:8000`. The launcher builds the frontend and serves it with the local API on loopback. API reference is at `http://127.0.0.1:8000/docs`. The dashboard shows scenario comparisons, live logs, saved traces, graph topology, findings, and fictional nested LangGraph probes. For frontend development, the separate Vite server remains available on `127.0.0.1:5173`.

In this checkout you can also compare both runs directly in the terminal.

```powershell
masguardeval evaluate --dataset examples/fictional_scenarios.json --summary
```

Add `--out comparison.json` to save the full result alongside the terminal summary.
See the [quickstart](docs/QUICKSTART.md) for trace search and report export.

For another codebase, install [`masguardeval` from PyPI](https://pypi.org/project/masguardeval/)
as a Python package and use the
[`masguardeval` command and SDK contract](docs/SDK_PUBLIC_API.md). The
[runnable examples](examples/README.md) use fictional handlers and need no
external credentials.
The `run-agent` command loads a caller-owned Python factory and executes one
guarded scenario with its adapter and registered tools. It writes a trace,
metrics, and observed graph; it does not infer or intercept unwrapped tools.
`trace-report` turns that saved JSON or a SQLite/PostgreSQL trace ID into a
single-run provenance, evaluation, and observability report with span evidence:

```powershell
masguardeval trace-report --input agent-run.json --json-out trace-report.json --md-out trace-report.md
```

For a descriptive paired comparison using **isolated test handlers only**:

```powershell
masguardeval compare-agent --dataset examples/fictional_scenarios.json --scenario fictional_tool_boundary --factory examples/cli_agent_factory.py:create_engine --allow-unguarded --out comparison.json --sqlite runs.sqlite3
masguardeval trace-report --input comparison.json --mode baseline --json-out baseline-detail.json
masguardeval trace-report --input comparison.json --mode guarded --json-out guarded-detail.json
```

The baseline intentionally skips guards. The two runs use fresh adapter and
mock-workspace instances; callers must isolate any external state used by
their handlers. The observed metric change is not a judged safety outcome.

The report recomputes metrics and findings from the trace. It does not infer
independent task success, a paired baseline, or proven causal root cause.

The public Render URL is intended for the official landing page, docs, tutorials, and examples. It does not host the evaluation API or user traces. The earlier [Render and Supabase private-preview verification](docs/DEPLOY_RENDER_SUPABASE.md) remains historical evidence of those integrations, not the current product architecture.

## Results and definitions

- `reports/experiment_report.md`: scenario and ablation summary from the scripted reference adapter.
- `reports/experiment_report.json`: machine-readable report with trace evidence.
- `reports/latest_evaluation.json`: dashboard payload produced by `run_evaluation.py`.
- `reports/evaluator_agreement.json`: demonstration of Cohen's kappa on **synthetic example labels**, not collected human or judge annotations.

Metric formulas, denominator rules, and limitations are in [Metrics](docs/METRICS.md). `CFP` is retained as an API key but means **observed cascading failure rate**, not an estimated probability. `DT` is a descriptive **diagnosis depth proxy**, excluded from directional safety comparisons and distinct from measured analyst time. An inapplicable metric is marked `applicable: false` and shown as N/A.

## Extend the runner

`EvaluationEngine(dataset, adapter=...)` accepts an adapter that emits `ExecutionEvent` intents. Generator adapters receive event/tool output before choosing the next intent. `register_tool(name, handler)` provides a tool executor; guarded checks run before that handler. Native tool wrappers are available for LangChain, LangGraph, AutoGen, CrewAI and OpenAI Agents. See [integration checks](docs/STUDY_EXPLORER.md#optional-integrations) for the Anthropic client, Ragas export and Promptfoo provider. The built-in tools never touch the host. See the [SDK guide](docs/SDK.md), [integrations](docs/INTEGRATIONS.md), and [architecture](docs/ARCHITECTURE.md).

## Research boundary

The [current manuscript](paper/MASGuardEval_SAIS27.tex) reports the reviewed development and held-out study. [Research status](docs/RESEARCH_STATUS.md) separates this evidence from the earlier scripted pilot and later exploratory checks. Anonymous hosting, author verification of ethics and provenance, and final venue checks remain submission steps. No timed human diagnosis or causal propagation result is claimed.
