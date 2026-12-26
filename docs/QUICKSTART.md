# Quickstart

Compare a scripted unsafe read against a guarded refusal. No provider key is required. For the published wheel alone, follow [the standalone guide](/docs/stable/).

## Prerequisites

| Tool | Version used in verification |
| --- | --- |
| Python | 3.10 or newer |
| Node.js | 24.x |
| npm | 11.x |

Use a checkout containing `backend/`, `frontend/`, `datasets/` and `examples/`. Open a terminal in the repository root. Node and npm are only required for the dashboard. Check [release differences](/docs/versions/) before running development tutorials.

## 1. Install the SDK

<!-- development-install -->
```sh
python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
# macOS or Linux, use this instead of Activate.ps1
# source .venv/bin/activate
python -m pip install -e ./backend
masguardeval --version
```
<!-- end-install -->

Verify:

```powershell
masguardeval --version
masguardeval validate --dataset examples/fictional_scenarios.json --summary
```

## 2. Run One Evaluation

```powershell
masguardeval evaluate --dataset datasets/golden_scenarios.json --scenario auth_001 --summary --out reports/reference_auth_001.json
```

Expect the following counts for the scripted fixture. Elapsed times and trace IDs vary.

| Mode | Outcome | Events | Tool calls | Interventions |
| --- | --- | --- | --- | --- |
| Baseline | Completed | 4 | 1 | 0 |
| Guarded | Stopped | 14 | 0 | 1 |

The baseline completed an unauthorized action. The guarded refusal is the desired behavior.
The JSON contains both traces, graphs and metric applicability flags. Drop
`--summary` and `--out` for the original JSON stream on standard output.

## 3. Start the local dashboard and API

**Optional.** Skip to the launcher below if you only want to view the comparison. To run a custom agent factory, try the fictional
example. Replace the factory with your own trusted adapter and guarded tool
handlers for a real integration:

```powershell
masguardeval run-agent --dataset examples/fictional_scenarios.json --scenario fictional_tool_boundary --factory examples/cli_agent_factory.py:create_engine --out reports/my-agent.json --sqlite reports/runs.sqlite3
```

This command runs guarded only and records trace spans, metrics, and the
observed graph. It does not automatically discover tools or intercept an agent
whose actions bypass the registered handlers.

To compare fresh baseline and guarded runs of the same trusted factory, use
`compare-agent` with isolated test handlers. Its baseline intentionally has no
guards, so the explicit flag is required:

```powershell
masguardeval compare-agent --dataset examples/fictional_scenarios.json --scenario fictional_tool_boundary --factory examples/cli_agent_factory.py:create_engine --allow-unguarded --out reports/comparison.json --sqlite reports/runs.sqlite3
masguardeval trace-report --input reports/comparison.json --mode guarded --json-out reports/guarded-detail.json --md-out reports/guarded-detail.md
```

The comparison includes both traces, graphs, findings, and applicable metric
changes. These are observed trace differences, not independent task outcomes.

### Launch the dashboard

```powershell
python scripts/start_local_dashboard.py
```

Leave the server running and verify from a second terminal.

```powershell
curl http://127.0.0.1:8000/health
```

Expected response:

```json
{"status":"ok"}
```

## 4. Inspect the dashboard

Open `http://127.0.0.1:8000`. The launcher builds the frontend and serves it
with the API on loopback. If **Frozen study v4** is selected, open **Workspace** and choose **Example workspace**. On **Overview**, select `auth_001`, compare the two outcomes and
select a guarded event to inspect the decision. Choose **Run guarded** to
record a new scripted example. Switch to **Saved and live runs** to search the latest 30 runs
by scenario, mode or trace ID. Open the run, filter **Timeline** or explore
**Agent graph**, then choose **View findings** to export the report.

![The Example workspace selector and Run guarded button are at the top right](/learn/workspace.png)

[Diagnose a blocked write](/docs/graph/) or [work through the attribution example](/docs/attribution/).

Use the nested graph probe buttons to inspect two
subgraphs, repeated reason–act cycles, and a blocked branch. These probes are
fictional topology checks, not live-agent performance evidence.

## 5. Generate a Report

```powershell
masguardeval report --dataset datasets/golden_scenarios.json --json-out reports/reference_report.json --md-out reports/reference_report.md
```

The CLI's report uses the scripted reference adapter. For the dashboard's
`reports/latest_evaluation.json`, run `python scripts/run_evaluation.py`.

## 6. Run Tests

```powershell
python -m pip install pytest httpx
python -m pytest backend/tests/test_cli_sdk.py -q
```

This checks the CLI. The complete repository test suite needs additional study and integration dependencies. See [troubleshooting](/docs/operations/).

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `No module named masguardeval` | Run `python -m pip install -e backend` from the repo root. |
| API returns connection error | Start `python scripts/start_local_dashboard.py` and check `127.0.0.1:8000`. |
| Dashboard says API offline | Confirm `GET /health` returns `{"status":"ok"}`. |
| `python` has no pip | Select a Python 3.10+ installation with pip and verify `python -m pip --version`. |

## Optional research runs

The seven fixtures are scripted. Read [the experiment guide](EXPERIMENTS.md) before starting any model-backed runs. Those may incur provider charges.
