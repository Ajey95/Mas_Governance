# Releases and migration

## Stable 0.4.0

[PyPI 0.4.0](https://pypi.org/project/masguardeval/0.4.0/) adds `discover`, `generate`, `probe`, `regress` and `advise`. The installed HTTP API includes seven fictional cases and defaults to `~/.masguardeval/runs.sqlite3`. Set `MASGUARDEVAL_DATASET_PATH` and `MASGUARDEVAL_TRACE_DB` for a custom dataset and store. A missing explicit dataset stops startup to avoid evaluating the wrong scenarios.

## Previous release 0.3.0

[PyPI 0.3.0](https://pypi.org/project/masguardeval/0.3.0/) ships the SDK and CLI. Work with a trusted factory using `run-agent`, compare isolated handlers using `compare-agent` and inspect saved evidence with `trace-report`. Datasets, local dashboard, example factories and research archives are separate. Use the [stable quickstart](/docs/stable/) to check your environment.

## From 0.2.2 to 0.3.0

Version 0.3.0 adds `score_credit`, `score_trace`, `attribute` and optional progress and graph recovery controls. Historical traces may lack decision receipts. Preserve unknown credit when selection evidence is missing. The release tag contains the matching examples and documentation even when the default branch lags.

## Move between environments

1. Keep the pinned wheel environment intact. Record the checkout revision with `git rev-parse HEAD` and record local changes separately.
2. In a fresh virtual environment in the checkout, install `python -m pip install -e ./backend`.
3. Verify the source and features before running the [attribution tutorial](/docs/attribution/).

```python
import masguardeval as sdk
print(sdk.__version__, sdk.__file__)
print("Attribution available", hasattr(sdk, "score_trace") and hasattr(sdk, "score_credit"))
```

Expect True with 0.3.0 and False with 0.2.2. Use separate trace stores for experiments. To return to stable, deactivate the development environment and activate the pinned one. Do not assume that saved results are comparable across scoring changes.
