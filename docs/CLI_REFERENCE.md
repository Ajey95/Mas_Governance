# Command reference

Use `masguardeval --help` to list commands and `masguardeval <command> --help` for all flags, defaults and required inputs. Commands run from the repository root unless you supply absolute file paths. The [CLI and SDK execution guide](SDK_PUBLIC_API.md) explains adapter loading and output formats.

## Evaluate and inspect

| Command | Example |
| --- | --- |
| Validate a dataset | `masguardeval validate --dataset examples/fictional_scenarios.json` |
| Run a scripted comparison | `masguardeval evaluate --dataset datasets/golden_scenarios.json --scenario auth_001 --summary` |
| Generate reference experiment tables | `masguardeval report --dataset datasets/golden_scenarios.json --json-out reports/reference.json --md-out reports/reference.md` |
| Run a guarded custom adapter | `masguardeval run-agent --dataset examples/fictional_scenarios.json --scenario fictional_tool_boundary --factory examples/cli_agent_factory.py:create_engine --out reports/agent.json` |
| Compare a custom adapter in isolated conditions | `masguardeval compare-agent --dataset examples/fictional_scenarios.json --scenario fictional_tool_boundary --factory examples/cli_agent_factory.py:create_engine --allow-unguarded --out reports/comparison.json` |
| Inspect one saved condition | `masguardeval trace-report --input reports/comparison.json --mode guarded` |
| Send a completed saved trace to your LangSmith account | `masguardeval export --help`. Review the trace before using the upload command. |

## Run a diagnosis study

| Command | Role in the workflow |
| --- | --- |
| `masguardeval diagnosis-packet --help` | Build masked trials and the coordinator's separate private trace map. |
| `masguardeval diagnosis-assign --help` | Build four counterbalanced reviewer panels. |
| `masguardeval diagnosis-review --help` | Run the interactive timing workflow for one masked panel. |
| `masguardeval diagnosis-reference-template --help` | Generate the expert's blank reference template. |
| `masguardeval diagnosis-analyze --help` | Combine the completed reviews with an independent reference. |

Follow the [review protocol](PAPER_STUDY_PROTOCOL.md) and the instructions included in the study packet. Keep masking maps and original reviewer data private. Use the [study explorer](STUDY_EXPLORER.md) to replay saved runs independently of the timing workflow.

## Common failures

- A factory could not load. Use `path/to/factory.py:function` and install its dependencies. Review factory code before executing it.
- The CLI declined an unguarded comparison. Use `--allow-unguarded` only with isolated handlers and fictional inputs.
- A trace report needs a mode. Specify `--mode baseline` or `--mode guarded` for a paired JSON file.
- A metric shows N/A. Inspect its applicability and the denominator in the [metric reference](METRICS.md).
