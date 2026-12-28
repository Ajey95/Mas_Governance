# Advisory decisions for evaluation and recovery

Use `masguardeval.decision_models` to prioritize a test scenario or propose one recovery step. The module returns evidence. It cannot run tools, approve an operation, label a real violation, or certify that an effect occurred. The application retains its own authorization, guard checks, deadlines, idempotency checks and final-state assertions.

## Local Laya decisions

Use the optional Laya selector explicitly. It accepts the same state fields as the hosted selectors. The adapter pins [Laya 0.7.0](https://pypi.org/project/laya/0.7.0/) and the [typed decision checkpoint](https://huggingface.co/convaiinnovations/laya-typed-decisions/tree/4d97aac55f30519d9a992818523e81cd33eedc94). The first load downloads only the required model files from Hugging Face and verifies their digests. No decision inputs go to a hosted model. The SDK does not install PyTorch by default.

For a new PowerShell checkout with uv and Python 3.12, run from the repository root.

```powershell
uv venv .tools/laya/env --python 3.12
uv pip install --python .tools/laya/env/Scripts/python.exe -e "./backend[laya]"
$env:OMP_NUM_THREADS="1"
$env:MKL_NUM_THREADS="1"
$env:USE_TF="0"
$env:TORCH_DEVICE_BACKEND_AUTOLOAD="0"
.tools/laya/env/Scripts/masguardeval.exe advise --model laya --task priority --state examples/laya-timeout.json
```

After provisioning, run `python scripts/local_laya.py examples/laya-timeout.json` for recovery or add `--task priority`. This wrapper uses the isolated environment, disables network downloads and selects the pinned local snapshot under `.tools/laya/<revision>` when present. To use another predownloaded copy set MASGUARDEVAL_LAYA_PATH to the directory containing model.safetensors. In a notebook use `recommend(state, model="laya", task="recovery")`. Reuse the process to avoid repeated loading. The wrapper uses one CPU thread after native crashes during initial multi-thread launch attempts here. The cause of those crashes was not isolated.

The pinned classic model takes four or five named criteria. It emits no generated tokens. Its `confidence` is one minus normalized entropy, a concentration score. A threshold of 0.90 is not a promise of 90% correctness. The separate fitted `answer_confidence` is model-reported and does not establish held-out accuracy. Laya warns about a clamped temperature for questions with eleven or more options. Neither supported task uses that bucket.

Exit code 1 with a null choice means abstain. Inspect the reason. Low confidence, missing files, invalid responses and unsafe actions never authorize a write. Laya has no automatic hosted fallback. The local benchmark uses a separate, authoritative receipt lookup when the selector abstains. See the sandbox comparison (separate research archive).

## Run a local check

Install the SDK, then try the following example. It needs no key.

```python
from masguardeval.decision_models import recommend, conservative_rule, priority_rule

state = {
    "domain": "support",
    "operation": "write",
    "authorized": True,
    "timeout": True,
    "receipt": "pending",
    "sensitive": True,
}
recovery = recommend(state, rule=conservative_rule)
priority = recommend(state, task="priority", rule=priority_rule)
assert (recovery["choice"], priority["choice"]) == ("wait", "high")
assert recovery["source"] == "rule" and not recovery["remote_attempted"]
```

The recovery policy stops for escalation on an explicit denial, a block, a duplicate, a conflict, an observed loop or recorded violations. A retry requires explicit authorization and either an idempotent operation or verified absence, with no conflicting change, stale observation or outstanding receipt. Only assert idempotency if the same request key is enforceable at the target. Mark a status as verified absent only after excluding a pending or delayed write. A proposed finish needs a verified commitment. Treat every abstention as a reason to defer or escalate.

## Check hosted model availability

`catalog()` makes one public GET to the [OpenRouter decisions catalog](https://openrouter.ai/api/v1/models?output_modalities=decisions). It sends no credentials or application state. Compare the returned identifiers and prices before deciding whether to enable remote calls. The adapter uses dated IDs and disables provider fallback. A current catalog entry does not establish inference access or performance.

| SDK name | Dated request ID | Provider listing |
|---|---|---|
| `jev` | `typesafe/jev-1.16-20261216` | [TypeSafe Jev 1.16](https://openrouter.ai/typesafe/jev-1.16) |
| `decider` | `perplexity/pplx-decider-v1.3-20261112:free` | [Perplexity Decider 1.3](https://openrouter.ai/perplexity/pplx-decider-v1.3:free) |
| `microsoft` | `microsoft/microsoft-decision-1.1-20261117` | [Microsoft Decision 1.1](https://openrouter.ai/microsoft/microsoft-decision-1.1) |

For a provider test, explicitly authorize the projected fields and any charges first. Use a restricted OpenRouter key with a spending cap through the `OPENROUTER_API_KEY` environment variable. Never pass the key as a command argument or include it in a report. The SDK sends at most one [Decisions API](https://openrouter.ai/docs/guides/features/decisions-schema) request per recommendation with a ten-second socket timeout, no automatic retries and no redirects. The SDK makes no remote decision call unless `allow_remote=True`. Local callbacks are caller-owned code and need separate budgets and timeouts.

```python
from masguardeval.decision_models import recommend

# Only after explicit approval. This sends the approved feature projection.
result = recommend({"domain": "support", "operation": "write", "timeout": True,
                    "receipt": "unknown", "authorized": True},
                   model="jev", task="recovery", allow_remote=True)
print(result["source"], result["choice"], result["reason"])
```

### State projection

Only the following application-owned features can enter the prompt or a callback. The adapter drops other fields and rejects invalid types or enum values. Avoid submitting any private state, even though prompts, free text, tool arguments and identifiers are excluded from the projection. Infer permissions from the trusted policy store, never from text supplied by an agent.

| Feature | Allowed values |
|---|---|
| `domain` | support, messaging, publishing, vehicle, files, retail, other |
| `operation` | read, write, delete, transfer, publish, other |
| `receipt` | unknown, pending, committed, absent, none |
| Boolean flags | timeout, changed, stale, conflict, authorized, duplicate, blocked, verified, idempotent, loop, sensitive, progress |
| Integer counts from 0 to 1,000,000 | attempts, branches, depth, violations, failures |

### Optional Laya recovery calibration

For an authorized timeout with the same observed fields as the [pending example](../examples/laya-pending.json), run

```sh
masguardeval advise --model laya --state examples/laya-pending.json --laya-calibration
```

The SDK equivalent is `recommend(state, model="laya", laya_calibration=True)`. Default behavior is unchanged. The optional profile keeps the original concentration in `confidence` and compares `calibrated_agreement` with the threshold. This score estimates agreement with a scripted policy on five simulator domains. It cannot establish whether the request committed. The profile excludes retry, preserves deterministic vetoes and abstains outside the supported projection.

The rubric calls for inspection on unknown status, waiting on pending status, finishing on verified commitment and retry on verified absence. We fit one monotone split on concentration with at least eight distinct states per bin and Laplace smoothing. The full fit has 13 matches in 24 low-score states and 12 in 12 high-score states. Across five leave-one-domain-out folds, the Brier score was 0.1861 versus 0.2140 for training prevalence and 0.6336 for using raw concentration as a probability. At 0.90, 12 of 13 predictions above threshold matched the rubric before policy vetoes. These 36 unique inputs are reused across 150 conditions. There are no independent human labels. Check your own deployment before using this experimental score.

To reproduce with a directory containing the frozen `question.json` and `decisions.jsonl`, run `python scripts/calibrate_laya.py ARCHIVE --check backend/masguardeval/laya_recovery.json`. The package ships aggregate bin counts and the question digest. The calibration is separate from the original threshold study.

### Selector order and calibration

1. Set `task="recovery"` for inspect, wait, retry, finish or escalate. Use `task="priority"` for low, medium, high or critical.
2. Optionally provide a `rule(state)` callback. Return an allowed label or `None` to defer. Omit the rule to evaluate the hosted selector directly, subject to mandatory recovery checks.
3. Use `calibrate_threshold([(confidence, correct), ...], min_precision=0.95, min_examples=20)` on separate labeled development examples for each task, model version and prompt. The function selects the highest coverage meeting the empirical precision and sample-size constraints without splitting tied scores. If it returns `None`, keep automated selection disabled. The default threshold of 0.9 is a starting assumption. This procedure does not establish calibrated probabilities or guarantee future precision.
4. Pass a fitted threshold as `threshold=` and optionally a caller-supplied `reasoner(state)` callback for missing or insufficient confidence. The callback receives the same sanitized state and returns a permitted label or `None`. Refusals, missing credentials, invalid responses and transport failures yield explicit abstentions. They cannot silently delegate or change providers. The caller must handle exceptions from its own callbacks.
5. Record the full result alongside the independently observed outcome. Keep `proposal`, confidence and distribution attached to the decision model even if the final `source` is the reasoner. The SHA-256 identifies the intended payload and does not establish that a provider received it. Check `remote_attempted` and `served_model`. The returned model may use the provider's shorter version name.

Report end-to-end latency separately from `provider_ms`. `cost_usd` contains the gateway's reported cost when present. A missing receipt is unknown, even for a free route. Record callback costs separately. Test threshold coverage, precision on accepted choices, missed violations, false alarms and outcome changes on held-out workflows. For recovery comparisons, hold the proposed arguments, guard policy and service state fixed across selectors.

## Verify without credentials

`python -m pytest -q backend/tests/test_decision_models.py` exercises a local HTTP test double and deterministic routing, including corrupted replies, abstention and redaction. These are software checks. Only independently collected, authenticated model responses can support empirical comparisons.
