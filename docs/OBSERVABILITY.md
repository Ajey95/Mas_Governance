# OpenTelemetry

The optional OpenTelemetry integration sends content-free operational signals over OTLP/HTTP. MASGuardEval stores research evidence separately in its native trace format. The integration is disabled by default.

## Start the local stack

```powershell
python -m pip install -e 'backend[telemetry]'
docker compose -f deploy/observability/compose.yaml up -d
$env:MASGUARDEVAL_OTEL_ENABLED = '1'
$env:OTEL_EXPORTER_OTLP_ENDPOINT = 'http://127.0.0.1:14318'
$env:OTEL_METRIC_EXPORT_INTERVAL = '5000'
python scripts/start_local_dashboard.py
```

In another terminal, run `curl.exe -i "http://127.0.0.1:8000/graph/cascade_001?mode=baseline"`. The second field of the returned `traceparent` is the trace ID. Find it in [Jaeger](http://127.0.0.1:16686). Look for the request, its evaluation spans, and the recorded links between events. Query `masguardeval_runs_total` or `http_server_request_duration_seconds_count` in [Prometheus](http://127.0.0.1:19090). In [Grafana Explore](http://127.0.0.1:13000), select **MASGuardEval metrics** or **MASGuardEval traces**. Grafana uses its local development login. Read correlated completion logs with `docker compose -f deploy/observability/compose.yaml logs collector`. Stop the stack with `docker compose -f deploy/observability/compose.yaml down`.

## Signals and data

| Signal | Exported data |
| --- | --- |
| HTTP spans | HTTP method, route template, response status and W3C Trace Context. Threaded batches and event streams preserve request context. |
| Evaluation spans | Mode, blocked flag and native UUIDs. Event spans use structural parents and OpenTelemetry links for resolved dependencies. Their start times are estimated from recorded end times and durations. |
| Model spans | Direct client call duration and the GenAI operation and provider attributes for built-in clients. Input, output, cached and cache-write counts are attached when reported. The span also carries the available USD estimate as a project attribute. See [model usage and cost](MODEL_COST.md). |
| Metrics | HTTP and run duration in seconds, completed run counts, guard decisions and reported provider tokens. Dimensions are bounded. |
| Logs | HTTP completion, status, route template and trace correlation. |

Payloads omit prompts, outputs, tool arguments, credentials, raw URLs, query strings, application headers and exception messages. Trace context retains W3C identifiers and vendor trace state. Model clients keep provider requests outside trace-context forwarding. Archived runs are not re-exported when replayed. Dependencies indicate recorded input relationships. They do not establish causation.

## Configuration and troubleshooting

The Python SDK honors `OTEL_SERVICE_NAME`, `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_EXPORTER_OTLP_HEADERS`, `OTEL_EXPORTER_OTLP_TIMEOUT` and signal-specific overrides. The general endpoint receives `/v1/traces`, `/v1/metrics` and `/v1/logs`. Specify the full URL for a per-signal override. Configure trace sampling with `OTEL_TRACES_SAMPLER` and `OTEL_TRACES_SAMPLER_ARG`. Sampling leaves aggregate metrics and completion logs enabled.

- No `traceparent` header. Install the optional extra and restart the workbench with the enable flag.
- No trace in Jaeger. Check the sampling flag, allow time for background export and inspect Collector logs.
- No metrics. Check Prometheus **Targets**, the metric export interval and the Collector metrics pipeline.
- Export returns 401 or 404. Check the destination credentials and the signal endpoint paths.
- Remote traces. Use an approved endpoint for the Collector's traces pipeline. The [LangSmith OTLP guide](https://docs.langchain.com/langsmith/trace-with-opentelemetry) and [Langfuse OTLP guide](https://langfuse.com/integrations/native/opentelemetry) describe destination-specific authentication. The separate [LangSmith native export](INTEGRATIONS.md#langsmith-export) can include full trace contents.

## Measure overhead

Install `httpx` and start the Collector and Jaeger. Run `python scripts/benchmark_telemetry.py --pairs 250 --out reports/otel-overhead-local.json`. The script checks W3C parent correlation, worker-thread parentage and span links in Jaeger after a real streamed evaluation. It then compares warm serial round trips to two local workbench processes with temporary SQLite stores. It saves the paired observations, median and p95 values. The benchmark uses scripted reference actions.

References: [Python OTLP exporters](https://opentelemetry.io/docs/languages/python/exporters/), [W3C Trace Context](https://www.w3.org/TR/trace-context/) and [OpenTelemetry span links](https://opentelemetry.io/docs/specs/otel/trace/api/#link).
