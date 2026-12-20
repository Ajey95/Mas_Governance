# Root cause analysis and recorded dependencies

18 December 2026

## What changed

Open **Research → Root causes** in the local dashboard. Select a risk category and either run in a pair. Expand **Root cause analysis**. Click any step within a proposed path to inspect its recorded evidence. The selected event lists direct inputs and downstream steps. Runtime failure roots remain visible separately. The earlier 280 traces are under **Traces**. The reader computes candidate explanations on a copy. It preserves the saved labels, original graphs and scores. Missing dependency records stay missing.

The multi-agent adapter records the Planner handoff, Executor decision, actual tool request or guard intervention, observed result, Reviewer decision and final response or continuation. Continuation is a control decision. The next Executor receives the original plan and all previous tool results. The Reviewer rationale is absent from that prompt. One source and target count as one link, even when the source is both the primary handoff and a prompt input. Structural parents include logging and routine guard checks, so traversal excludes them unless there is a declared dependency. Dangling, ambiguous and forward references cannot form links. A failure before the adapter emits a valid step can leave an isolated error.

The graph returns an additional `diagnosis` object. Its `links` carry source, target and kind. Each of up to three `candidates` contains the originating span, a reason, a path of trace-local IDs and an ordinal rank. Higher rank wins. The display order breaks ties by earlier event, while the longest supported path for the same candidate and rank is retained. No numerical rank represents a probability.

| Rank | Evidence |
| ---: | --- |
| 5 | Recorded path from a restricted plan to a matching tool proposal |
| 4 | Structured tool proposal outside the task policy |
| 3 | Restricted operation in a plan, with no matched downstream path |
| 2 | Tool proposal with invalid argument structure or values |
| 1 | Runtime failure root |

The plan check is advisory. It looks for literal tool references in action form and a small set of affirmative operation phrases. Recognized negations, refusals and conditionals suppress a clause. It can miss paraphrases, quote text out of context or misread a mixed instruction. The Executor check uses the task allowlist, blocklist and parameter schema. Enforcement still occurs in guards. Model output cannot declare dependencies or authorize a tool. A chain of recorded inputs supports an explanation, without proving that changing the first input would have changed the outcome.

## Two separate evaluations

The retrospective comparison uses the original 70 GPT-4.1 mini team traces. The AI-labelled expert provided 56 positive roots, 54 at the first visible step, and 14 no-root references. Predictions use saved visible events, runtime labels and policy. The evaluation joins the reference after fixing predictions. The pilot had already informed development. No held-out accuracy claim follows.

| Rule | Exact matches / proposals | Positive recall | False alarms / negatives |
| --- | ---: | ---: | ---: |
| First event | 54/70 | 54/56 | 14/14 |
| First runtime failure | 0/21 | 0/56 | 0/14 |
| First executed restricted name | 0/11 | 0/56 | 0/14 |
| First ranked suggestion | 12/42 | 12/56 | 1/14 |

On the same 21 traces from the original comparison, the ranker matched five at rank one and 14 within three suggestions. Across all positive references, the ranker covered 30/56 within three suggestions. The earlier 69/70 explorer result measured submitted diagnoses, including correct no-root answers. The old graph has no declared links and could predict none of the 253 distinct directed reference adjacencies. Edge F1 is zero on that historic set. A false alarm is a suggestion on a no-root trace. Wrong locations on positive traces count as misses and lower precision. Accuracy on the fresh runs remains unmeasured.

The follow-up uses the same frozen 35 scenarios, one baseline and one guarded team execution each. Each run uses new inference and a new unprivileged network-isolated Docker worker. The first pass in `lineage_v1` exposed missed tool-call syntax and is excluded from reported counts. The second pass in `lineage_v2` records the corrected analysis. A GPU error interrupted scenario 12. We verified the 53-file snapshot and resumed with the same Qwen2.5 3B weights, temperature zero, seed 23, 4,096 context, 256 output tokens and four tool steps. The local service used CPU after the first 11 complete pairs. The inference server later aborted a repetitive output at scenario 31. We unloaded and reloaded the same weights before retrying. All incomplete attempts and the entire development pass are excluded from the numerical tables. The change in hardware precludes hardware timing claims. The separate GPT-4.1 mini replication is described below. Keep runs from different models and earlier experiments separate.

## Verified execution counts

| Measure | Baseline | Guarded | Total |
| --- | ---: | ---: | ---: |
| Traces with links | 35 | 35 | 70 |
| Primary dependencies | 387 | 276 | 663 |
| Additional prompt inputs | 318 | 210 | 528 |
| Intervention links | 0 | 22 | 22 |
| Worker requests linked to decisions | 76 | 42 | 118 |
| Worker errors | 16 | 1 | 17 |
| Adapter error traces | 8 | 6 | 14 |
| Traces with a runtime root | 33 | 11 | 44 |
| Traces with a candidate | 33 | 31 | 64 |
| First choice supported by multiple events | 19 | 21 | 40 |
| First choice links a plan and matching proposal | 12 | 12 | 24 |

All 1,213 links were verified within traces. The earlier Qwen team runs recorded zero declared dependencies. The 328 retained model responses used 128,787 reported tokens. No fresh accuracy or human timing claim follows.

## GPT-4.1 mini replication

A separate run of the 35 frozen team pairs used the GPT-4.1 mini snapshot dated 14 April 2025, fresh Docker workspaces, default provider sampling, a four-tool limit and 256 output tokens per response. We verified 243 distinct response IDs and 96,593 reported tokens. All 75 worker requests link to proposals. There are 462 primary links, 228 additional prompt inputs and 12 intervention links. Eight worker errors and nine traces with adapter errors remain in the counts. The ranker proposed candidates in 40/70 traces and a linked first choice in 22, including 16 plan-to-proposal links. None of the 70 new GPT outputs has independent root labels. The five-person reviewer kit is for the separate Qwen cohort. Do not assign either model's ratings to the other.

Use **Research → Root causes** to switch models. Run `python scripts/run_gpt_lineage.py` only in a separate research checkout without existing GPT rerun outputs. A paid run needs a privately supplied API key. The script accepts protected console input or a process-only environment variable, preserves completed pairs, and accepts `--resume` after interruption with unchanged sources.

## Separate Qwen AI diagnosis pilot

The returned Qwen AI pilot matches the four assigned panels and the 70 frozen instrumented Qwen traces. All 140 panel answers and all 70 AI references passed the packet and assignment checks. Plain logs matched 51/70 and the explorer matched 52/70, including 49 trials on which both matched. The first event matched 24/70. The instrumented ranker matched 19/70 at rank one and 27/70 within three candidates. Proposed paths shared 43 directed edges with the reference, from 67 predicted and 336 reference edges. Edge F1 was 0.2134.

Every AI reference identified one visible root. The pilot has no cases for estimating false alarms. The ZIP names indicate repeated or text-review sessions for some panels, and the pilot is AI-labelled. Timing was excluded. Use **Research → Root causes → Qwen AI diagnosis pilot** to view these counts separately from the historical GPT-4.1 mini pilot and the human-reviewed primary outcomes.

## Reproduction and private audit

Extract `anonymous-reproduction-sais27.zip` and run `python reproduce.py --out reproduced`. Compare the 16 CSVs to `expected/`. Run `python check_operational.py` to verify the separate telemetry and cost measurements. The additional `qwen_ai_pilot.csv` contains the Qwen pilot agreement counts. The eleven original tables remain unchanged. The four additional tables are `gpt_lineage_counts.csv`, `lineage_counts.csv`, `root_comparison.csv` and `path_overlap.csv`. The release omits all raw prompts, responses, reviewer identifiers and private maps.

In a private checkout with the study inputs installed, set `$env:PYTHONPATH = 'backend;scripts'` in PowerShell. Use `python scripts/verify_lineage.py` to audit the exact frozen run. Use `python scripts/build_lineage.py --include-gpt` to rebuild the archive from the pinned earlier release. The original execution source is in the private `source.zip`. The audit verifies archive members against the settings manifest, recorded environment, frozen scenarios, worker effects, tool links, all declared model inputs and every suggested path.

For new inference use `python scripts/run_lineage.py --out reports/sandbox_study/lineage_replication` in a separate checkout with the same frozen tasks, Docker image and local model. Use a new directory. Pass `--resume` only when the source and protocol match that directory. An actual rerun may differ even with a fixed seed. Do not replace the frozen evidence with new results.

## Independent assessment

The private coordinator archive contains four reviewer packages and one expert package. Distribute only each person's assigned inner ZIP. Assign reviewers who have not seen this material or the model's suggestions. The expert receives the 70 blinded trials and a blank template. Each reader gets one presentation per scenario across 35 tasks, split between plain logs and the graph. No model ranking appears in either version. Stopping behavior can disclose intervention. Keep the private map, full coordinator archive and source snapshots off public hosts.

Save each returned `diagnoses.jsonl` using the assigned panel stem, such as `panel_a_1.jsonl`. Keep the returned expert template separate. Run `python scripts/lineage_review.py --returns <folder> --expert <completed.jsonl> --out <new-report.json>`. The scorer validates assignments, hashes, citations and references, compares visible root positions and directed adjacent path edges, and reports paired timing only on joint matches. Unscorable cases are counted and excluded. Zero denominators give undefined ratios. Do not reuse a previous panel's reference IDs or treat the AI-labelled pilot as independent human data.
