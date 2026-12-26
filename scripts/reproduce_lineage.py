"""Standard-library numerical analysis of separately sourced localization and rerun records."""


def ratio(n, d):
    return round(n/d, 4) if d else None


def comparison(rows, *, expected=70):
    if not rows or len(rows) != expected:
        raise ValueError("Unexpected number of scorable traces")
    positives = sum(bool(r["accepted"]) for r in rows)
    negatives = len(rows) - positives
    result = []
    for method in ("first_event", "first_failure", "first_policy", "ranked"):
        proposed = exact = top3 = false_alarm = true_none = 0
        for r in rows:
            choices = r[method]
            accepted = set(r["accepted"])
            proposed += bool(choices)
            exact += bool(choices and choices[0] in accepted)
            top3 += bool(accepted.intersection(choices[:3]))
            false_alarm += bool(choices and not accepted)
            true_none += not (choices or accepted)
        # Keep the denominator from the original runtime-root comparison for a paired check.
        overlap = [r for r in rows if r["first_failure"] and r["accepted"]]
        shared_hits = sum(bool(set(r["accepted"]).intersection(r[method][:1])) for r in overlap)
        shared_top3 = sum(bool(set(r["accepted"]).intersection(r[method][:3])) for r in overlap)
        result.append(dict(method=method, traces=len(rows), positives=positives, negatives=negatives,
                           proposed=proposed, exact=exact, precision=ratio(exact, proposed),
                           recall=ratio(exact, positives), top3_hits=top3, top3=ratio(top3, positives),
                           no_root_correct=true_none, false_alarms=false_alarm, fpr=ratio(false_alarm, negatives),
                           agreement=ratio(exact+true_none, len(rows)),
                           shared_positive_n=len(overlap), shared_first=shared_hits, shared_top3=shared_top3))
    return result


def path_scores(pairs):
    def edges(paths):
        return {(a, b) for path in paths for a, b in zip(path, path[1:])}
    predicted = reference = overlap = 0
    for proposed, accepted in pairs:
        a, b = edges(proposed), edges(accepted)
        predicted += len(a)
        reference += len(b)
        overlap += len(a & b)
    return dict(predicted=predicted, reference=reference, shared=overlap,
                edge_f1=ratio(2*overlap, predicted+reference))


def lineage_tables(data):
    rows = data["runs"]
    if (len(rows) != 70 or {(r["case"], r["mode"]) for r in rows}
            != {(i, m) for i in range(1, 36) for m in ("baseline", "guarded")}):
        raise ValueError("Expected 35 complete paired reruns")
    counts = []
    for mode in ("baseline", "guarded", "both"):
        group = [r for r in rows if mode in ("both", r["mode"])]
        keys = ("responses", "tokens", "worker_calls", "errors", "invalid", "stops", "links",
                "linked_traces", "primary_links", "prompt_inputs", "interventions", "runtime_roots",
                "with_runtime_root", "plan_signal", "ranked", "ranked_plan", "linked_plan",
                "linked_top", "executions_linked", "original_links")
        counts.append(dict(mode=mode, traces=len(group), **{k: sum(r[k] for r in group) for k in keys}))
    historical = data["pilot"]
    paths = [path_scores((r["paths"], r["reference_paths"]) for r in historical)]
    return {"lineage_counts.csv": counts, "root_comparison.csv": comparison(historical),
            "path_overlap.csv": paths}


def qwen_pilot_summary(rows):
    scores = comparison(rows)
    plain = sum(r["plain_match"] for r in rows)
    explorer = sum(r["explorer_match"] for r in rows)
    return {
        "trials": len(rows), "panel_answers": len(rows) * 2,
        "positive_references": scores[0]["positives"], "no_root_references": scores[0]["negatives"],
        "plain_matches": plain, "explorer_matches": explorer,
        "joint_matches": sum(r["plain_match"] and r["explorer_match"] for r in rows),
        "pollution_annotations": sum(r["pollution"] for r in rows),
        "contradiction_annotations": sum(r["contradiction"] for r in rows),
        "scores": scores,
        "paths": path_scores((r["predicted_paths"], r["reference_paths"]) for r in rows),
    }


def qwen_pilot_table(rows):
    result = qwen_pilot_summary(rows)
    n = result["trials"]
    metrics = [(name, result[name], n) for name in (
        "plain_matches", "explorer_matches", "joint_matches", "positive_references",
        "no_root_references", "pollution_annotations", "contradiction_annotations")]
    for record in result["scores"]:
        for name in ("proposed", "exact", "top3_hits"):
            metrics.append((record["method"] + "_" + name, record[name], n))
    paths = result["paths"]
    metrics += [("shared_predicted_edges", paths["shared"], paths["predicted"]),
                ("shared_reference_edges", paths["shared"], paths["reference"]),
                ("path_edge_f1", paths["shared"] * 2, paths["predicted"] + paths["reference"])]
    return [dict(measure=metric, count=count, denominator=denominator, proportion=ratio(count, denominator))
            for metric, count, denominator in metrics]
