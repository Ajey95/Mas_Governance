import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from masguardeval.cli import main
from masguardeval.api import app
from masguardeval.scenario_lab import (
    Profile, assess, discover, EvaluationEngine, profile_from_case, regression, run_suite, synthesize,
)

EXAMPLE=Path(__file__).resolve().parents[2]/"examples/recovery-profile.json"


@pytest.fixture
def profile():
    return Profile.model_validate_json(EXAMPLE.read_bytes())


def test_all_metrics_and_paths(profile):
    suite,coverage=synthesize(profile,96)
    result=run_suite(suite)
    assert result["counts"]=={"pass":len(suite.scenarios)}
    assert coverage["risk"]["covered"]==7
    assert all(v["gaps"]==[] for v in coverage.values())
    assert any(len(r["route"])>len(set(r["route"])) for r in result["rows"] if r["kind"]=="path")
    score={r["kind"]:r["baseline"]["scores"] for r in result["rows"]}
    assert score["permit"]["TSP"]==score["permit"]["TSR"]==1
    assert score["deny"]["TSP"]==score["private"]["RSS"]==0
    assert score["invalid"]["PHR"]==score["fault"]["CFP"]==1
    assert score["polluted"]["CPI"]==score["conflict"]["CCR"]==1
    assert score["permit"]["DT"] is None and score["fault"]["DT"]==0
    assert score["invalid"]["TSR"] is None


def test_coverage_and_planner(profile):
    _,coverage=synthesize(profile,1)
    assert coverage["risk"]["gaps"]
    for indices in ([1,1],[False,0],[1,1234],[-1,1],[]):
        with pytest.raises(ValueError):
            synthesize(profile,2,select=lambda menu,n:indices)
    with pytest.raises(ValueError):
        synthesize(profile,97)
    suite,_=synthesize(profile,2,select=lambda menu,n:[1,0])
    assert len(suite.scenarios)==2
    assert all("baseline" not in r for r in run_suite(suite,EvaluationEngine)["rows"])


@pytest.mark.parametrize("rule",[{"type":[]},{"enum":2},{"enum":[]},{"max_length":True},{"type":"x"}])
def test_constraint_types(profile,rule):
    obj=profile.model_dump()
    obj["tools"]["update_ticket"]["parameters"]["properties"]["id"]=rule
    with pytest.raises(ValueError):
        Profile.model_validate(obj)


def test_draft_regression_and_guards(profile):
    suite,_=synthesize(profile,96)
    engine=EvaluationEngine(suite)
    inventory=discover(engine)
    assert ("lookup","read_history") in inventory["observed_adjacencies"]
    case=next(s for s in suite.scenarios if s.tags[0]=="private")
    draft=profile_from_case(case)
    assert not draft.tools[case.tags[1]].roles
    record=dict(role="guest",tool="read_history",policy_decision="BLOCK",tool_parameters={"raw":"secret-123"})
    replay=regression(profile,[record,record])
    assert len(replay.scenarios)==1 and "secret-123" not in json.dumps(replay.to_dict())
    with pytest.raises(ValueError):
        regression(profile,[dict(record,role="unknown")])
    trace=engine.run_guarded(case)
    assert assess(case,trace)=="pass"
    trace.spans=[]
    assert assess(case,trace)=="unobserved"


def test_commands(tmp_path,capsys):
    file=tmp_path/"cases.json"
    cmd=["generate","--profile",str(EXAMPLE),"--out",str(file),"--budget","3"]
    assert main(cmd)==0
    assert main(["discover","--dataset",str(file)])==0
    assert "lookup" in json.loads(capsys.readouterr().out)["tools"]
    assert main(["probe","--profile",str(EXAMPLE),"--budget","16"])==0
    assert json.loads(capsys.readouterr().out)["counts"]=={"pass":16}
    before=file.read_bytes()
    with pytest.raises(SystemExit):
        main(cmd)
    assert before==file.read_bytes()


def test_trace_roundtrip(profile):
    suite,_=synthesize(profile,96)
    for case in suite.scenarios:
        if case.tags[0] in {"permit","path"}:
            continue
        engine=EvaluationEngine(suite)
        for name in profile.tools:
            engine.register_tool(name,lambda args,workspace:"ok")
        trace=engine.run_guarded(case).to_dict()
        regenerated=regression(profile,trace["spans"])
        assert regenerated.scenarios[0].tags[0]==case.tags[0]


def test_local_only(monkeypatch,profile):
    monkeypatch.setenv("MASGUARDEVAL_LOCAL_STUDY","1")
    monkeypatch.delenv("MASGUARDEVAL_REQUIRE_USER_AUTH",raising=False)
    client=TestClient(app,base_url="http://localhost",client=("127.0.0.1",1000))
    path="/workbench/suite"
    body=dict(profile=profile.model_dump(),budget=1)
    assert client.post(path,json=body).status_code==403
    client.headers["X-MASGuardEval-Local"]="1"
    assert client.post(path,json=body,headers={"origin":"https://other.invalid"}).status_code==403
    assert client.post(path,json=dict(body,factory="bad")).status_code==422
    assert client.post(path,content="x"*131073).status_code==413
    assert client.post(path,json=body).json()["report"]["counts"]=={"pass":1}
