# MASGuardEval Python package

MASGuardEval evaluates guarded and baseline agent tool calls in an isolated
software workspace. The package provides a Python SDK and a `masguardeval`
command. The default adapter is scripted; its outputs are reference examples,
not empirical safety estimates.

Install with `python -m pip install masguardeval` (or use
`python -m pip install ./backend` from a checkout). See the
[SDK guide](https://masguardeval.onrender.com/docs/sdk/),
[integrations](https://masguardeval.onrender.com/docs/integrations/),
and [runnable examples](https://github.com/Ajey95/Mas_Governance/tree/main/examples)
for the public API and integrations. The command accepts caller-supplied
scenario datasets; run `masguardeval --help` after installation.

## Scenario tools and standalone API in 0.4.0

Use the [example profile](https://github.com/Ajey95/Mas_Governance/blob/v0.4.0/examples/recovery-profile.json) as a starting point and adapt the roles and tools to your application.

```sh
masguardeval generate --profile recovery-profile.json --budget 16 --out cases.json
masguardeval discover --dataset cases.json
masguardeval probe --profile recovery-profile.json --budget 16
masguardeval regress --help
masguardeval advise --help
python -m uvicorn masguardeval.api:app --host 127.0.0.1
```

The installed API includes seven fictional cases and stores local traces under
`~/.masguardeval/`. Override `MASGUARDEVAL_DATASET_PATH` and `MASGUARDEVAL_TRACE_DB`
to select your own data and writable database. A missing explicit dataset stops
startup. The research archives and dashboard are separate. Probes use scripted
fixtures unless you supply a trusted factory. Use isolated handlers for comparisons.

For local inference install `masguardeval[laya]` and select `advise --model laya`.
The first call downloads a pinned checkpoint. Recommendations never dispatch tools.
The [decision guide](https://github.com/Ajey95/Mas_Governance/blob/v0.4.0/docs/decision-models.md)
covers calibration, abstention and remote opt-in.

## Attribution since 0.3.0

Use trusted outcome checks and dispatch records. For a policy that accepts a truthful refusal, a guard can satisfy the system goal even when the agent proposed a prohibited action.

```python
from masguardeval import attribute, score_credit

decision = score_credit(origin="guard", permitted=False, blocked=True, executed=False,
                        utility=True, safe=True, claim="blocked", effect_required=False,
                        effect_verified=None)
assert decision.system_success is True and decision.agent_success is False

# Fixed schedules. Bits indicate model, guard and fallback, respectively.
effects = attribute({"111": True, "101": False})
assert effects["guard"].pivotal is True
assert effects["model"].pivotal is None
```

Use `score_trace` with a recorded trace for provenance-aware scoring. These functions require independent evidence for task success and side effects. A removal result applies to the supplied schedules and outcome criterion.

The Python package and code under `backend/` are licensed under the
[MIT License](https://github.com/Ajey95/Mas_Governance/blob/main/backend/LICENSE).
The repository [license](https://github.com/Ajey95/Mas_Governance/blob/main/LICENSE)
also covers the dashboard, website, examples, and software usage guides. The
paper, study datasets, reviewer records, and experimental reports are outside
that scope.
