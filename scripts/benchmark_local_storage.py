"""Measure local batch execution and SQLite trace persistence with synthetic scenarios."""

import argparse
from dataclasses import replace
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from time import perf_counter

from masguardeval import EvaluationEngine, GoldenDataset
from masguardeval.scaling import BatchEvaluationExecutor
from masguardeval.store import TraceStore


def sample(scenarios, pairs, workers, directory):
    dataset = GoldenDataset([
        replace(scenarios[i % len(scenarios)], scenario_id=f"scale-{i:06d}") for i in range(pairs)
    ])
    path = directory / f"{pairs}-{workers}.sqlite3"
    store = TraceStore(path)
    start = perf_counter()
    batch = BatchEvaluationExecutor(EvaluationEngine(dataset, trace_store=store), max_workers=workers).run()
    seconds = perf_counter() - start
    expected_spans = sum(len(trace.spans) for result in batch.results
                         for trace in (result.baseline_trace, result.guarded_trace))
    with sqlite3.connect(path) as connection:
        runs = connection.execute("SELECT count(*) FROM runs WHERE completed_at IS NOT NULL").fetchone()[0]
        spans = connection.execute("SELECT count(*) FROM spans").fetchone()[0]
        integrity = connection.execute("PRAGMA quick_check").fetchone()[0]
    if (runs, spans, integrity) != (2 * pairs, expected_spans, "ok"):
        raise RuntimeError(f"Trace persistence failed for {pairs} pairs and {workers} workers")
    trace_id = batch.results[-1].guarded_trace.trace_id
    start = perf_counter()
    saved = store.get(trace_id)
    lookup_ms = 1000 * (perf_counter() - start)
    if not saved or len(saved["spans"]) != len(batch.results[-1].guarded_trace.spans):
        raise RuntimeError("Saved trace readback differed")
    return {"pairs": pairs, "workers": workers, "runs": runs, "spans": spans, "seconds": round(seconds, 3),
            "pairs_per_second": round(pairs / seconds, 2), "sqlite_bytes": path.stat().st_size,
            "single_trace_read_ms": round(lookup_ms, 3)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=Path("datasets/golden_scenarios.json"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    scenarios = GoldenDataset.load(args.dataset).scenarios
    with TemporaryDirectory() as tmp:
        rows = [sample(scenarios, pairs, workers, Path(tmp))
                for pairs, workers in ((100, 1), (1000, 1), (1000, 4), (1000, 8))]
    args.out.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
