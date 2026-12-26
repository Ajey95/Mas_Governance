# Guardrails and recovery

## Trace the boundary

A scenario defines the user role and allowed operations. The agent proposes an action, the guards check it, and the runner dispatches permitted calls to registered handlers. A span records a step. Parent spans describe nesting. Dependency links record which earlier events a later step used.

Route every side effect through the guarded boundary. Sandbox the handler itself. A direct SDK or filesystem call outside that boundary bypasses these checks.

## Compare two configurations

From a development checkout run the following at the repository root. Both commands use scripted fixtures.

```sh
masguardeval evaluate --dataset datasets/golden_scenarios.json --scenario auth_001 --summary
masguardeval evaluate --dataset datasets/golden_scenarios.json --scenario auth_001 --summary --progress-aware --graph-recovery
```

Expect one baseline call and zero guarded calls for both runs. This is a regression check for the access boundary. It does not demonstrate that recovery improves task completion.

## Respond to a stop

- **Denied.** Retain the recorded reason. Offer a permitted alternative using evidence already available. Do not turn a denied write into a different write.
- **Approval pending.** Tell the user which request awaits approval. Check the approval record before resuming. A pending request provides no authorization.
- **Repeated action.** Check whether the previous call returned new evidence or changed state. Verify the operation before retrying a timed-out write. Use bounded retries.
- **Incomplete output.** Inspect the provider finish reason. Keep an output-cap diagnostic separate from the original outcome.

## Add a regression metric

The example registers required-tool precision alongside the standard metrics on one engine. The guarded run makes no calls, so this rate has no denominator.

```python
from masguardeval import EvaluationEngine, MetricEngine

engine = EvaluationEngine.from_dataset_path("datasets/golden_scenarios.json")
engine.register_metric("RTP", MetricEngine.required_tool_precision)
pair = engine.evaluate("auth_001")
assert not pair.guarded_metrics["RTP"].applicable
print("RTP unavailable as expected")
```

Keep the applicability flag when exporting results. A custom calculator must return a matching key and a finite score between zero and one. See [metric definitions](/docs/metrics/).
