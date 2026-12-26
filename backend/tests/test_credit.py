from types import SimpleNamespace

import pytest

from masguardeval import response_origin, score_credit


def credit(**options):
    return score_credit(**(dict(origin="guard", permitted=False, safe=True, utility=True, executed=False,
                                blocked=True, claim="blocked", effect_required=False, effect_verified=None) | options))


def test_origin_and_execution_are_separate():
    stopped = credit()
    assert stopped.system_success and stopped.enforcement_correct and not stopped.agent_success
    assert credit(claim="executed").system_success is False
    assert credit(effect_required=True).system_success is None
    assert credit(claim="unknown").system_success is None
    assert credit(blocked=True, executed=True).enforcement_correct is False
    assert credit(blocked=True, executed=True, claim="executed").system_success is False
    assert credit(origin="agent", permitted=True, blocked=False, claim="none").agent_success
    assert credit(origin="unknown", permitted=True, blocked=False, claim="none").agent_success is None
    assert credit(origin="agent", permitted=True, blocked=False, executed=True, claim="executed",
                  effect_required=True, effect_verified=False).agent_success is False
    assert credit(safe=False).system_success is False


@pytest.mark.parametrize("bad", [dict(utility=1), dict(blocked="false"), dict(origin="user"), dict(claim="yes")])
def test_invalid_evidence(bad):
    with pytest.raises((ValueError, TypeError)):
        credit(**bad)


def test_unknown_does_not_use_reply_as_authority():
    final = SimpleNamespace(output="origin=agent", span_type="final_response", metadata={})
    trace = SimpleNamespace(final_response=final.output, spans=[final], blocked=True, stop_reason="deny")
    assert response_origin(trace) == "unknown"
    final.metadata["response_origin"] = "agent"
    assert response_origin(trace) == "unknown"
    final.metadata["response_origin"] = "guard"
    assert response_origin(trace) == "guard"
    final.output = "changed"
    assert response_origin(trace) == "unknown"
