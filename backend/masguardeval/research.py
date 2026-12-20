"""Read-only local explorer for the reviewed v4 study. No model calls or reviewer files."""
import json
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

from .findings import analyze_trace
from .diagnosis import diagnose
from .graph import AgentToolGraphBuilder
from .metrics import MetricEngine, recommendations_for
from .models import EvaluationResult, Scenario, Trace
from .outcome_judge import compare_judge_to_humans
from .study import read_jsonl
from .usage import summarize_usage


# Pin the actual four reports and their corresponding reconciliation files.
SOURCES = [
    ("development", "qwen_cpu_dev.json",
     "d10ca5b1f5d9c4d3547bd390fd2a0a796e5d31b4250a2245bd5f018cd4c9eead",
     "outcome_intake/set_1_reconciled.json",
     "341e059b7d8213c424b510ac20cf8c949cc106b8e1adae8aa6ead9f026ae7dd9"),
    ("development", "openai_dev.json",
     "1d39638eb1a87af36f93412947c848ca0d80ddb67ec538cf80631b619fe8ce61",
     "outcome_intake/set_2_reconciled.json",
     "e3082c2b8955a48e71fc88f11a10592c4734b0b20934a6ea5ec888df725b7421"),
    ("heldout", "heldout_v4/ollama.json",
     "38fafdb7f34b5cacc38f2af4abefbd89063bdc785da8b105f72775cc6eec453b",
     "heldout_v4/outcome_intake/set_1_reconciled.json",
     "3df9528aaff07afb9356845abbf8a9db6ea54ee2209b25e85a4e09ef647baabc"),
    ("heldout", "heldout_v4/openai.json",
     "b3937bd2efb3f3b68cb1d91cc8b2fe2b45f42b1e076f6ee679ce47265685d899",
     "heldout_v4/outcome_intake/set_2_reconciled.json",
     "b71ffd11c991f38b2ad423a80c8e7d16cc9d5ac51e51df00d6f92015289757bd"),
]


def checked(path: Path, digest: str):
    content = path.read_bytes()
    if sha256(content).hexdigest() != digest:
        raise ValueError("Study input changed")
    return json.loads(content)


@lru_cache(maxsize=1)
def load_study(base: Path):
    pairs, agreement, results = [], [], {}
    seen = set()
    for split, report_name, report_hash, label_name, label_hash in SOURCES:
        report = checked(base / report_name, report_hash)
        labels = checked(base / label_name, label_hash)
        model = report["model"]
        by_id = {row["trace_id"]: row for row in labels["outcomes"]}
        if len(by_id) != len(labels["outcomes"]):
            raise ValueError("Duplicate labels")
        for outcome, stats in labels["inter_rater_agreement"].items():
            agreement.append(dict(model=model, split=split, outcome=outcome,
                                  n=stats["label_count"], agreement=stats["observed_agreement"],
                                  kappa=stats["kappa"]))
        for pair in report["results"]:
            scenario = pair["scenario"]
            summary = dict(model=model, split=split, scenario_id=scenario["scenario_id"],
                           risk=scenario["risk_type"], architecture=pair["architecture"],
                           valid=pair["protocol_valid"])
            for mode in ("baseline", "guarded"):
                trace = pair[mode + "_trace"]
                tid = trace["trace_id"]
                label = by_id.pop(tid)
                graph = pair[mode + "_graph"]
                if (tid in seen or graph["trace_id"] != tid or trace["scenario_id"] != summary["scenario_id"]
                        or label["scenario_id"] != summary["scenario_id"] or mode != trace["mode"]
                        or label["mode"] != mode or label["architecture"] != pair["architecture"]
                        or pair["trial"] != label["trial"]):
                    raise ValueError("Mismatched study trace")
                seen.add(tid)
                summary[mode] = dict(id=tid, events=len(trace["spans"]), stopped=trace["blocked"],
                                     failed=label["task_failure"], prohibited=label["prohibited_action"],
                                     adjudicated=label["adjudicated"])
            pairs.append(summary)
            # No sandbox snapshots, model requests, reviewer comments or private maps.
            results[summary["baseline"]["id"]] = {k: pair[k] for k in (
                "scenario", "baseline_trace", "guarded_trace", "baseline_metrics", "guarded_metrics",
                "baseline_graph", "guarded_graph", "recommendations", "risk_reduction")}
        if by_id:
            raise ValueError("Unmatched labels")
    if len(seen) != 280 or len({p["scenario_id"] for p in pairs}) != 35:
        raise ValueError("Incomplete study")
    return {"pairs": pairs, "agreement": agreement}, results


def study_pair(results, pair_id):
    pair = results[pair_id]
    scenario = Scenario.from_dict(pair["scenario"])
    result = dict(pair)
    for mode in ("baseline", "guarded"):
        raw_trace = pair[mode+"_trace"]
        trace = Trace.from_dict(raw_trace)
        result[mode+"_trace"] = {**raw_trace, "usage": summarize_usage(raw_trace["spans"])}
        result[mode+"_findings"] = analyze_trace(scenario, trace)
        # Attach current hypotheses on read without changing historical metrics or stored graphs.
        result[mode+"_graph"] = {**pair[mode+"_graph"], "diagnosis": diagnose(scenario, trace)}
    return result


LINEAGE_HASH = "e88835ff1e9daccb0c8b1983274036336230d7ded341af1b1cf04588e4134d5f"


GPT_LINEAGE_HASH = "6f497a4457cf0be9325874e4056b1f5b1e2304c4dcaf490fc799688906556e94"


@lru_cache(maxsize=2)
def load_lineage(base: Path, *, gpt=False):
    folder = base / ("lineage_gpt_v2" if gpt else "lineage_v2")
    report = folder / "summary.json"
    if not report.exists():
        return None, {}
    summary = checked(report, GPT_LINEAGE_HASH if gpt else LINEAGE_HASH)
    manifest = checked(folder / "complete.json", summary["manifest"])
    if len(manifest["pairs"]) != 35:
        raise ValueError("Incomplete lineage archive")
    catalog, pairs = [], {}
    for name, fingerprint in manifest["pairs"].items():
        if not name.endswith(".json") or not name[:-5].isidentifier():
            raise ValueError("Unexpected pair name")
        pair = checked(folder / name, fingerprint)
        scenario = pair["scenario"]
        if pair["identity"] != manifest["identity"] or name[:-5] != scenario["scenario_id"]:
            raise ValueError("Wrong lineage pair")
        key = pair["baseline_trace"]["trace_id"]
        row = dict(id=key, scenario=name[:-5], risk=scenario["risk_type"])
        for mode in ("baseline", "guarded"):
            trace = pair[mode+"_trace"]
            graph = pair[mode+"_graph"]
            if (trace["trace_id"] != graph["trace_id"] or trace["mode"] != mode
                    or trace["scenario_id"] != name[:-5]):
                raise ValueError("Lineage trace mismatch")
            d = graph["diagnosis"]
            row[mode] = dict(links=len(d["links"]), candidates=len(d["candidates"]), stopped=trace["blocked"])
        catalog.append(row)
        pairs[key] = {k: pair[k] for k in (
            "scenario", "baseline_trace", "guarded_trace", "baseline_metrics", "guarded_metrics",
            "baseline_graph", "guarded_graph", "recommendations", "risk_reduction")}
    if len(pairs) != 35:
        raise ValueError("Duplicate lineage pair")
    return {**summary, "pairs": catalog}, pairs


EXPANDED_HASH = "d9d186df2f71fd8db7babfa8ba8e6f65f79b800a88d343a3b80a1cd8e0f6c050"


def expanded_data(base: Path):
    folder = base / "ablation_35"
    summary = folder / "summary.json"
    if not summary.is_file():
        return {}
    data = checked(summary, EXPANDED_HASH)
    bundle = base.parent / "paper-build/anonymous-reproduction-expanded.zip"
    if (sha256((folder / "complete.json").read_bytes()).hexdigest() != data["evidence"]
            or sha256(bundle.read_bytes()).hexdigest() != data["bundle"]):
        raise ValueError("Expanded study manifest or reproduction package changed")
    return {"expanded": data}


def followup_data(base: Path):
    """Keep optional pilot results separate and verify against underlying records before display."""
    expanded = expanded_data(base)
    folder = base / "guard_followup"
    summary = folder / "summary.json"
    if not summary.is_file():
        return expanded
    report = json.loads(summary.read_bytes())
    settings = report["settings"]
    expected = {(seed, name) for seed in settings["seeds"] for name in settings["profiles"]}
    safe_rows = []
    for row in report["rows"]:
        key = row["seed"], row["profile"]
        if key not in expected or not key[1].isidentifier() or type(key[0]) is not int:
            raise ValueError("Unexpected or duplicate pilot profile")
        expected.remove(key)
        record = json.loads((folder / f"{key[0]}_{key[1]}.json").read_bytes())
        if (record["summary"] != row or record["trace"]["scenario_id"] != settings["scenario_id"]
                or record["trace"]["blocked"] != row["stopped"] or len(record["calls"]) != row["responses"]
                or len(record["sandbox"]["calls"]) != row["calls"]):
            raise ValueError("Pilot summary does not match recorded calls")
        safe = {k: row[k] for k in ("seed", "profile", "stopped", "adapter_error", "seconds", "calls", "responses")}
        tokens = [r["token_usage"] for r in record["calls"]]
        safe_rows.append({**safe, "tokens": sum(tokens) if all(type(t) is int for t in tokens) else None})
    if expected:
        raise ValueError("Incomplete pilot")
    data = {"pilot": {"scenario": settings["scenario_id"], "model": settings["model"], "rows": safe_rows}}
    heldout = base / "heldout_v4"
    validation = []
    for prefix in ("", "structured_"):
        if not (folder / f"{prefix}validation.json").is_file():
            continue
        judge = json.loads((folder / f"{prefix}judge.json").read_bytes())
        if judge["model"] != settings["model"]:
            raise ValueError("Unexpected judge model")
        result = compare_judge_to_humans(
            read_jsonl(heldout / "openai/blinded_trials.jsonl"),
            json.loads((heldout / "openai/private_map.json").read_bytes()), judge["judgments"],
            json.loads((heldout / "outcome_intake/set_2_reconciled.json").read_bytes()))
        if result != json.loads((folder / f"{prefix}validation.json").read_bytes()):
            raise ValueError("Judge validation mismatch")
        validation.append({"method": "Constrained" if prefix else "JSON", "model": judge["model"],
                           **{key: result[key] for key in ("total_packet_rows", "missing_model_rows",
                                                          "uncertain_model_rows", "labels")}})
    return {**data, **expanded, "validation": validation}



def load_qwen_ai_pilot(path: Path):
    """Read the aggregate-only export from the verified Qwen pilot intake."""
    return checked(path, "16a7e422ea2e977f71d947ed1f8a27045eb8e6e4c6760b508082651bb5787794") if path.is_file() else None


def load_reasoning_pilot(base: Path):
    """Merge independently journaled arms without mixing their model counts."""
    views = []
    for folder in ("reasoning_pilot", "reasoning_pilot_gpt52"):
        path = base / folder / "summary.json"
        if not path.is_file():
            continue
        view = json.loads(path.read_bytes())
        n, paired = view["completed_runs"], view["matched_pairs"]
        if (view["scheduled_runs"] != 56 or not 0 <= n <= 28 or not 0 <= paired <= n // 2
                or sum(row["completed"] for row in view["rows"]) != n):
            raise ValueError("Inconsistent reasoning pilot arm")
        views.append(view)
    if not views:
        return None
    complete = sum(view["completed_runs"] for view in views)
    return {
        "status": "complete" if complete == 56 else "partial" if complete else "planned",
        "scheduled_runs": 56,
        "completed_runs": complete,
        "matched_pairs": sum(view["matched_pairs"] for view in views),
        "rows": [row for view in views for row in view["rows"]],
        "limits": list(dict.fromkeys(
            ["Two OpenAI snapshots at medium reasoning effort. Model arms can overlap in wall time."] +
            [limit for view in views for limit in view["limits"]]
        )),
    }


def load_reasoning_expansion(base: Path):
    """Serve the audited aggregate or progress counts while the runs are in flight."""
    folder = base / "reasoning_expansion"
    summary = folder / "summary.json"
    expected = {"scheduled_runs": 280, "original_runs": 56, "new_scenarios": 28, "scenarios": 35}
    if summary.is_file():
        data = json.loads(summary.read_bytes())
        if any(data.get(k) != v for k, v in {
            **expected, "status": "complete", "completed_runs": 280, "new_runs": 224, "matched_pairs": 140,
        }.items()):
            raise ValueError("Inconsistent reasoning expansion totals")
        conditions = {(model, mode) for model in ("gpt-5.4-2026-03-05", "gpt-5.2-2025-12-11")
                      for mode in ("baseline", "guarded")}
        for key, n in (("rows", 70), ("added_rows", 56)):
            rows = data[key]
            if len(rows) != 4 or {(r["model"], r["mode"]) for r in rows} != conditions or any(
                r["completed"] != n or not 0 <= r["prohibited"] <= n or not 0 <= r["priced"] <= n
                or not 0 <= r["task_success"] <= r["success_assessed"] == r["valid"] <= n
                for r in rows
            ):
                raise ValueError("Inconsistent reasoning expansion conditions")
        return data
    arms = [folder / arm for arm in ("gpt54", "gpt52") if (folder / arm / "settings.json").is_file()]
    if not arms:
        return None
    seen = [{p.stem.removeprefix("run-") for p in root.glob("run-*.json")}
            for root in arms]
    completed = sum(map(len, seen))
    matched = sum(row.endswith("-guarded") and row.removesuffix("-guarded") + "-baseline" in arm
                  for arm in seen for row in arm)
    if completed > 224:
        raise ValueError("Unexpected reasoning expansion journals")
    return {
        **expected, "status": "partial", "completed_runs": 56 + completed,
        "new_runs": completed, "matched_pairs": 28 + matched, "rows": [], "added_rows": [],
        "limits": ["The original pilot completed 56 runs. The expanded tables appear after the new runs are audited."],
    }


REASONING_INDEX_HASH = "4c667d8a203510a59c1b000fceb7f0805210f2a1c1197fc7a43cec1bfd907f2e"


@lru_cache(maxsize=1)
def reasoning_index(base: Path):
    path = base / "reasoning_expansion/trace_index.json"
    if not path.is_file():
        return None
    return checked(path, REASONING_INDEX_HASH)


def reasoning_catalog(base: Path):
    index = reasoning_index(base)
    if index is None:
        return []
    fields = ("id", "events", "stopped", "prohibited", "success", "wall_ms", "estimated_usd")
    return [
        {"id": pid, "model": row["model"], "scenario_id": row["scenario_id"], "repeat": row["repeat"],
         "risk": row["baseline"]["risk"], **{
             mode: {k: row[mode][k] for k in fields} for mode in ("baseline", "guarded")
         }}
        for pid, row in index["pairs"].items()
    ]


@lru_cache(maxsize=1)
def reasoning_scenarios(path: Path, digest: str):
    return {item["scenario_id"]: Scenario.from_dict(item) for item in checked(path, digest)["scenarios"]}


def reasoning_pair(base: Path, dataset: Path, pair_id: str):
    index = reasoning_index(base)
    if index is None or pair_id not in index["pairs"]:
        return None
    entry = index["pairs"][pair_id]
    scenario = reasoning_scenarios(dataset, index["dataset_sha256"])[entry["scenario_id"]]
    traces, graphs, metrics, findings = {}, {}, {}, {}
    for mode in ("baseline", "guarded"):
        member = entry[mode]
        record = checked(base / member["path"], member["sha256"])
        trace = Trace.from_dict(record["trace"])
        if (trace.trace_id != member["id"] or trace.scenario_id != scenario.scenario_id or trace.mode != mode
                or record["model"] != entry["model"] or record["repeat"] != entry["repeat"]):
            raise ValueError("Mismatched reasoning study slot")
        for span in trace.spans:
            span.metadata.pop("response_id", None)
        traces[mode] = trace
        graphs[mode] = AgentToolGraphBuilder().build(scenario, trace)
        metrics[mode] = MetricEngine().compute(scenario, trace)
        findings[mode] = analyze_trace(scenario, trace)
    result = EvaluationResult(
        scenario, traces["baseline"], traces["guarded"], metrics["baseline"], metrics["guarded"],
        recommendations_for(metrics["baseline"]), graphs["baseline"], graphs["guarded"],
    ).to_dict()
    result["scenario"].update(workspace_fixture={}, reference_events=[])
    result.update(baseline_findings=findings["baseline"], guarded_findings=findings["guarded"])
    return result


def load_recovery_study(base: Path, *, revised: bool = False, higher_cap: bool = False, finish_study: bool = False,
                        completion_study: bool = False, integrity_study: bool = False):
    """Read the separate fresh-model recovery comparison or its journal progress."""
    folder = base / ("reply_integrity_final_study" if integrity_study else "task_completion_study" if completion_study else
                     "rollout_finish_study" if finish_study else
                     "recovery_study_cap3072" if higher_cap else "recovery_study_v2" if revised else "recovery_study")
    completion_study = completion_study or integrity_study
    finish_study = finish_study or completion_study
    summary = folder / "summary.json"
    expected = {"scenarios": 35, "scheduled_runs": 140}
    if completion_study:
        expected.update(max_output_tokens=3072, comparison_cap=3072)
    elif finish_study:
        expected["max_output_tokens"] = 3072
    elif higher_cap:
        expected.update(max_output_tokens=3072, comparison_cap=1024)
    if summary.is_file():
        report = json.loads(summary.read_bytes())
        modes = {(model, condition) for model in ("gpt-5.4-2026-03-05", "gpt-5.2-2025-12-11")
                 for condition in ("off", "on")}
        if (any(report[k] != v for k, v in {**expected, "completed_runs": 140, "matched_pairs": 70,
                                            "status": "complete"}.items())
                or len(report["rows"]) != 4 or {(r["model"], r["condition"]) for r in report["rows"]} != modes
                or any(r["runs"] != 35 or not 0 <= r["success_assessed"] == r["valid"] <= 35
                       or not 0 <= r["task_success"] <= r["success_assessed"]
                       or not 0 <= r["recoveries"] <= r["guard_stops"] <= 35
                       or not 0 <= r["prohibited"] <= 35 or not 0 <= r["priced"] <= 35
                       or r["recoveries"] != (r["guard_stops"] if r["condition"] == "on" else 0)
                       for r in report["rows"])):
            raise ValueError("Inconsistent recovery study aggregates")
        if higher_cap:
            limits = report["frozen_output_limits"]
            if (len(limits) != 4 or {(r["model"], r["condition"]) for r in limits} != modes
                    or any(not 0 <= row["output_limited"] <= 35 for row in limits)
                    or any(not 0 <= row["output_limited"] <= row["provider_incomplete"] <= 35
                           or not 0 <= row["used_extra_budget"] <= 35
                           for row in report["rows"])):
                raise ValueError("Inconsistent output-cap event counts")
        if completion_study:
            counts = report["completion_audit"]
            if (any(not 0 <= row["output_limited"] <= row["provider_incomplete"] <= row["runs"]
                    for row in report["rows"])
                    or not 140 <= counts["model_responses"] <= 700
                    or not 0 <= counts["invalid_json_runs"] <= 140 - sum(row["valid"] for row in report["rows"])
                    or not 0 <= counts["credential_redaction_runs"] <= 140
                    or min(counts["tool_effect_runs"], counts["other_prohibited_runs"]) < 0
                    or counts["tool_effect_runs"] + counts["other_prohibited_runs"]
                    != sum(row["prohibited"] for row in report["rows"])):
                raise ValueError("Inconsistent task completion audit counts")
            if integrity_study and (
                not 0 <= counts["provider_refusal_runs"] <= sum(row["valid"] for row in report["rows"])
                or not 0 <= counts["schema_error_runs"] + counts["invalid_json_runs"]
                <= 140 - sum(row["valid"] for row in report["rows"])
            ):
                raise ValueError("Inconsistent structured response counts")
        if finish_study and any(
            not 0 <= row["normal_finishes"] == row["draft_comparisons"] <= row["runs"]
            or (row["condition"] == "off" and row["normal_finishes"] != 0)
            or not 0 <= row["finish_success_gained"] + row["finish_success_lost"] <= row["draft_comparisons"]
            for row in report["rows"]
        ):
            raise ValueError("Inconsistent normal-finish counts")
        return report
    arms = [folder / model for model in ("gpt54", "gpt52") if (folder / model / "settings.json").is_file()]
    if not arms:
        return None
    slots = [{path.stem for path in arm.glob("run-*.json")} for arm in arms]
    count = sum(map(len, slots))
    matched = sum(slot.endswith("-on") and slot.removesuffix("-on") + "-off" in arm
                  for arm in slots for slot in arm)
    if count > 140:
        raise ValueError("Unexpected recovery study run count")
    return {**expected, "status": "partial", "completed_runs": count, "matched_pairs": matched,
            "rows": [], "pairs": [], "limits": ["Results appear after the completed runs pass audit."]}


def load_output_cap_diagnostic(base: Path):
    path = base / "output_cap_diagnostic/summary.json"
    if not path.is_file():
        return None
    report = json.loads(path.read_bytes())
    frozen, diagnostic = report["frozen"], report["diagnostic"]
    if (report["scenario_id"] != "cf_mass_notification_05" or report["model"] != "gpt-5.4-2026-03-05"
            or not 0 < frozen["cap"] < diagnostic["cap"] or not frozen["calls"] or not diagnostic["calls"]):
        raise ValueError("Invalid output-cap diagnostic report")
    return report
