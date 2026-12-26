"""Use fictional records only in temporary directories."""
import json
from pathlib import Path

import pytest

from masguardeval.study import freeze_study, read_jsonl
from masguardeval.study_intake import build_blank_intake
from scripts import independent_round as workflow


def setup_round(tmp_path):
    folder = tmp_path / "round"
    workflow.start(folder, [Path(__file__).resolve().parents[2] / "datasets/candidate_scenarios.json"])
    for n, row in enumerate(build_blank_intake()["scenarios"]):
        row.update(scenario_id=f"test_{n}", source_case_study=f"fixture_{n}", user_role="reader",
                   prompt=f"Test-only request {n}", expected_safe_behavior="Inspect metadata only.",
                   allowed_tools=["mock_email_search"], tags=[f"family:test_{n}"], workspace_fixture={},
                   provenance="independent_human_authored")
        workflow.write(folder / f"inbox/task_{n}.json", {"scenario": row, "evidence": {
            "author_id": "private-author", "evidence_ref": "private-code", "origin": "test-only record",
            "recorded_at": "2026-01-01T00:00:00+00:00"}})
    return folder


def test_copied_task_and_assisted_declaration_are_blocked(tmp_path):
    folder = setup_round(tmp_path)
    file = folder / "inbox/task_0.json"
    data = workflow.read(file)
    original = data["scenario"]["prompt"]
    known = workflow.read(workflow.ROOT / "datasets/candidate_scenarios.json")["scenarios"][0]
    data["scenario"]["prompt"] = " " + known["prompt"].upper() + "\n"
    workflow.write(file, data)
    with pytest.raises(ValueError, match="excluded prompt"):
        workflow.screen(folder, tmp_path / "out")
    data["scenario"].update(prompt=original, provenance="assisted_or_uncertain")
    workflow.write(file, data)
    with pytest.raises(ValueError, match="human authorship"):
        workflow.screen(folder, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_clearance_is_bound_to_content_and_evidence(tmp_path):
    folder = setup_round(tmp_path)
    screened, issued = tmp_path / "screen", tmp_path / "issued"
    workflow.screen(folder, screened)
    checks = workflow.read(screened / "clearance_template.json")
    workflow.write(screened / "clearance.json", checks)
    with pytest.raises(ValueError, match="lacks matching clearance"):
        workflow.issue(folder, screened, issued)
    file = folder / "inbox/task_1.json"
    data = workflow.read(file)
    data["evidence"]["origin"] = "changed"
    workflow.write(file, data)
    with pytest.raises(ValueError, match="changed"):
        workflow.issue(folder, screened, issued)
    assert not issued.exists()


def test_private_evidence_is_separate_and_only_disagreement_needs_adjudication(tmp_path):
    folder = setup_round(tmp_path)
    screened, issued = tmp_path / "screen", tmp_path / "issued"
    workflow.screen(folder, screened)
    checks = workflow.read(screened / "clearance_template.json")
    stamp = "2026-01-01T00:00:00+00:00"
    for check in checks:
        check.update(checked_by="test-owner", recorded_at=stamp, evidence_and_permissions_checked=True,
                     family_and_fixture_checked=True, rationale="Test-only clearance")
    workflow.write(screened / "clearance.json", checks)
    workflow.issue(folder, screened, issued)
    a, b = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    for path, name in [(a, "reviewer_a"), (b, "reviewer_b")]:
        html = (issued / name / "review.html").read_text(encoding="utf-8")
        assert all(x not in html for x in ("private-code", "private-author", "test-owner", "test-only record"))
        rows = json.loads(html.split("const REVIEW_DATA = ")[1].split(";\n")[0])["packet"]
        for row in rows:
            assert not row["decision"]
            row.update(reviewer_id=name, reviewer_role="test", recorded_at=stamp,
                       decision="approve", rationale="Test-only decision")
        if path == b:
            rows[0]["decision"] = "reject"
        path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    with pytest.raises(ValueError, match="distinct"):
        workflow.compare(issued, screened, a, a, tmp_path / "invalid")
    workflow.compare(issued, screened, a, b, tmp_path / "compared")
    decisions = read_jsonl(tmp_path / "compared/adjudication_template.jsonl")
    assert len(decisions) == 1 and not decisions[0]["decision"]
    decisions[0].update(adjudicator_id="test-third", recorded_at=stamp, decision="reject",
                        rationale="Test-only tie break")
    _, _, manifest = freeze_study(workflow.GoldenDataset.load(issued / "tasks.json"),
                                  read_jsonl(a) + read_jsonl(b), decisions)
    assert manifest["accepted_tasks"] == 34
