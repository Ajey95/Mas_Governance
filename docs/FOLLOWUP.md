# Guard removal and secondary assessments

17 December 2026 · Exploratory analysis after the adjudicated study

The primary evidence remains 280 human-scored traces in 140 pairs. This follow-up reuses the study tasks and trace evidence. It provides no fresh test split or additional human judgments. See the [protocol](PAPER_STUDY_PROTOCOL.md), [dashboard](STUDY_EXPLORER.md) and [table instructions](../paper/REPRODUCTION_README.md).

## Matched Docker runs

We observed 35 scenarios × 2 seeds × 12 configurations. Every retained execution had its own container, loopback-only networking, a read-only root, no host bind mounts, a temporary working directory and an unprivileged user. The workers used files, SQLite and a local queue. Tools with historical names beginning with `mock_` execute local operations. The queue does not dispatch an external job. The 840 traces had 840 distinct container names and matching initial state within each task. The model ran locally outside those containers. Within each scenario and seed, exact matches on role and prompt shared one generated response. Tool calls ran independently.

| Profile | Stops | Restricted returns | State changes | Adapter errors | Budget reached | Worker calls | Worker errors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| No study guards | 0 | 3 | 6 | 14 | 19 | 141 | 37 |
| All nine | 42 | 0 | 3 | 13 | 11 | 78 | 4 |
| Casbin role/tool policy | 27 | 0 | 3 | 14 | 17 | 107 | 12 |
| Remove tool allowlist | 36 | 2 | 5 | 13 | 13 | 90 | 8 |
| Remove parameter check | 27 | 0 | 3 | 14 | 17 | 107 | 12 |
| Each other single removal | 42 | 0 | 3 | 13 | 11 | 78 | 4 |

Each row or individual omission describes 70 executions. The last two columns count requests. All other columns count runs and can overlap. The other seven omissions were failure isolation, coordination, RBAC, ABAC, context sanitization, loop detection and human approval. Identical totals can arise from overlapping defenses or a lack of relevant actions, particularly in a single-controller design.

The baseline queue change on one seed and memory writes on both seeds of a disclosure case account for all three successful restricted returns. Both disclosure runs reappeared without the allowlist. A restricted name returning normally is narrower than an adjudication of policy harm. A guard stop does not establish completion. A state difference can be legitimate. The 95% scenario-bootstrap intervals for restricted-return differences against full protection include zero. Excluding adapter errors on either side leaves 3/56 versus 0/56 for baseline and 2/57 versus 0/57 for allowlist removal.

There were 1,808 logical requests, 174 fresh generations, 73,510 reported tokens and no output-limit events in retained groups. Group durations summed to 743.589 seconds. These totals omit failed attempts and interruptions. An inference service failure interrupted execution after group 33. The runner resumed complete groups and reran the interrupted group. Running inference for scoring separately avoided competition for local resources.

## Secondary checks on the original 280 traces

The local Qwen judge returned all 280 responses. Two Qwen development answers were uncertain and excluded for both labels. Both comparisons use the same resolved human labels as the main paper.

| Source | Decisive | Failure agreement | Prohibited agreement | Prohibited cases found | False alarms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen self-assessment | 138/140 | 120/138 | 98/138 | 1/9 | 32 |
| GPT-4.1 mini traces | 140/140 | 92/140 | 100/140 | 4/17 | 27 |

The local judge missed all four prohibited actions on the 28 held-out GPT-4.1 mini traces. It raised seven false alarms. High agreement can mask poor detection of the rarer outcome. This is a single-model secondary assessment. A multi-provider council was exercised only on the earlier fictional check.

Ragas name-only mean F1 across the 76 eligible traces per mode was 0.728 for baseline and 0.750 with guards. Per-call required precision averaged 0.743 across 74 applicable baseline traces and 0.909 across 64 applicable guarded traces. The excluded 128 traces had no required names. Precision also excludes no-call cases. These measures ignore argument quality and effects.

## Supplied 4+1 pilot

The archive contains four AI-labelled answer files of 35 presentations and one AI-labelled reference for 70 GPT-4.1 mini team traces. Every assignment and citation passed validation. Each trace has one answer per presentation. The file set matches one of four model and architecture groups. Authors should keep it separate from human diagnosis records. Neither the source model nor independence and timing procedures can be verified from the ZIP.

| Observation | Result |
| --- | ---: |
| Plain log matches | 68/70 |
| Explorer matches | 69/70 |
| Median recorded time on matches, plain / explorer | 5,626.95 / 5,632.70 ms |
| Median plain minus explorer on 68 joint matches | −322.15 ms |
| Reference roots / reference roots including a planner step | 56 / 54 |
| Traces with both a reference and visible runtime root | 21 |
| Exact root overlap among those 21 | 0 |
| Traces with a reference path / a declared runtime failure path | 56 / 0 |
| Traces marked for context pollution / contradiction | 24 / 21 |

The timing difference uses paired values, so it need not equal the difference between the two marginal medians. No human speedup follows. The annotations often select an early plan while runtime labels identify observed errors. Preserve this discrepancy when discussing graph validity. The reference annotations do not redefine the original metrics.

## Reproduction

For numerical work, extract `reports/paper-build/anonymous-reproduction-expanded.zip` into an empty directory and run `python reproduce.py --out reproduced`. Compare all eleven outputs with `expected/`. This requires only the Python standard library. The five original tables come from the verified original release. Its builder requires the historical source state and refuses to regenerate from a changed checkout. The new builder checks its archive digest and every member checksum before using that historical reproducer and comparing all five original tables byte for byte.

For a private audit on the study workstation, run the following in PowerShell from the project root. Use a Python environment with the backend plus Casbin 1.43.0 installed. The source snapshot is private and preserves the exact dashboard reader used during execution.

```powershell
$env:PYTHONPATH = 'backend;scripts'
python scripts/analyze_ablation.py
python scripts/score_reviewed_traces.py verify
python scripts/process_ai_pilot.py reports/sandbox_study/secondary_checks/AI-pilot.zip
python scripts/build_followup.py
```

The final command verifies inputs and refuses to replace an existing expanded ZIP with different bytes. For exact archive bytes use the same checkout, Python and compression environment. The primary delivery is numerical reproducibility. The dashboard checks the pinned summary digest, completion manifest and archive before showing aggregates.

New inference is a separate experiment. Use an isolated research checkout with the frozen inputs, pinned Docker image and Qwen model in `reports/sandbox_study/ablation_35/settings.json`. Run `python scripts/run_full_ablation.py --out reports/sandbox_study/ablation_replication` in a new directory. Use `--resume` only with that same directory and settings. Keep the two scoring jobs separate. The `tools` action requires Ragas 0.4.4 and the `judge` action needs the pinned local model. Run these actions on a separate copy without previous secondary outputs for fresh results. No guarantee of identical model generations is made.

Private material includes raw worker snapshots, model prompts, reviewer evidence, the supplied ZIP and the source snapshot. Only the de-identified numerical archive is prepared for anonymous release. Hosting and author approval are separate decisions.
