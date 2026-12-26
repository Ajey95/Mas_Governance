
"""Opt-in, content-free OTLP. Research records remain the source of evidence."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from functools import wraps
import logging
import os
from threading import Lock
from time import perf_counter, time_ns
from typing import get_args

from .models import SpanType

_ENABLED = "MASGUARDEVAL_OTEL_ENABLED"
_LOG = logging.getLogger(__name__)
_lock = Lock()
_runtime = None
_span_types = set(get_args(SpanType))
_decisions = {"ALLOW", "BLOCK", "MODIFY", "REQUIRE_APPROVAL", "LOG_ONLY"}
_link_kinds = {"declared", "prompt_input", "intervention", "handoff", "tool_result",
               "plan_handoff", "continue_control", "plan_input", "answer", "tool_intent",
               "review_input", "review_decision", "budget_control"}


class Telemetry:
    def __init__(self):
        from opentelemetry import trace
        from opentelemetry._logs import SeverityNumber
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
        from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        from opentelemetry.sdk.metrics import MeterProvider
        from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
        from opentelemetry.sdk._logs import LoggerProvider
        from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
        from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

        resource = Resource.create({"service.name": os.getenv("OTEL_SERVICE_NAME", "masguardeval")})
        self.traces = TracerProvider(resource=resource)
        self.traces.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        self.metrics = MeterProvider(
            resource=resource,
            metric_readers=[PeriodicExportingMetricReader(OTLPMetricExporter())],
        )
        self.logs = LoggerProvider(resource=resource)
        self.logs.add_log_record_processor(BatchLogRecordProcessor(OTLPLogExporter()))
        self.tracer = self.traces.get_tracer("masguardeval")
        self.logger = self.logs.get_logger("masguardeval")
        meter = self.metrics.get_meter("masguardeval")
        self.http_duration = meter.create_histogram("http.server.request.duration", unit="s")
        self.run_duration = meter.create_histogram("masguardeval.run.duration", unit="s")
        self.runs = meter.create_counter("masguardeval.runs", unit="{run}")
        self.guards = meter.create_counter("masguardeval.guard.decisions", unit="{decision}")
        self.tokens = meter.create_counter("masguardeval.model.tokens", unit="{token}")
        self.trace = trace
        self.log_info = SeverityNumber.INFO
        self.propagator = TraceContextTextMapPropagator()

    def flush(self) -> bool:
        return all([provider.force_flush() for provider in (self.traces, self.metrics, self.logs)])

    def record_run(self, root, trace):
        from .diagnosis import recorded_links
        from .propagation import PropagationAnalyzer

        root.set_attributes({"masguardeval.trace.id": trace.trace_id, "masguardeval.blocked": trace.blocked})
        mode = {"masguardeval.mode": trace.mode}
        self.run_duration.record((trace.elapsed_ms or 0) / 1000, mode)
        self.runs.add(1, {**mode, "masguardeval.blocked": trace.blocked})
        if not root.is_recording():
            for span in trace.spans:
                self.record_guard(span)
            return
        inputs = defaultdict(list)
        for link in recorded_links(trace, PropagationAnalyzer().analyze(trace)):
            inputs[link["target"]].append(link)
        seen = {}
        for span in trace.spans:
            self.record_guard(span)
            category = span.span_type if span.span_type in _span_types else "event"
            attributes = {"masguardeval.span.id": span.span_id, "masguardeval.span.type": category}
            if category == "tool_call":
                attributes["gen_ai.operation.name"] = "execute_tool"
            if span.policy_decision in _decisions:
                attributes["masguardeval.policy.decision"] = span.policy_decision
            links = []
            for link in inputs[span.span_id]:
                kind = link["kind"]
                links.append(self.trace.Link(seen[link["source"]].get_span_context(),
                                             {"masguardeval.dependency.kind": kind if kind in _link_kinds else "other"}))
            end = int(datetime.fromisoformat(span.timestamp).timestamp() * 1_000_000_000)
            start = end - int(max(span.latency_ms, 0) * 1_000_000)
            parent = seen.get(span.parent_span_id, root)
            child = self.tracer.start_span(category, context=self.trace.set_span_in_context(parent),
                                           attributes=attributes, links=links, start_time=start)
            if span.failure_label in {"tool_execution_error", "adapter_error"}:
                child.set_status(self.trace.StatusCode.ERROR)
                root.set_status(self.trace.StatusCode.ERROR)
            child.end(end_time=end)
            seen[span.span_id] = child

    def record_guard(self, span):
        if span.span_type == "guard_decision" and span.policy_decision in _decisions:
            self.guards.add(1, {"masguardeval.policy.decision": span.policy_decision})


def telemetry():
    global _runtime
    if os.getenv(_ENABLED) != "1":
        return None
    if _runtime is None:
        with _lock:
            if _runtime is None:
                _runtime = Telemetry()
    return _runtime


def instrument_run(execute):
    @wraps(execute)
    def wrapped(self, scenario, mode, *args, **kwargs):
        runtime = telemetry()
        if runtime is None:
            return execute(self, scenario, mode, *args, **kwargs)
        with runtime.tracer.start_as_current_span(
            "masguardeval.run", attributes={"masguardeval.mode": mode},
            record_exception=False, set_status_on_exception=False,
        ) as root:
            try:
                run = execute(self, scenario, mode, *args, **kwargs)
            except Exception:
                root.set_status(runtime.trace.StatusCode.ERROR)
                raise
            try:
                runtime.record_run(root, run)
            except Exception:
                _LOG.warning("Could not map native events to OpenTelemetry spans")
            return run
    return wrapped


def instrument_model(provider, operation):
    def decorate(complete):
        @wraps(complete)
        def wrapped(self, role, prompt):
            runtime = telemetry()
            if runtime is None:
                return complete(self, role, prompt)
            attrs = {"gen_ai.operation.name": operation, "gen_ai.provider.name": provider}
            with runtime.tracer.start_as_current_span(
                operation, kind=runtime.trace.SpanKind.CLIENT, attributes=attrs,
                record_exception=False, set_status_on_exception=False,
            ) as span:
                try:
                    result = complete(self, role, prompt)
                except Exception:
                    span.set_status(runtime.trace.StatusCode.ERROR)
                    raise
                if result.token_usage is not None:
                    span.set_attribute("masguardeval.gen_ai.usage.total_tokens", result.token_usage)
                    runtime.tokens.add(result.token_usage, {"gen_ai.provider.name": provider})
                usage = result.usage
                if usage is not None:
                    for key, attribute in (
                        ("input_tokens", "gen_ai.usage.input_tokens"),
                        ("output_tokens", "gen_ai.usage.output_tokens"),
                        ("cached_input_tokens", "gen_ai.usage.cache_read.input_tokens"),
                        ("cache_write_tokens", "gen_ai.usage.cache_creation.input_tokens"),
                        ("estimated_usd", "masguardeval.gen_ai.estimated_usd"),
                    ):
                        if usage[key] is not None:
                            span.set_attribute(attribute, usage[key])
                return result
        return wrapped
    return decorate


class TelemetryMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or (runtime := telemetry()) is None:
            await self.app(scope, receive, send)
            return

        carrier = {key.decode("ascii"): value.decode("latin1") for key, value in scope["headers"]
                   if key in (b"traceparent", b"tracestate")}
        method = scope["method"]
        method = method if method in {"GET", "HEAD", "POST", "PUT", "PATCH", "OPTIONS", "DELETE"} else "_OTHER"
        status = 500
        started = perf_counter()
        with runtime.tracer.start_as_current_span(
            method, context=runtime.propagator.extract(carrier), kind=runtime.trace.SpanKind.SERVER,
            record_exception=False, set_status_on_exception=False,
        ) as span:
            async def correlated_send(message):
                nonlocal status
                if message["type"] == "http.response.start":
                    status = message["status"]
                    response_carrier = {}
                    runtime.propagator.inject(response_carrier)
                    if "traceparent" in response_carrier:
                        message = {**message, "headers": [*message.get("headers", []),
                                   (b"traceparent", response_carrier["traceparent"].encode("ascii"))]}
                await send(message)

            try:
                await self.app(scope, receive, correlated_send)
            finally:
                route = getattr(scope.get("route"), "path_format", None)
                attrs = {"http.request.method": method, "http.response.status_code": status}
                if route is not None:
                    attrs["http.route"] = route
                    span.update_name(f"{method} {route}")
                span.set_attributes(attrs)
                if status >= 500:
                    span.set_status(runtime.trace.StatusCode.ERROR)
                runtime.http_duration.record(perf_counter() - started, attrs)
                runtime.logger.emit(timestamp=time_ns(), severity_number=runtime.log_info, severity_text="INFO",
                                    body="HTTP request completed", attributes=attrs)
