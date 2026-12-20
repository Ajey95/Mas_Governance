# Model usage and estimated cost

Open **Runs → Saved runs** and choose a run. **Model usage** shows the token counts for the whole trace and the estimated API spend. Select a model event in **Events** or **Agent graph** to inspect its own usage and estimate. Export the trace to retain these fields. Historical traces can display the available token total even when the breakdown is missing.

## Read the counts

| Field | Meaning |
| --- | --- |
| Input tokens | All reported prompt tokens, including input read from or written to cache. |
| Cached input | The subset served from a provider cache. A reported zero means the provider recorded no cache read. Unavailable means the provider or the archived trace lacks the field. |
| Output tokens | Provider-reported generated tokens, including separately reported reasoning tokens where applicable. |
| Cache writes | A separate input subset when the provider reports it. |
| Total tokens | The published total when available, or the sum of known input and output counts. |

The app records usage on model events. Tool events, handoffs and guard checks do not add a second charge for the same model call. When a provider returns a billed output that is truncated or cannot be parsed, the built-in workspace adapter keeps its usage on the failure event. A transport failure with no usage payload remains unknown.

## Interpret the estimate

The built-in price card applies to direct, standard-tier **GPT-4.1 mini (2025-04-14)** text requests. Rates verified 18 December 2026 are **$0.40** per million uncached input tokens, **$0.10** per million cached input tokens and **$1.60** per million output tokens. Input tokens served from cache receive only the cached input rate. Each priced step stores its rate snapshot and USD estimate as a decimal string. [OpenAI model pricing](https://developers.openai.com/api/docs/models/gpt-4.1-mini)

The run estimate sums the priced model events. If a step lacks a rate or a required breakdown, the dashboard labels any subtotal as a partial estimate. Local Ollama calls report input and output but leave cached input and compute cost unavailable. Other built-in clients retain their reported token counts where available. Estimates cover model token charges. Invoices, credits, contract discounts, taxes, tool fees and local hardware or electricity are outside that estimate.

## Reproduce the live check

Use a checkout with the `live` extra and a working OpenAI API credential. The script prompts privately for the credential. Single-agent verification makes one model call per run. Use `--team --repeats 1` to verify the sum across separate Planner and Executor calls. The example uses a synthetic task and invokes no tools.

```powershell
python scripts/verify_model_cost.py openai --db reports/cost-check.sqlite3 --out reports/cost-check-openai.json --repeats 4
python scripts/verify_model_cost.py ollama --db reports/cost-check.sqlite3 --out reports/cost-check-local.json --repeats 1
python scripts/start_local_dashboard.py --trace-db reports/cost-check.sqlite3
```

The OpenAI verification uses an identical prefix long enough for prompt caching. Cache reads depend on the provider and can be zero. The script reconciles the step amount, stored run estimate and published rates for each actual response. The Ollama check expects reported input and output counts and an unavailable provider cost. [OpenAI prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching) · [Ollama chat usage](https://docs.ollama.com/api/chat)
