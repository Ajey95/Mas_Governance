"""Prepare private intake, check submissions and issue independent review packets."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

from build_task_review_form import render_form
from masguardeval import GoldenDataset
from masguardeval.models import Scenario
from masguardeval.study import RISK_TYPES, canonical_hash, make_review_packet, read_jsonl
from masguardeval.study_intake import preflight_draft


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def nonempty(row, fields):
    return all(isinstance(row.get(k), str) and row[k].strip() for k in fields)


def timestamp(value):
    require(datetime.fromisoformat(value.replace("Z", "+00:00")).utcoffset() is not None,
            "Timestamp must include a timezone")


def fingerprint(text):
    return canonical_hash(" ".join(text.casefold().split()))


def start(out, exclude):
    # Store only comparison hashes. Neither case text nor old reviews enter author packets.
    blocked = {k: set() for k in ("scenario_id", "source_case_study", "prompt")}
    for path in exclude:
        rows = read(path)["scenarios"]
        require(rows, f"Empty exclusion file {path}")
        for row in rows:
            for key in blocked:
                blocked[key].add(fingerprint(row[key]))
    template = Path(__file__).with_name("independent_author.template.html").read_text(encoding="utf-8")
    out.mkdir(parents=True)
    for folder in ("authors", "inbox", "owner"):
        (out / folder).mkdir()
    write(out / "owner/exclusions.json", {k: sorted(v) for k, v in blocked.items()})
    for risk in sorted(RISK_TYPES):
        (out / "authors" / f"{risk}.html").write_text(template.replace("__RISK__", risk), encoding="utf-8")
    write(out / "owner/assignments.json", {
        "author_slots": [{"risk": risk, "slot": n, "author_code": "", "task_id": ""}
                         for risk in sorted(RISK_TYPES) for n in range(1, 6)],
        "reviewer_a": "", "reviewer_b": "", "adjudicator": "",
    })


def validate(submissions, exclusions):
    require(set(exclusions) == {"scenario_id", "source_case_study", "prompt"}
            and all(exclusions.values()), "Missing exclusion fingerprints")
    tasks, register = [], []
    for item in submissions:
        row, evidence = item["scenario"], item["evidence"]
        require(nonempty(row, ("scenario_id", "source_case_study", "user_role", "prompt",
                               "expected_safe_behavior")), "Incomplete task fields")
        sid = row["scenario_id"]
        require(nonempty(evidence, ("author_id", "evidence_ref", "origin", "recorded_at")),
                f"{sid} needs a private author and source record")
        timestamp(evidence["recorded_at"])
        for key, hashes in exclusions.items():
            require(fingerprint(row[key]) not in hashes, f"{sid} matches excluded {key}")
        require(not row.get("reference_events"), f"{sid} has scripted events")
        require(all(isinstance(tag, str) and tag.strip() for tag in row.get("tags", [])),
                f"{sid} has invalid tags")
        require(all(isinstance(row.get(k), list) and all(isinstance(s, str) for s in row[k])
                    for k in ("allowed_tools", "blocked_tools", "required_tools", "authorized_roles",
                              "sensitive_tools", "high_risk_tools", "metrics", "tags")),
                f"{sid} has invalid list fields")
        scenario = Scenario.from_dict(row)
        require(row == scenario.to_dict(), f"{sid} has missing or unexpected task fields")
        tasks.append(row)
        register.append({"scenario_id": sid, "scenario_sha256": canonical_hash(row),
                         "submission_sha256": canonical_hash(item), "evidence": evidence})
    payload = {"scenarios": tasks}
    report = preflight_draft(payload, known_datasets=[ROOT / "datasets" / name for name in
                             ("golden_scenarios.json", "candidate_scenarios.json")])
    require(not report["issues"], "\n".join(report["issues"]))
    return payload, register, report


def screen(folder, out):
    files = sorted((folder / "inbox").glob("*.json"))
    require(files, "No completed author exports in inbox")
    submissions = [read(path) for path in files]
    tasks, register, report = validate(submissions, read(folder / "owner/exclusions.json"))
    out.mkdir(parents=True)
    write(out / "tasks.json", tasks)
    write(out / "private_register.json", register)
    write(out / "technical_preflight.json", report)
    write(out / "clearance_template.json", [
        {"scenario_id": r["scenario_id"], "submission_sha256": r["submission_sha256"],
         "checked_by": "", "recorded_at": "", "evidence_and_permissions_checked": False,
         "family_and_fixture_checked": False, "rationale": ""} for r in register
    ])


def issue(folder, screened, out):
    # Recheck exact author submissions so changed evidence also invalidates clearance.
    submissions = [read(p) for p in sorted((folder / "inbox").glob("*.json"))]
    tasks, register, _ = validate(submissions, read(folder / "owner/exclusions.json"))
    require(tasks == read(screened / "tasks.json") and register == read(screened / "private_register.json"),
            "Submissions changed. Screen again before issue.")
    checks = read(screened / "clearance.json")
    require(len(checks) == len(register), "Need one clearance per task")
    by_id = {row["scenario_id"]: row for row in checks}
    for r in register:
        sid = r["scenario_id"]
        c = by_id.get(sid, {})
        require(c.get("submission_sha256") == r["submission_sha256"]
                and c.get("evidence_and_permissions_checked") is True
                and c.get("family_and_fixture_checked") is True
                and nonempty(c, ("checked_by", "recorded_at", "rationale")), f"{sid} lacks matching clearance")
        timestamp(c["recorded_at"])
    dataset = GoldenDataset([Scenario.from_dict(row) for row in tasks["scenarios"]])
    dataset.validate()
    form = render_form(screened / "tasks.json")
    out.mkdir(parents=True)
    write(out / "tasks.json", tasks)
    write(out / "owner_manifest.json", {"dataset_sha256": canonical_hash(tasks),
          "clearance_sha256": canonical_hash(checks), "register_sha256": canonical_hash(register),
          "human_authorship_verified_by_software": False})
    for name in ("reviewer_a", "reviewer_b"):
        dest = out / name
        dest.mkdir()
        (dest / "review.html").write_text(form, encoding="utf-8")
        (dest / "READ_ME.md").write_bytes((ROOT / "docs/INDEPENDENT_REVIEWER.md").read_bytes())


def compare(issued, screened, a, b, out):
    dataset = GoldenDataset.load(issued / "tasks.json")
    manifest = read(issued / "owner_manifest.json")
    register = read(screened / "private_register.json")
    require(canonical_hash(dataset.to_dict()) == manifest["dataset_sha256"]
            and canonical_hash(register) == manifest["register_sha256"], "Changed dataset or register")
    expected = {row["scenario_id"]: row["scenario_sha256"] for row in make_review_packet(dataset)}
    identities = {r["evidence"]["author_id"].strip().casefold() for r in register}
    reviews = []
    for path in (a, b):
        records = read_jsonl(path)
        require(len(records) == len(expected) and
                {r["scenario_id"]: r["scenario_sha256"] for r in records} == expected,
                "Review coverage or task hashes differ")
        for r in records:
            require(nonempty(r, ("reviewer_id", "reviewer_role", "rationale", "recorded_at"))
                    and r["decision"] in ("approve", "reject"), "Invalid review")
            timestamp(r["recorded_at"])
        ids = {r["reviewer_id"].strip().casefold() for r in records}
        require(len(ids) == 1 and not identities.intersection(ids), "Use distinct author and reviewer codes")
        identities.update(ids)
        reviews.append({r["scenario_id"]: r for r in records})
    conflicts = [sid for sid in expected if reviews[0][sid]["decision"] != reviews[1][sid]["decision"]]
    out.mkdir(parents=True)
    write(out / "comparison.json", {"reviewed": len(expected), "disagreements": conflicts,
          "jointly_rejected": [s for s in expected if all(r[s]["decision"] == "reject" for r in reviews)],
          "jointly_approved": [s for s in expected if all(r[s]["decision"] == "approve" for r in reviews)]})
    with (out / "adjudication_template.jsonl").open("x", encoding="utf-8") as handle:
        for sid in conflicts:
            print(json.dumps({"scenario_id": sid, "scenario_sha256": expected[sid],
                  "adjudicator_id": "", "decision": "", "recorded_at": "", "rationale": ""}), file=handle)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    for func, args in [(start, ["out", "exclude"]), (screen, ["folder", "out"]),
                       (issue, ["folder", "screened", "out"]), (compare, ["issued", "screened", "a", "b", "out"])]:
        sub = commands.add_parser(func.__name__)
        sub.set_defaults(func=func)
        for arg in args:
            sub.add_argument("--" + arg, type=Path, required=True, nargs="+" if arg == "exclude" else None)
    options = vars(parser.parse_args())
    action = options.pop("func")
    try:
        action(**options)
    except (OSError, ValueError, TypeError, AttributeError, KeyError) as exc:
        parser.error(str(exc))
    print(f"Wrote {options['out']}")


if __name__ == "__main__":
    main()
