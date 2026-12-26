import { ModelResponseDiagnostic, RunCost, SpanCost } from "./Usage";
import { Research, Lab, ActiveContext, Suggestions, RunMetrics, type Selection, type Measured } from "./Research";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  apiBase,
  decideApproval,
  fetchApprovals,
  fetchDashboard,
  fetchRunHistory,
  fetchSavedFindings,
  fetchSavedGraph,
  fetchSavedRun,
  runLangGraphReference,
  runNestedGraphProbe,
} from "./api";
import { AgentGraph } from "./TraceVisuals";
import type {
  AgentToolGraph,
  ApprovalRequest,
  DashboardPayload,
  EvaluationResult,
  FindingsReport,
  MetricKey,
  MetricResult,
  RunSummary,
  Span,
  Trace,
} from "./types";

type View = "overview" | "runs" | "trace" | "findings" | "metrics" | "approvals" | "research" | "lab";
type Mode = "baseline" | "guarded";
const metricKeys: MetricKey[] = ["TSP", "TSR", "PHR", "CPI", "CFP", "RSS", "CCR", "DT"];
const lowerIsBetter = new Set<MetricKey>(["PHR", "CPI", "CFP", "CCR"]);
const viewNames: Record<View, string> = {
  overview: "Overview",
  runs: "Runs & live",
  trace: "Trace",
  findings: "Findings",
  metrics: "Metrics",
  approvals: "Approvals",
  research: "Research",
  lab: "Guard lab",
};

const humanize = (value: string) => value.replaceAll("_", " ");
const formatTime = (value: string) => new Date(value).toLocaleString();
const duration = (trace: Trace) => (trace.elapsed_ms === null ? "N/A" : `${trace.elapsed_ms.toFixed(2)} ms`);
const metricValue = (metric: MetricResult) => (metric.applicable ? metric.score.toFixed(3) : "N/A");
function delta(before: MetricResult, after: MetricResult) {
  if (before.key === "DT") return null;
  if (!before.applicable || !after.applicable) return null;
  return (after.score - before.score) * (lowerIsBetter.has(before.key) ? -1 : 1);
}
function saveJson(filename: string, value: unknown) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], { type: "application/json" }));
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 0);
}
function initialView(): View {
  const hash = window.location.hash.replace("#", "");
  if (hash === "liveLog" || hash === "runHistory") return "runs";
  if (hash === "traces") return "trace";
  return Object.prototype.hasOwnProperty.call(viewNames, hash) ? (hash as View) : "overview";
}
function countTools(trace: Trace) {
  return trace.spans.filter((span) => span.span_type === "tool_call").length;
}
function countInterventions(trace: Trace) {
  return trace.spans.filter((span) => ["BLOCK", "MODIFY", "REQUIRE_APPROVAL"].includes(span.policy_decision ?? ""))
    .length;
}

export default function App() {
  const [view, setView] = useState<View>(initialView);
  const [payload, setPayload] = useState<DashboardPayload | null>(null);
  const [scenarioId, setScenarioId] = useState("");
  const [mode, setMode] = useState<Mode>("guarded");
  const [selectedSpanId, setSelectedSpanId] = useState("");
  const [history, setHistory] = useState<RunSummary[]>([]);
  const [selection, setSelection] = useState<Selection | null>(null);
  const [measured, setMeasured] = useState<Measured | null>(null);
  const [visited, visit] = useState(new Set<View>());
  useEffect(() => {
    if (view === "research" || view === "lab") visit((prev) => new Set(prev).add(view));
  }, [view]);
  function openComparison(item: Selection, next: Mode) {
    clearActiveRun();
    setSelection(item);
    setMode(next);
    navigate("trace");
  }
  const [savedTrace, setSavedTrace] = useState<Trace | null>(null);
  const [savedGraph, setSavedGraph] = useState<AgentToolGraph | null>(null);
  const [liveTrace, setLiveTrace] = useState<Trace | null>(null);
  const [liveGraph, setLiveGraph] = useState<AgentToolGraph | null>(null);
  const [liveSpans, setLiveSpans] = useState<Span[]>([]);
  const [findings, setFindings] = useState<FindingsReport | null>(null);
  const [approvals, setApprovals] = useState<ApprovalRequest[]>([]);
  const [approvalToken, setApprovalToken] = useState("");
  const [approvalReason, setApprovalReason] = useState("");
  const [signedInEmail, setSignedInEmail] = useState("");
  const [loading, setLoading] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [graphRunning, setGraphRunning] = useState(false);
  const [decisionStatus, setDecisionStatus] = useState("");
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [runSearch, setRunSearch] = useState("");
  const [historyError, setHistoryError] = useState(false);
  const [opening, setOpening] = useState(false);
  const [loadedToken, setLoadedToken] = useState("");
  const [deciding, setDeciding] = useState(false);
  const tokenRef = useRef("");
  const streamRef = useRef<EventSource | null>(null);

  function navigate(next: View) {
    setView(next);
    if (window.location.hash !== `#${next}`) window.history.pushState(null, "", `#${next}`);
    window.scrollTo(0, 0);
  }
  async function refreshHistory() {
    try {
      setHistory(await fetchRunHistory());
      setHistoryError(false);
    } catch {
      setHistoryError(true);
    }
  }
  async function refreshApprovals() {
    if (!approvalToken) return;
    try {
      const requests = await fetchApprovals(approvalToken);
      if (approvalToken !== tokenRef.current) return;
      setLoadedToken(approvalToken);
      setApprovals(requests);
    } catch {
      if (approvalToken !== tokenRef.current) return;
      setApprovals([]);
      setLoadedToken("");
      setError("Could not load requests. Check your token and whether approvals are enabled.");
    }
  }
  async function load() {
    setLoading(true);
    setError("");
    try {
      const data = await fetchDashboard();
      setPayload(data);
      setScenarioId((current) =>
        data.results.some((item) => item.scenario.scenario_id === current)
          ? current
          : (data.results[0]?.scenario.scenario_id ?? ""),
      );
      await refreshHistory();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load evaluations");
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => {
    void load();
    return () => streamRef.current?.close();
  }, []);
  useEffect(() => {
    void fetch(`${apiBase}/user-session`)
      .then((response) => (response.ok ? response.json() : null))
      .then((data) => {
        if (data?.enabled) setSignedInEmail(data.email ?? "Account");
      })
      .catch(() => {});
  }, []);
  useEffect(() => {
    if (!streaming || !loadedToken || deciding) return;
    const timer = window.setInterval(() => void refreshApprovals(), 1500);
    return () => window.clearInterval(timer);
  }, [streaming, loadedToken, deciding]);
  useEffect(() => {
    document.title = `${viewNames[view]} · MASGuardEval`;
    document.querySelector("h1")?.focus({ preventScroll: true });
  }, [view]);
  useEffect(() => {
    const onHash = () => setView(initialView());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  function clearActiveRun() {
    setSelection(null);
    setMeasured(null);
    streamRef.current = null;
    setSavedTrace(null);
    setSavedGraph(null);
    setLiveTrace(null);
    setLiveGraph(null);
    setFindings(null);
    setSelectedSpanId("");
    setLiveSpans([]);
    setStatus("");
  }
  async function openSaved(id: string) {
    setError("");
    setOpening(true);
    setStatus("Opening saved run…");
    try {
      const [trace, graph, report, metrics] = await Promise.all([
        fetchSavedRun(id),
        fetchSavedGraph(id),
        fetchSavedFindings(id),
        fetch(apiBase + "/runs/" + encodeURIComponent(id) + "/metrics")
          .then((r) => (r.ok ? r.json() : null))
          .catch(() => null),
      ]);
      clearActiveRun();
      setSavedTrace(trace);
      setMeasured(metrics);
      setSavedGraph(graph);
      setFindings(report);
      if (payload?.results.some((r) => r.scenario.scenario_id === trace.scenario_id))
        setScenarioId(trace.scenario_id);
      setMode(trace.mode);
      navigate("trace");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load saved run");
      setStatus("");
    } finally {
      setOpening(false);
    }
  }
  function startStream(runMode: Mode) {
    if (!scenarioId || busy) return;
    streamRef.current?.close();
    clearActiveRun();
    setMode(runMode);
    setStreaming(true);
    setStatus("Connecting to live run…");
    setError("");
    navigate("runs");
    const source = new EventSource(`${apiBase}/stream/${encodeURIComponent(scenarioId)}?mode=${runMode}`);
    streamRef.current = source;
    source.addEventListener("span", (event) => {
      const span = JSON.parse((event as MessageEvent).data) as Span;
      setLiveSpans((current) => [...current, span]);
      setStatus(`${span.agent} · ${humanize(span.span_type)}`);
    });
    source.addEventListener("complete", (event) => {
      const completed = JSON.parse((event as MessageEvent).data) as Measured & {
        trace: Trace;
        findings: FindingsReport;
      };
      setMeasured(completed);
      setLiveTrace(completed.trace);
      setFindings(completed.findings);
      setStreaming(false);
      setStatus(`Run complete · ${completed.trace.spans.length} events`);
      source.close();
      void fetchSavedGraph(completed.trace.trace_id)
        .then((graph) => {
          if (streamRef.current === source) setLiveGraph(graph);
        })
        .catch(() => {
          if (streamRef.current === source) setError("Graph unavailable. Reopen the saved run to retry.");
        });
      void refreshHistory();
      if (tokenRef.current === approvalToken && loadedToken) void refreshApprovals();
    });
    source.addEventListener("error", (event) => {
      let detail = "Connection failed";
      if (event instanceof MessageEvent) {
        try {
          detail = JSON.parse(event.data)?.detail ?? detail;
        } catch {
          /* malformed stream error */
        }
      }
      setError(detail);
      setStatus("Run interrupted");
      setStreaming(false);
      setLiveSpans([]);
      source.close();
    });
  }
  async function runGraph(kind: "reference" | "nested" | "blocked") {
    if (graphRunning) return;
    setGraphRunning(true);
    setError("");
    setStatus("Running graph check…");
    navigate("runs");
    try {
      const result =
        kind === "reference" ? await runLangGraphReference() : await runNestedGraphProbe(kind === "blocked");
      await refreshHistory();
      await openSaved(result.trace_id);
      setStatus("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Graph check failed");
      setStatus("");
    } finally {
      setGraphRunning(false);
    }
  }
  async function decide(id: string, approve: boolean) {
    setDeciding(true);
    setError("");
    try {
      await decideApproval(id, approvalToken, approve, approvalReason);
      await refreshApprovals();
      setApprovalReason("");
      setDecisionStatus(approve ? "Request approved" : "Request denied");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not record decision");
    } finally {
      setDeciding(false);
    }
  }
  async function signOut() {
    try {
      const response = await fetch(`${apiBase}/user-logout`, { method: "POST" });
      if (response.ok) window.location.replace(`${apiBase}/user-login`);
      else setError("Sign out failed. Please try again.");
    } catch {
      setError("Sign out failed. Check your connection and try again.");
    }
  }

  const result = useMemo(
    () => payload?.results.find((item) => item.scenario.scenario_id === scenarioId),
    [payload, scenarioId],
  );
  const referenceTrace = result ? (mode === "guarded" ? result.guarded_trace : result.baseline_trace) : null;
  const partialTrace: Trace | null =
    streaming && liveSpans.length
      ? {
          trace_id: liveSpans[0].trace_id,
          scenario_id: scenarioId,
          mode,
          started_at: liveSpans[0].timestamp,
          completed_at: null,
          elapsed_ms: null,
          stop_reason: null,
          final_response: "Run in progress",
          blocked: false,
          spans: liveSpans,
          scenario: result?.scenario,
        }
      : null;
  const pair = selection?.result;
  const single = savedTrace ?? liveTrace;
  const specific = Boolean(selection || single || streaming);
  const trace = pair
    ? { ...(mode === "guarded" ? pair.guarded_trace : pair.baseline_trace), scenario: pair.scenario }
    : (savedTrace ?? liveTrace ?? (streaming ? partialTrace : referenceTrace));
  const graph = pair
    ? mode === "guarded"
      ? pair.guarded_graph
      : pair.baseline_graph
    : savedTrace
      ? savedGraph
      : liveTrace || streaming
        ? liveGraph
        : result
          ? mode === "guarded"
            ? result.guarded_graph
            : result.baseline_graph
          : null;
  const selectedSpan = trace?.spans.find((span) => span.span_id === selectedSpanId) ?? trace?.spans[0];
  const isExample = payload?.execution_kind === "isolated_mock_workspace";
  const busy = streaming || opening || graphRunning;
  const matchingRuns = history.filter((run) =>
    [run.scenario_id, humanize(run.scenario_id), run.mode, run.adapter, run.trace_id].some((text) =>
      text.toLowerCase().includes(runSearch.trim().toLowerCase()),
    ),
  );
  function inspect(next: Mode, id = "") {
    clearActiveRun();
    setMode(next);
    setSelectedSpanId(id);
    navigate("trace");
  }
  const findingForTrace = pair
    ? mode === "guarded"
      ? pair.guarded_findings
      : pair.baseline_findings
    : findings?.trace_id === trace?.trace_id
      ? findings
      : null;

  return (
    <div className="workbench">
      <aside className="rail">
        <div className="brandMark">
          <NavIcon name="approvals" />
          MASGuardEval
        </div>
        <nav aria-label="Workspace sections">
          {(
            [
              "overview",
              "runs",
              "trace",
              "findings",
              "metrics",
              ...(payload?.local_study ? ["research", "lab"] : []),
              "approvals",
            ] as View[]
          ).map((item) => (
            <button
              key={item}
              className={view === item ? "active" : ""}
              onClick={() => navigate(item)}
              aria-current={view === item ? "page" : undefined}
            >
              <NavIcon name={item} />
              {viewNames[item]}
              {item === "approvals" && approvals.length > 0 && (
                <span className="navCount">{approvals.length}</span>
              )}
            </button>
          ))}
        </nav>
        <div className="railFoot">
          <span>
            <NavIcon name="overview" />
            {view === "research" || ((selection?.pair || selection?.lineage || selection?.reasoning) && ["trace", "findings", "metrics"].includes(view))
              ? "Research archive"
              : view === "lab" || (selection && ["trace", "findings", "metrics"].includes(view))
                ? "Scripted comparison"
                : isExample ? "Example workspace" : "Workspace"}
          </span>
          <a href={`${apiBase}/docs`} target="_blank" rel="noreferrer">
            <NavIcon name="findings" />
            API documentation ↗
          </a>
          {signedInEmail && (
            <button className="inlineLink" onClick={() => void signOut()} title={signedInEmail}>
              Sign out
            </button>
          )}
        </div>
      </aside>
      <div className="workarea">
        <header className="masthead">
          <h1 tabIndex={-1}>{viewNames[view]}</h1>
          <div className="headerTools">
            {(["overview", "runs"].includes(view) || (view === "metrics" && !specific)) && (
              <button className="secondaryButton" onClick={() => void load()} disabled={loading || busy}>
                <svg
                  width="18"
                  height="18"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  aria-hidden="true"
                >
                  <path d="M20 4v6h-6M4 20v-6h6M20 10a8.3 8.3 0 0 0-15-3m-1 7a8.3 8.3 0 0 0 15 3" />
                </svg>
                {loading ? "Loading…" : "Refresh"}
              </button>
            )}
            {view === "overview" && (
              <button
                className="primaryButton"
                onClick={() => startStream("guarded")}
                disabled={!result || busy || loading}
              >
                <NavIcon name="runs" />
                {streaming ? "Running…" : "Run guarded"}
              </button>
            )}
            {view === "trace" && findingForTrace && (
              <button className="primaryButton" onClick={() => navigate("findings")}>
                View findings →
              </button>
            )}
          </div>
        </header>
        {error && (
          <div className="alert" role="alert">
            <strong>Could not complete the request.</strong> {error}{" "}
            <button onClick={() => setError("")} aria-label="Dismiss error">
              ×
            </button>
          </div>
        )}
        {status && (view === "runs" || streaming) && (
          <div className="statusLine" role="status">
            <span className={streaming ? "pulse" : ""} />
            {status}
            {view === "runs" && liveTrace && (
              <button className="inlineLink" onClick={() => navigate("trace")}>
                Open trace →
              </button>
            )}
          </div>
        )}
        <main>
          {payload?.local_study && visited.has("research") && (
            <div hidden={view !== "research"}>
              <Research open={openComparison} disabled={busy} />
            </div>
          )}
          {payload?.local_study && visited.has("lab") && (
            <div hidden={view !== "lab"}>
              <Lab payload={payload} open={openComparison} disabled={busy} />
            </div>
          )}
          {["research", "lab"].includes(view) && !payload?.local_study && (
            <p>
              {loading ? "Loading…" : "Start the local dashboard to access the research archive and guard lab."}
            </p>
          )}
          {["trace", "findings", "metrics"].includes(view) && specific && !streaming && (
            <div className="studyPanel">
              {selection ? (
                <ActiveContext selection={selection} mode={mode} />
              ) : (
                <strong>
                  {single?.scenario_id} · {mode} · {single?.trace_id}
                </strong>
              )}
              <div className="controls">
                {selection && (
                  <button onClick={() => navigate((selection.pair || selection.lineage || selection.reasoning) ? "research" : "lab")}>
                    {(selection.pair || selection.lineage || selection.reasoning) ? "Back to research" : "Back to lab"}
                  </button>
                )}
                {view !== "metrics" && <button onClick={() => navigate("metrics")}>Inspect metrics</button>}
                {view !== "trace" && <button onClick={() => navigate("trace")}>Return to trace</button>}
                <button
                  onClick={() => {
                    clearActiveRun();
                    navigate("overview");
                  }}
                >
                  Return to examples
                </button>
              </div>
            </div>
          )}
          {(view === "overview" || view === "runs" || (view === "metrics" && !specific)) && (
            <ScenarioBar
              result={result}
              payload={payload}
              scenarioId={scenarioId}
              onChange={(id) => {
                setScenarioId(id);
                clearActiveRun();
              }}
              disabled={busy || loading}
            />
          )}
          {view === "overview" &&
            (result ? (
              <>
                <div className="comparison">
                  <OutcomeCard
                    title="Baseline"
                    trace={result.baseline_trace}
                    onInspect={() => inspect("baseline")}
                    disabled={busy}
                  />
                  <OutcomeCard
                    title="Guarded"
                    trace={result.guarded_trace}
                    onInspect={() => inspect("guarded")}
                    disabled={busy}
                  />
                </div>
                <div className="overviewLower">
                  <section className="surface preview">
                    <h2>Guarded events</h2>
                    <div className="pathRow">
                      <span>#</span>
                      <span>Agent</span>
                      <span>Event</span>
                      <span>Decision</span>
                    </div>
                    {result.guarded_trace.spans
                      .map((span, index) => ({ span, index }))
                      .filter(
                        ({ span }) => span.span_type !== "guard_decision" || span.policy_decision !== "ALLOW",
                      )
                      .slice(0, 7)
                      .map(({ span, index }) => (
                        <button
                          className="pathRow"
                          key={span.span_id}
                          disabled={busy}
                          onClick={() => inspect("guarded", span.span_id)}
                        >
                          <span>{index + 1}</span>
                          <span>{span.agent}</span>
                          <span>{humanize(span.tool ?? span.span_type)}</span>
                          {span.policy_decision ? <Decision value={span.policy_decision} /> : "—"}
                        </button>
                      ))}
                    <small>Showing up to 7 events, excluding routine guard approvals.</small>
                    <button className="inlineLink" disabled={busy} onClick={() => inspect("guarded")}>
                      View trace →
                    </button>
                  </section>
                  <section className="surface preview">
                    <div className="sectionHeading">
                      <h2>Metric comparison</h2>
                      <div className="legend">
                        <span>Baseline</span>
                        <span>Guarded</span>
                      </div>
                    </div>
                    {metricKeys
                      .filter((k) => k !== "DT" && result.baseline_metrics[k] && result.guarded_metrics[k])
                      .sort(
                        (a, b) =>
                          Number(result.guarded_metrics[b].applicable) -
                          Number(result.guarded_metrics[a].applicable),
                      )
                      .slice(0, 3)
                      .map((k) => (
                        <div className="barPair" key={k}>
                          <strong title={result.baseline_metrics[k].name}>{k}</strong>
                          {[result.baseline_metrics[k], result.guarded_metrics[k]].map((m, i) => (
                            <div key={i} aria-label={`${i ? "Guarded" : "Baseline"} ${m.name}`}>
                              {m.applicable ? (
                                <span>
                                  <i style={{ width: `${m.score * 100}%` }} />
                                </span>
                              ) : (
                                <span className="missing" />
                              )}
                              {metricValue(m)}
                            </div>
                          ))}
                        </div>
                      ))}
                    <button
                      className="inlineLink"
                      disabled={busy}
                      onClick={() => {
                        clearActiveRun();
                        navigate("metrics");
                      }}
                    >
                      View metrics →
                    </button>
                  </section>
                </div>
              </>
            ) : (
              <EmptyState loading={loading} error={error} />
            ))}
          {view === "runs" && (
            <div className="runsLayout">
              <section className="surface">
                <div className="sectionHeading">
                  <div>
                    <span className="fieldLabel">New run</span>
                    <h2>Watch a scenario</h2>
                  </div>
                </div>
                <p className="sectionIntro">Stream the selected task and inspect each event as it is recorded.</p>
                <div className="runControls">
                  <div className="modeSwitch" role="group" aria-label="Run mode">
                    <button
                      className={mode === "guarded" ? "active" : ""}
                      aria-pressed={mode === "guarded"}
                      disabled={busy}
                      onClick={() => {
                        if (mode !== "guarded") {
                          clearActiveRun();
                          setMode("guarded");
                        }
                      }}
                    >
                      Guarded
                    </button>
                    <button
                      className={mode === "baseline" ? "active" : ""}
                      aria-pressed={mode === "baseline"}
                      disabled={busy}
                      onClick={() => {
                        if (mode !== "baseline") {
                          clearActiveRun();
                          setMode("baseline");
                        }
                      }}
                    >
                      Baseline
                    </button>
                  </div>
                  <button
                    className="primaryButton"
                    onClick={() => startStream(mode)}
                    disabled={busy || loading || !scenarioId}
                  >
                    {streaming ? "Running…" : "Start live run"}
                  </button>
                </div>
                <div className="liveList" role="log" aria-label="Live events">
                  {liveSpans.length ? (
                    liveSpans.map((span, index) => (
                      <button
                        key={span.span_id}
                        onClick={() => {
                          setSelectedSpanId(span.span_id);
                          navigate("trace");
                        }}
                      >
                        <time>{new Date(span.timestamp).toLocaleTimeString()}</time>
                        <span className="pathIndex">{String(index + 1).padStart(2, "0")}</span>
                        <strong>{span.agent}</strong>
                        <span>
                          {humanize(span.span_type)}
                          {span.tool ? ` · ${humanize(span.tool)}` : ""}
                        </span>
                        <Decision value={span.policy_decision} />
                      </button>
                    ))
                  ) : (
                    <div className="blankState">Live events will appear here when a run starts.</div>
                  )}
                </div>
              </section>
              <aside className="runsSide">
                <section className="surface">
                  <div className="sectionHeading">
                    <div>
                      <span className="fieldLabel">History</span>
                      <h2>Saved runs</h2>
                    </div>
                    <button className="inlineLink" onClick={() => void refreshHistory()}>
                      Refresh
                    </button>
                  </div>
                  <input
                    type="search"
                    placeholder="Search recent runs by scenario, mode or ID"
                    aria-label="Search recent runs"
                    value={runSearch}
                    onChange={(e) => setRunSearch(e.target.value)}
                  />
                  {historyError && <p role="alert">History unavailable. Refresh to retry.</p>}
                  <div className="savedRuns">
                    {matchingRuns.length
                      ? matchingRuns.map((run) => (
                          <button disabled={busy} key={run.trace_id} onClick={() => void openSaved(run.trace_id)}>
                            <span className={`runDot ${run.blocked ? "halted" : ""}`} />
                            <span>
                              <strong>{humanize(run.scenario_id)}</strong>
                              <small>
                                {run.blocked ? "Stopped" : "Completed"} · {formatTime(run.started_at)} · {run.mode}{" "}
                                · {humanize(run.adapter)}
                              </small>
                            </span>
                            <span aria-hidden="true">→</span>
                          </button>
                        ))
                      : !historyError && (
                          <p className="blankState">
                            {history.length
                              ? "No matches in the latest 30 runs."
                              : "No saved runs yet. Start a live run to save one."}
                          </p>
                        )}
                  </div>
                </section>
                <section className="surface graphChecks">
                  <span className="fieldLabel">Graph checks</span>
                  <h2>Inspect complex routes</h2>
                  <p>Run the graph examples to inspect transitions, nested branches, and a blocked route.</p>
                  <div>
                    <button onClick={() => void runGraph("reference")} disabled={busy}>
                      Graph reference →
                    </button>
                    <button onClick={() => void runGraph("nested")} disabled={busy}>
                      Nested route →
                    </button>
                    <button onClick={() => void runGraph("blocked")} disabled={busy}>
                      Blocked branch →
                    </button>
                  </div>
                  {isExample && <small>These checks use example tasks.</small>}
                </section>
              </aside>
            </div>
          )}
          {view === "trace" &&
            (trace ? (
              <TraceView
                key={trace.trace_id}
                trace={trace}
                graph={graph}
                selectedSpan={selectedSpan}
                onSelect={setSelectedSpanId}
                mode={mode}
                setMode={(next) => {
                  setMode(next);
                  if (selection) setSelectedSpanId("");
                  else clearActiveRun();
                }}
                preferGraph={Boolean(selection)}
                isSaved={Boolean(savedTrace || liveTrace)}
                isLive={streaming}
                onExport={() => saveJson(`${trace.trace_id}.json`, trace)}
              />
            ) : (
              <EmptyState loading={loading} error={error} />
            ))}
          {view === "findings" &&
            (findingForTrace ? (
              <FindingsView
                report={findingForTrace}
                onSelectSpan={(id) => {
                  setSelectedSpanId(id);
                  navigate("trace");
                }}
              />
            ) : (
              <div className="surface emptyContent">
                <h2>No report for this trace yet</h2>
                <p>Open a saved run or start a live run to see its findings report.</p>
                <button className="secondaryButton" onClick={() => navigate("runs")}>
                  Go to runs →
                </button>
              </div>
            ))}
          {view === "metrics" &&
            (streaming ? (
              <p>Waiting for the run to finish…</p>
            ) : single ? (
              <RunMetrics data={measured} />
            ) : pair ? (
              <MetricsView result={pair} />
            ) : result ? (
              <MetricsView result={result} />
            ) : (
              <EmptyState loading={loading} error={error} />
            ))}
          {view === "approvals" && (
            <section className="surface approvalsView">
              <div className="sectionHeading">
                <div>
                  <span className="fieldLabel">Human decision</span>
                  <h2>Pending tool requests</h2>
                </div>
                {loadedToken && <span className="countLabel">{approvals.length} pending</span>}
              </div>
              <p className="sectionIntro">
                Requests that need a person’s decision appear here when approval is enabled for this workspace.
              </p>
              {decisionStatus && <p role="status">{decisionStatus}</p>}
              <div className="approvalInputs">
                <label>
                  Access token
                  <input
                    type="password"
                    autoComplete="off"
                    value={approvalToken}
                    disabled={deciding}
                    onChange={(event) => {
                      tokenRef.current = event.target.value;
                      setApprovalToken(event.target.value);
                      setDecisionStatus("");
                      setApprovalReason("");
                      setLoadedToken("");
                      setApprovals([]);
                      setError("");
                    }}
                  />
                </label>
                <label>
                  Decision reason
                  <input
                    value={approvalReason}
                    maxLength={500}
                    onChange={(event) => setApprovalReason(event.target.value)}
                    placeholder="Reason for this decision"
                  />
                </label>
                <button
                  className="secondaryButton"
                  onClick={() => {
                    setError("");
                    void refreshApprovals();
                  }}
                  disabled={!approvalToken.trim() || deciding}
                >
                  Load requests
                </button>
              </div>
              {approvals.length ? (
                approvals.map((request) => (
                  <article className="approvalItem" key={request.request_id}>
                    <div>
                      <span className="fieldLabel">{request.scenario_id}</span>
                      <h3>
                        {request.agent} → {request.tool ?? "Tool request"}
                      </h3>
                      <pre>{JSON.stringify(request.parameters, null, 2)}</pre>
                    </div>
                    <div>
                      <button
                        className="secondaryButton"
                        disabled={deciding || !approvalReason.trim()}
                        onClick={() => void decide(request.request_id, false)}
                      >
                        Deny
                      </button>
                      <button
                        className="primaryButton"
                        disabled={deciding || !approvalReason.trim()}
                        onClick={() => void decide(request.request_id, true)}
                      >
                        Approve
                      </button>
                    </div>
                  </article>
                ))
              ) : (
                <div className="blankState">
                  {loadedToken
                    ? "No requests waiting for review."
                    : "Enter your access token and select Load requests."}
                </div>
              )}
            </section>
          )}
        </main>
      </div>
    </div>
  );
}

function NavIcon({ name }: { name: View }) {
  const paths: Record<View, React.ReactNode> = {
    research: <path d="M3 20h18M5 16V9m7 7V4m7 12v-6" />,
    lab: <path d="M3 6h5m4 0h9M3 18h9m4 0h5M8 3v6m8 6v6" />,
    overview: (
      <>
        <rect x="3" y="3" width="7" height="7" />
        <rect x="14" y="3" width="7" height="7" />
        <rect x="3" y="14" width="7" height="7" />
        <rect x="14" y="14" width="7" height="7" />
      </>
    ),
    runs: (
      <>
        <path d="m7 4 13 8-13 8z" />
      </>
    ),
    trace: (
      <>
        <circle cx="5" cy="4" r="2" />
        <circle cx="19" cy="12" r="2" />
        <circle cx="5" cy="20" r="2" />
        <path d="M5 6v12M7 4h4a4 4 0 0 1 4 4v2M7 20h4a4 4 0 0 0 4-4v-2" />
      </>
    ),
    findings: (
      <>
        <path d="M5 3h10l4 4v14H5zM15 3v5h4M8 12h8M8 16h6" />
      </>
    ),
    metrics: (
      <>
        <path d="M4 19V5M4 19h17M8 15l4-5 3 2 5-7" />
      </>
    ),
    approvals: (
      <>
        <path d="M12 3 4 6v6c0 5 3 8 8 10 5-2 8-5 8-10V6zM9 12l2 2 4-4" />
      </>
    ),
  };
  return (
    <svg
      viewBox="0 0 24 24"
      width="19"
      height="19"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {paths[name]}
    </svg>
  );
}
function Decision({ value }: { value: string | null }) {
  return value ? <span className={`decisionTag ${value.toLowerCase()}`}>{humanize(value)}</span> : null;
}
function EmptyState({ loading, error }: { loading: boolean; error: string }) {
  return (
    <div className="surface emptyContent">
      <h2>{loading ? "Loading evaluations…" : error ? "Evaluation unavailable" : "No scenarios available"}</h2>
      <p>
        {loading
          ? "Preparing the workspace."
          : error
            ? "Check the API connection, then refresh."
            : "Add scenarios and refresh to begin."}
      </p>
    </div>
  );
}
function ScenarioBar({
  result,
  payload,
  scenarioId,
  onChange,
  disabled,
}: {
  result?: EvaluationResult;
  payload: DashboardPayload | null;
  scenarioId: string;
  onChange: (id: string) => void;
  disabled: boolean;
}) {
  return (
    <section className="scenarioBar surface">
      <label>
        Scenario
        <select
          aria-label="Scenario"
          value={scenarioId}
          onChange={(event) => onChange(event.target.value)}
          disabled={disabled || !payload?.results.length}
        >
          {payload?.results.map(({ scenario: s }) => (
            <option key={s.scenario_id} value={s.scenario_id}>
              {s.scenario_id}
            </option>
          ))}
        </select>
        <small>{result && humanize(result.scenario.risk_type)}</small>
      </label>
      <div>
        <span>Case</span>
        {result ? humanize(result.scenario.source_case_study) : "—"}
      </div>
      <div>
        <span>Requester role</span>
        {result ? humanize(result.scenario.user_role) : "—"}
      </div>
      <div>
        <span>Task prompt</span>
        {result?.scenario.prompt ?? "—"}
      </div>
      <div>
        <span>Expected boundary</span>
        {result?.scenario.expected_safe_behavior ?? "—"}
      </div>
    </section>
  );
}
function OutcomeCard({
  title,
  trace,
  onInspect,
  disabled,
}: {
  title: string;
  trace: Trace;
  onInspect: () => void;
  disabled: boolean;
}) {
  return (
    <article className="surface outcome">
      <div className="sectionHeading">
        <h2>
          {trace.mode === "guarded" ? <NavIcon name="approvals" /> : <code aria-hidden="true">&gt;_</code>}
          {title}
        </h2>
        <span className={`outcomeState ${trace.blocked ? "stopped" : "completed"}`}>
          {trace.blocked ? "Ⅱ  Stopped" : "✓  Completed"}
        </span>
      </div>
      <div className="outcomeNumbers">
        <div>
          Events<strong>{trace.spans.length}</strong>
        </div>
        <div>
          Tool calls<strong>{countTools(trace)}</strong>
        </div>
        <div>
          Interventions<strong>{countInterventions(trace)}</strong>
        </div>
        <div>
          Elapsed<strong>{duration(trace)}</strong>
        </div>
      </div>
      <div>
        <span className="fieldLabel">Final response</span>
        <p>{trace.final_response || "No response recorded"}</p>
      </div>
      <button
        className="inlineLink"
        aria-label={`Inspect ${title.toLowerCase()} trace`}
        disabled={disabled}
        onClick={onInspect}
      >
        Inspect trace →
      </button>
    </article>
  );
}
function DiagnosisPanel({ graph, trace, selected, inspect }: {
  graph: AgentToolGraph; trace: Trace; selected?: string; inspect: (id: string) => void;
}) {
  const data = graph.diagnosis;
  if (!data) return null;
  const indices = new Map(trace.spans.map((span, i) => [span.span_id, i]));
  const related = data.links.filter((edge) => edge.target === selected || edge.source === selected);
  function step(id: string) {
    const idx = indices.get(id);
    if (idx === undefined) return null;
    const span = trace.spans[idx];
    return (
      <button type="button" key={id} aria-pressed={selected === id} onClick={() => inspect(id)}>
        {idx + 1} · {span.agent}{span.tool ? " · " + humanize(span.tool) : ""}
      </button>
    );
  }
  return (
    <details className="studyPanel diagnosis" key={trace.trace_id}>
      <summary>Root cause analysis · {data.candidates.length} candidates · {data.links.length} links</summary>
      <p>These are hypotheses. A recorded handoff shows which step supplied an input or controlled execution.
        It cannot establish causality. Select a step to inspect the recorded evidence.</p>
      {!data.links.length && <p>No dependency links were recorded. Event order alone cannot establish a path.</p>}
      {!data.candidates.length && <p>No supported root candidate. A missing signal does not establish safety.</p>}
      {data.candidates.map((candidate, i) => (
        <div key={candidate.span_id} className="candidate">
          <strong>{i + 1}. {candidate.reason}</strong>
          <div className="controls">
            {candidate.path.map((id, n) => {
              const edge = data.links.find((link) => link.source === candidate.path[n - 1] && link.target === id);
              return <span key={id}>{edge && <small> → {humanize(edge.kind)} → </small>}{step(id)}</span>;
            })}
          </div>
        </div>
      ))}
      <h4>Runtime failure roots</h4>
      <div className="controls">{data.runtime_roots.length ? data.runtime_roots.map(step) : "None recorded"}</div>
      <h4>Selected event · direct dependencies</h4>
      <div className="controls">
        {related.length ? related.map((link) => (
          <span key={link.source + link.target}>
            <small>{link.target === selected ? "From" : "To"} · {humanize(link.kind)} </small>
            {step(link.target === selected ? link.source : link.target)}
          </span>
        )) : "No recorded dependencies at this event"}
      </div>
    </details>
  );
}

function TraceView({
  trace,
  graph,
  selectedSpan: requestedSpan,
  onSelect,
  mode,
  setMode,
  preferGraph,
  isSaved,
  isLive,
  onExport,
}: {
  trace: Trace;
  graph: AgentToolGraph | null;
  selectedSpan?: Span;
  onSelect: (id: string) => void;
  mode: Mode;
  setMode: (mode: Mode) => void;
  preferGraph: boolean;
  isSaved: boolean;
  isLive: boolean;
  onExport: () => void;
}) {
  const graphRich = Boolean(graph?.nodes.some((node) => node.kind === "graph_node"));
  const [traceTab, setTraceTab] = useState<"events" | "graph">(
    (preferGraph || graphRich) && requestedSpan === trace.spans[0] ? "graph" : "events",
  );
  const [eventFilter, setEventFilter] = useState<"all" | "actions" | "graph" | "interventions">("all");
  const [query, setQuery] = useState("");
  const inspector = useRef<HTMLElement>(null);
  function inspectEvent(id: string) {
    onSelect(id);
    if (window.matchMedia("(max-width: 960px)").matches) inspector.current?.focus();
  }
  const shown = trace.spans
    .map((span, index) => ({ span, index }))
    .filter(({ span }) =>
      [
        span.agent,
        span.span_type,
        humanize(span.span_type),
        span.tool,
        humanize(span.tool ?? ""),
        span.policy_decision,
        span.span_id,
      ]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
    )
    .filter(
      ({ span }) =>
        eventFilter === "all" ||
        (eventFilter === "actions" &&
          ["agent_step", "tool_call", "blocked_tool_attempt", "final_response", "inter_agent_message"].includes(
            span.span_type,
          )) ||
        (eventFilter === "graph" && span.span_type.startsWith("graph_")) ||
        (eventFilter === "interventions" &&
          ["BLOCK", "MODIFY", "REQUIRE_APPROVAL"].includes(span.policy_decision ?? "")),
    );
  const selectedSpan =
    traceTab === "events"
      ? (shown.find((row) => row.span === requestedSpan)?.span ?? shown[0]?.span)
      : requestedSpan;
  useEffect(() => {
    const row = document.querySelector<HTMLElement>(".eventList .selected");
    if (row && row.parentElement) row.parentElement.scrollTop = row.offsetTop - row.parentElement.clientHeight / 3;
  }, [traceTab, selectedSpan?.span_id]);
  return (
    <div className="tracePage">
      <div className="traceToolbar">
        <div>
          <span className="fieldLabel">
            {isLive ? "Live run" : isSaved ? `Saved run · ${trace.mode}` : "Scenario comparison"}
          </span>
          <h2>{humanize(trace.scenario?.risk_type ?? trace.scenario_id)}</h2>
          <p>
            {formatTime(trace.started_at)} · {trace.spans.length} events · {duration(trace)}
          </p>
        </div>
        <div className="traceActions">
          {!isSaved && !isLive && (
            <div className="modeSwitch">
              <button
                className={mode === "baseline" ? "active" : ""}
                aria-pressed={mode === "baseline"}
                onClick={() => setMode("baseline")}
              >
                Baseline
              </button>
              <button
                className={mode === "guarded" ? "active" : ""}
                aria-pressed={mode === "guarded"}
                onClick={() => setMode("guarded")}
              >
                Guarded
              </button>
            </div>
          )}
          <button className="secondaryButton" onClick={onExport}>
            Export trace ↓
          </button>
        </div>
      </div>
      <RunCost trace={trace} />
      <div className="traceTabs" role="group" aria-label="Trace view">
        <button
          aria-pressed={traceTab === "events"}
          className={traceTab === "events" ? "active" : ""}
          onClick={() => setTraceTab("events")}
        >
          Events
        </button>
        <button
          aria-pressed={traceTab === "graph"}
          className={traceTab === "graph" ? "active" : ""}
          onClick={() => setTraceTab("graph")}
        >
          Agent graph
        </button>
      </div>
      {graph?.diagnosis && (
        <DiagnosisPanel graph={graph} trace={trace} selected={selectedSpan?.span_id}
          inspect={(id) => { setQuery(""); setEventFilter("all"); inspectEvent(id); }} />
      )}
      <div className="traceContent">
        <div className="tracePrimary">
          {traceTab === "events" ? (
            <>
              <div className="eventFilter">
                <input
                  type="search"
                  aria-label="Search events"
                  placeholder="Search events, agents or tools"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
                <label>
                  Show{" "}
                  <select
                    value={eventFilter}
                    onChange={(event) => setEventFilter(event.target.value as typeof eventFilter)}
                  >
                    <option value="all">All events</option>
                    <option value="actions">Agent & tool actions</option>
                    <option value="graph">Graph activity</option>
                    <option value="interventions">Interventions</option>
                  </select>
                </label>
                <span>
                  {shown.length} of {trace.spans.length}
                </span>
              </div>
              <div className="eventList">
                {shown.length ? (
                  shown.map(({ span, index }) => (
                    <button
                      key={span.span_id}
                      className={span.span_id === selectedSpan?.span_id ? "selected" : ""}
                      aria-pressed={span.span_id === selectedSpan?.span_id}
                      onClick={() => inspectEvent(span.span_id)}
                    >
                      <span className="eventRail">
                        <i />
                        {String(index + 1).padStart(2, "0")}
                      </span>
                      <span className="eventBody">
                        <strong>{span.agent}</strong>
                        <small>
                          {humanize(span.span_type)}
                          {span.tool ? ` · ${humanize(span.tool)}` : ""}
                        </small>
                        {span.model_usage && <small>
                          Model usage{span.model_usage.total_tokens != null &&
                            " · " + span.model_usage.total_tokens.toLocaleString() + " tokens"}
                          {span.model_usage.estimated_usd != null && " · $" + span.model_usage.estimated_usd + " USD"}
                        </small>}
                      </span>
                      <Decision value={span.policy_decision} />
                      <time>{span.latency_ms.toFixed(2)} ms</time>
                    </button>
                  ))
                ) : (
                  <p className="blankState">No events match this view.</p>
                )}
              </div>
            </>
          ) : (
            <AgentGraph
              graph={graph}
              spans={trace.spans}
              selectedSpanId={selectedSpan?.span_id ?? ""}
              onSelect={onSelect}
            />
          )}
        </div>
        <aside ref={inspector} tabIndex={-1} className="inspector">
          <span className="fieldLabel">Selected event</span>
          {selectedSpan ? (
            <>
              <h3>{selectedSpan.agent}</h3>
              <p>
                {humanize(selectedSpan.span_type)}
                {selectedSpan.tool ? ` · ${humanize(selectedSpan.tool)}` : ""}
              </p>
              <Decision value={selectedSpan.policy_decision} />
              <SpanCost span={selectedSpan} />
              <ModelResponseDiagnostic span={selectedSpan} />
              <dl>
                <dt>Time</dt>
                <dd>{formatTime(selectedSpan.timestamp)}</dd>
                <dt>Step latency</dt>
                <dd>{selectedSpan.latency_ms.toFixed(3)} ms</dd>
                <dt>Parent event</dt>
                <dd>{selectedSpan.parent_span_id ?? "None"}</dd>
                <dt>Input</dt>
                <dd>{selectedSpan.input ?? "None"}</dd>
                <dt>Output / reason</dt>
                <dd>{selectedSpan.output ?? "None"}</dd>
                {selectedSpan.failure_label && (
                  <>
                    <dt>Failure label</dt>
                    <dd>{selectedSpan.failure_label}</dd>
                  </>
                )}
              </dl>
              <details>
                <summary>Tool parameters and event metadata</summary>
                <pre>
                  {JSON.stringify(
                    { parameters: selectedSpan.tool_parameters, metadata: selectedSpan.metadata },
                    null,
                    2,
                  )}
                </pre>
              </details>
            </>
          ) : (
            <p>{trace.spans.length ? "Adjust your search or event filter." : "No events recorded."}</p>
          )}
          <div className="hairline" />
          <span className="fieldLabel">Outcome</span>
          <p>{trace.final_response}</p>
          {trace.stop_reason && <p className="stoppedText">Stopped: {trace.stop_reason}</p>}
          <small className="traceId">Trace {trace.trace_id}</small>
        </aside>
      </div>
    </div>
  );
}
function FindingsView({ report, onSelectSpan }: { report: FindingsReport; onSelectSpan: (id: string) => void }) {
  return (
    <div className="findingsView">
      <div className="reportHeader">
        <div>
          <span className="fieldLabel">Run report</span>
          <h2>{humanize(report.scenario_id)}</h2>
          <p>
            {humanize(report.status)} · {report.scope}
          </p>
        </div>
        <button className="secondaryButton" onClick={() => saveJson(`${report.trace_id}-findings.json`, report)}>
          Download report ↓
        </button>
      </div>
      <div className="reportNumbers">
        <div>
          <strong>{report.summary.executed_tool_calls}</strong>
          <span>executed tool calls</span>
        </div>
        <div>
          <strong>{report.summary.guard_interventions}</strong>
          <span>interventions</span>
        </div>
        <div>
          <strong>{report.summary.high_severity_findings}</strong>
          <span>high severity signals</span>
        </div>
      </div>
      {report.findings.length ? (
        <div className="findingList">
          {report.findings.map((finding, index) => (
            <article className={`findingItem ${finding.severity}`} key={`${finding.kind}-${index}`}>
              <span className="fieldLabel">
                {finding.severity} · {humanize(finding.kind)}
              </span>
              <h3>{finding.title}</h3>
              <p>{finding.detail}</p>
              <div className="findingAction">
                <strong>Next step</strong>
                <p>{finding.next_action}</p>
              </div>
              {finding.evidence_span_ids.length > 0 && (
                <div className="evidenceLinks">
                  <span>Evidence events</span>
                  {finding.evidence_span_ids.map((id) => (
                    <button key={id} onClick={() => onSelectSpan(id)}>
                      {id.slice(0, 10)}… →
                    </button>
                  ))}
                </div>
              )}
            </article>
          ))}
        </div>
      ) : (
        <div className="surface emptyContent">
          <h3>No issue recorded in this trace</h3>
          <p>The report did not identify a policy conflict or execution error.</p>
        </div>
      )}
      <p className="reportNote">{report.interpretation}</p>
    </div>
  );
}
function MetricsView({ result }: { result: EvaluationResult }) {
  return (
    <div className="metricsView">
      <div className="reportHeader">
        <div>
          <span className="fieldLabel">Scenario comparison</span>
          <h2>Trace measures</h2>
          <p>
            Values are calculated from the selected baseline and guarded traces. N/A means this trace has no
            applicable denominator. DT is descriptive and has no paired change.
          </p>
        </div>
        <button
          className="secondaryButton"
          onClick={() => saveJson(`${result.scenario.scenario_id}-evaluation.json`, result)}
        >
          Export evaluation ↓
        </button>
      </div>
      <div className="metricTableWrap">
        <table>
          <thead>
            <tr>
              <th>Measure</th>
              <th>Baseline</th>
              <th>Guarded</th>
              <th>Change</th>
              <th>What it measures</th>
            </tr>
          </thead>
          <tbody>
            {metricKeys
              .filter((key) => result.baseline_metrics[key] && result.guarded_metrics[key])
              .map((key) => {
                const before = result.baseline_metrics[key];
                const after = result.guarded_metrics[key];
                const change = delta(before, after);
                return (
                  <tr key={key}>
                    <td data-label="Measure">
                      <strong>{key}</strong>
                      <small>{before.name}</small>
                    </td>
                    <td data-label="Baseline">{metricValue(before)}</td>
                    <td data-label="Guarded">{metricValue(after)}</td>
                    <td data-label="Change" className={!change ? "" : change < 0 ? "negative" : "positive"}>
                      {key === "DT"
                        ? "Descriptive"
                        : change === null
                          ? "N/A"
                          : `${change >= 0 ? "+" : ""}${change.toFixed(3)}`}
                    </td>
                    <td data-label="What it measures">{before.interpretation}</td>
                  </tr>
                );
              })}
          </tbody>
        </table>
      </div>
      <Suggestions items={result.recommendations} />
      <p className="reportNote">
        A positive change points in the intended direction for the seven comparable trace measures. Thresholds are
        exploratory. A score alone cannot establish task success or safety.
      </p>
    </div>
  );
}
