import json

from fastapi.testclient import TestClient
from pydantic import TypeAdapter

from masguardeval import api
from masguardeval.api_contract import Comparison, Dashboard, Error, Graph, StreamComplete, TracePayload
from masguardeval.models import Span
from masguardeval.store import TraceStore


def test_openapi_contract_and_executed_requests(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "trace_store", TraceStore(str(tmp_path / "contract.sqlite3")))
    monkeypatch.setenv("MASGUARDEVAL_APPROVAL_TOKEN", "local-test")
    with TestClient(api.app) as client:
        document = client.get("/openapi.json").json()
        assert document == json.loads((api.ROOT / "docs/openapi.json").read_text(encoding="utf-8"))
        assert document["components"]["securitySchemes"]["ApprovalBearer"]["scheme"] == "bearer"
        assert document["paths"]["/approvals"]["get"]["security"] == [{"ApprovalBearer": []}]
        assert "requestBody" in document["paths"]["/workbench/compare"]["post"]
        assert all(item["description"] and item["tags"]
                   for operations in document["paths"].values() for item in operations.values())
        contents = document["paths"]["/evaluations/{scenario_id}/stream"]["post"]["responses"]["200"]["content"]
        assert set(contents) == {"text/event-stream"}

        def check(model, path, method="GET"):
            response = client.request(method, path)
            assert response.status_code == 200, response.text
            return TypeAdapter(model).validate_python(response.json())

        check(Dashboard, "/dashboard")
        comparison = check(Comparison, "/evaluations/auth_001", "POST")
        trace_id = comparison["guarded_trace"]["trace_id"]
        check(TracePayload, f"/runs/{trace_id}")
        check(Graph, f"/runs/{trace_id}/graph")
        assert client.get("/approvals").headers["www-authenticate"] == "Bearer"
        assert client.get("/approvals", headers={"Authorization": "Bearer local-test"}).json() == []
        unknown = client.post("/evaluations/missing")
        assert unknown.status_code == 404
        TypeAdapter(Error).validate_python(unknown.json())
        stream = client.post("/evaluations/cascade_001/stream?mode=baseline")
        assert stream.headers["content-type"].startswith("text/event-stream")
        frames = stream.text.strip().split("\n\n")
        for frame in frames[:-1]:
            assert frame.startswith("event: span\ndata: ")
            TypeAdapter(Span).validate_json(frame.split("data: ", 1)[1])
        assert frames[-1].startswith("event: complete\ndata: ")
        TypeAdapter(StreamComplete).validate_json(frames[-1].split("data: ", 1)[1])
