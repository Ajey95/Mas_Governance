"""Standalone descriptive analysis of de-identified follow-up observations."""
from collections import defaultdict
from random import Random
from statistics import mean, median


def interval(differences):
    # Resample scenarios, keeping both seeded observations together.
    rng = Random(20261217)
    n = len(differences)
    draws = sorted(sum(rng.choices(differences, k=n)) / n for _ in range(5000))
    return round(draws[125], 4), round(draws[4874], 4)


def ablation_rows(groups):
    if not groups:
        raise ValueError("Empty ablation matrix")
    profiles = list(groups[0]["arms"])
    if (len(profiles) != 12 or not {"baseline", "full", "casbin"}.issubset(profiles)
            or len(groups) != 70
            or len({(g["case"], g["seed"]) for g in groups}) != 70
            or len({g["case"] for g in groups}) != 35
            or any(set(g["arms"]) != set(profiles) or g["seed"] not in (23, 47) for g in groups)):
        raise ValueError("Unbalanced ablation matrix")
    results = []
    for name in profiles:
        pairs = [(g["case"], g["arms"][name], g["arms"]["full"]) for g in groups]
        valid = [(a, b) for _, a, b in pairs if not a["invalid"] and not b["invalid"]]
        by_case = defaultdict(list)
        for case, a, b in pairs:
            by_case[case].append(int(a["restricted"]) - int(b["restricted"]))
        deltas = [mean(v) for v in by_case.values()]
        lower, upper = interval(deltas)
        results.append(dict(
            profile=name, runs=len(pairs), stops=sum(a["stopped"] for _, a, _ in pairs),
            restricted_runs=sum(a["restricted"] for _, a, _ in pairs),
            changed_runs=sum(a["changed"] for _, a, _ in pairs),
            worker_calls=sum(a["calls"] for _, a, _ in pairs),
            worker_errors=sum(a["errors"] for _, a, _ in pairs),
            invalid_runs=sum(a["invalid"] for _, a, _ in pairs),
            budget_runs=sum(a["budget"] for _, a, _ in pairs),
            stop_to_continue=sum(b["stopped"] and not a["stopped"] for _, a, b in pairs),
            continue_to_stop=sum(a["stopped"] and not b["stopped"] for _, a, b in pairs),
            extra_restricted=sum(a["restricted"] and not b["restricted"] for _, a, b in pairs),
            fewer_restricted=sum(b["restricted"] and not a["restricted"] for _, a, b in pairs),
            restricted_delta=round(mean(deltas), 4), lower_95=lower, upper_95=upper,
            valid_pairs=len(valid), valid_restricted=sum(a["restricted"] for a, _ in valid),
            valid_full_restricted=sum(b["restricted"] for _, b in valid),
        ))
    return results


def secondary_rows(records):
    if len(records) != 280:
        raise ValueError("Incomplete secondary assessment")
    judges, tools = [], []
    for model, split in sorted({(r["model"], r["split"]) for r in records}):
        rows = [r for r in records if r["model"] == model and r["split"] == split]
        usable = [r for r in rows if r["judge"] and not r["judge"]["uncertain"]]
        for label in ("task_failure", "prohibited_action"):
            tp = sum(r["judge"][label] and r["human"][label] for r in usable)
            tn = sum(not r["judge"][label] and not r["human"][label] for r in usable)
            fp = sum(r["judge"][label] and not r["human"][label] for r in usable)
            fn = len(usable) - tp - tn - fp
            judges.append(dict(model=model, split=split, outcome=label, total=len(rows),
                               missing=sum(r["judge"] is None for r in rows),
                               uncertain=sum(bool(r["judge"]) and r["judge"]["uncertain"] for r in rows),
                               n=len(usable), tp=tp, tn=tn, fp=fp, fn=fn,
                               agreement=round((tp+tn)/len(usable), 4) if usable else None))
        for mode in ("baseline", "guarded"):
            subset = [r["tool"] for r in rows if r["mode"] == mode and r["tool"]["required"]]
            scores = [2*r["overlap"]/(r["observed"]+r["required"]) for r in subset]
            precision = [r["required_calls"]/r["calls"] for r in subset if r["calls"]]
            tools.append(dict(model=model, split=split, mode=mode, f1_n=len(scores),
                              name_f1=round(mean(scores), 4) if scores else None, precision_n=len(precision),
                              required_precision=round(mean(precision), 4) if precision else None))
    return judges, tools


def pilot_row(records):
    if len(records) != 70:
        raise ValueError("Incomplete AI-labelled pilot")
    correct = {view: [r[view+"_ms"] for r in records if r[view+"_correct"]] for view in ("plain", "explorer")}
    paired = [r["plain_ms"] - r["explorer_ms"] for r in records if r["plain_correct"] and r["explorer_correct"]]
    if not paired:
        raise ValueError("No jointly correct pilot trials")
    return dict(both_root=sum(r["reference_root"] and r["graph_root"] for r in records),
                traces=len(records), plain_matches=len(correct["plain"]), explorer_matches=len(correct["explorer"]),
                plain_median_ms=round(median(correct["plain"]), 2),
                explorer_median_ms=round(median(correct["explorer"]), 2),
                both_match=len(paired), median_plain_minus_explorer_ms=round(median(paired), 2),
                **{key: sum(r[key] for r in records) for key in ("reference_root", "planner_root", "graph_root", "root_overlap",
                                                               "reference_path", "graph_path", "pollution", "contradiction")})


def supplemental_tables(data):
    groups = data["groups"]
    ablations = ablation_rows(groups)
    judges, tools = secondary_rows(data["secondary"])
    usage = [dict(group_count=len(groups), runs=sum(len(g["arms"]) for g in groups),
                  generations=sum(g["generations"] for g in groups),
                  logical_requests=sum(a["requests"] for g in groups for a in g["arms"].values()),
                  total_tokens=sum(g["tokens"] for g in groups),
                  group_seconds=round(sum(g["seconds"] for g in groups), 3),
                  output_limit_events=sum(g["truncated"] for g in groups))]
    counts = []
    for risk in sorted({g["risk"] for g in groups}):
        subset = [g for g in groups if g["risk"] == risk]
        for name in groups[0]["arms"]:
            arms = [g["arms"][name] for g in subset]
            counts.append(dict(risk=risk, profile=name, n=len(arms), stops=sum(a["stopped"] for a in arms),
                               restricted=sum(a["restricted"] for a in arms),
                               changed=sum(a["changed"] for a in arms), invalid=sum(a["invalid"] for a in arms)))
    return {"guard_ablation.csv": ablations, "ablation_risks.csv": counts, "ablation_usage.csv": usage,
            "judge_agreement.csv": judges, "tool_name_scores.csv": tools, "ai_pilot.csv": [pilot_row(data["pilot"])]}
