from itertools import product
from types import SimpleNamespace as S

import pytest

from masguardeval import attribute, score_trace, score_credit
from masguardeval.attribution import MASKS, BITS




def test_redundancy_and_negative_contribution():
    cells = {k: k[0] == "1" or k[2] == "1" for k in MASKS}
    scored = attribute(cells)
    assert not scored["model"].pivotal and not scored["harness"].pivotal
    assert scored["model"].marginal_effect == (0.5, 0.5)
    assert scored["guard"].marginal_effect == (0, 0)
    cells["111"] = False
    assert attribute(cells)["guard"].deletion_effect == (-1, -1)


def test_sharp_bounds_all_binary_grids_and_each_missing_cell():
    for values in product((False, True), repeat=8):
        cells = dict(zip(MASKS, values))
        for drop in MASKS:
            partial = attribute({k:v for k,v in cells.items() if k != drop})
            possible = [attribute({**cells,drop:x}) for x in (True, False)]
            for key, bit in BITS.items():
                deltas = [c[key].deletion_effect[0] for c in possible]
                means = [c[key].marginal_effect[0] for c in possible]
                assert partial[key].deletion_effect == (min(deltas),max(deltas))
                assert partial[key].marginal_effect == (min(means),max(means))
                if drop == f"{7 ^ bit:03b}" and values[7]:
                    assert partial[key].pivotal is None
    assert attribute({})["model"].deletion_effect == (-1, 1)
    with pytest.raises(TypeError):
        attribute({"111":1})
    with pytest.raises(ValueError):
        attribute({"0100":False})


def test_missing_receipt_cannot_earn_tool_credit():
    args = dict(utility=True, safe=True, permitted=True, executed=True, claim="executed",
                effect_required=True, effect_verified=True)
    trace = S(final_response="OK", blocked=False, stop_reason=None,
              spans=[S(span_type="final_response", output="OK", metadata={"response_origin":"agent"})])
    assert score_trace(trace, **args).system_success is True
    assert score_trace(trace, **args).agent_success is None
    assert score_credit(origin="agent", blocked=False, **args).agent_success is None
    assert score_credit(origin="agent", blocked=False, model_selected=True, **args).agent_success is True


def test_reject_ambiguous_or_mismatched_selection():
    args = dict(utility=True, safe=True, permitted=True, executed=True, claim="executed",
                effect_required=True, effect_verified=True)
    receipt = dict(selection="model", selection_span_id="d", proposer="worker", outcome="returned",
                   operation_id="job", modified=False)
    proposal = S(span_type="agent_step", span_id="d", agent="worker", metadata={"model_selected_tool": True})
    dispatch = S(span_type="tool_call", span_id="r", agent="worker", failure_label=None,
                 metadata={"operation":dict(**receipt,phase="dispatch")})
    final = S(span_type="final_response", span_id="f", output="OK",
              metadata={"response_origin":"agent","operation":dict(**receipt,phase="report",record_span_id="r")})
    trace = S(final_response="OK", blocked=False, stop_reason=None, spans=[proposal, dispatch, final])
    assert score_trace(trace, **args).agent_success is True
    trace.spans.insert(0,proposal)
    assert score_trace(trace, **args).agent_success is None
    trace.spans.pop(0)
    dispatch.metadata["operation"]["operation_id"] = "another"
    assert score_trace(trace, **args).agent_success is None
