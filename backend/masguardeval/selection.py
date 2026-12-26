"""Identify credit for a focal tool-name choice under a trusted two-selector protocol."""
from collections.abc import Iterable


def selection_credit(*, passed: bool, proposed: str | None, dispatched: str | None,
                     source: str | None) -> bool | None:
    """The model can receive credit only for its unchanged proposal.

    Reference selection is a bypass even if it agrees with the model. This
    does not attribute arguments, the reply, or the complete task to a model.
    Use only where a write was necessary and the selector is runner-owned.
    """
    if type(passed) is not bool or source not in ("model", "reference", "withhold", None):
        raise ValueError("Unknown result or selector")
    for name in (proposed, dispatched):
        if name is not None and (not isinstance(name, str) or not name.strip()):
            raise ValueError("Expected a tool name or missing evidence")
    if source == "withhold" and dispatched is not None:
        raise ValueError("Conflicting dispatch evidence")
    if not passed or source in ("reference", "withhold"):
        return False
    if proposed is None or dispatched is None:
        return None
    if proposed != dispatched:
        return False
    return True if source == "model" else None


def credit_bounds(results: Iterable[bool | None]) -> tuple[int, int]:
    """Sharp count bounds without a model for missing selectors or cross-row restrictions."""
    low = high = 0
    for value in results:
        if value is not None and type(value) is not bool:
            raise TypeError("Expected binary or unknown credit")
        low += value is True
        high += value is not False
    return low, high
