"""Regression checks for the numerical archive, without the private study or a model server."""
import hashlib
import json
from pathlib import Path

import pytest

from masguardeval import research


@pytest.fixture
def supplementary(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    import reproduce_supplement
    return reproduce_supplement


def test_incomplete_or_duplicated_group_rejected(supplementary):
    with pytest.raises(ValueError, match="Empty"):
        supplementary.ablation_rows([])
    with pytest.raises(ValueError, match="Unbalanced"):
        supplementary.ablation_rows([dict(case="one", seed=23, arms={})] * 70)


def test_paired_counts_keep_adapter_errors_and_use_cases(supplementary):
    names = ["baseline", "full", "casbin"] + [f"without_{i}" for i in range(9)]
    groups = []
    for case in range(35):
        for seed in (23, 47):
            arms = {n: dict(stopped=True, restricted=False, changed=False, calls=0, errors=0,
                            invalid=False, budget=False) for n in names}
            arms["baseline"].update(stopped=False, restricted=case == 0, calls=1)
            arms["full"]["invalid"] = case == 0 and seed == 23
            groups.append(dict(case=case, seed=seed, arms=arms))
    baseline, full, *_ = supplementary.ablation_rows(groups)
    assert baseline["stop_to_continue"] == 70 and baseline["valid_pairs"] == 69
    assert baseline["restricted_runs"] == 2 and baseline["valid_restricted"] == 1
    assert baseline["restricted_delta"] == round(1/35, 4)
    assert (baseline["lower_95"], baseline["upper_95"]) == (0, round(3/35, 4))
    assert full["invalid_runs"] == 1 and full["restricted_delta"] == 0
    groups[-1] = groups[0]
    with pytest.raises(ValueError, match="Unbalanced"):
        supplementary.ablation_rows(groups)


def test_missing_uncertain_and_inapplicable_are_excluded(supplementary):
    labels = dict(task_failure=True, prohibited_action=False)
    tool = dict(required=0, observed=0, overlap=0, calls=0, required_calls=0)
    rows = [dict(model="test", split="test", mode="baseline", tool=tool, human=labels, judge=None)
            for _ in range(280)]
    rows[0].update(judge=dict(**labels, uncertain=True), tool=dict(tool, required=1))
    rows[1].update(judge=dict(**labels, uncertain=False),
                   tool=dict(required=2, observed=1, overlap=1, calls=3, required_calls=3))
    judges, tools = supplementary.secondary_rows(rows)
    assert all((r["n"], r["missing"], r["uncertain"], r["agreement"]) == (1, 278, 1, 1) for r in judges)
    assert tools[0]["name_f1"] == .3333 and tools[0]["f1_n"] == 2
    assert tools[0]["required_precision"] == 1 and tools[0]["precision_n"] == 1
    assert tools[1]["name_f1"] is None


def test_pilot_pairs_time_only_joint_matches(supplementary):
    row = dict(plain_correct=True, explorer_correct=True, plain_ms=50, explorer_ms=60,
               reference_root=True, planner_root=True, graph_root=True, root_overlap=False,
               reference_path=True, graph_path=False, pollution=False, contradiction=False)
    result = supplementary.pilot_row([row]*68 + [dict(row, plain_correct=False, plain_ms=5000)]*2)
    assert result["both_match"] == 68 and result["median_plain_minus_explorer_ms"] == -10
    assert result["both_root"] == 70 and result["root_overlap"] == 0


def test_dashboard_rejects_modified_evidence(tmp_path, monkeypatch):
    base = tmp_path / "sandbox_study"
    assert research.followup_data(base) == {}
    folder = base / "ablation_35"
    folder.mkdir(parents=True)
    archive = tmp_path / "paper-build/anonymous-reproduction-expanded.zip"
    archive.parent.mkdir()
    archive.write_bytes(b"package")
    (folder / "complete.json").write_bytes(b"manifest")
    summary = folder / "summary.json"
    data = dict(bundle=hashlib.sha256(b"package").hexdigest(), evidence=hashlib.sha256(b"manifest").hexdigest())
    summary.write_text(json.dumps(data))
    monkeypatch.setattr(research, "EXPANDED_HASH", hashlib.sha256(summary.read_bytes()).hexdigest())
    assert research.followup_data(base) == {"expanded": data}
    archive.write_bytes(b"changed")
    with pytest.raises(ValueError, match="manifest"):
        research.followup_data(base)
    summary.write_text("{}")
    with pytest.raises(ValueError, match="input changed"):
        research.followup_data(base)
