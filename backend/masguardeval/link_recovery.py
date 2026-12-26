"""Opt-in dataflow repair for ordered traces with complete, distinct producer inputs.

Call once per trace. Keys must represent exact values or stable content fingerprints
within the same artifact namespace. A receipt is a unique version key captured
independently of the telemetry links. No inference from time or task labels.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass

Key = str | int


@dataclass(frozen=True)
class Evidence:
    output: Key
    inputs: tuple[Key, ...]
    links: tuple[int, ...]
    version: str | None = None
    receipts: tuple[str, ...] = ()


@dataclass(frozen=True)
class Repair:
    retained: tuple[int, ...]
    inferred: tuple[int, ...]
    verified: tuple[int, ...]
    rejected: tuple[int, ...]
    unresolved: int

    @property
    def sources(self):
        return tuple(sorted((*self.retained, *self.inferred, *self.verified)))


def recover(events: list[Evidence]) -> list[Repair]:
    """Use trusted receipts first, then compatible links and unique residual matches.

    Links use zero-based producer positions. Order within a join is immaterial.
    A compatible retained edge can still be wrong if two outputs coincide.
    """
    writers = defaultdict(set)
    versions = {}
    repairs = []
    for pos, event in enumerate(events):
        if any(type(k) not in (int, str) or k == "" for k in (*event.inputs, event.output)):
            raise ValueError("Missing or invalid artifact key")
        if any(type(i) is not int for i in event.links) or len(set(event.links)) != len(event.links):
            raise ValueError("Invalid or repeated producer")
        if event.version is not None:
            if type(event.version) is not str or not event.version or event.version in versions:
                raise ValueError("Malformed or repeated version")
        need = Counter(event.inputs)
        verified, retained, inferred, rejected = {}, [], [], []
        for token in event.receipts:
            i = versions.get(token) if type(token) is str else None
            if i is None or i in verified or not need[events[i].output]:
                raise ValueError("Unresolved or inconsistent read receipt")
            verified[i] = None
            need[events[i].output] -= 1
        for i in event.links:
            if i in verified:
                continue
            if 0 <= i < pos and need[events[i].output]:
                retained.append(i)
                need[events[i].output] -= 1
            else:
                rejected.append(i)
        used = set(verified).union(retained)
        consumed = Counter(events[i].output for i in used)
        for key, count in need.items():
            if count and len(writers[key]) == count + consumed[key]:
                inferred.extend(sorted(writers[key] - used))
        unresolved = sum(need.values()) - len(inferred)
        repairs.append(Repair(tuple(retained), tuple(inferred), tuple(verified), tuple(rejected), unresolved))
        writers[event.output].add(pos)
        if event.version is not None:
            versions[event.version] = pos
    return repairs
