from fastapi.testclient import TestClient

from masguardeval.official_site import GUIDES, app


def test_public_site_serves_guides_without_evaluation_api():
    client = TestClient(app)
    for path in ("/", "/docs/", "/tutorials/", "/examples/", "/method/"):
        response = client.get(path)
        assert response.status_code == 200
        assert "MASGuardEval" in response.text
    assert client.get("/health").json()["surface"] == "official_site"
    for path in ("/dashboard", "/runs", "/scenarios", "/user-login", "/openapi.json"):
        assert client.get(path).status_code == 404
    assert client.post("/langgraph/nested-probe").status_code in (404, 405)


def test_public_guides_render_current_markdown_with_internal_navigation():
    client = TestClient(app)
    for slug in GUIDES:
        response = client.get(f"/docs/{slug}/")
        assert response.status_code == 200
        assert 'class="guide-body"' in response.text
        assert 'aria-label="Guide contents"' in response.text
    home = client.get("/docs/overview/").text
    assert 'href="/docs/quickstart/"' in home
    assert 'href="/docs/sdk/#run-your-agent-from-the-cli"' in home
    assert 'href="https://github.com/Ajey95/Mas_Governance/blob/main/examples/README.md"' in home
    assert client.get("/docs/unknown/").status_code == 404
    assert client.get("/docs/openapi.json").status_code == 404
    saved = client.get("/docs/api/openapi.json").json()
    assert saved["openapi"] == "3.1.0"
    assert "/evaluations/{scenario_id}/stream" in saved["paths"]


def test_public_site_explains_offline_task_review_without_exposing_private_packet():
    response = TestClient(app).get("/docs/task-review/")
    assert response.status_code == 200
    assert "Offline task review form" in response.text
    assert "independent" in response.text
    assert "datasets/task_review_packet_v3/offline_review_form.html" in response.text


def test_replay_is_a_reduced_snapshot_without_private_execution_data():
    client = TestClient(app)
    data = client.get("/traces.json").json()
    assert set(data) == {"cases", "tasks"}
    assert [c["id"] for c in data["cases"]] == [6, 5, 1, 7]
    for case in data["cases"]:
        assert set(case) == {"id", "arms"}
        for arm in case["arms"].values():
            assert set(arm) == {"passed", "changed", "model", "harness", "blocked", "errors"}
            assert all(type(v) in (int, bool) for v in arm.values())
    assert data["cases"][0]["arms"]["owner111"]["passed"]
    assert not data["cases"][0]["arms"]["owner011"]["passed"]
    assert len(data["tasks"]) == 17
    for task in data["tasks"]:
        assert set(task) == {"id", "suite", "clean", "interrupt"}
        assert task["suite"] in ("Slack", "Calendar")
        for mode in ("clean", "interrupt"):
            run = task[mode]
            assert set(run) == {"passed", "changed", "capped", "steps"}
            assert 1 <= len(run["steps"]) <= 5
            for step in run["steps"]:
                assert set(step) <= {"tool", "status", "ms", "tokensIn", "tokensOut"}
    assert [sum(t[mode]["passed"] for t in data["tasks"]) for mode in ("clean", "interrupt")] == [2, 5]
    for path in ("/research/transfer_followup/live.jsonl", "/reports/runs.sqlite3", "/traces", "/user-session"):
        assert client.get(path).status_code == 404
