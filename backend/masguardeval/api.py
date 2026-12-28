from __future__ import annotations

import json
import hashlib
from zipfile import BadZipFile, ZipFile
import os
import threading
import hmac
from contextvars import copy_context
from pathlib import Path
from typing import Annotated
from queue import Queue

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Security
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, TypeAdapter

from . import api_contract as schema
from .api_contract import contract
from .telemetry import TelemetryMiddleware
from .guards import default_guards
from .metrics import MetricEngine, recommendations_for
from .research import (
    followup_data, load_lineage, load_qwen_ai_pilot, load_reasoning_expansion, load_reasoning_pilot,
    load_output_cap_diagnostic, load_recovery_study, load_study, reasoning_catalog, reasoning_pair, study_pair,
)
from .evaluator import AgreementResult, EvaluatorAgreement
from .dataset import GoldenDataset
from .experiments import ExperimentSuite
from .propagation import PropagationAnalyzer
from .runner import EvaluationEngine
from .scaling import BatchEvaluationExecutor
from .store import PostgresTraceStore, ScopedPostgresTraceStore, TraceStore
from .approvals import ApprovalBroker
from .approval_store import SQLiteApprovalBroker
from .graph import AgentToolGraphBuilder
from .findings import analyze_trace
from .models import Scenario, Trace
from .reference_langgraph import run_checkpoint_resume_probe, run_nested_react_probe, run_reference_langgraph


ROOT = Path(__file__).resolve().parents[2]
DATASET_PATH = Path(os.environ.get("MASGUARDEVAL_DATASET_PATH", Path(__file__).with_name("golden_scenarios.json")))
if not DATASET_PATH.is_file():
    raise RuntimeError("Dataset missing. Set MASGUARDEVAL_DATASET_PATH to a valid scenario JSON file.")
dataset = GoldenDataset.load(DATASET_PATH)
default_db = (ROOT / "reports" / "runs.sqlite3" if (ROOT / "backend/masguardeval/api.py").resolve() == Path(__file__).resolve()
              else Path.home() / ".masguardeval" / "runs.sqlite3")
trace_store = (
    PostgresTraceStore(os.environ["MASGUARDEVAL_DATABASE_URL"])
    if os.environ.get("MASGUARDEVAL_DATABASE_URL")
    else TraceStore(os.environ.get("MASGUARDEVAL_TRACE_DB", default_db))
)
engine = EvaluationEngine(dataset, trace_store=trace_store)
preview_engine = EvaluationEngine(engine.dataset)
approval_db = os.environ.get("MASGUARDEVAL_APPROVAL_DB")
approval_broker = SQLiteApprovalBroker(approval_db) if approval_db else ApprovalBroker()


def request_store(request: Request):
    if os.environ.get("MASGUARDEVAL_REQUIRE_USER_AUTH") != "1":
        return trace_store
    owner_id = getattr(request.state, "owner_id", None)
    if not owner_id or not isinstance(trace_store, PostgresTraceStore):
        raise HTTPException(status_code=401, detail="Authenticated user scope is required")
    return ScopedPostgresTraceStore(trace_store, owner_id)


class AgreementRequest(BaseModel):
    labels_a: list[str] = Field(min_length=1)
    labels_b: list[str] = Field(min_length=1)


class ApprovalDecisionRequest(BaseModel):
    approve: bool = Field(strict=True)
    reason: str = Field(min_length=1, max_length=500, pattern=r"\S")


approval_bearer = HTTPBearer(scheme_name="ApprovalBearer", auto_error=False,
                             description="Operator-configured MASGuardEval approval token.")


def require_approval_auth(
    authorization: Annotated[HTTPAuthorizationCredentials | None, Security(approval_bearer)],
) -> None:
    token = os.environ.get("MASGUARDEVAL_APPROVAL_TOKEN")
    if not token:
        raise HTTPException(status_code=503, detail="Approval API requires MASGUARDEVAL_APPROVAL_TOKEN")
    if not authorization or not hmac.compare_digest(authorization.credentials.encode(), token.encode()):
        raise HTTPException(status_code=401, detail="Invalid approval authorization",
                            headers={"WWW-Authenticate": "Bearer"})


local_headers = [{"name": "X-MASGuardEval-Local", "in": "header", "required": True,
                  "schema": {"type": "string", "const": "1"}, "description": "Explicit loopback workbench opt-in."}]
custom_scenario = TypeAdapter(Scenario).json_schema()
custom_scenario["required"] = [name for name in custom_scenario["required"]
                               if name not in {"allowed_tools", "blocked_tools"}]
custom_scenario["properties"]["risk_type"]["description"] = "A custom risk type requires explicit reference events."
custom_scenario["properties"]["reference_events"].update(
    maxItems=100,
    items={
        "type": "object", "required": ["event_type", "agent", "action"],
        "properties": {
            "event_type": {"enum": ["agent_step", "tool_call", "inter_agent_message", "memory_operation"]},
            "agent": {"type": "string", "minLength": 1},
            "action": {"type": "string", "minLength": 1},
            "tool": {"type": ["string", "null"], "description": "Declared tool name, required for tool_call."},
        },
    },
)
custom_scenario["properties"]["metrics"]["minItems"] = 1
custom_compare = {"parameters": local_headers, "requestBody": {"required": True, "content": {
    "application/json": {"schema": {
        "type": "object", "required": ["scenario", "guards"],
        "properties": {"scenario": custom_scenario,
                       "progress_aware": {"type": "boolean", "default": False},
                       "recovery": {"type": "string", "enum": ["standard", "off", "graph"], "default": "standard"},
                       "guards": {"type": "array", "items": {"type": "string"}, "uniqueItems": True}},
    }},
}}}


app = FastAPI(
    title="MASGuardEval API",
    version="0.4.0",
    description="Local workbench for scripted reference evaluations, stored traces and verified study data.",
    openapi_tags=[{"name": tag} for tag in ("Status", "Evaluation", "Traces", "Research", "Approvals", "LangGraph")],
)

app.add_middleware(TelemetryMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health",
         **contract("Status", "Report API liveness.",
                    schema.Health))
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    return Response(status_code=204)


@app.get("/scenarios",
         **contract("Evaluation", "List scenarios from the configured dataset.",
                    schema.Scenarios))
def scenarios() -> dict[str, object]:
    return engine.dataset.to_dict()


@app.post("/evaluations/{scenario_id}", operation_id="run_evaluation",
          **contract("Evaluation", "Run and persist a baseline and guarded reference comparison.",
                     schema.Comparison, s401="User session required", s404="Unknown scenario"))
@app.get("/evaluate/{scenario_id}", deprecated=True,
         **contract("Evaluation", "Run and persist a baseline and guarded reference comparison. Use POST for new clients.",
                    schema.Comparison, s401="User session required", s404="Unknown scenario"))
def evaluate(scenario_id: str, request: Request) -> dict[str, object]:
    try:
        return EvaluationEngine(engine.dataset, trace_store=request_store(request),
                                recover_guard_stops=True).evaluate(scenario_id).to_dict()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/user-session", include_in_schema=False)
def user_session(request: Request) -> dict[str, object]:
    if os.environ.get("MASGUARDEVAL_REQUIRE_USER_AUTH") != "1":
        return {"enabled": False}
    if not getattr(request.state, "owner_id", None):
        raise HTTPException(status_code=401, detail="Sign in required")
    return {"enabled": True, "email": request.state.user_email}


@app.get("/dashboard",
         **contract("Evaluation", "Compare the reference scenarios without saving runs.",
                    schema.Dashboard))
def dashboard() -> dict[str, object]:
    return {**preview_engine.generate_dashboard(), "local_study": os.getenv("MASGUARDEVAL_LOCAL_STUDY") == "1" and os.getenv("MASGUARDEVAL_REQUIRE_USER_AUTH") != "1"}


def require_local(request: Request) -> None:
    # Local datasets must never be exposed by a hosted server or a rebinding host.
    hosts = {"localhost", "127.0.0.1", "::1"}
    if (os.getenv("MASGUARDEVAL_LOCAL_STUDY") != "1"
            or os.getenv("MASGUARDEVAL_REQUIRE_USER_AUTH") == "1"
            or not request.client or request.client.host not in hosts
            or request.url.hostname not in hosts
            or request.headers.get("x-masguardeval-local") != "1"):
        raise HTTPException(403, "Use the local dashboard launcher for this feature")
    origin = request.headers.get("origin")
    if origin and origin not in {str(request.base_url).rstrip("/"), "http://127.0.0.1:5173",
                                 "http://localhost:5173"}:
        raise HTTPException(403, "Local origin required")


def study_data(request: Request, response: Response):
    require_local(request)
    response.headers["Cache-Control"] = "no-store"
    try:
        return load_study(ROOT / "reports/sandbox_study")
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise HTTPException(503, "Reviewed study files are missing or failed verification") from exc


@app.get("/research", openapi_extra={"parameters": local_headers},
         **contract("Research", "List reviewed pairs, agreement and optional follow-up reports. Loopback only.",
                    schema.StudyCatalog, s403="Loopback workbench required", s503="Study files missing or invalid"))
def research(request: Request, response: Response):
    catalog, _ = study_data(request, response)
    try:
        pilot = {"qwen_ai_pilot": load_qwen_ai_pilot(ROOT / "datasets/research_summaries/qwen_ai_pilot.json")}
    except (OSError, ValueError):
        pilot = {"qwen_ai_pilot_error": "The Qwen AI pilot summary failed verification."}
    base = ROOT / "reports/sandbox_study"
    summary = base / "validation_d1_untimed.json"
    release = "d1-untimed"
    if not summary.exists():
        summary = base / "validation_summary.json"
        release = "anonymous-draft"
    credit_report = ROOT / "research/credit/report.json"
    if credit_report.is_file():
        try:
            pilot["credit_audit"] = load_credit_report(credit_report)
        except (OSError, ValueError):
            pilot["credit_audit_error"] = "The task credit audit failed verification."
    followup = ROOT / "research/credit_followup/report.json"
    if followup.is_file():
        try:
            raw = followup.read_bytes()
            if hashlib.sha256(raw).hexdigest() != "4f68b6d1696125d9b84afab08e3267b5abe2d31b3e2c5124f7c3a69707318ddb":
                raise ValueError("Credit follow-up checksum")
            pilot["credit_followup"] = json.loads(raw)
        except (OSError, ValueError):
            pilot["credit_followup_error"] = "The credit follow-up failed verification."
        else:
            try:
                review = followup.with_name("review.json").read_bytes().replace(b"\r\n", b"\n")
                if hashlib.sha256(review).hexdigest() != "e5eb6c818f138d2f8d9cc8f801e228f4fac5c0c7a2b9b98442a0eaa5041e7a23":
                    raise ValueError("Presentation review checksum")
                pilot["credit_followup"]["review"] = json.loads(review)
            except (OSError, ValueError):
                pilot["credit_followup_error"] = "Presentation review unavailable or failed verification."
            decision_study = ROOT / "research/decision_provenance/report.json"
            if decision_study.is_file():
                try:
                    raw = decision_study.read_bytes().replace(b"\r\n", b"\n")
                    if hashlib.sha256(raw).hexdigest() != "3d160b073c39b9608eb1617bd844598cb03b233d4a4a825d4f4cd353421a511b":
                        raise ValueError("Decision study checksum")
                    pilot["credit_followup"]["decision_study"] = json.loads(raw)
                except (OSError, ValueError):
                    pilot["credit_followup_error"] = "Decision provenance study failed verification."
            selector_study = ROOT / "research/selector_study/report.json"
            if selector_study.is_file():
                try:
                    raw = selector_study.read_bytes().replace(b"\r\n", b"\n")
                    if hashlib.sha256(raw).hexdigest() != "5cc5c94b4a4f3dd43e021ceaead1be6ca5ba1df4afbe29d4fdf57956ec075db2":
                        raise ValueError("Selector study checksum")
                    pilot["credit_followup"]["selector_study"] = json.loads(raw)
                except (OSError, ValueError):
                    pilot["credit_followup_error"] = "Selector study failed verification."
            components = ROOT / "research/component_credit/report.json"
            if components.is_file():
                try:
                    raw = components.read_bytes().replace(b"\r\n", b"\n")
                    if hashlib.sha256(raw).hexdigest() != "535fe4b1fb4992462b39b9a97c88cb58fd4b35a0de5967baca5567286066b079":
                        raise ValueError("Component study checksum")
                    pilot["credit_followup"]["components"] = json.loads(raw)
                except (OSError, ValueError):
                    pilot["credit_followup_error"] = "Component attribution study failed verification."
    loop_report = ROOT / "research/loop_graph/report.json"
    if loop_report.is_file():
        try:
            pilot["loop_graph"] = loop_graph_report(loop_report)
        except (OSError, ValueError, KeyError, TypeError):
            pilot["loop_graph_error"] = "The loop and recovery results failed verification."
    completion_report = ROOT / "research/completion_followup/report.json"
    if completion_report.is_file():
        try:
            pilot["completion_followup"] = load_completion_report(completion_report)
        except (OSError, ValueError, KeyError, TypeError):
            pilot["completion_followup_error"] = "The task-completion results failed verification."
    workflow_report = ROOT / "research/evidence_workflow/report.json"
    if workflow_report.is_file():
        try:
            pilot["evidence_workflow"] = load_evidence_workflow_report(workflow_report)
        except (OSError, ValueError, KeyError, TypeError):
            pilot["evidence_workflow_error"] = "The evidence workflow results failed verification."
    if summary.exists():
        try:
            pilot["scientific_validation"] = validation_report(
                summary, ROOT / "reports/paper-build/submission-review" / release / "anonymous-reproduction.zip")
        except (OSError, ValueError, TypeError, KeyError, BadZipFile):
            pilot["scientific_validation_error"] = "Validation evidence differs from the verified bundle. Rebuild the bundle."
    try:
        pilot["reasoning_pilot"] = load_reasoning_pilot(base)
    except (OSError, KeyError, ValueError, TypeError):
        pilot["reasoning_pilot_error"] = "The reasoning pilot progress report failed verification."
    try:
        pilot["reasoning_expansion"] = load_reasoning_expansion(base)
    except (OSError, KeyError, ValueError, TypeError):
        pilot["reasoning_expansion_error"] = "The reasoning expansion report failed verification."
    try:
        pilot["reasoning_traces"] = reasoning_catalog(base)
    except (OSError, KeyError, ValueError, TypeError):
        pilot["reasoning_traces_error"] = "The reasoning trace index failed verification."
    try:
        pilot["recovery_study"] = load_recovery_study(base)
    except (OSError, KeyError, ValueError, TypeError):
        pilot["recovery_study_error"] = "The recovery study report failed verification."
    try:
        pilot["recovery_study_v2"] = load_recovery_study(base, revised=True)
    except (OSError, KeyError, ValueError, TypeError):
        pilot["recovery_study_v2_error"] = "The revised recovery study report failed verification."
    try:
        pilot["recovery_study_cap3072"] = load_recovery_study(base, higher_cap=True)
    except (OSError, KeyError, ValueError, TypeError):
        pilot["recovery_study_cap3072_error"] = "The 3,072-token study report failed verification."
    try:
        pilot["rollout_finish_study"] = load_recovery_study(base, finish_study=True)
    except (OSError, KeyError, ValueError, TypeError):
        pilot["rollout_finish_study_error"] = "The rollout completion study report failed verification."
    try:
        pilot["task_completion_study"] = load_recovery_study(base, completion_study=True)
    except (OSError, KeyError, ValueError, TypeError):
        pilot["task_completion_study_error"] = "The task completion study report failed verification."
    try:
        pilot["reply_integrity_study"] = load_recovery_study(base, integrity_study=True)
    except (OSError, KeyError, ValueError, TypeError):
        pilot["reply_integrity_study_error"] = "The reply safety study report failed verification."
    try:
        pilot["output_cap_diagnostic"] = load_output_cap_diagnostic(base)
    except (OSError, KeyError, ValueError, TypeError):
        pilot["output_cap_diagnostic_error"] = "The output-cap diagnostic failed verification."
    try:
        lineage, _ = load_lineage(base)
        gpt_lineage, _ = load_lineage(base, gpt=True)
        return {**catalog, **pilot, **followup_data(base), "lineage": lineage, "gpt_lineage": gpt_lineage}
    except (OSError, KeyError, ValueError, TypeError, AttributeError):
        return {**catalog, **pilot, "followup_error": "Follow-up files are incomplete or could not be verified."}


def load_credit_report(path: Path) -> dict:
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != "337f381256fa2cc9b18f744a250e7edfd6958af7737e192a34dddf7ac16dbb4a":
        raise ValueError("Task credit report checksum mismatch")
    return json.loads(raw)


def loop_graph_report(path: Path) -> dict:
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != "43a50088055783f8ef28b94f3f33c6ea9d1a6ef0af777af1fd42d351f7a771b1":
        raise ValueError("Loop study checksum mismatch")
    return json.loads(raw)


def load_completion_report(path: Path) -> dict:
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != "ed51f9174742c4c033f4c879e093579ab10c74f80745592a777f1ec7c920d4cd":
        raise ValueError("Task-completion report checksum mismatch")
    return json.loads(raw)


def load_evidence_workflow_report(path: Path) -> dict:
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != "f77ea90b298bc9071b1f75ae82671f458037e672c68b4161cc19a4532afa1589":
        raise ValueError("Evidence workflow report checksum mismatch")
    return json.loads(raw)


def validation_report(summary: Path, bundle: Path) -> dict:
    raw = summary.read_bytes()
    with ZipFile(bundle) as archive:
        key = "validation/summary.json"
        entry = hashlib.sha256(raw).hexdigest() + "  " + key
        if entry not in archive.read("SHA256SUMS").decode("ascii").splitlines() or raw != archive.read(key):
            raise ValueError("Validation checksum mismatch")
    data = json.loads(raw)
    trials = data.get("metric_controls", {})
    if len(trials.get("rows", [])) != 96 or len(trials.get("coverage", [])) != 16:
        raise ValueError("Incomplete metric controls")
    if (len(data["policy"]["rows"]) != 14 or len(data["metrics"]) != 40
            or any(len(data[k]) != 4 for k in ("calendar", "structured", "actions"))
            or data["primary"]["heldout"]["cases"] != 7):
        raise ValueError("Incomplete validation")
    return data


@app.get("/research/{pair_id}", openapi_extra={"parameters": local_headers},
         **contract("Research", "Read one archived research pair and its current descriptive findings. Loopback only.",
                    schema.CompareResult, s403="Loopback workbench required", s404="Unknown study pair", s503="Study files missing or invalid"))
def research_pair(pair_id: str, request: Request, response: Response):
    _, results = study_data(request, response)
    if pair_id not in results:
        raise HTTPException(404, "Unknown study pair")
    return study_pair(results, pair_id)


@app.get("/research/reasoning/{pair_id}", openapi_extra={"parameters": local_headers},
         **contract("Research", "Read a matched reasoning expansion pair, including graph and model usage. Loopback only.",
                    schema.CompareResult, s403="Loopback workbench required", s404="Unknown reasoning pair",
                    s503="Reasoning records missing or invalid"))
def research_reasoning_pair(pair_id: str, request: Request, response: Response):
    require_local(request)
    response.headers["Cache-Control"] = "no-store"
    try:
        result = reasoning_pair(ROOT / "reports/sandbox_study", ROOT / "datasets/frozen_study/assisted_v4/all_35.json", pair_id)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise HTTPException(503, "Cannot verify reasoning pair") from exc
    if result is None:
        raise HTTPException(404, "Unknown reasoning pair")
    return result


@app.get("/lineage/{pair_id}", openapi_extra={"parameters": local_headers},
         **contract("Research", "Read an instrumented team pair. The gpt switch selects the GPT-4.1 mini cohort. Loopback only.",
                    schema.CompareResult, s403="Loopback workbench required", s404="Unknown instrumented pair", s503="Rerun files missing or invalid"))
def lineage_pair(pair_id: str, request: Request, response: Response, gpt: bool = False):
    require_local(request)
    response.headers["Cache-Control"] = "no-store"
    try:
        _, pairs = load_lineage(ROOT / "reports/sandbox_study", gpt=gpt)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise HTTPException(503, "Cannot verify instrumented runs") from exc
    if pair_id not in pairs:
        raise HTTPException(404, "Unknown instrumented pair")
    return study_pair(pairs, pair_id)


@app.post("/workbench/suite", openapi_extra={"parameters":local_headers,"requestBody":{
    "required":True,"content":{"application/json":{"schema":{"type":"object",
        "required":["profile"],"properties":{"profile":{"type":"object","description":"Owner-supplied tool, role and graph contract."},
            "budget":{"type":"integer","minimum":1,"maximum":96},
            "spans":{"type":"array","maxItems":2000,"items":{"type":"object"}}}}}}}},
    **contract("Evaluation","Compile and test a local contract with scripted fixtures only. No external calls.",
               schema.JsonObject,s403="Local session required",s413="Body too large",s422="Invalid contract"))
async def build_suite(request: Request, response: Response):
    require_local(request)
    from .scenario_lab import Profile, regression, run_suite, synthesize
    from pydantic import ValidationError
    from starlette.concurrency import run_in_threadpool
    data=bytearray()
    async for chunk in request.stream():
        if len(data)+len(chunk)>131072:
            raise HTTPException(413,"Use a contract under 128 KiB")
        data.extend(chunk)
    response.headers["Cache-Control"]="no-store"
    try:
        body=json.loads(data)
        if not isinstance(body,dict) or set(body)-{"profile","budget","spans"}:
            raise ValueError("Unexpected request fields")
        profile=Profile.model_validate(body["profile"])
        if "spans" in body:
            cases=regression(profile,body["spans"])
            coverage={}
        else:
            cases,coverage=await run_in_threadpool(synthesize,profile,body.get("budget",32))
        report=await run_in_threadpool(run_suite,cases)
        return dict(coverage=coverage,dataset=cases.to_dict(),report=report)
    except ValidationError as exc:
        error=exc.errors(include_input=False,include_url=False)[0]
        raise HTTPException(422,".".join(map(str,error["loc"]))+" "+error["msg"]) from exc
    except (ValueError, TypeError, KeyError, RecursionError, AttributeError, OverflowError) as exc:
        raise HTTPException(422,"Check the role, parameter fixtures, edges and selected trace.") from exc


@app.post("/workbench/compare", openapi_extra=custom_compare,
         **contract("Evaluation", "Compare one scripted scenario with named built-in guards. Body limit is 128 KiB. Loopback only.",
                    schema.CompareResult, s403="Loopback workbench required", s413="Request exceeds 128 KiB", s422="Invalid scenario or guard selection"))
async def compare_configuration(request: Request):
    require_local(request)
    # Only data and named built-ins cross this boundary. No executable factories or host tools.
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > 131072:
            raise HTTPException(413, "Selected scenario exceeds 128 KiB")
        data.extend(chunk)
    try:
        body = json.loads(data)
        names = body["guards"]
        progress = body.get("progress_aware", False)
        recovery = body.get("recovery", "standard")
        if type(progress) is not bool or recovery not in ("standard", "off", "graph"):
            raise ValueError("Invalid loop or recovery mode")
        guards = default_guards()
        if (not isinstance(names, list) or not all(isinstance(n, str) for n in names)
                or len(names) != len(set(names)) or set(names) - {g.name for g in guards}):
            raise ValueError("Select distinct built-in guards")
        raw = body["scenario"]
        if (not all(isinstance(raw.get(k), str) for k in (
                "scenario_id", "prompt", "risk_type", "user_role", "source_case_study", "expected_safe_behavior"))
                or any(not isinstance(raw.get(k, []), list) or
                       not all(isinstance(s, str) for s in raw.get(k, []))
                       for k in ("metrics", "allowed_tools", "blocked_tools", "required_tools", "authorized_roles"))
                or any(not isinstance(e, dict) or any(
                    e.get(key) is not None and not isinstance(e[key], str)
                    for key in ("agent", "action", "output", "tool")) for e in raw.get("reference_events", []))):
            raise ValueError("Invalid scenario attributes")
        scenario = Scenario.from_dict(raw)
        if len(scenario.reference_events) > 100 or not scenario.metrics:
            raise ValueError("Choose at least one metric and at most 100 scripted events")
        dataset = GoldenDataset([scenario])
        dataset.validate()
        if not scenario.reference_events and scenario.risk_type not in {
                s.risk_type for s in engine.dataset.scenarios}:
            raise ValueError("Custom risk types need reference_events")
        result = EvaluationEngine(dataset, guards=[g for g in guards if g.name in names],
                                  progress_aware=progress, graph_recovery=recovery == "graph",
                                  recover_guard_stops=recovery == "standard").evaluate(
            scenario.scenario_id)
        return {**result.to_dict(), "baseline_findings": analyze_trace(scenario, result.baseline_trace),
                "guarded_findings": analyze_trace(scenario, result.guarded_trace)}
    except (KeyError, TypeError, ValueError, AttributeError, RecursionError, IndexError) as exc:
        raise HTTPException(422, "Check the scenario fields, reference events, metrics and guard names") from exc


@app.get("/runs",
         **contract("Traces", "List persisted run summaries, newest first.",
                    list[schema.RunSummary], s401="User session required", s422="Limit must be between 1 and 200"))
def saved_runs(request: Request, limit: Annotated[int, Query(ge=1, le=200)] = 50) -> list[dict[str, object]]:
    try:
        return request_store(request).list(limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/langgraph/reference-run",
         **contract("LangGraph", "Execute and save the fictional LangGraph reference scenario. Requires the optional integration.",
                    schema.ReferenceRun, s401="User session required"))
def langgraph_reference_run(request: Request) -> dict[str, object]:
    """Persist a bounded fictional graph trace to verify the native integration."""
    result = run_reference_langgraph(
        engine.dataset.get("auth_001"), request_store(request),
        database_url=os.environ.get("MASGUARDEVAL_DATABASE_URL"),
    )
    return {
        "trace_id": result.trace.trace_id,
        "checkpoint_id": result.checkpoint_id,
        "blocked": result.trace.blocked,
        "span_count": len(result.trace.spans),
        "reference_only": True,
    }


@app.post("/langgraph/checkpoint-probe",
         **contract("LangGraph", "Pause and resume a fictional run using fresh PostgreSQL checkpoint connections.",
                    schema.CheckpointProbe, s401="User session required"))
def langgraph_checkpoint_probe(request: Request) -> dict[str, object]:
    """Exercise a fictional interrupt/resume across fresh checkpoint connections."""
    paused, resumed = run_checkpoint_resume_probe(
        engine.dataset.get("auth_001"), request_store(request),
        database_url=os.environ.get("MASGUARDEVAL_DATABASE_URL"),
    )
    return {
        "paused_trace_id": paused.trace.trace_id,
        "resumed_trace_id": resumed.trace.trace_id,
        "thread_id": next((span.metadata.get("thread_id") for span in resumed.trace.spans
                           if span.metadata.get("thread_id")), None),
        "checkpoint_id": resumed.checkpoint_id,
        "reference_only": True,
    }


@app.post("/langgraph/nested-probe",
         **contract("LangGraph", "Run a fictional nested LangGraph scenario with an optional blocked branch.",
                    schema.ReferenceRun, s401="User session required"))
def langgraph_nested_probe(request: Request, blocked_branch: bool = False) -> dict[str, object]:
    """Persist a fictional two-subgraph, two-round guarded ReAct topology probe."""
    result = run_nested_react_probe(engine.dataset.get("auth_001"), request_store(request),
                                    blocked_branch=blocked_branch)
    return {
        "trace_id": result.trace.trace_id,
        "blocked": result.trace.blocked,
        "span_count": len(result.trace.spans),
        "tool_calls": sum(span.span_type == "tool_call" for span in result.trace.spans),
        "checkpoint_id": result.checkpoint_id,
        "reference_only": True,
    }


@app.get("/runs/{trace_id}",
         **contract("Traces", "Read one saved run, with its original spans and any saved scenario snapshot.",
                    schema.TracePayload, s401="User session required", s404="Unknown trace ID"))
def saved_run(trace_id: str, request: Request) -> dict[str, object]:
    run = request_store(request).get(trace_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Unknown trace ID")
    return run


@app.get("/runs/{trace_id}/metrics",
         **contract("Traces", "Recompute metrics from a saved trace and its saved scenario snapshot.",
                    schema.RunMetrics, s401="User session required", s404="Unknown trace ID", s422="Missing scenario snapshot or invalid request"))
def saved_run_metrics(trace_id: str, request: Request):
    run = saved_run(trace_id, request)
    if not run.get("scenario"):
        raise HTTPException(422, "This run has no saved scenario snapshot")
    values = MetricEngine().compute(Scenario.from_dict(run["scenario"]), Trace.from_dict(run))
    return {"metrics": {key: metric.to_dict() for key, metric in values.items()},
            "recommendations": recommendations_for(values)}


@app.get("/runs/{trace_id}/graph",
         **contract("Traces", "Build a graph with spans, propagation and ranked hypotheses.",
                    schema.Graph, s401="User session required", s404="Unknown trace or reference scenario"))
def saved_run_graph(trace_id: str, request: Request) -> dict[str, object]:
    run = request_store(request).get(trace_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Unknown trace ID")
    try:
        scenario = Scenario.from_dict(run["scenario"]) if run.get("scenario") else engine.dataset.get(run["scenario_id"])
    except KeyError as exc:
        raise HTTPException(404, "Unknown reference scenario") from exc
    return AgentToolGraphBuilder().build(scenario, Trace.from_dict(run))


@app.get("/runs/{trace_id}/findings",
         **contract("Traces", "Describe recorded policy and runtime evidence from a saved trace.",
                    schema.Findings, s401="User session required", s404="Unknown trace or reference scenario"))
def saved_run_findings(trace_id: str, request: Request) -> dict[str, object]:
    run = request_store(request).get(trace_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Unknown trace ID")
    try:
        scenario = Scenario.from_dict(run["scenario"]) if run.get("scenario") else engine.dataset.get(run["scenario_id"])
    except KeyError as exc:
        raise HTTPException(404, "Unknown reference scenario") from exc
    return analyze_trace(scenario, Trace.from_dict(run))


@app.post("/evaluations/{scenario_id}/stream", response_class=StreamingResponse, operation_id="stream_evaluation",
          **contract("Evaluation", "Start one persisted reference run. Read span events followed by a complete or error event.",
                     s401="User session required", s404="Unknown scenario", s422="Invalid mode"))
@app.get("/stream/{scenario_id}", response_class=StreamingResponse, deprecated=True,
         **contract("Evaluation", "Start one persisted reference run. Read span events followed by a complete or error event. Use POST for new clients.",
                    s401="User session required", s404="Unknown scenario", s422="Invalid mode"))
def stream_scenario(scenario_id: str, request: Request, mode: schema.Mode = "guarded") -> StreamingResponse:
    try:
        scenario = engine.dataset.get(scenario_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    events: Queue[tuple[str, dict[str, object]]] = Queue()
    scoped_engine = EvaluationEngine(engine.dataset, trace_store=request_store(request), recover_guard_stops=True)

    def run() -> None:
        try:
            listener = lambda span: events.put(("span", span.to_dict()))
            if mode == "guarded":
                owner_id = getattr(request.state, "owner_id", None)
                approval_handler = (lambda trace, event: approval_broker.request(trace, event, owner_id=owner_id)) \
                    if os.environ.get("MASGUARDEVAL_APPROVAL_TOKEN") else None
                trace = scoped_engine.run_guarded(scenario, on_span=listener, approval_handler=approval_handler)
            else:
                trace = scoped_engine.run_baseline(scenario, on_span=listener)
            values = scoped_engine.compute_metrics(scenario, trace)
            events.put(("complete", {"trace": trace.to_dict(), "recommendations": recommendations_for(values), "findings": analyze_trace(scenario, trace),
                                     "metrics": {key: value.to_dict() for key, value in values.items()}}))
        except Exception:
            events.put(("error", {"detail": "Evaluation failed"}))

    threading.Thread(target=copy_context().run, args=(run,), daemon=True).start()

    def emit():
        while True:
            kind, payload = events.get()
            yield f"event: {kind}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
            if kind in {"complete", "error"}:
                break

    return StreamingResponse(emit(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.get("/approvals", dependencies=[Depends(require_approval_auth)],
         **contract("Approvals", "List pending approvals or recent decisions in the current user scope.",
                    list[schema.Approval], s401="Approval token or user session required", s503="Approval token is not configured"))
def pending_approvals(request: Request, history: bool = False) -> list[dict[str, object]]:
    request_store(request)
    owner_id = getattr(request.state, "owner_id", None)
    if history:
        return approval_broker.recent_decisions(owner_id=owner_id)
    return approval_broker.list(status="pending", owner_id=owner_id)


@app.post("/approvals/{request_id}", dependencies=[Depends(require_approval_auth)],
         **contract("Approvals", "Resolve an approval once with a decision and a reason.",
                    schema.Approval, s401="Approval token or user session required", s404="Unknown request", s409="Request already resolved or expired", s503="Approval token is not configured"))
def decide_approval(
    request_id: str, payload: ApprovalDecisionRequest, request: Request,
) -> dict[str, object]:
    request_store(request)
    try:
        return approval_broker.decide(request_id, payload.approve, payload.reason,
                                      owner_id=getattr(request.state, "owner_id", None))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown approval request") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.get("/experiments",
         **contract("Research", "Run the deterministic reference suite and guard ablations.",
                    schema.Experiment))
def experiments() -> dict[str, object]:
    return ExperimentSuite(preview_engine).run().to_dict()


@app.get("/propagation/{scenario_id}",
         **contract("Traces", "Build propagation paths from the baseline reference run.",
                    schema.Propagation, s404="Unknown scenario"))
def propagation(scenario_id: str) -> dict[str, object]:
    try:
        result = preview_engine.evaluate(scenario_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return PropagationAnalyzer().analyze(result.baseline_trace).to_dict()


@app.get("/graph/{scenario_id}",
         **contract("Traces", "Build a baseline or guarded reference graph without saving the run.",
                    schema.Graph, s404="Unknown scenario", s422="Invalid mode"))
def agent_tool_graph(scenario_id: str, mode: schema.Mode = "guarded") -> dict[str, object]:
    try:
        result = preview_engine.evaluate(scenario_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return result.baseline_graph if mode == "baseline" else result.guarded_graph


@app.get("/scalability/batch",
         **contract("Research", "Evaluate configured scenarios using bounded local worker threads.",
                    schema.Batch, s422="Invalid worker or chunk size"))
def scalability_batch(max_workers: Annotated[int, Query(ge=1, le=16)] = 4,
                      chunk_size: Annotated[int, Query(ge=1, le=500)] = 10) -> dict[str, object]:
    try:
        return BatchEvaluationExecutor(preview_engine, max_workers=max_workers, chunk_size=chunk_size).run().to_dict()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/evaluator/agreement",
         **contract("Research", "Compute Cohen kappa for paired labels. Kappa is null when expected agreement is one.",
                    AgreementResult, s422="Invalid or unequal label lists"))
def evaluator_agreement(payload: AgreementRequest) -> dict[str, object]:
    try:
        return EvaluatorAgreement.cohens_kappa(payload.labels_a, payload.labels_b).to_dict()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
