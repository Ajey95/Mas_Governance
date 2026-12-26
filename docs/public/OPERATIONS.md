# Deploy and troubleshoot

## Choose the surface

| Surface | Purpose | Access |
| --- | --- | --- |
| Public docs | Guides and reduced recorded traces | Static assets and allowlisted guides only |
| Local dashboard | Run examples and inspect stored evidence | Loopback, trusted operator |
| Telemetry stack | Correlate operations across services | Optional, local test stack |

The public image has no execution service. Never point a shared reverse proxy at the local workbench. A production evaluation service would need separate identity, authorization, isolation, retention rules and deployment review.

## Preview the public image

Run from the development source tree with Docker running. Port 10000 binds to this machine only.

```sh
docker build -t masguardeval-docs .
docker run --rm -p 127.0.0.1:10000:10000 masguardeval-docs
```

In a second shell request `http://127.0.0.1:10000/health`. Expect `surface` to be `official_site`. Verify `/docs/quickstart/` and `/docs/api/openapi.json` return 200. Expect 404 at `/runs`, `/dashboard` and `/openapi.json`. Stop the container with Ctrl+C. Keep the last verified image digest for rollback.

## Protect a local run

Use a fresh SQLite file for each test campaign. Close writers before copying a database. Preserve its journal and associated reports together, restrict access and test recovery on a copy. Inspect native spans and exports for prompts, tool arguments, responses and identifiers before sharing. Send only reviewed operational fields to the [telemetry stack](/docs/observability/).

## Troubleshooting

| Symptom | Check | Action |
| --- | --- | --- |
| No Run guarded button | Workspace says Frozen study v4 | Select Example workspace, then Overview |
| ImportError for score_trace | Inspect `python -m pip show masguardeval` | Install masguardeval 0.3.0 in the active environment |
| Command unavailable | Verify `python -m pip --version` and environment activation | Reinstall into the active interpreter and reopen the shell |
| Cannot find example files | Check for `datasets/golden_scenarios.json` | Execute from the checkout root or use [the standalone example](/docs/stable/) |
| No module named pytest | Runtime dependencies only | Install pytest and httpx as in [Quickstart](/docs/quickstart/) |
| Port 8000 occupied | Inspect the launcher output | Use `python scripts/start_local_dashboard.py --port 8001` and open that port |
| Empty archive | Local research data is unavailable | Switch to examples or use [the public replay](/docs/attribution/) |
| Saved runs missing | Check the selected trace store | Pass the same SQLite path to `--sqlite` and the launcher's `--trace-db` |
| No telemetry spans | Check opt-in flag, collector port and process environment | Issue a request after starting the collector, then locate the traceparent ID |
| Metric is N/A | Look at applicability and evidence | Check the denominator before comparing scores |
| Trace data unavailable | Check the public /traces.json response | Retry after restoring the reviewed static export |

## Report a problem

Use the feedback link on the affected guide. Include your version, operating system, failing command and a redacted error. Omit credentials, private traces and review packets.
