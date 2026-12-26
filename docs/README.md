# MASGuardEval documentation

Track a proposed action through policy checks, execution and the final response. Then test whether system success also supports credit for the agent.

## Choose your installation

- [Published 0.3.0](/docs/stable/) runs a standalone example with the wheel.
- [Development quickstart](QUICKSTART.md) runs the seven scripted fixtures and local dashboard from a checkout. Some research features require files that have not been released.
- [Interactive attribution tutorial](/docs/attribution/) works in the browser. Compare fixed schedules and inspect recorded AgentDojo calls without a model key.

## Find a workflow

| Need | Guide |
| --- | --- |
| Install and run | [Quickstart](QUICKSTART.md) |
| Integrate a custom adapter and tool handlers | [Python SDK](SDK.md) |
| Install the library and use its command | [Package and CLI contract](SDK_PUBLIC_API.md) |
| Run a caller-owned adapter from the CLI | [Python SDK: Run Your Agent](SDK.md#run-your-agent-from-the-cli) |
| Run external-codebase examples | [Runnable integrations](../examples/README.md) |
| Use LangChain, LangGraph, AutoGen, CrewAI, PostgreSQL, pgvector, or LangSmith | [Integrations](INTEGRATIONS.md) |
| Use HTTP endpoints and validate the machine-readable contract | [API](API.md) |
| Look up an installed command | [CLI reference](CLI_REFERENCE.md) |
| Replay a saved trace, compare runs or use Guard lab | [Local research explorer](STUDY_EXPLORER.md) |
| Interpret recorded dependencies and root hypotheses | [Root cause study](ROOT_CAUSE_STUDY.md) |
| Export traces, metrics and logs | [OpenTelemetry](OBSERVABILITY.md) |
| Inspect token usage and estimated API cost | [Model usage and cost](MODEL_COST.md) |
| Reproduce guard ablations and understand the validation pilot | [Research follow-up](FOLLOWUP.md) |
| Audit the evidence and prepare an anonymous submission | [Research status](RESEARCH_STATUS.md) |
| Understand formulas and caveats | [Metrics](METRICS.md) |
| Reproduce reference reports | [Experiments](EXPERIMENTS.md) |
| Understand the design | [Architecture](ARCHITECTURE.md) |
| Assess paper readiness | [Research status](RESEARCH_STATUS.md) |
| Run an independent study | [Paper study protocol](PAPER_STUDY_PROTOCOL.md) |
| Author the study task set | [Study authoring guide](STUDY_AUTHORING_GUIDE.md) |
| Collect offline, hash-bound task reviews | [Offline task review form](TASK_REVIEW_FORM.md) |
| Check novelty claims against nearby work | [Related-work audit](RELATED_WORK_AUDIT.md) |

The included synthetic annotation pairs demonstrate the agreement calculation only. See [research status](RESEARCH_STATUS.md) for independent data and validation required for a paper.
