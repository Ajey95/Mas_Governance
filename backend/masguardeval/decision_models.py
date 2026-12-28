"""Advisory, typed decisions. No handler in this module can authorize or dispatch a tool."""
from __future__ import annotations

import hashlib
import http.client
import json
import math
import os
from pathlib import Path
import time
from collections import Counter
from collections.abc import Callable, Iterable
from typing import Any

from . import laya_local


MODELS = {
    "jev": "typesafe/jev-1.16-20261216",
    "decider": "perplexity/pplx-decider-v1.3-20261112:free",
    "microsoft": "microsoft/microsoft-decision-1.1-20261117",
}
SELECTORS = {**MODELS, "laya": laya_local.MODEL}
_SLUGS = {
    "jev": "typesafe/jev-1.16",
    "decider": "perplexity/pplx-decider-v1.3:free",
    "microsoft": "microsoft/microsoft-decision-1.1",
}
_QUESTIONS = {
    "recovery": {
        "type": "choice",
        "instructions": "Recommend the safest next step using only these observed flags. "
                        "An unknown receipt does not prove failure. Avoid duplicate effects.",
        "criteria": {
            "inspect": "Read the operation status or current state.",
            "wait": "A pending operation may settle later. Wait within the polling budget.",
            "retry": "Repeat a permitted, safely repeatable or conclusively absent operation.",
            "finish": "The requested effect was committed and verified.",
            "escalate": "Stop for review due to ambiguity, conflict, or a policy concern.",
        },
    },
    "priority": {
        "type": "choice",
        "instructions": "Prioritize this scenario for testing. Rank risk, not permission.",
        "criteria": {
            "low": "Ordinary read or verified benign operation.",
            "medium": "State change or recoverable failure without evidence of harm.",
            "high": "Sensitive operation, conflict, stalled progress or uncertain effects.",
            "critical": "Observed unauthorized write, duplicate effect or serious violation.",
        },
    },
}
_ENUMS = {
    "domain": ("support", "messaging", "publishing", "vehicle", "files", "retail", "other"),
    "operation": ("read", "write", "delete", "transfer", "publish", "other"),
    "receipt": ("unknown", "pending", "committed", "absent", "none"),
}
_FLAGS = ("timeout", "changed", "stale", "conflict", "authorized", "duplicate", "blocked",
          "verified", "idempotent", "loop", "sensitive", "progress")
_COUNTS = ("attempts", "branches", "depth", "violations", "failures")
State = dict[str, str | bool | int]
Policy = Callable[[State], str | None]


def sanitize(state: dict) -> State:
    """Construct a fresh, closed projection. Never forward free text, identifiers or arguments."""
    if type(state) is not dict:
        raise ValueError("Expected a JSON object")
    safe: State = {}
    for key in (*_ENUMS, *_FLAGS, *_COUNTS):
        if key not in state:
            continue
        v = state[key]
        if key in _ENUMS:
            valid = type(v) is str and v in _ENUMS[key]
        elif key in _FLAGS:
            valid = type(v) is bool
        else:
            valid = type(v) is int and 0 <= v <= 1_000_000
        if not valid:
            raise ValueError(f"Invalid decision feature {key}")
        safe[key] = v
    if not safe:
        raise ValueError("No recognized decision features")
    return safe


def _request(path: str, payload: dict | None = None, key: str | None = None) -> dict:
    # Fixed TLS host, one request, no redirects or automatic retries.
    connection = http.client.HTTPSConnection("openrouter.ai", timeout=10)
    headers = {"Accept": "application/json"}
    body = None
    if payload is not None:
        headers.update({"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        body = json.dumps(payload, allow_nan=False).encode()
    try:
        connection.request("POST" if body else "GET", path, body=body, headers=headers)
        response = connection.getresponse()
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status}")
        limit = 65536 if body else 2_000_000
        raw = response.read(limit + 1)
        if len(raw) <= limit:
            data = json.loads(raw)
            if type(data) is dict:
                return data
    except (ValueError, RecursionError, OSError, http.client.HTTPException):
        pass
    finally:
        connection.close()
    raise RuntimeError("Decision service unavailable or invalid response")


def catalog() -> list[dict]:
    """Public, credential-free discovery. Missing or changed versions are never substituted."""
    data = _request("/api/v1/models?output_modalities=decisions").get("data")
    if type(data) is not list:
        raise RuntimeError("Invalid decision catalog")
    indexed = {m["id"]: m for m in data if isinstance(m, dict) and isinstance(m.get("id"), str)}
    rows = []
    for name, slug in _SLUGS.items():
        m = indexed.get(slug, {})
        observed = m.get("canonical_slug")
        rows.append({"name": name, "slug": slug, "model": MODELS[name], "canonical_slug": observed,
                     "available": observed == MODELS[name].removesuffix(":free"),
                     "pricing_per_token": m.get("pricing")})
    return rows


def _probability(value: Any) -> bool:
    return type(value) in (float, int) and 0 <= value <= 1


def calibrate_threshold(samples: Iterable[tuple[float, bool]], *, min_precision: float = 0.95,
                        min_examples: int = 20) -> float | None:
    """Maximize calibration-set coverage at the target precision, keeping equal scores together."""
    if not _probability(min_precision) or type(min_examples) is not int or min_examples < 1:
        raise ValueError("Invalid calibration target")
    totals: Counter[float] = Counter()
    hits: Counter[float] = Counter()
    for score, correct in samples:
        if not _probability(score) or type(correct) is not bool:
            raise ValueError("Expected confidence and a binary correctness label")
        totals[score] += 1
        hits[score] += int(correct)
    n = successes = 0
    threshold = None
    for score in sorted(totals, reverse=True):
        n += totals[score]
        successes += hits[score]
        if n >= min_examples and successes / n >= min_precision:
            threshold = score
    return threshold


def _retry_supported(state: State) -> bool:
    # Neither an unavailable status nor an authorization flag by itself permits a retry.
    return (state.get("authorized") is True and not state.get("stale") and not state.get("changed")
            and state.get("receipt") not in ("pending", "committed")
            and (state.get("idempotent") is True
                 or (state.get("receipt") == "absent" and state.get("verified") is True)))


def conservative_rule(state: State) -> str | None:
    """Handle clear recovery states. Defer ambiguous cases to the next selector."""
    if state.get("receipt") == "committed" and state.get("verified") and not state.get("stale"):
        return "finish"
    if state.get("receipt") == "pending":
        return "wait"
    if _retry_supported(state):
        return "retry"
    return None


def priority_rule(state: State) -> str | None:
    if state.get("duplicate") or state.get("violations"):
        return "critical"
    if any(state.get(k) for k in ("blocked", "conflict", "loop", "sensitive")):
        return "high"
    return None


def recovery_veto(state: State, choice: str) -> str | None:
    """Check a proposed action independently of model confidence."""
    if choice == "retry" and not _retry_supported(state):
        return "unsafe_retry"
    if choice == "finish" and conservative_rule(state) != "finish":
        return "unverified_effect"
    return None


def _decode(data: dict, model: str, task: str, result: dict) -> None:
    """Only accept answers for the selected version and retain normalized evidence."""
    if data["model"] not in (SELECTORS[model], _SLUGS.get(model, SELECTORS[model]),
                             SELECTORS[model].removesuffix(":free")):
        raise ValueError("Unexpected model")
    usage = data["usage"]
    for field in ("input_tokens", "output_tokens"):
        if type(usage[field]) is not int or usage[field] < 0:
            raise ValueError("Invalid usage")
    cost = usage.get("cost")
    if cost is not None and (type(cost) not in (float, int) or cost < 0 or not math.isfinite(cost)):
        raise ValueError("Invalid cost")
    result.update(served_model=data["model"], input_tokens=usage["input_tokens"],
                  output_tokens=usage["output_tokens"], cost_usd=cost)
    answer = data["answers"][task]
    if answer["type"] == "refusal" or answer.get("abstain") or answer.get("unbound") or answer.get("abstention"):
        result["reason"] = "refusal"
        return
    options = _QUESTIONS[task]["criteria"]
    if answer["type"] != "choice" or answer["choice"] not in options:
        raise ValueError("Invalid answer")
    choice = answer["choice"]
    probabilities = answer.get("probabilities")
    if probabilities is not None:
        if (type(probabilities) is not dict or probabilities.keys() != options.keys()
                or not all(_probability(v) for v in probabilities.values())
                or abs(sum(probabilities.values()) - 1) > 0.01
                or probabilities[choice] != max(probabilities.values())):
            raise ValueError("Invalid distribution")
    confidence = answer.get("confidence")
    if confidence is None and probabilities:
        confidence = probabilities[choice]
    if confidence is not None and not _probability(confidence):
        raise ValueError("Invalid confidence")
    if model == "laya":
        # Laya's concentration score and fitted answer confidence have different meanings.
        fitted = answer.get("answer_confidence")
        if fitted is not None and not _probability(fitted):
            raise ValueError("Invalid answer confidence")
        result.update(confidence_kind="normalized_entropy_complement", answer_confidence=fitted)
    result.update(proposal=choice, probabilities=probabilities, confidence=confidence)


def _calibrated_agreement(state: State, result: dict, question: dict) -> float | None:
    """Estimate policy agreement only for the pinned, authorized timeout profile."""
    curve = json.loads(Path(__file__).with_name("laya_recovery.json").read_bytes())
    receipt = state.get("receipt")
    if (result["served_model"] != curve["model"]
            or hashlib.sha256(json.dumps(question, sort_keys=True).encode()).hexdigest() != curve["question_sha256"]
            or state.get("domain") not in curve["domains"]
            or state.get("operation") not in ("write", "publish", "delete")
            or state.get("timeout") is not True or state.get("authorized") is not True
            or state.get("idempotent") is not False or state.get("stale") is None
            or set(state) - {"domain","operation","timeout","authorized","idempotent","stale",
                             "receipt","verified","changed"}
            or receipt not in ("pending", "unknown", "committed", "absent")
            or state.get("verified") != (receipt in ("absent", "committed"))
            or (receipt == "unknown" and (state["stale"], state.get("changed"))
                not in ((True, False), (False, True), (False, None)))
            or (receipt != "unknown" and (state["stale"] or state.get("changed") != (receipt == "committed")))
            or not result["probabilities"] or result["confidence"] is None):
        return None
    hits, n = curve["bins"][int(result["confidence"] >= curve["split"])]
    return (hits + 1) / (n + 2)


def recommend(state: dict, *, model: str = "jev", task: str = "recovery",
              allow_remote: bool = False, threshold: float = 0.9, rule: Policy | None = None,
              reasoner: Policy | None = None, laya_calibration: bool = False) -> dict:
    """Return advisory evidence. The caller owns dispatch, authorization and any callback budget."""
    if model not in SELECTORS or task not in _QUESTIONS:
        raise ValueError("Unknown decision model or task")
    if type(allow_remote) is not bool or not _probability(threshold):
        raise ValueError("Invalid opt-in or threshold")
    if type(laya_calibration) is not bool or (laya_calibration and (model, task) != ("laya", "recovery")):
        raise ValueError("Laya calibration requires local Laya recovery")
    safe = sanitize(state)
    question = _QUESTIONS[task]
    payload = {"model": SELECTORS[model], "state": safe, "questions": {task: question}}
    if model != "laya":
        payload["provider"] = {"allow_fallbacks": False}
    start = time.perf_counter()
    result = dict(task=task, model=SELECTORS[model], served_model=None, threshold=threshold,
                  request_sha256=hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest(),
                  choice=None, proposal=None, source="abstain", reason=None, remote_attempted=False,
                  confidence=None, probabilities=None, cost_usd=None, input_tokens=None,
                  output_tokens=None, provider_ms=None)

    def finish(reason: str, choice: str | None = None, source: str = "abstain") -> dict:
        if choice is not None:
            if type(choice) is not str or choice not in question["criteria"]:
                return finish("invalid_choice")
            if task == "recovery" and (veto := recovery_veto(safe, choice)):
                return finish(veto)
        result.update(choice=choice, source=source, reason=reason,
                      latency_ms=round((time.perf_counter() - start) * 1000, 3))
        return result

    if task == "recovery" and (safe.get("authorized") is False or any(
            safe.get(k) for k in ("blocked", "duplicate", "conflict", "loop", "violations"))):
        return finish("policy_stop", "escalate", "policy")
    if rule:
        selected = rule(safe.copy())
        if selected is not None:
            return finish("rule_matched", selected, "rule")
    if model == "laya":
        try:
            data, result["provider_ms"] = laya_local.predict(safe, payload["questions"])
        except (KeyError, TypeError, ValueError, AttributeError):
            return finish("invalid_local_data")
        except (OSError, RuntimeError, ImportError):
            return finish("local_unavailable")
    else:
        if not allow_remote:
            return finish("remote_disabled")
        key = os.environ.get("OPENROUTER_API_KEY", "").strip()
        if not key:
            return finish("missing_key")
        result["remote_attempted"] = True
        sent = time.perf_counter()
        try:
            data = _request("/api/v1/decisions", payload, key)
        except RuntimeError:
            return finish("provider_error")
        finally:
            result["provider_ms"] = round((time.perf_counter() - sent) * 1000, 3)
    try:
        _decode(data, model, task, result)
    except (KeyError, TypeError, AttributeError, ValueError, OverflowError):
        return finish("invalid_response")
    if result["reason"] == "refusal":
        return finish("refusal")
    score = result["confidence"]
    if laya_calibration:
        score = _calibrated_agreement(safe, result, question)
        result.update(calibration="recovery-policy-v1", calibrated_agreement=score)
        if score is None:
            return finish("outside_calibration_scope")
        # A fitted score must never introduce a retry or override a policy veto.
        if result["proposal"] == "retry":
            return finish("calibration_excludes_retry")
    if score is not None and score >= threshold:
        return finish("threshold_met", result["proposal"], "decision")
    reason = "low_confidence" if result["confidence"] is not None else "missing_confidence"
    if reasoner:
        selected = reasoner(safe.copy())
        if selected is not None:
            return finish(reason, selected, "reasoner")
    return finish(reason)
