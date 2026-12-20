
"""Measure HTTP overhead with two isolated workbenches and a real OTLP receiver."""
from __future__ import annotations

import argparse
from contextlib import ExitStack, contextmanager
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
from random import Random
from statistics import median, quantiles
import subprocess
import sys
import sysconfig
from tempfile import TemporaryDirectory
from time import monotonic, perf_counter_ns, sleep
from uuid import uuid4

import httpx


ROOT = Path(__file__).resolve().parents[1]
WORKLOAD = "/graph/cascade_001?mode=baseline"


def eventually(action, seconds=25):
    end = monotonic() + seconds
    while True:
        try:
            result = action()
            if result:
                return result
        except (httpx.RequestError, httpx.HTTPStatusError):
            pass
        if monotonic() >= end:
            raise RuntimeError("Service did not return the expected evidence before the timeout")
        sleep(0.25)


@contextmanager
def workbench(port, endpoint, db, enabled):
    env = {key: value for key, value in os.environ.items()
           if not key.startswith(("OTEL_", "MASGUARDEVAL_"))}
    env.update(PYTHONPATH=os.pathsep.join((str(ROOT / "backend"), sysconfig.get_path("purelib"))),
               MASGUARDEVAL_TRACE_DB=str(db))
    if enabled:
        env.update(MASGUARDEVAL_OTEL_ENABLED="1", OTEL_EXPORTER_OTLP_ENDPOINT=endpoint,
                   OTEL_TRACES_SAMPLER="always_on", OTEL_METRIC_EXPORT_INTERVAL="1000",
                   OTEL_BSP_SCHEDULE_DELAY="500", OTEL_BLRP_SCHEDULE_DELAY="500",
                   OTEL_EXPORTER_OTLP_TIMEOUT="3")
    base = f"http://127.0.0.1:{port}"
    with db.with_suffix(".log").open("wb") as log, httpx.Client(base_url=base, timeout=10) as client:
        # The Windows venv redirector starts a child that can outlive the monitored PID.
        python = sys._base_executable if os.name == "nt" else sys.executable
        proc = subprocess.Popen([python, "-m", "uvicorn", "masguardeval.api:app",
                                 "--host", "127.0.0.1", "--port", str(port), "--no-access-log"],
                                cwd=ROOT, env=env, stdout=log, stderr=log)
        try:
            def healthy():
                if proc.poll() is not None:
                    raise RuntimeError(db.with_suffix(".log").read_text(errors="replace"))
                return client.get("/health").raise_for_status().json()["status"] == "ok"
            eventually(healthy)
            yield client
            if proc.poll() is not None:
                raise RuntimeError(db.with_suffix(".log").read_text(errors="replace"))
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=10)


def trace_check(client, jaeger):
    inbound = uuid4().hex
    sentinel = "telemetry-private-content-canary"
    headers = {"traceparent": f"00-{inbound}-00aabbccddeeff01-01", "x-private-content": sentinel}
    stream = client.post("/evaluations/cascade_001/stream", params={"mode": "baseline", "unused": sentinel},
                         headers=headers).raise_for_status()
    stream_headers = stream.headers["traceparent"].split("-")
    assert stream_headers[1] == inbound
    assert "event: complete" in stream.text and "event: error" not in stream.text

    def lookup():
        rows = httpx.get(f"{jaeger.rstrip('/')}/api/traces/{inbound}", timeout=2).raise_for_status().json()["data"]
        return rows[0] if rows and any(span.get("operationName") == "masguardeval.run"
                                       for span in rows[0]["spans"]) else None

    trace = eventually(lookup)
    assert sentinel not in json.dumps(trace)
    server = next(span for span in trace["spans"] if span["spanID"] == stream_headers[2])
    assert any(ref["spanID"] == "00aabbccddeeff01" for ref in server["references"])
    run = next(span for span in trace["spans"] if span["operationName"] == "masguardeval.run")
    assert any(ref["spanID"] == server["spanID"] for ref in run["references"])
    links = [ref for span in trace["spans"] for ref in span["references"] if ref["refType"] == "FOLLOWS_FROM"]
    assert links, "Expected recorded dependency links in the Jaeger trace"
    return {"trace_id": inbound, "spans": len(trace["spans"]), "links": len(links)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint", default="http://127.0.0.1:14318")
    parser.add_argument("--jaeger", default="http://127.0.0.1:16686")
    parser.add_argument("--ports", type=int, nargs=2, default=[18400, 18401])
    parser.add_argument("--pairs", type=int, default=250)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.pairs < 20 or len(set(args.ports)) != 2:
        parser.error("Choose at least 20 pairs and two distinct unused ports.")
    if args.out.exists():
        parser.error("Select a fresh output path for the measurements.")
    samples = [[], []]
    random = Random(23)
    with TemporaryDirectory() as tmp, ExitStack() as stack:
        clients = [stack.enter_context(workbench(port, args.endpoint, Path(tmp) / f"{i}.sqlite", bool(i)))
                   for i, port in enumerate(args.ports)]
        check = trace_check(clients[1], args.jaeger)
        for i in range(30 + args.pairs):
            order = [0, 1]
            random.shuffle(order)
            for j in order:
                start = perf_counter_ns()
                reply = clients[j].get(WORKLOAD).raise_for_status()
                elapsed = (perf_counter_ns() - start) / 1_000_000
                assert bool(reply.headers.get("traceparent")) == bool(j)
                if i >= 30:
                    samples[j].append(elapsed)
        sleep(2)
    result = {
        "workload": WORKLOAD, "pairs": args.pairs, "warmup_per_condition": 30, "order_seed": 23,
        "host": {"platform": platform.platform(), "processor": platform.processor(),
                 "python": platform.python_version(), "opentelemetry": version("opentelemetry-sdk")},
        "endpoint": args.endpoint, "jaeger_check": check,
        "results_ms": {name: {"median": round(median(values), 4), "p95": round(quantiles(values, n=100)[94], 4)}
                       for name, values in zip(("off", "on"), samples)},
        "paired_median_delta_ms": round(median(on - off for off, on in zip(*samples)), 4),
        "ordered_samples_ms": dict(zip(("off", "on"), samples)),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    print(json.dumps({key: value for key, value in result.items() if key != "ordered_samples_ms"}, indent=2))


if __name__ == "__main__":
    main()
