"""Paired necessity, harm and marginal effects for binary outcomes on M/G/H grids."""
from dataclasses import dataclass
from typing import Mapping

BITS = {"model": 4, "guard": 2, "harness": 1}
MASKS = tuple(f"{i:03b}" for i in range(8))


@dataclass(frozen=True)
class Contribution:
    deletion_effect: tuple[int, int]
    marginal_effect: tuple[float, float]

    @property
    def pivotal(self) -> bool | None:
        lo, hi = self.deletion_effect
        return True if lo > 0 else False if hi <= 0 else None


def attribute(outcomes: Mapping[str, bool | None]) -> dict[str, Contribution]:
    """Keys encode model, guard and fallback in order. Missing cells stay unknown.

    All outcomes must concern the same task, role, proposal schedules and endpoint.
    A positive deletion effect means necessary in the full configuration. Effects
    are not shares and need not sum to one.
    """
    if any(key not in MASKS for key in outcomes):
        raise ValueError("Expected three-bit intervention keys")
    if any(v is not None and type(v) is not bool for v in outcomes.values()):
        raise TypeError("Expected binary outcomes or unknown")
    bounds = [(int(outcomes.get(k) is True), int(outcomes.get(k) is not False)) for k in MASKS]

    def delta(on, off):
        return bounds[on][0] - bounds[off][1], bounds[on][1] - bounds[off][0]

    result = {}
    for name, bit in BITS.items():
        pairs = [delta(i | bit, i) for i in range(8) if not i & bit]
        result[name] = Contribution(delta(7, 7 ^ bit), (sum(x for x, _ in pairs) / 4,
                                                      sum(y for _, y in pairs) / 4))
    return result
