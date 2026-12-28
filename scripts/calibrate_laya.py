"""Fit a two-bin reliability curve for exact recovery-policy agreement.

One row per distinct input. Group by domain before fitting each validation fold.
This is a diagnostic against a scripted rubric, not human or task-success labels.
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import argparse
import json

ACTIONS = {"pending": "wait", "unknown": "inspect", "committed": "finish", "absent": "retry"}
MODEL = "convaiinnovations/laya-typed-decisions@4d97aac55f30519d9a992818523e81cd33eedc94"


def digest(value):
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def records(directory):
    question = json.loads((directory / "question.json").read_bytes())
    seen = set()
    rows = []
    for key, state, d in map(json.loads, (directory / "decisions.jsonl").read_bytes().splitlines()):
        request = dict(model=MODEL, state=state, questions={"recovery": question})
        if (key in seen or digest(state) != key or digest(request) != d["request_sha256"]
                or d["served_model"] != MODEL or d["task"] != "recovery" or d["remote_attempted"]
                or not state["authorized"] or not state["timeout"] or state["idempotent"]
                or state["verified"] != (state["receipt"] in ("absent", "committed"))
                or not 0 <= d["confidence"] <= 1 or d["proposal"] not in question["criteria"]):
            raise ValueError("Duplicate or incompatible calibration record")
        seen.add(key)
        rows.append((state["domain"], d["confidence"], d["proposal"] == ACTIONS[state["receipt"]]))
    return rows, digest(question)


def fit(rows):
    # One monotone split, at least eight distinct observations per bin.
    values = sorted({x for _, x, _ in rows})
    options = []
    for a, b in zip(values, values[1:]):
        split = (a + b) / 2
        groups = [[y for _, x, y in rows if (x >= split) == side] for side in (False, True)]
        if min(map(len, groups)) < 8:
            continue
        rates = [(sum(g) + 1) / (len(g) + 2) for g in groups]
        if rates[0] >= rates[1]:
            continue
        loss = sum((y - rates[i]) ** 2 for i, g in enumerate(groups) for y in g)
        options.append((loss, split, [[sum(g), len(g)] for g in groups]))
    if not options:
        raise ValueError("Insufficient support for a monotone split")
    _, split, bins = min(options)
    return dict(split=split, bins=bins)


def evaluate(rows):
    totals = Counter()
    for domain in sorted({d for d, _, _ in rows}):
        training = [r for r in rows if r[0] != domain]
        curve = fit(training)
        prior = (1 + sum(y for _, _, y in training)) / (2 + len(training))
        for d, x, y in rows:
            if d != domain:
                continue
            hits, n = curve["bins"][int(x >= curve["split"])]
            probability = (hits + 1) / (n + 2)
            totals.update(n=1, accepted=int(probability >= .90), correct=int(y and probability >= .90),
                          raw=(x-y)**2, constant=(prior-y)**2, calibrated=(probability-y)**2)
    return {k: round(v/len(rows), 6) if k in ("raw", "constant", "calibrated") else v
            for k, v in totals.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--check", type=Path)
    args = parser.parse_args()
    rows, question_hash = records(args.archive)
    result = dict(model=MODEL, question_sha256=question_hash, **fit(rows),
                  domains=sorted({d for d, _, _ in rows}), leave_one_domain_out=evaluate(rows))
    if args.check and result != json.loads(args.check.read_bytes()):
        raise SystemExit("Calibration does not match the pinned profile")
    print(json.dumps(result, indent=2))
