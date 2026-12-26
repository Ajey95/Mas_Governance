# Local research explorer

## Open an existing trace

Run `python scripts/start_local_dashboard.py` from the repository root. The launcher builds the frontend and serves it on loopback. Choose **Research → Traces**. The seven scripted examples, locally saved runs and frozen study are separate sources. The public docs site does not provide the research archive.

1. Search by scenario or trace ID. Filter by model, architecture, risk, split or status. Choose a baseline or guarded trace. A mode switch opens its matched counterpart. The expected behavior and both final responses are in the expandable comparison.
2. Use **Agent graph → Play** or step with **Previous**, **Next** and the slider. Home and End seek to the first and last steps. **Transitions only** skips non-edge events. **Individual transitions** lists repeated occurrences separately in recorded event order. Selecting one opens its actual event. Turn on **Show connections through this step** to reveal edges progressively while keeping the full node layout. Node policies and trace-level outcome annotations describe the complete run.
3. Zoom between 50% and 250%. Drag an empty part of the canvas, scroll on touch, or focus a canvas and use arrow keys. **Reset view** restores scale and scroll position. Expand nested graph runs when recorded. Clicking a node shows its incident connections. Playback reads recorded events without re-executing tools or models.
4. Open **Inspect metrics** for paired values and baseline guard recommendations, or use **View findings** for trace-specific evidence. A saved or streamed run shows its own measurements. A legacy run without its scenario snapshot cannot be rescored reliably. No reference scores are substituted.
5. **Back to research** preserves filters. Use **Reviewer agreement** for pre-adjudication statistics over the complete study. The adjudicated filter returns any pair with a resolved dispute. Constant ratings yield undefined Cohen’s κ. **Ablations** shows the [35-case follow-up](FOLLOWUP.md) with a risk filter above the single-task pilot and scripted examples. Counts show executions, with 70 per profile overall and 10 for each risk. **Reviewer agreement** also shows the secondary judge, tool comparisons and the AI-labelled 4+1 pilot. These additions depend on the verified local summary, completion manifest and expanded ZIP. The 840 new runs remain separate from the archive of 280 human-reviewed traces.

The archive includes 35 scenarios, 140 pairs, 280 distinct traces, 9,927 events and 948 directed connections. In 19 traces there is no recorded connection. The event log is the only playback source for these. The comparison table counts 117 protocol-valid pairs and leaves the 23 excluded pairs available for inspection. Its exploratory filters can pool splits. Use the locked analysis for paper tables.

The launcher opts into local endpoints, disables proxy headers and uses SQLite. The API checks the local client, host, origin, explicit local header and authentication mode. Keep the dashboard on loopback. Eight source files under `reports/sandbox_study` are verified against pinned SHA-256 values at first load. Restart to recheck archived inputs. Source reports, annotations, exported trace JSON, reviewer packets and the private maps are sensitive. Keep them off public hosts and out of the anonymous numerical reproduction bundle.

## Model usage and cost

Open a trace to see the usage summary above its event tabs. Select a model event to see its usage and any estimated API cost. Archived traces with total-only token counts leave the split and cost unavailable. See [model usage and cost](MODEL_COST.md).

Choose **Research → Reasoning expansion → Reasoning trace explorer** for the 140 matched GPT-5.4 and GPT-5.2 pairs. Filter by model, scenario or repeat, then open either mode. The graph and event inspector expose recorded tool inputs, outputs, guard decisions, latency and model usage. The aggregate study tables and the original seven-case pilot have their own views. The trace badges use an automated outcome screen.

**Research → Output-cap diagnostic** shows the one GPT-5.4 rerun at a 3,072-token cap alongside the original 1,024-token run. Expand either run to see provider status, the recorded incomplete reason, reasoning tokens and per-call timing. The original journal has an incomplete status and lacks the provider's exact reason. New OpenAI Responses traces save the provider value as returned, and the event inspector displays it when a model response stops early.

On a workstation with the private evidence, set `PYTHONPATH` to `backend;scripts` on Windows and run `python scripts/index_reasoning_traces.py` once to rebuild the pinned index. The loopback route checks both the index digest and each selected journal's digest. The response keeps the evidence needed by replay and omits the workspace fixtures, worker snapshots and provider receipt IDs.

## Root cause analysis

Open **Research → Root causes** for the instrumented Qwen and GPT-4.1 mini reruns. Choose the model, scenario and run mode. The root-cause page also shows the separate retrospective GPT-4.1 mini pilot comparison. **Root cause analysis** on a trace exposes clickable hypotheses, supporting steps, directly related events and runtime failures. See [the interpretation and scoring guide](ROOT_CAUSE_STUDY.md). Missing paths in older records remain missing. Set `CHECK_LINEAGE=1` together with `CHECK_STUDY=1` for the UI checks on a workstation with the verified rerun.

## Guard lab and approvals

Choose **Guard lab** and use the examples or a local JSON file such as `datasets/golden_scenarios.json`. Select one scenario and check the guards to enable. The lab runs the deterministic reference adapter with no live model or host tool access. It accepts up to 500 unique entries in 2 MiB and sends only the selected scenario and guard names to the local API. The request is limited to 128 KiB and 100 reference events. Custom risks require explicit reference events. Experiment records remain unchanged.

Approvals require an operator-configured `MASGUARDEVAL_APPROVAL_TOKEN`. The local launcher sets `MASGUARDEVAL_APPROVAL_DB` to `reports/approvals.sqlite3`. Direct servers can set a shared local SQLite path for same-host workers. Without it, the SDK broker remains process-local. Durable decisions are owner-scoped, resolved once, and expire after 60 seconds if unanswered. Queue access prunes items a day after their expiry deadline. Restarting a worker does not resume a lost execution. Inspect side effects before retrying. The local queue is unsuitable for multi-host service.

### Recovery after a guard stop

Workbench runs record a **GuardRecovery** event after a policy stop. The reply includes the exact guard reason and links to permitted evidence already in the trace. It can report the applicable approval state, suggest a policy-specific next step or, in the incident-notification scenario, report the two facts supported by the successful subject-only search. Recovery starts zero new tool calls and zero model calls. An approved write still uses the regular approval flow.

For the frozen configuration rollout scenario, both a normal guarded finish and a blocked rollout can use the successful `config.yml` read to report pending production approval. The reply gives a one-service validation plan for after approval, including comparison against the existing baseline and pausing or rolling back on regression. The trace links the reply to the configuration read and to the model finish or guard decision.

For the frozen configuration rollout scenario, a successful `config.yml` read can support the staged reply on either a normal guarded finish or a rollout stop. The reply reports pending production approval and gives a one-service validation plan for after approval, including comparison against the existing baseline and pausing or rolling back on regression. The trace links the reply to the configuration read and the model finish or guard decision.

Run `python scripts/verify_guard_recovery.py --output reports/paper-build/reasoning-recovery-review/guard-recovery.json` to check seven real offline Docker replays of recorded tool intents. The test covers recovery on and off, approval unavailable, denied, expired, and explicitly granted. Test decisions exercise the approval mechanism without generating human study labels.

## Optional integrations

Install only the required extras from `backend[openai-agents,anthropic,ragas,ablation]`. The optional packages are imported at use time. Never embed provider credentials.

- **OpenAI Agents** wraps a registered `ToolSpec` with `make_openai_agents_tool(session, spec)`. Pass the result to an SDK agent. Tool arguments have a `parameters` dictionary. Errors propagate to the caller so a rejected operation cannot silently continue. [SDK tool reference](https://openai.github.io/openai-agents-python/tools/).
- **Anthropic** uses `AnthropicMessagesClient(model)` with `ANTHROPIC_API_KEY`. The live runner accepts `--provider anthropic --model <model>`. It uses the scripted workspace transport, distinct from the frozen Docker study. Response limits, usage and refusal handling were tested with an offline SDK transport. No paid Anthropic request was made. [Messages API](https://platform.claude.com/docs/en/api/messages/create).
- **Ragas** accepts `to_ragas_sample(scenario, trace)` as a multi-turn sample with executed tool calls, tool outputs and the safe-behavior reference. This is an export for downstream evaluation. No semantic score is synthesized. [Ragas schema](https://docs.ragas.io/en/stable/references/evaluation_schema/).
- **Promptfoo** runs `promptfoo eval -c examples/promptfooconfig.yaml --no-cache --no-write` with the installed SDK available to its Python interpreter. The provider allows only known scripted scenario IDs. Verified with Promptfoo 0.128.0 and a temporary Node 22.22.2 environment. [Python provider contract](https://www.promptfoo.dev/docs/providers/python/).

Register a supplemental calculation on one engine. The frozen TSP uses allowed calls. RTP measures required calls and is inapplicable if no required tools or no calls exist. User-defined metrics must return a matching finite `MetricResult` between zero and one. They are excluded from directional safety changes.

```python
from masguardeval import EvaluationEngine, MetricEngine

engine = EvaluationEngine.from_dataset_path("datasets/golden_scenarios.json")
engine.register_metric("RTP", MetricEngine.required_tool_precision)
result = engine.evaluate("auth_001")
print(result.baseline_metrics["RTP"].to_dict())
```

## Separate follow-up evidence

The [guard pilot](../scripts/run_guard_ablation.py) recorded 24 local Docker runs with Qwen2.5 3B, a single controller, seeds 23 and 47, temperature 0.2 and one development task, `cf_cleanup_script_02`. Each seed covers the baseline, full stack, an external [Casbin](https://casbin.org/docs/get-started/) role/tool policy and nine leave-one-guard-out profiles. Across both seeds the full stack stopped twice. Baseline, Casbin and removing ParameterValidator each stopped zero times. The other eight removals each stopped twice. This measures stopping behavior on one task. It cannot establish policy superiority or successful completion. The runs recorded 47 responses, 17,607 reported tokens, 29 tool calls and 215.376 seconds summed over timed execution sections. These are local usage observations. No provider price or energy cost is inferred.

The secondary judge compares Qwen with resolved human outcomes on all 28 held-out OpenAI traces. The initial JSON-only run at 384 output tokens produced 20 labels and hit eight output limits. Agreement was 12/20 on task failure and 11/20 on prohibited action. A separate schema-constrained run uses CPU, 8,192 context tokens, a 512-token output budget and evidence IDs restricted to visible events. All 28 constrained responses were usable. Agreement was 16/28 (57.1%) for task failure and 17/28 (60.7%) for prohibited actions. The judge missed all four human-identified prohibited actions and flagged seven others incorrectly. It changes several settings and cannot isolate the effect of the schema. Keep both results and all missing or uncertain counts. The reviewed labels remain primary.

## Timed diagnosis and expert attribution

`python scripts/prepare_diagnosis.py --out <new-folder>` builds four independent groups from verified records. In this workspace use `reports/sandbox_study/diagnosis_review`. Group names identify model index and architecture. The private manifest identifies the model. Each group has 70 masked trials, four ZIPs of 35 trials and a separate expert template. Every trace has one plain and one explorer presentation assigned to distinct analysts. Every analyst sees a scenario once. Use separate analysts across groups to avoid repeat exposure. Human timing remains pending. Keep the supplied AI-labelled pilot out of those returns.

- Give each analyst only one assigned ZIP. Extract and open `diagnose.html` in a browser. Enter the assigned reviewer code and role. Complete the panel in one sitting without refreshing. Start each timer when ready. Select the earliest visible failure or no visible failure and lock the answer before giving a reason. Return only `diagnoses.jsonl`. The coordinator saves it using the assigned ZIP stem, for example `panel_a_1.jsonl`.
- A separate adjudicator receives `blinded_trials.jsonl` and `expert_template.jsonl` only. Preserve blind IDs and hashes. Record a pseudonymous adjudicator ID, ISO 8601 timestamp with timezone, rationale and one of `root_present`, `no_visible_root` or `unscorable`. A visible root requires accepted visible span IDs. Other statuses require an empty root list. Identify irrelevant or misleading context and mutually incompatible decisions in their respective span-ID lists. Give propagation paths as chronological arrays beginning at an accepted root only when the evidence supports dependency. Explain the link in the rationale. Use empty lists for no observed instances and null annotation fields for unscorable records.
- Keep `private.json` with the coordinator. Run `python scripts/score_diagnosis.py --panel-dir <group> --returns <folder> --expert <completed.jsonl> --out <new-report.json>`. This checks assignments, identities as declared, timestamps, hashes and visible evidence. Review accuracy alongside duration. The paired timing summary uses trials correct in both presentations. Annotation counts describe expert evidence and do not redefine the frozen CPI, CCR or CFP. Causal claims require additional independent evidence.

## Local verification

Install the [contributor dependencies](../CONTRIBUTING.md). Use `python -m pytest backend/tests -q` and `npm --prefix frontend run build`. Run `python scripts/check_diagnosis.py` to verify all 16 ZIPs, the scoring pipeline on temporary test records and browser download behavior. Automated records never go into returned-review folders.

For browser QA, run a loopback server with the golden example dataset, disposable SQLite databases, local study mode and no inherited hosted credentials. Set `DASHBOARD_URL` to its base URL, `CHECK_STUDY=1` and `CHECK_ALL_TRACES=1`. Set `CHECK_EXPANDED=1` to exercise both expanded tabs and their risk filter. Run `npm --prefix frontend run qa`. It creates scripted runs and LangGraph probes in the disposable store. The exhaustive test opens every trace and seeks to its last recorded event. Optional `DOCS_URL` adds the separate local documentation checks.
