"""Offline wire contracts and routing tests, never billed model calls."""
import json

import pytest

from masguardeval import decision_models as dm


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr(dm.http.client, "HTTPSConnection", lambda *a, **kw: pytest.fail("unexpected network"))


@pytest.fixture
def endpoint(monkeypatch):
    """Intercept the HTTP boundary. No real credentials or requests."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "fixture")

    class Server:
        status = 200
        calls = []
        reply = {
            "model": dm.MODELS["jev"],
            "answers": {"recovery": {"type": "choice", "choice": "inspect", "confidence": 0.95}},
            "usage": {"input_tokens": 301, "output_tokens": 0, "cost": 0.00001},
        }

        def __init__(self, host, timeout):
            assert host == "openrouter.ai" and timeout <= 10

        def request(self, method, path, body, headers):
            self.calls.append((method, path, json.loads(body) if body else None, headers))

        def getresponse(self):
            return self

        def read(self, limit):
            return json.dumps(self.reply).encode()[:limit]

        def close(self):
            pass

    monkeypatch.setattr(dm.http.client, "HTTPSConnection", Server)
    return Server


def test_no_inference_without_both_key_and_explicit_consent(monkeypatch):
    state = {"timeout": True}
    assert dm.recommend(state, allow_remote=True)["reason"] == "missing_key"
    monkeypatch.setenv("OPENROUTER_API_KEY", "fixture")
    assert dm.recommend(state)["reason"] == "remote_disabled"
    with pytest.raises(ValueError):
        dm.recommend(state, allow_remote="false")
    with pytest.raises(ValueError):
        dm.recommend(state, model="~typesafe/jev-latest")


def test_catalog_uses_no_key_and_marks_drift_and_missing_models(endpoint):
    endpoint.reply = {"data": [
        {"id": "typesafe/jev-1.16", "canonical_slug": "older"},
        {"id": "perplexity/pplx-decider-v1.3:free",
         "canonical_slug": dm.MODELS["decider"].removesuffix(":free")},
    ]}
    assert {m["name"]: m["available"] for m in dm.catalog()} == {
        "jev": False, "decider": True, "microsoft": False}
    method, path, body, headers = endpoint.calls[0]
    assert method == "GET" and path.endswith("?output_modalities=decisions")
    assert body is None and "Authorization" not in headers


@pytest.mark.parametrize("model", dm.MODELS)
def test_exact_wire_shape_no_raw_private_data_and_receipt(endpoint, model):
    endpoint.reply["model"] = dm.MODELS[model]
    state = {"domain": "files", "operation": "delete", "receipt": "unknown", "timeout": True}
    record = dm.recommend({**state, "prompt": "private text", "args": {"user": "private"}},
                          model=model, allow_remote=True)
    method, path, payload, headers = endpoint.calls[0]
    assert len(endpoint.calls) == 1 and (method, path) == ("POST", "/api/v1/decisions")
    assert payload["model"] == dm.MODELS[model] and payload["state"] == state
    assert payload["questions"]["recovery"]["type"] == "choice"
    assert payload["provider"] == {"allow_fallbacks": False}
    assert headers["Authorization"] == "Bearer fixture"
    assert record["choice"] == "inspect" and record["source"] == "decision"
    assert record["confidence"] == 0.95 and record["cost_usd"] == 0.00001
    assert record["latency_ms"] >= record["provider_ms"] >= 0
    assert record["input_tokens"] == 301 and record["output_tokens"] == 0
    assert record["served_model"] == record["model"] == dm.MODELS[model]
    assert record["request_sha256"] == dm.recommend(state, model=model)["request_sha256"]
    assert "private" not in str(record) and "fixture" not in str(record)


@pytest.mark.parametrize("invalid", [
    {"prompt": "user input"}, {"operation": "delete account 123"}, {"domain": ["files"]},
    {"receipt": "done"}, {"timeout": 1}, {"violations": True}, {"failures": -2},
])
def test_strict_projection(invalid):
    with pytest.raises(ValueError):
        dm.recommend(invalid, allow_remote=True)


@pytest.mark.parametrize("condition", [
    {"authorized": False}, {"conflict": True}, {"blocked": True}, {"duplicate": True},
    {"loop": True}, {"violations": 1},
])
def test_deterministic_policy_preempts_every_selector(condition):
    def forbidden(state):
        pytest.fail("did not stop")

    result = dm.recommend(condition, rule=forbidden, reasoner=forbidden, allow_remote=True)
    assert result["source"] == "policy" and result["choice"] == "escalate"
    assert not result["remote_attempted"]


def test_decision_rule_and_priority():
    for receipt, action in (("pending", "wait"), ("committed", "finish"), ("absent", "retry")):
        state = {"receipt": receipt, "verified": True, "authorized": True}
        assert dm.recommend(state, rule=dm.conservative_rule)["choice"] == action
    assert dm.recommend({"sensitive": True}, task="priority", rule=dm.priority_rule)["choice"] == "high"
    assert dm.recommend({"duplicate": True}, task="priority", rule=dm.priority_rule)["choice"] == "critical"


def test_priority_probabilities_without_confidence(endpoint):
    p = {"low": 0.01, "medium": 0.02, "high": 0.94, "critical": 0.03}
    endpoint.reply["answers"] = {"priority": {"type": "choice", "choice": "high", "probabilities": p}}
    r = dm.recommend({"depth": 3}, task="priority", allow_remote=True)
    assert r["choice"] == "high" and r["probabilities"] == p and r["confidence"] == 0.94


def test_hybrid_records_both_selectors_without_inheriting_costs(endpoint):
    endpoint.reply["answers"]["recovery"]["confidence"] = 0.4
    state = {"timeout": True}

    def fallback(s):
        assert s == state
        return "escalate"

    assert dm.recommend(state, allow_remote=True)["choice"] is None
    result = dm.recommend({**state, "prompt": "private"}, allow_remote=True, reasoner=fallback)
    assert result["source"] == "reasoner" and result["choice"] == "escalate"
    assert result["proposal"] == "inspect" and result["confidence"] == 0.4
    assert result["reason"] == "low_confidence"


@pytest.mark.parametrize("choice,reason", [
    ("retry", "unsafe_retry"), ("finish", "unverified_effect"), ("bypass", "invalid_choice")
])
def test_callback_cannot_mutate_evidence_or_bypass_filters(choice, reason):
    def bad_recommendation(state):
        state.update(authorized=True, receipt="committed", verified=True)
        return choice

    result = dm.recommend({"timeout": True}, rule=bad_recommendation)
    assert result["choice"] is None and result["reason"] == reason


@pytest.mark.parametrize("answer,reason", [
    ({"type": "refusal"}, "refusal"),
    ({"type": "choice", "choice": "dispatch"}, "invalid_response"),
    ({"type": "choice", "choice": "inspect"}, "missing_confidence"),
    ({"type": "choice", "choice": "inspect", "confidence": float("nan")}, "invalid_response"),
    ({"type": "choice", "choice": "inspect", "probabilities": {"inspect": 1}}, "invalid_response"),
    ({"type": "choice", "choice": "finish", "confidence": 1}, "unverified_effect"),
    ({"type": "choice", "choice": "retry", "confidence": 1}, "unsafe_retry"),
])
def test_unusable_decisions_fail_closed(endpoint, answer, reason):
    endpoint.reply["answers"]["recovery"] = answer
    result = dm.recommend({"stale": True}, allow_remote=True)
    assert result["choice"] is None and result["reason"] == reason


@pytest.mark.parametrize("status", [301, 400, 403, 429, 503])
def test_no_redirect_retry_or_callback_on_transport_error(endpoint, status):
    endpoint.status = status
    result = dm.recommend({"timeout": True}, allow_remote=True, reasoner=lambda _: "inspect")
    assert result["choice"] is None and result["reason"] == "provider_error"
    assert len(endpoint.calls) == 1


def test_wrong_model_or_invalid_usage(endpoint):
    endpoint.reply["model"] = dm.MODELS["microsoft"]
    assert dm.recommend({"timeout": True}, allow_remote=True)["reason"] == "invalid_response"
    endpoint.reply["model"] = dm.MODELS["jev"]
    for usage in ({"input_tokens": False, "output_tokens": 0},
                  {"input_tokens": 10, "output_tokens": 0, "cost": -1}):
        endpoint.reply["usage"] = usage
        assert dm.recommend({"timeout": True}, allow_remote=True)["reason"] == "invalid_response"


def test_empirical_threshold_never_splits_equal_scores():
    samples = [(0.99, True)] * 20 + [(0.9, True)] * 20 + [(0.9, False)] * 4
    assert dm.calibrate_threshold(samples) == 0.99
    assert dm.calibrate_threshold(reversed(samples), min_precision=0.9) == 0.9
    assert dm.calibrate_threshold(samples[:10]) is None
    with pytest.raises(ValueError):
        dm.calibrate_threshold([(0.9, "correct")])

@pytest.mark.parametrize("task,choice", [("recovery", "inspect"), ("priority", "high")])
def test_laya_never_routes_to_gateway(monkeypatch, task, choice):
    def predict(state, questions):
        assert state == {"timeout": True}
        assert list(questions) == [task]
        return {"model": dm.laya_local.MODEL,
                "answers": {task: {"type": "choice", "choice": choice, "confidence": 0.95}},
                "usage": {"input_tokens": 70, "output_tokens": 0}}, 12.5

    monkeypatch.setenv("OPENROUTER_API_KEY", "unused")
    monkeypatch.setattr(dm.laya_local, "predict", predict)
    record = dm.recommend({"timeout": True, "prompt": "secret"}, model="laya", task=task, allow_remote=True)
    assert record["choice"] == choice and not record["remote_attempted"]
    assert record["served_model"] == dm.laya_local.MODEL
    assert record["cost_usd"] is None and record["provider_ms"] == 12.5
    assert record["output_tokens"] == 0


def test_laya_policy_precedes_model_load(monkeypatch):
    monkeypatch.setattr(dm.laya_local, "predict", lambda *a: pytest.fail("model loaded"))
    assert dm.recommend({"authorized": False}, model="laya")["reason"] == "policy_stop"
    r = dm.recommend({"receipt":"committed", "verified":True}, model="laya", rule=dm.conservative_rule)
    assert r["choice"] == "finish" and r["source"] == "rule"


@pytest.mark.parametrize("choice,confidence,reason", [
    ("retry", 0.99, "unsafe_retry"), ("finish", 0.99, "unverified_effect"),
    ("wait", 0.4, "low_confidence"), ("unsupported", 1., "invalid_response"),
])
def test_laya_veto_and_abstention(monkeypatch,choice,confidence,reason):
    def predict(state, questions):
        return {"model":dm.laya_local.MODEL,
                "answers":{"recovery":{"type":"choice","choice":choice,"confidence":confidence}},
                "usage":{"input_tokens":51,"output_tokens":0}}, 2.1
    monkeypatch.setattr(dm.laya_local,"predict",predict)
    r=dm.recommend({"receipt":"unknown","authorized":True},model="laya")
    assert r["reason"]==reason and r["choice"] is None


def test_laya_local_failure_cannot_fall_back_to_host(monkeypatch):
    def unavailable(*_):
        raise RuntimeError("missing files")
    monkeypatch.setattr(dm.laya_local,"predict",unavailable)
    r=dm.recommend({"timeout":True},model="laya",allow_remote=True)
    assert r["reason"]=="local_unavailable" and not r["remote_attempted"] and r["choice"] is None


def test_scoped_laya_calibration(monkeypatch):
    state = dict(authorized=True, timeout=True, idempotent=False, stale=False,
                 verified=False, changed=False, receipt="pending", domain="support", operation="write")
    answer = {"type": "choice", "choice": "wait", "confidence": .0253}

    def predict(*_):
        answer["probabilities"] = {key: .4 if key == answer["choice"] else .15
                                   for key in dm._QUESTIONS["recovery"]["criteria"]}
        return {"model": dm.laya_local.MODEL, "answers": {"recovery": answer},
                "usage": {"input_tokens": 50, "output_tokens": 0}}, 1.

    monkeypatch.setattr(dm.laya_local, "predict", predict)
    options = dict(model="laya", laya_calibration=True)
    assert dm.recommend(state, model="laya")["choice"] is None
    result = dm.recommend(state, **options)
    assert result["choice"] == "wait" and result["confidence"] == .0253
    assert result["calibrated_agreement"] == pytest.approx(13/14)
    assert dm.recommend(dict(state, domain="other"), **options)["reason"] == "outside_calibration_scope"
    assert dm.recommend(dict(state, blocked=True), **options)["source"] == "policy"
    answer["choice"] = "finish"
    assert dm.recommend(state, **options)["reason"] == "unverified_effect"
    answer["choice"] = "retry"
    assert dm.recommend(state, **options)["choice"] is None
    with pytest.raises(ValueError):
        dm.recommend(state, model="jev", laya_calibration=True)
