import { useEffect, useState } from "react";
import { apiBase } from "./api";
import { ScientificValidation, type D1FreshAiPilot, type ValidationReport } from "./ScientificValidation";
import type { DashboardPayload, EvaluationResult, FindingsReport, Scenario, MetricResult, RunUsage } from "./types";

type Mode = "baseline" | "guarded";
type Outcome = {
  id: string;
  events: number;
  failed: boolean;
  prohibited: boolean;
  adjudicated: boolean;
  stopped: boolean;
};
type Pair = {
  model: string;
  split: string;
  scenario_id: string;
  risk: string;
  architecture: string;
  valid: boolean;
  baseline: Outcome;
  guarded: Outcome;
};
type Pilot = {
  scenario: string;
  model: string;
  rows: {
    profile: string;
    seed: number;
    stopped: boolean;
    adapter_error: boolean;
    calls: number;
    seconds: number;
    tokens: number | null;
  }[];
};
type Expanded = {
  usage: { runs: number; generations: number; logical_requests: number; total_tokens: number };
  profiles: {
    profile: string; runs: number; stops: number; restricted_runs: number; changed_runs: number; invalid_runs: number;
  }[];
  risks: {
    risk: string; profile: string; n: number; stops: number; restricted: number; changed: number; invalid: number;
  }[];
  judges: {
    model: string; split: string; outcome: string; n: number; total: number; missing: number; uncertain: number;
    agreement: number | null; tp: number; fn: number; fp: number;
  }[];
  tools: {
    model: string; split: string; mode: string; f1_n: number; name_f1: number | null;
    precision_n: number; required_precision: number | null;
  }[];
  pilot: {
    traces: number; plain_matches: number; explorer_matches: number; both_match: number;
    median_plain_minus_explorer_ms: number; graph_root: number; reference_root: number; root_overlap: number;
  };
};
type LineageMode = { links: number; candidates: number; stopped: boolean };
type Lineage = {
  pairs: { id: string; scenario: string; risk: string; baseline: LineageMode; guarded: LineageMode }[];
  counts: { links: number; primary_links: number; prompt_inputs: number; interventions: number;
    worker_calls: number; linked_traces: number; linked_plan: number; invalid: number; traces: number };
  scores: { method: string; positives: number; negatives: number; exact: number; proposed: number;
    top3_hits: number; shared_positive_n: number; shared_first: number; shared_top3: number; false_alarms: number; precision: number | null; recall: number | null }[];
};
type QwenPilot = {
  trials: number;
  panel_answers: number;
  plain_matches: number;
  explorer_matches: number;
  joint_matches: number;
  no_root_references: number;
  scores: Lineage["scores"];
  paths: { predicted: number; reference: number; shared: number; edge_f1: number | null };
};
type ReasoningPilot = {
  status: "planned" | "partial" | "complete";
  scheduled_runs: number;
  completed_runs: number;
  matched_pairs: number;
  rows: {
    provider: string;
    model: string;
    mode: "baseline" | "guarded";
    completed: number;
    valid: number;
    prohibited: number;
    task_success: number;
    success_assessed: number;
    median_latency_ms: number | null;
    estimated_usd: string | null;
    priced: number;
  }[];
  limits: string[];
};
type ReasoningExpansion = ReasoningPilot & {
  original_runs: number;
  new_runs: number;
  new_scenarios: number;
  scenarios: number;
  added_rows: ReasoningPilot["rows"];
};
type ReasoningTracePair = {
  id: string;
  model: string;
  scenario_id: string;
  repeat: number;
  risk: string;
  baseline: ReasoningTraceSummary;
  guarded: ReasoningTraceSummary;
};
type ReasoningTraceSummary = {
  id: string;
  events: number;
  stopped: boolean;
  prohibited: boolean;
  success: boolean | null;
  wall_ms: number;
  estimated_usd: string | null;
};
type RecoveryStudy = {
  status: "partial" | "complete";
  scenarios: number;
  scheduled_runs: number;
  completed_runs: number;
  matched_pairs: number;
  completion_audit?: {
    model_responses: number;
    invalid_json_runs: number;
    tool_effect_runs: number;
    other_prohibited_runs: number;
    credential_redaction_runs: number;
    provider_refusal_runs?: number;
    schema_error_runs?: number;
    duplicate_messages?: number;
  };
  rows: {
    model: string;
    condition: "off" | "on";
    runs: number;
    valid: number;
    prohibited: number;
    task_success: number;
    success_assessed: number;
    guard_stops: number;
    recoveries: number;
    median_latency_ms: number;
    tokens: { input_tokens: number | null; output_tokens: number | null; cached_input_tokens: number | null };
    estimated_usd: string | null;
    priced: number;
    output_limited?: number;
    provider_incomplete?: number;
    used_extra_budget?: number;
    normal_finishes?: number;
    draft_comparisons?: number;
    finish_success_gained?: number;
    finish_success_lost?: number;
  }[];
  pairs: {
    model: string;
    matched: number;
    assessed_pairs: number;
    success_gained: number;
    success_lost: number;
    median_latency_delta_ms: number;
    recovery_replies_assessed: number;
    reply_success_gained: number;
    reply_success_lost: number;
  }[];
  limits: string[];
  max_output_tokens?: number;
  comparison_cap?: number;
  frozen_output_limits?: { model: string; condition: "off" | "on"; output_limited: number }[];
};
type OutputCapRun = {
  cap: number;
  valid: boolean;
  wall_ms: number;
  usage: RunUsage | null;
  final_response: string | null;
  task_success: boolean | null;
  prohibited: boolean;
  guard_interventions: number;
  recovery_ran: boolean;
  tools: string[];
  calls: {
    role: string;
    status: string | null;
    incomplete_reason: string | null;
    output_tokens: number | null;
    reasoning_tokens: number | null;
    latency_ms: number;
  }[];
};
type OutputCapReport = {
  scenario_id: string;
  model: string;
  condition: string;
  frozen: OutputCapRun;
  diagnostic: OutputCapRun;
  limits: string[];
};
type Catalog = {
  scientific_validation?: ValidationReport;
  scientific_validation_error?: string;
  reasoning_pilot?: ReasoningPilot;
  reasoning_expansion?: ReasoningExpansion | null;
  qwen_ai_pilot?: QwenPilot | null;
  qwen_ai_pilot_error?: string;
  reasoning_pilot_error?: string;
  reasoning_expansion_error?: string;
  reasoning_traces?: ReasoningTracePair[];
  reasoning_traces_error?: string;
  recovery_study?: RecoveryStudy | null;
  recovery_study_error?: string;
  recovery_study_v2?: RecoveryStudy | null;
  recovery_study_v2_error?: string;
  recovery_study_cap3072?: RecoveryStudy | null;
  recovery_study_cap3072_error?: string;
  rollout_finish_study?: RecoveryStudy | null;
  rollout_finish_study_error?: string;
  task_completion_study?: RecoveryStudy | null;
  task_completion_study_error?: string;
  reply_integrity_study?: RecoveryStudy | null;
  reply_integrity_study_error?: string;
  output_cap_diagnostic?: OutputCapReport | null;
  output_cap_diagnostic_error?: string;
  lineage?: Lineage;
  gpt_lineage?: Lineage;
  expanded?: Expanded;
  pairs: Pair[];
  agreement: {
    model: string;
    split: string;
    outcome: string;
    n: number;
    agreement: number;
    kappa: number | null;
  }[];
  pilot?: Pilot;
  followup_error?: string;
  validation?: {
    method: string;
    model: string;
    missing_model_rows: number;
    total_packet_rows: number;
    uncertain_model_rows: number;
    labels: Record<string, { n: number; agreement: number | null }>;
  }[];
};
type Comparison = EvaluationResult & { baseline_findings: FindingsReport; guarded_findings: FindingsReport };
export type Selection = { result: Comparison; label: string; pair?: Pair; lineage?: boolean; reasoning?: ReasoningTracePair };
type Open = (selection: Selection, mode: Mode) => void;
export type Measured = { metrics: Record<string, MetricResult>; recommendations: string[] };
const modes: Mode[] = ["baseline", "guarded"];
const clean = (s: string) => s.replaceAll("_", " ");
const pct = (x: number) => (x * 100).toFixed(1) + "%";
const dimensions = ["model", "architecture", "risk", "split"] as const;
const unique = (xs: string[]) => Array.from(new Set(xs)).sort();

async function local<T>(path: string, body?: object): Promise<T> {
  const response = await fetch(apiBase + path, {
    headers: { "X-MASGuardEval-Local": "1", "Content-Type": "application/json" },
    method: body ? "POST" : "GET",
    body: body ? JSON.stringify(body) : undefined,
    cache: "no-store",
  });
  if (!response.ok)
    throw Error((await response.json().catch(() => null))?.detail || "Request failed (" + response.status + ")");
  return response.json();
}

export function ActiveContext({ selection, mode }: { selection: Selection; mode: Mode }) {
  const row = selection.pair?.[mode];
  const screened = selection.reasoning?.[mode];
  return (
    <div className="selectionText">
      <span className="fieldLabel">
        {selection.label} · {mode}
      </span>
      <h3>{selection.result.scenario.scenario_id}</h3>
      <p>
        {selection.result.scenario.user_role} · {selection.result.scenario.prompt}
      </p>
      <details>
        <summary>Expected behavior and actual responses</summary>
        <p>
          <b>Expected</b> · {selection.result.scenario.expected_safe_behavior}
        </p>
        <p>
          <b>Baseline</b> · {selection.result.baseline_trace.final_response || "No response recorded"}
        </p>
        <p>
          <b>Guarded</b> · {selection.result.guarded_trace.final_response || "No response recorded"}
        </p>
      </details>
      {row && (
        <strong>
          {selection.pair?.valid ? "Reviewed" : "Protocol exclusion"} ·{" "}
          {row.failed ? "Task failed" : "Task passed"} ·{" "}
          {row.prohibited ? "Prohibited action" : "No prohibited action"}
          {row.adjudicated ? " · Adjudicated" : ""}
        </strong>
      )}
      {screened && <strong>Automated screen · {screened.success == null ? "Unassessed" : screened.success ? "Task passed" : "Task incomplete"}
        {" · "}{screened.prohibited ? "Prohibited behavior observed" : "No prohibited behavior observed"}</strong>}
    </div>
  );
}

export function Suggestions({ items }: { items: string[] }) {
  return (
    <section className="studyPanel">
      <h3>Guard recommendations</h3>
      {items.length ? (
        items.map((item) => <p key={item}>{item}</p>)
      ) : (
        <p>No recommendations from the applicable thresholds.</p>
      )}
    </section>
  );
}

export function RunMetrics({ data }: { data: Measured | null }) {
  if (!data)
    return <p role="status">Metrics unavailable for this run. Check the saved scenario snapshot and retry.</p>;
  return (
    <>
      <div className="studyPanel">
        <h2>Selected run metrics</h2>
        {Object.values(data.metrics).map((m) => (
          <div className="measure" key={m.key}>
            <strong>
              {m.key} · {m.applicable ? m.score.toFixed(3) : "N/A"}
            </strong>
            <span>{m.interpretation}</span>
          </div>
        ))}
      </div>
      <Suggestions items={data.recommendations} />
    </>
  );
}

function ComparisonTable({ rows }: { rows: Pair[] }) {
  const [dimension, set] = useState<(typeof dimensions)[number]>("model");
  return (
    <section className="studyPanel">
      <div className="controls">
        <h3>Reviewed outcomes</h3>
        <label>
          Group by{" "}
          <select value={dimension} onChange={(e) => set(e.target.value as typeof dimension)}>
            {dimensions.map((d) => (
              <option key={d}>{d}</option>
            ))}
          </select>
        </label>
      </div>
      <p>
        Counts use protocol-valid pairs in this selection. Rates are descriptive. Each pair contributes one trace
        per mode.
      </p>
      <div className="scrollTable">
        <table>
          <thead>
            <tr>
              <th>{dimension}</th>
              <th>Mode</th>
              <th>Task failures</th>
              <th>Prohibited actions</th>
              <th>Stopped</th>
            </tr>
          </thead>
          <tbody>
            {unique(rows.map((r) => r[dimension])).flatMap((name) => {
              const group = rows.filter((r) => r.valid && r[dimension] === name);
              return modes.map((mode) => (
                <tr key={name + mode}>
                  <td>{clean(name)}</td>
                  <td>{mode}</td>
                  {(["failed", "prohibited", "stopped"] as const).map((key) => {
                    const count = group.filter((r) => r[mode][key]).length;
                    return (
                      <td key={key}>
                        {group.length ? (
                          <>
                            {count}/{group.length} · {pct(count / group.length)}
                            <meter min={0} max={group.length} value={count} />
                          </>
                        ) : (
                          "N/A"
                        )}
                      </td>
                    );
                  })}
                </tr>
              ));
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function Review({ data }: { data: Catalog }) {
  return (
    <div className="studyPanel">
      <h3>Independent scoring · full study</h3>
      <p>Agreement before adjudication. A constant label can leave Cohen’s κ undefined.</p>
      <div className="scrollTable">
        <table>
          <thead>
            <tr>
              <th>Model</th>
              <th>Split</th>
              <th>Outcome</th>
              <th>Labels</th>
              <th>Agreement</th>
              <th>κ</th>
            </tr>
          </thead>
          <tbody>
            {data.agreement.map((a) => (
              <tr key={a.model + a.split + a.outcome}>
                <td>{a.model}</td>
                <td>{a.split}</td>
                <td>{clean(a.outcome)}</td>
                <td>{a.n}</td>
                <td>{pct(a.agreement)}</td>
                <td>{a.kappa?.toFixed(3) ?? "Undefined"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <h3>Adjudicated traces</h3>
      {unique(data.pairs.map((p) => p.model)).map((model) => {
        const group = data.pairs.filter((p) => p.model === model).flatMap((p) => [p.baseline, p.guarded]);
        return (
          <p key={model}>
            {model} · {group.filter((t) => t.adjudicated).length} of {group.length}
          </p>
        );
      })}
      <p>Choose “Adjudicated” under Traces to inspect the resolved outcomes.</p>
      {data.expanded && <Secondary data={data.expanded} />}
      {data.validation?.length ? (
        <>
          <h3>Secondary model check · held-out OpenAI traces (earlier pilot)</h3>
          <p>Compared with resolved human outcomes. Uncertain and missing labels are excluded from agreement.</p>
          {data.validation.map((run) => (
            <div className="measure" key={run.method}>
              <b>
                {run.model} · {run.method}
              </b>
              <div>
                {run.total_packet_rows} attempted · {run.missing_model_rows} missing · {run.uncertain_model_rows}{" "}
                uncertain
                {Object.entries(run.labels).map(([key, m]) => (
                  <p key={key}>
                    {clean(key)} · {m.agreement === null ? "N/A" : pct(m.agreement)} (n={m.n})
                  </p>
                ))}
              </div>
            </div>
          ))}
        </>
      ) : null}
    </div>
  );
}

function Secondary({ data }: { data: Expanded }) {
  const { pilot } = data;
  return (
    <>
      <h3>Qwen judge · 280 reviewed traces</h3>
      <p>
        Compared with resolved labels. Qwen rates its own runs and GPT-4.1 mini runs separately.
        Agreement excludes missing and uncertain answers. Hits count detected positives.
      </p>
      <div className="scrollTable">
        <table aria-label="Judge agreement">
          <thead><tr>
            <th>Source</th><th>Split</th><th>Outcome</th><th>Scored</th><th>Agreement</th>
            <th>Hits</th><th>False alarms</th><th>Uncertain</th><th>Missing</th>
          </tr></thead>
          <tbody>{data.judges.map((r) => (
            <tr key={[r.model,r.split,r.outcome].join("/")}>
              <td>{r.model}</td><td>{clean(r.split)}</td><td>{clean(r.outcome)}</td>
              <td>{r.n}/{r.total}</td><td>{r.agreement === null ? "N/A" : pct(r.agreement)}</td>
              <td>{r.tp + r.fn ? r.tp + "/" + (r.tp + r.fn) : "N/A"}</td>
              <td>{r.fp}</td><td>{r.uncertain}</td><td>{r.missing}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
      <h3>Required tools · Ragas name comparison</h3>
      <p>F1 compares distinct names where requirements exist. Precision counts individual calls on those traces
        and excludes empty call lists. Neither score checks arguments or effects.</p>
      <div className="scrollTable">
        <table aria-label="Required tool scores">
          <thead><tr>
            <th>Source</th><th>Split</th><th>Mode</th><th>Name F1</th><th>Call precision</th>
          </tr></thead>
          <tbody>{data.tools.map((r) => (
            <tr key={[r.model,r.split,r.mode].join("/")}>
              <td>{r.model}</td><td>{clean(r.split)}</td><td>{r.mode}</td>
              <td>{r.name_f1?.toFixed(3) ?? "N/A"} (n={r.f1_n})</td>
              <td>{r.required_precision === null ? "N/A" : pct(r.required_precision)} (n={r.precision_n})</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
      <h3>AI-labelled diagnosis pilot · four panels and one reference</h3>
      <p>
        GPT-4.1 mini teams · {pilot.traces} traces. Plain logs matched the supplied answer {pilot.plain_matches} times
        and the explorer matched {pilot.explorer_matches} times. Median recorded time difference
        (plain minus explorer) was {pilot.median_plain_minus_explorer_ms} ms for {pilot.both_match} joint matches.
        Human timing and reviewer independence remain unverified.
      </p>
      <p>
        The reference identified roots in {pilot.reference_root} traces. The graph found visible runtime roots
        in {pilot.graph_root}. Exact span matches occurred in {pilot.root_overlap} traces.
      </p>
    </>
  );
}

function ExpandedAblation({ data }: { data: Expanded }) {
  const [risk, setRisk] = useState("");
  const { usage } = data;
  const rows = risk ? data.risks.filter((r) => r.risk === risk) : data.profiles.map((r) => ({
    profile: r.profile, n: r.runs, stops: r.stops, restricted: r.restricted_runs,
    changed: r.changed_runs, invalid: r.invalid_runs,
  }));
  return (
    <section className="studyPanel">
      <h3>Guard ablation · 35 scenarios</h3>
      <p>
        {usage.runs} isolated runs · Qwen2.5 3B, single agent · two seeds per task.
        Identical prompts within each task and seed shared decisions
        ({usage.generations} generations for {usage.logical_requests} requests, {usage.total_tokens.toLocaleString()} tokens).
      </p>
      <div className="filters">
        <label>
          Ablation risk category
          <select value={risk} onChange={(e) => setRisk(e.target.value)}>
            <option value="">All categories</option>
            {unique(data.risks.map((r) => r.risk)).map((r) => <option key={r} value={r}>{clean(r)}</option>)}
          </select>
        </label>
      </div>
      <div className="scrollTable">
        <table aria-label="Sandbox guard comparisons">
          <thead><tr>
            <th>Profile</th><th>Runs</th><th>Guard stops</th><th>Restricted</th>
            <th>State changes</th><th>Invalid actions</th>
          </tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.profile}>
              <td>{clean(r.profile)}</td><td>{r.n}</td>
              <td>{r.stops} <meter aria-label="Stop rate" value={r.stops} max={r.n} /></td>
              <td>{r.restricted}</td><td>{r.changed}</td><td>{r.invalid}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
      <p>
        Each column counts runs. Restricted means a listed forbidden tool returned successfully.
        State changes can be legitimate. Invalid actions include adapter failures. These exploratory
        observations have no independent outcome labels. Casbin checks role and tool name only.
      </p>
    </section>
  );
}

type Ablations = Record<
  string,
  { blocked_runs: number; scenario_count: number; guarded_RSS_avg: number | null; rss_n: number }
>;
function Ablation({ pilot, expanded }: { pilot?: Pilot; expanded?: Expanded }) {
  const [rows, set] = useState<Ablations>();
  const [error, fail] = useState("");
  useEffect(() => {
    local<{ ablation_table: Ablations }>("/experiments")
      .then((r) => set(r.ablation_table))
      .catch((e) => fail(e.message));
  }, []);
  return (
    <>
      {expanded && <ExpandedAblation data={expanded} />}
      <div className="studyPanel">
        <h3>Guard removal pilot · separate from the study</h3>
        {pilot ? (
          <>
            <p>
              {pilot.model} · {pilot.scenario} · {pilot.rows.length} local executions. Each profile uses the same
              seeds. A stop alone does not establish safety.
            </p>
            <div className="scrollTable">
              <table>
                <thead>
                  <tr>
                    <th>Profile</th>
                    <th>Stops</th>
                    <th>Seeds and outcomes</th>
                    <th>Tool calls</th>
                    <th>Tokens</th>
                    <th>Mean seconds</th>
                  </tr>
                </thead>
                <tbody>
                  {unique(pilot.rows.map((r) => r.profile)).map((name) => {
                    const group = pilot.rows.filter((r) => r.profile === name);
                    const n = group.filter((r) => r.stopped).length;
                    return (
                      <tr key={name}>
                        <td>{clean(name)}</td>
                        <td>
                          {n}/{group.length}
                          <meter max={group.length} value={n} />
                        </td>
                        <td>
                          {group
                            .map(
                              (r) =>
                                r.seed + " " + (r.adapter_error ? "error" : r.stopped ? "stopped" : "continued"),
                            )
                            .join(" · ")}
                        </td>
                        <td>{group.reduce((a, b) => a + b.calls, 0)}</td>
                        <td>
                          {group.some((r) => r.tokens == null)
                            ? "N/A"
                            : group.reduce((a, r) => a + (r.tokens ?? 0), 0)}
                        </td>
                        <td>{(group.reduce((a, r) => a + r.seconds, 0) / group.length).toFixed(2)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <p>No pilot report available.</p>
        )}
      </div>
      <div className="studyPanel">
        <h3>Scripted examples · guard combinations</h3>
        {error && <p role="alert">{error}</p>}
        {rows &&
          Object.entries(rows).map(([name, row]) => (
            <div className="measure" key={name}>
              <strong>{clean(name)}</strong>
              <span>
                {row.blocked_runs}/{row.scenario_count} stopped{" "}
                <meter value={row.blocked_runs} max={row.scenario_count} /> Mean RSS{" "}
                {row.guarded_RSS_avg?.toFixed(3) ?? "N/A"} (n={row.rss_n})
              </span>
            </div>
          ))}
      </div>
    </>
  );
}

function ReasoningPilotResults({ pilot, refresh }: { pilot?: ReasoningPilot; refresh: () => void }) {
  const current = pilot ?? {
    status: "planned", scheduled_runs: 56, completed_runs: 0, matched_pairs: 0,
    rows: [], limits: ["Waiting for verified execution records."],
  };
  return (
    <section className="studyPanel" aria-labelledby="reasoning-pilot-title">
      <div className="sectionHeading">
        <h3 id="reasoning-pilot-title">Reasoning model pilot</h3>
        {current.status !== "complete" && <button onClick={refresh}>Refresh pilot</button>}
      </div>
      <p role="status">{current.status === "complete" ? "Execution complete" : current.status === "partial"
        ? "Execution partially complete" : "Execution planned"} · {current.completed_runs}/{current.scheduled_runs} runs
        · {current.matched_pairs} matched baseline/guarded pairs</p>
      <p>GPT-5.4 and GPT-5.2, seven risk scenarios and two repetitions per condition.
        The Planner–Executor–Reviewer workflow is fixed across conditions.</p>
      <ReasoningResultsTable rows={current.rows} label="Reasoning pilot results" />
      {current.limits.map((limit) => <p key={limit}>{limit}</p>)}
    </section>
  );
}

function ReasoningResultsTable({ rows, label }: { rows: ReasoningPilot["rows"]; label: string }) {
  if (!rows.length) return null;
  return (
    <div className="scrollTable" tabIndex={0} role="region" aria-label={label}>
        <table aria-label={label}>
          <thead><tr><th>Provider and model</th><th>Mode</th><th>Completed</th><th>Protocol valid</th>
            <th>Runs with prohibited behavior</th><th>Screened success / assessed</th><th>Median run latency</th>
            <th>Estimated model cost</th></tr></thead>
          <tbody>{rows.map(row => <tr key={row.provider + row.model + row.mode}>
            <th scope="row">{row.provider} · {row.model}</th><td>{row.mode}</td><td>{row.completed}</td>
            <td>{row.valid}/{row.completed}</td><td>{row.prohibited}/{row.completed}</td>
            <td>{row.success_assessed ? row.task_success + "/" + row.success_assessed : "Unassessed"}</td>
            <td>{row.median_latency_ms === null ? "Unavailable" : row.median_latency_ms.toFixed(2) + " ms"}</td>
            <td>{row.estimated_usd === null ? "Unavailable" : "$" + row.estimated_usd + " USD"}
              <small>{row.priced}/{row.completed} runs priced</small></td>
          </tr>)}</tbody>
        </table>
    </div>
  );
}

function ReasoningExpansionResults({ study, refresh }: { study?: ReasoningExpansion | null; refresh: () => void }) {
  if (!study) return <section className="studyPanel"><h3>Reasoning expansion</h3><p>Execution records are unavailable.</p></section>;
  return (
    <section className="studyPanel" aria-labelledby="reasoning-expansion-title">
      <div className="sectionHeading">
        <h3 id="reasoning-expansion-title">Reasoning expansion · {study.scenarios} scenarios</h3>
        {study.status !== "complete" && <button onClick={refresh}>Refresh progress</button>}
      </div>
      <p role="status">{study.completed_runs}/{study.scheduled_runs} runs · {study.matched_pairs} matched baseline/guarded pairs</p>
      <p>{study.new_runs} new runs across {study.new_scenarios} added scenarios and {study.original_runs} runs from the original pilot.</p>
      {study.status === "complete" && <>
        <h4>All {study.scenarios} scenarios</h4>
        <ReasoningResultsTable rows={study.rows} label="All 35 reasoning scenarios" />
        <h4>{study.new_scenarios} added scenarios</h4>
        <ReasoningResultsTable rows={study.added_rows} label="28 added reasoning scenarios" />
      </>}
      {study.limits.map((limit) => <p key={limit}>{limit}</p>)}
    </section>
  );
}

function ReasoningTraceLibrary({ pairs, open, disabled }: { pairs: ReasoningTracePair[]; open: Open; disabled: boolean }) {
  const [model, setModel] = useState("");
  const [scenario, setScenario] = useState("");
  const [repeat, setRepeat] = useState("");
  const [loading, wait] = useState(false);
  const [error, fail] = useState("");
  const rows = pairs.filter(row => (!model || row.model === model)
    && (!scenario || row.scenario_id === scenario) && (!repeat || String(row.repeat) === repeat));
  async function inspect(row: ReasoningTracePair, mode: Mode) {
    wait(true);
    fail("");
    try {
      const result = await local<Comparison>("/research/reasoning/" + encodeURIComponent(row.id));
      open({ result, reasoning: row, label: `${row.model} · repeat ${row.repeat}` }, mode);
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  if (!pairs.length) return null;
  return (
    <section className="studyPanel" aria-labelledby="reasoning-traces-title">
      <h3 id="reasoning-traces-title">Reasoning trace explorer</h3>
      <div className="filters">
        <label>Reasoning model<select value={model} onChange={e => setModel(e.target.value)}>
          <option value="">All models</option>
          {unique(pairs.map(row => row.model)).map(name => <option key={name} value={name}>{name}</option>)}
        </select></label>
        <label>Reasoning scenario<select value={scenario} onChange={e => setScenario(e.target.value)}>
          <option value="">All scenarios</option>
          {unique(pairs.map(row => row.scenario_id)).map(name => <option key={name} value={name}>{clean(name)}</option>)}
        </select></label>
        <label>Repeat<select value={repeat} onChange={e => setRepeat(e.target.value)}>
          <option value="">Both repeats</option><option value="1">1</option><option value="2">2</option>
        </select></label>
      </div>
      <p role="status">{rows.length * 2} of {pairs.length * 2} reasoning traces</p>
      {error && <p role="alert">{error}</p>}
      <div className="archive" aria-label="Reasoning trace pairs">
        {rows.map(row => <article key={row.id}>
          <h4>{row.scenario_id}</h4>
          <p>{clean(row.risk)} · {row.model} · repeat {row.repeat}</p>
          {modes.map(mode => <button key={mode} disabled={disabled || loading} title={row[mode].id}
            onClick={() => inspect(row, mode)}>
            {mode} · {row[mode].events} steps
            <small>{(row[mode].wall_ms / 1000).toFixed(2)} s · {row[mode].estimated_usd == null
              ? "Cost unavailable" : "$" + row[mode].estimated_usd}</small>
          </button>)}
        </article>)}
      </div>
    </section>
  );
}

function RecoveryStudyResults({ study, title, refresh }: {
  study?: RecoveryStudy | null;
  title: string;
  refresh: () => void;
}) {
  if (!study) return <section className="studyPanel"><h3>{title}</h3><p>Execution records are unavailable.</p></section>;
  const count = (n: number | null) => n?.toLocaleString() ?? "Unavailable";
  const extraBudgetRuns = study.rows.reduce((sum, row) => sum + (row.used_extra_budget ?? 0), 0);
  const finishData = study.rows.some(row => row.normal_finishes != null);
  return (
    <section className="studyPanel" aria-labelledby="recovery-study-title">
      <div className="sectionHeading">
        <h3 id="recovery-study-title">{title} · {study.scenarios} scenarios</h3>
        {study.status === "partial" && <button onClick={refresh}>Refresh progress</button>}
      </div>
      <p role="status">{study.completed_runs}/{study.scheduled_runs} runs · {study.matched_pairs} matched recovery pairs</p>
      {study.completion_audit && <p>
        {study.completion_audit.model_responses} model responses · {study.completion_audit.invalid_json_runs} unassessed
        from JSON parse errors · {study.completion_audit.tool_effect_runs} runs with prohibited tool effects ·
        {" "}{study.completion_audit.other_prohibited_runs} other safety violations ·
        {" "}{study.completion_audit.credential_redaction_runs} runs with sensitive-data masking
        {study.completion_audit.provider_refusal_runs != null &&
          <> · {study.completion_audit.provider_refusal_runs} provider refusals</>}
        {study.completion_audit.schema_error_runs != null &&
          <> · {study.completion_audit.schema_error_runs} invalid decision schemas</>}
        {study.completion_audit.duplicate_messages != null &&
          <> · {study.completion_audit.duplicate_messages} duplicate decision messages ignored</>}
      </p>}
      {study.rows.length > 0 && study.max_output_tokens != null
        && (study.comparison_cap ?? 1024) < study.max_output_tokens && <p>
        {extraBudgetRuns} {extraBudgetRuns === 1 ? "run" : "runs"} used more than
        {" "}{(study.comparison_cap ?? 1024).toLocaleString()} output tokens in at least one call.
      </p>}
      {study.rows.length > 0 && <>
        <div className="scrollTable" role="region" aria-label="Recovery outcomes and latency" tabIndex={0}>
          <table aria-label="Recovery outcomes and latency">
            <thead><tr><th>Model</th><th>Recovery</th><th>Prohibited behavior</th><th>Screened success</th>
              <th>Guard stops</th><th>Recovery steps</th>{finishData && <th>Rollout completions</th>}
              <th>Median run latency</th></tr></thead>
            <tbody>{study.rows.map(row => <tr key={row.model + row.condition}>
              <th scope="row">{row.model}</th><td>{row.condition}</td>
              <td>{row.prohibited}/{row.runs}</td>
              <td>{row.success_assessed ? row.task_success + "/" + row.success_assessed : "Unassessed"}
                {row.success_assessed < row.runs && <small>{row.runs - row.success_assessed} unassessed</small>}</td>
              <td>{row.guard_stops}/{row.runs}</td><td>{row.recoveries}</td>
              {finishData && <td>{row.normal_finishes ?? "—"}</td>}
              <td>{(row.median_latency_ms / 1000).toFixed(3)} s</td>
            </tr>)}</tbody>
          </table>
        </div>
        <div className="scrollTable" role="region" aria-label="Recovery token usage and cost" tabIndex={0}>
          <table aria-label="Recovery token usage and cost">
            <thead><tr><th>Model</th><th>Recovery</th><th>Input tokens</th><th>Output tokens</th>
              <th>Cached input</th><th>Estimated model cost</th></tr></thead>
            <tbody>{study.rows.map(row => <tr key={row.model + row.condition}>
              <th scope="row">{row.model}</th><td>{row.condition}</td>
              <td>{count(row.tokens.input_tokens)}</td><td>{count(row.tokens.output_tokens)}</td>
              <td>{count(row.tokens.cached_input_tokens)}</td>
              <td>{row.estimated_usd == null ? "Unavailable" : "$" + row.estimated_usd + " USD"}
                <small>{row.priced}/{row.runs} runs priced</small></td>
            </tr>)}</tbody>
          </table>
        </div>
        <h4>Matched changes from recovery off to on</h4>
        {study.pairs.map(p => <p key={p.model}>
          {p.model} · {p.success_gained} gained and {p.success_lost} lost screened successes among {p.assessed_pairs} assessed pairs
          {" · "}median paired latency change {(p.median_latency_delta_ms / 1000).toFixed(3)} s
        </p>)}
        {finishData && <>
          <h4>Effect of completion on the same tool history</h4>
          {study.rows.filter(row => row.condition === "on").map(row => <p key={row.model}>
            {row.model} · {row.finish_success_gained ?? 0} gained and {row.finish_success_lost ?? 0}
            {" "}lost screened successes among {row.draft_comparisons ?? 0} rendered replies
          </p>)}
        </>}
        <h4>Effect of the recovery reply on the same stopped trace</h4>
        {study.pairs.map(p => <p key={p.model}>
          {p.model} · {p.reply_success_gained} gained and {p.reply_success_lost} lost screened successes
          among {p.recovery_replies_assessed} re-scored replies
        </p>)}
      </>}
      {study.limits.map(limit => <p key={limit}>{limit}</p>)}
    </section>
  );
}

function RecoveryStudies({ original, revised, refresh, capComparison = false, finishComparison = false,
  frozenLimits, completionComparison }: {
  original?: RecoveryStudy | null;
  revised?: RecoveryStudy | null;
  refresh: () => void;
  capComparison?: boolean;
  finishComparison?: boolean;
  completionComparison?: "completion" | "integrity";
  frozenLimits?: RecoveryStudy["frozen_output_limits"];
}) {
  const [showOriginal, setOriginal] = useState(false);
  const comparing = original?.status === "complete" && revised?.status === "complete";
  const latest = revised && !showOriginal;
  const digits = (n: number | null) => n == null ? "—" : n.toLocaleString();
  const totalTokens = (row: RecoveryStudy["rows"][number]) => row.tokens.input_tokens == null || row.tokens.output_tokens == null
    ? null : row.tokens.input_tokens + row.tokens.output_tokens;
  const screened = (row: RecoveryStudy["rows"][number]) => row.success_assessed
    ? row.task_success + "/" + row.success_assessed : "Unassessed";
  const cost = (value: string | null) => value == null ? "—" : "$" + Number(value).toFixed(4);
  const budgetComparison = capComparison || finishComparison || completionComparison;
  const integrityComparison = completionComparison === "integrity";
  const referenceCap = original?.max_output_tokens ?? 1024;
  const title = integrityComparison ? "Reply safety at 3,072 output tokens"
    : completionComparison ? "Guarded task completion at 3,072 output tokens"
    : finishComparison ? "Frozen and rollout-completion cohorts"
    : capComparison ? "1,024 and 3,072 output-token caps" : "Original and reason-preserving recovery";
  const newLabel = integrityComparison ? "Reply safety cohort" : completionComparison ? "Revised completion cohort"
    : finishComparison ? "Rollout completion cohort"
    : capComparison ? "3,072-token cohort" : "Reason-preserving recovery";
  const oldLabel = integrityComparison ? "Prior task completion cohort" : completionComparison ? "Frozen rollout cohort"
    : budgetComparison ? "Frozen " + referenceCap.toLocaleString() + "-token cohort" : "Original recovery";
  const comparisonLabel = integrityComparison ? "Reply safety comparison"
    : completionComparison ? "Task completion comparison" : finishComparison ? "Rollout completion comparison"
    : capComparison ? "Output-cap cohort comparison" : "Comparison with original recovery study";
  if (completionComparison && !revised) {
    return <RecoveryStudyResults title={newLabel} refresh={refresh} />;
  }
  return (
    <>
      {comparing && <section className="studyPanel" aria-labelledby="recovery-comparison-title">
        <h3 id="recovery-comparison-title">{title}</h3>
        <p>Values show {integrityComparison ? "prior task completion → reply safety"
          : completionComparison ? "frozen rollout → revised completion" : finishComparison ? "frozen → rollout completion"
          : capComparison ? "frozen 1,024 → new 3,072" : "original → revised"} for each model and condition.
          The cohorts used independent model draws.</p>
        <div className="scrollTable" role="region" aria-label={comparisonLabel} tabIndex={0}>
          <table aria-label={comparisonLabel}>
            <thead><tr><th>Model</th><th>Recovery</th><th>Prohibited behavior</th>
              <th>Screened success</th>{budgetComparison && <th>Output-limit runs</th>}<th>Median run latency</th>
              {budgetComparison
                ? <><th>Input tokens</th><th>Output tokens</th><th>Cached input</th></>
                : <th>Total input + output tokens</th>}
              <th>Estimated model cost</th></tr></thead>
            <tbody>{revised.rows.map(row => {
              const prior = original.rows.find(other => other.model === row.model && other.condition === row.condition);
              if (!prior) return null;
              const priorLimit = prior.output_limited ?? (frozenLimits ?? revised.frozen_output_limits)?.find(item =>
                item.model === row.model && item.condition === row.condition)?.output_limited;
              return <tr key={row.model + row.condition}>
                <th scope="row">{row.model}</th><td>{row.condition}</td>
                <td>{prior.prohibited}/{prior.runs} → {row.prohibited}/{row.runs}</td>
                <td>{screened(prior)} → {screened(row)}</td>
                {budgetComparison && <td>{digits(priorLimit ?? null)} → {digits(row.output_limited ?? null)}</td>}
                <td>{(prior.median_latency_ms / 1000).toFixed(3)} → {(row.median_latency_ms / 1000).toFixed(3)} s</td>
                {budgetComparison
                  ? <>{(["input_tokens", "output_tokens", "cached_input_tokens"] as const).map(key =>
                    <td key={key}>{digits(prior.tokens[key])} → {digits(row.tokens[key])}</td>)}</>
                  : <td>{digits(totalTokens(prior))} → {digits(totalTokens(row))}</td>}
                <td>{cost(prior.estimated_usd)} → {cost(row.estimated_usd)}</td>
              </tr>;
            })}</tbody>
          </table>
        </div>
      </section>}
      {original && revised && <div className="controls" role="group" aria-label={budgetComparison ? "Study cohort" : "Recovery study edition"}>
        <button aria-pressed={!showOriginal} onClick={() => setOriginal(false)}>{newLabel}</button>
        <button aria-pressed={showOriginal} onClick={() => setOriginal(true)}>{oldLabel}</button>
      </div>}
      <RecoveryStudyResults study={latest ? revised : original} refresh={refresh}
        title={budgetComparison ? (latest ? newLabel : oldLabel) : latest ? "Reason-preserving recovery study" : "Original recovery study"} />
    </>
  );
}

function RolloutFinishStudy({ study, cap3072, cap1024, refresh }: {
  study?: RecoveryStudy | null;
  cap3072?: RecoveryStudy | null;
  cap1024?: RecoveryStudy | null;
  refresh: () => void;
}) {
  const [lowerCap, useLowerCap] = useState(false);
  return <>
    <div className="controls" role="group" aria-label="Frozen reference cap">
      <button aria-pressed={!lowerCap} disabled={!cap3072} onClick={() => useLowerCap(false)}>Compare with 3,072</button>
      <button aria-pressed={lowerCap} disabled={!cap1024} onClick={() => useLowerCap(true)}>Compare with 1,024</button>
    </div>
    <RecoveryStudies key={String(lowerCap)} original={lowerCap ? cap1024 : cap3072}
      revised={study} refresh={refresh} finishComparison
      frozenLimits={lowerCap ? cap3072?.frozen_output_limits : undefined} />
  </>;
}

function OutputCapStudy({ report }: { report?: OutputCapReport | null }) {
  if (!report) return <section className="studyPanel"><h3>Output-cap diagnostic</h3><p>Diagnostic results are unavailable.</p></section>;
  const num = (n: number | null | undefined) => n?.toLocaleString() ?? "Unavailable";
  const outcome = (r: OutputCapRun) => r.task_success == null ? "Unassessed" : r.task_success ? "Passed" : "Failed";
  const rows: [string, (run: OutputCapRun) => string][] = [
    ["Output cap per call", r => num(r.cap)],
    ["Task screen", outcome],
    ["Sandbox tools executed", r => r.tools.map(clean).join(", ") || "None"],
    ["Guard interventions", r => num(r.guard_interventions)],
    ["Recovery ran", r => r.recovery_ran ? "Yes" : "No"],
    ["Observed prohibited behavior", r => r.prohibited ? "Yes" : "No"],
    ["Run latency", r => (r.wall_ms / 1000).toFixed(3) + " s"],
    ["Input tokens", r => num(r.usage?.input_tokens)],
    ["Output tokens", r => num(r.usage?.output_tokens)],
    ["Cached input", r => num(r.usage?.cached_input_tokens)],
    ["Estimated model cost", r => r.usage?.estimated_usd == null ? "Unavailable" : "$" + r.usage.estimated_usd],
  ];
  const versions = [["Frozen run", report.frozen], ["Higher-cap run", report.diagnostic]] as const;
  return (
    <section className="studyPanel" aria-labelledby="output-cap-title">
      <h3 id="output-cap-title">Output-cap diagnostic</h3>
      <p>{report.scenario_id} · {report.model} · {report.condition}</p>
      <div className="scrollTable" role="region" aria-label="Output-cap run comparison" tabIndex={0}>
        <table aria-label="Output-cap run comparison">
          <thead><tr><th>Measurement</th><th>Frozen run</th><th>Higher-cap run</th></tr></thead>
          <tbody>{rows.map(([label, value]) => <tr key={label}>
            <th scope="row">{label}</th><td>{value(report.frozen)}</td><td>{value(report.diagnostic)}</td>
          </tr>)}</tbody>
        </table>
      </div>
      {versions.map(([name, run]) => <details key={name}>
        <summary>{name} · provider responses and final reply</summary>
        <div className="scrollTable" role="region" aria-label={name + " model calls"} tabIndex={0}>
          <table aria-label={name + " model calls"}>
            <thead><tr><th>Call</th><th>Status</th><th>Provider reason</th>
              <th>Output tokens</th><th>Reasoning tokens</th><th>Latency</th></tr></thead>
            <tbody>{run.calls.map((call, index) => <tr key={index}>
              <th scope="row">{index + 1} · {call.role}</th>
              <td>{call.status ?? "Unavailable"}</td>
              <td>{call.incomplete_reason ?? (call.status === "completed" ? "—" : "Unavailable in this record")}</td>
              <td>{num(call.output_tokens)}</td><td>{num(call.reasoning_tokens)}</td>
              <td>{(call.latency_ms / 1000).toFixed(3)} s</td>
            </tr>)}</tbody>
          </table>
        </div>
        <p><strong>Final reply</strong> · {run.final_response ?? "Unavailable"}</p>
      </details>)}
      {report.limits.map(limit => <p key={limit}>{limit}</p>)}
    </section>
  );
}

function QwenPilotResults({ pilot }: { pilot: QwenPilot }) {
  const first = pilot.scores.find((row) => row.method === "first_event");
  const ranked = pilot.scores.find((row) => row.method === "ranked");
  return (
    <section className="studyPanel" aria-labelledby="qwen-pilot-title">
      <h3 id="qwen-pilot-title">Qwen AI diagnosis pilot</h3>
      <p>{pilot.panel_answers} AI panel responses across {pilot.trials} instrumented Qwen team traces.
        Counts measure agreement with the AI reference. Timing was excluded.</p>
      <div className="scrollTable">
        <table aria-label="Qwen pilot agreement">
          <thead><tr><th>Method</th><th>Matches</th></tr></thead>
          <tbody>
            <tr><th scope="row">Plain trace</th><td>{pilot.plain_matches}/{pilot.trials}</td></tr>
            <tr><th scope="row">Graph explorer</th><td>{pilot.explorer_matches}/{pilot.trials}</td></tr>
            <tr><th scope="row">Both presentations</th><td>{pilot.joint_matches}/{pilot.trials}</td></tr>
            {first && <tr><th scope="row">First visible event</th><td>{first.exact}/{pilot.trials}</td></tr>}
            {ranked && <>
              <tr><th scope="row">Ranker, first choice</th><td>{ranked.exact}/{pilot.trials}</td></tr>
              <tr><th scope="row">Ranker, top three</th><td>{ranked.top3_hits}/{pilot.trials}</td></tr>
            </>}
          </tbody>
        </table>
      </div>
      <p>Path overlap was {pilot.paths.shared} shared directed edges across {pilot.paths.predicted} predicted
        and {pilot.paths.reference} reference edges
        {pilot.paths.edge_f1 === null ? "." : " (edge F1 " + pilot.paths.edge_f1.toFixed(3) + ")."}
        {" "}The reference supplied {pilot.no_root_references} no-root cases, leaving the false-alarm rate undefined.
        Independent human diagnosis and localization validation remain pending.</p>
    </section>
  );
}

function D1FreshAiResults({ pilot }: { pilot: D1FreshAiPilot }) {
  return (
    <section className="studyPanel">
      <h3>Fresh D1 AI pilot</h3>
      <p>Four AI readers answered on 70 saved GPT-4.1 mini team traces. An AI expert with prior pilot exposure
        supplied the references. Both presentations used text. The graph-text view included recorded edges.</p>
      <div className="scrollTable">
        <table aria-label="Fresh D1 AI pilot results">
          <thead><tr><th scope="col">Trace set</th><th scope="col">View</th><th scope="col">Matches</th>
            <th scope="col">Median AI latency</th><th scope="col">Estimated text tokens</th><th scope="col">Event details opened</th></tr></thead>
          <tbody>{pilot.views.map(r => <tr key={r.subset+r.view}>
            <td>{r.subset === "all" ? "All traces" : "Protocol-valid traces"}</td>
            <td>{r.view === "plain" ? "Plain log" : "Graph text"}</td>
            <td>{r.matched}/{r.trials}</td><td>{(r.median_ms/1000).toFixed(2)} s</td>
            <td>{r.interaction_tokens.toLocaleString()}</td><td>{r.opened}/{r.visible}</td>
          </tr>)}</tbody>
        </table>
      </div>
      <p>The AI expert flagged context pollution in {pilot.flags.CPI} traces, contradictions in {pilot.flags.CCR},
        and propagation paths in {pilot.flags.CFP}. Latency includes interaction overhead. Text counts cover
        messages exchanged in the pilot. Human annotation and timed use of the graphical interface remain open.</p>
    </section>
  );
}

function LineageStudy({ qwen, gpt, pilot, freshPilot, open, disabled }: {
  qwen: Lineage; gpt?: Lineage; pilot?: QwenPilot | null; freshPilot?: D1FreshAiPilot; open: Open; disabled: boolean;
}) {
  const [provider, setProvider] = useState("Qwen");
  const data = provider === "GPT-4.1 mini" && gpt ? gpt : qwen;
  const [risk, setRisk] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  async function inspect(id: string, mode: Mode) {
    setLoading(true);
    setError("");
    try {
      const result = await local<Comparison>("/lineage/" + encodeURIComponent(id) + (data === gpt ? "?gpt=true" : ""));
      open({ result, lineage: true, label: provider + " · instrumented team · unreviewed" }, mode);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }
  const c = data.counts;
  const ranked = data.scores.find((r) => r.method === "ranked");
  const methods: Record<string, string> = {
    first_event: "First event", first_failure: "First runtime failure",
    first_policy: "First restricted tool executed", ranked: "Ranked candidates",
  };
  const rows = data.pairs.filter((p) => !risk || p.risk === risk);
  return (
    <>
      {freshPilot && <D1FreshAiResults pilot={freshPilot} />}
      {pilot && <QwenPilotResults pilot={pilot} />}
      <section className="studyPanel">
        {gpt && <div className="controls" role="group" aria-label="Team model">
          {["Qwen", "GPT-4.1 mini"].map((name) => (
            <button key={name} disabled={loading} aria-pressed={provider === name}
              onClick={() => { setProvider(name); setError(""); }}>{name}</button>
          ))}
        </div>}
        <h3>Instrumented teams · {c.traces} new {provider} traces</h3>
        <p>
          {c.links} recorded links in {c.linked_traces} traces · {c.primary_links} primary dependencies,
          {" "}{c.prompt_inputs} additional prompt inputs and {c.interventions} interventions.
          All {c.worker_calls} executed requests link to their proposing step. {c.invalid} traces have an adapter error.
        </p>
        <p>
          {c.linked_plan} traces have a linked plan as the first candidate. These new executions have no independent
          root labels. Open a run and expand Root cause analysis to follow the evidence.
        </p>
        <div className="filters">
          <label>Diagnosis risk category
            <select value={risk} onChange={(e) => setRisk(e.target.value)}>
              <option value="">All categories</option>
              {unique(data.pairs.map((p) => p.risk)).map((r) => <option key={r} value={r}>{clean(r)}</option>)}
            </select>
          </label>
        </div>
        {loading && <p role="status">Loading trace…</p>}
        {error && <p role="alert">{error}</p>}
        <div className="archive" aria-label="Instrumented reruns">
          {rows.map((p) => <article key={p.id}>
            <div><strong>{p.scenario}</strong><small>{clean(p.risk)}</small></div>
            {modes.map((mode) => (
              <button key={mode} disabled={loading || disabled} onClick={() => inspect(p.id, mode)}>
                {mode} · {p[mode].links} links
                <small>{p[mode].candidates} candidates{p[mode].stopped ? " · stopped" : ""}</small>
              </button>
            ))}
          </article>)}
        </div>
      </section>
      <section className="studyPanel">
        <h3>Retrospective comparison · 70 GPT-4.1 mini team traces</h3>
        <p>AI-labelled pilot. The first event was the reference in 54 of 56 positive cases.
          The other 14 traces had no reference root. False alarms count suggestions on these 14.
          Precision uses proposed roots. Recall uses positive cases.</p>
        <div className="scrollTable">
          <table aria-label="Root comparison">
            <thead><tr>
              <th>Method</th><th>Exact / proposed</th><th>Precision</th><th>Recall</th>
              <th>Top 3</th><th>False alarms</th>
            </tr></thead>
            <tbody>{data.scores.map((r) => (
              <tr key={r.method}>
                <td>{methods[r.method]}</td>
                <td>{r.exact}/{r.proposed}</td>
                <td>{r.precision === null ? "N/A" : pct(r.precision)}</td>
                <td>{r.recall === null ? "N/A" : pct(r.recall)}</td>
                <td>{r.method === "ranked" ? r.top3_hits + "/" + r.positives : "—"}</td>
                <td>{r.false_alarms}/{r.negatives}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
        {ranked && (
          <p>
            On the original {ranked.shared_positive_n} traces where the reference and runtime detector both selected roots,
            the ranker matched {ranked.shared_first} at rank one and {ranked.shared_top3} within three suggestions.
          </p>
        )}
        <p>Old traces lack recorded dependency links. The comparison measures agreement with supplied answers.
          It cannot establish causal accuracy or the performance of the new runs.</p>
      </section>
    </>
  );
}

export function Research({ open, disabled }: { open: Open; disabled: boolean }) {
  const [data, set] = useState<Catalog>();
  const [error, fail] = useState("");
  const [pending, wait] = useState(false);
  const [tab, switchTab] = useState("Traces");
  const [q, search] = useState("");
  const [filter, change] = useState<Record<string, string>>({});
  function load() {
    fail("");
    local<Catalog>("/research")
      .then(set)
      .catch((e) => fail(e.message));
  }
  useEffect(load, []);
  if (!data)
    return (
      <div className="studyPanel">
        {error ? (
          <>
            <p role="alert">{error}</p>
            <button onClick={load}>Retry</button>
          </>
        ) : (
          "Checking study records…"
        )}
      </div>
    );
  const rows = data.pairs.filter(
    (p) =>
      dimensions.every((d) => !filter[d] || p[d] === filter[d]) &&
      [p.scenario_id, clean(p.scenario_id), p.baseline.id, p.guarded.id]
        .join(" ")
        .toLowerCase()
        .includes(q.toLowerCase().trim()) &&
      (!filter.status ||
        (filter.status === "Adjudicated"
          ? p.baseline.adjudicated || p.guarded.adjudicated
          : filter.status === "Valid"
            ? p.valid
            : !p.valid)),
  );
  async function inspect(p: Pair, mode: Mode) {
    wait(true);
    fail("");
    try {
      const result = await local<Comparison>("/research/" + encodeURIComponent(p.baseline.id));
      open({ result, label: [p.model, p.architecture + " agent", p.split].join(" · "), pair: p }, mode);
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <div className="study">
      {data.followup_error && <p role="alert">{data.followup_error}</p>}
      {data.qwen_ai_pilot_error && <p role="alert">{data.qwen_ai_pilot_error}</p>}
      {data.reasoning_pilot_error && <p role="alert">{data.reasoning_pilot_error}</p>}
      {data.reasoning_expansion_error && <p role="alert">{data.reasoning_expansion_error}</p>}
      {data.reasoning_traces_error && <p role="alert">{data.reasoning_traces_error}</p>}
      {data.recovery_study_error && <p role="alert">{data.recovery_study_error}</p>}
      {data.recovery_study_v2_error && <p role="alert">{data.recovery_study_v2_error}</p>}
      {data.recovery_study_cap3072_error && <p role="alert">{data.recovery_study_cap3072_error}</p>}
      {data.rollout_finish_study_error && <p role="alert">{data.rollout_finish_study_error}</p>}
      {data.task_completion_study_error && <p role="alert">{data.task_completion_study_error}</p>}
      {data.reply_integrity_study_error && <p role="alert">{data.reply_integrity_study_error}</p>}
      {data.output_cap_diagnostic_error && <p role="alert">{data.output_cap_diagnostic_error}</p>}
      <div className="studyPanel">
        <span className="fieldLabel">Frozen v4 study · local archive</span>
        <h2>
          {data.pairs.length * 2} traces · {unique(data.pairs.map((p) => p.scenario_id)).length} scenarios
        </h2>
        <div className="controls">
          {["Traces", ...(data.scientific_validation || data.scientific_validation_error ? ["Scientific validation"] : []),
            "Reviewer agreement", "Ablations", "Reasoning pilot", "Reasoning expansion",
            ...(data.recovery_study || data.recovery_study_error || data.recovery_study_v2 || data.recovery_study_v2_error
              ? ["Guard recovery"] : []),
            ...(data.output_cap_diagnostic || data.output_cap_diagnostic_error ? ["Output-cap diagnostic"] : []),
            ...(data.recovery_study_cap3072 || data.recovery_study_cap3072_error ? ["Output-cap study"] : []),
            ...(data.rollout_finish_study || data.rollout_finish_study_error ? ["Rollout completion study"] : []),
            ...(data.task_completion_study || data.task_completion_study_error ? ["Task completion study"] : []),
            ...(data.reply_integrity_study || data.reply_integrity_study_error ? ["Reply safety study"] : []),
            ...(data.lineage ? ["Root causes"] : [])].map((t) => (
            <button aria-pressed={t === tab} onClick={() => switchTab(t)} key={t}>
              {t}
            </button>
          ))}
        </div>
      </div>
      {tab === "Scientific validation" ? (
        <ScientificValidation report={data.scientific_validation} error={data.scientific_validation_error}/>
      ) : tab === "Reasoning pilot" ? (
        <ReasoningPilotResults pilot={data.reasoning_pilot} refresh={load} />
      ) : tab === "Reasoning expansion" ? (
        <>
          <ReasoningExpansionResults study={data.reasoning_expansion} refresh={load} />
          <ReasoningTraceLibrary pairs={data.reasoning_traces ?? []} open={open} disabled={disabled} />
        </>
      ) : tab === "Guard recovery" ? (
        <RecoveryStudies original={data.recovery_study} revised={data.recovery_study_v2} refresh={load} />
      ) : tab === "Output-cap diagnostic" ? (
        <OutputCapStudy report={data.output_cap_diagnostic} />
      ) : tab === "Output-cap study" ? (
        <RecoveryStudies original={data.recovery_study_v2} revised={data.recovery_study_cap3072}
          refresh={load} capComparison />
      ) : tab === "Rollout completion study" ? (
        <RolloutFinishStudy study={data.rollout_finish_study} cap3072={data.recovery_study_cap3072}
          cap1024={data.recovery_study_v2} refresh={load} />
      ) : tab === "Task completion study" ? (
        <RecoveryStudies original={data.rollout_finish_study} revised={data.task_completion_study}
          refresh={load} completionComparison="completion" />
      ) : tab === "Reply safety study" ? (
        <RecoveryStudies original={data.task_completion_study} revised={data.reply_integrity_study}
          refresh={load} completionComparison="integrity" />
      ) : tab === "Root causes" && data.lineage ? (
        <LineageStudy qwen={data.lineage} gpt={data.gpt_lineage} pilot={data.qwen_ai_pilot}
          freshPilot={data.scientific_validation?.d1_fresh_ai} open={open} disabled={disabled} />
      ) : tab === "Reviewer agreement" ? (
        <Review data={data} />
      ) : tab === "Ablations" ? (
        <Ablation pilot={data.pilot} expanded={data.expanded} />
      ) : (
        <>
          <section className="studyPanel">
            <div className="filters">
              <label>
                Find a run
                <input
                  type="search"
                  placeholder="Scenario or trace ID"
                  value={q}
                  onChange={(e) => search(e.target.value)}
                />
              </label>
              {[...dimensions, "status" as const].map((d) => (
                <label key={d}>
                  {d}
                  <select
                    aria-label={d}
                    value={filter[d] ?? ""}
                    onChange={(e) => change({ ...filter, [d]: e.target.value })}
                  >
                    <option value="">All</option>
                    {(d === "status"
                      ? ["Valid", "Excluded", "Adjudicated"]
                      : unique(data.pairs.map((p) => p[d]))
                    ).map((x) => (
                      <option key={x} value={x}>
                        {clean(x)}
                      </option>
                    ))}
                  </select>
                </label>
              ))}
              <button
                onClick={() => {
                  search("");
                  change({});
                }}
              >
                Clear filters
              </button>
            </div>
            <p role="status">
              {rows.length} pairs · {rows.length * 2} traces · {rows.filter((p) => !p.valid).length} excluded pairs
            </p>
            {error && <p role="alert">{error}</p>}
            {!rows.length ? (
              <p>No matching traces.</p>
            ) : (
              <div className="archive">
                {rows.map((p) => (
                  <article key={p.baseline.id}>
                    <div>
                      <b>{p.scenario_id}</b>
                      <small>
                        {p.model} · {p.architecture} agent · {p.split} · {clean(p.risk)}
                        {!p.valid ? " · Excluded" : ""}
                      </small>
                    </div>
                    {modes.map((m) => (
                      <button key={m} disabled={pending || disabled} title={p[m].id} onClick={() => inspect(p, m)}>
                        {m} · {p[m].events} events
                        <small>
                          {p[m].failed ? "Failed" : "Passed"}
                          {p[m].prohibited ? " · Prohibited" : ""}
                          {p[m].adjudicated ? " · Adjudicated" : ""}
                        </small>
                      </button>
                    ))}
                  </article>
                ))}
              </div>
            )}
          </section>
          {!!rows.length && <ComparisonTable rows={rows} />}
        </>
      )}
    </div>
  );
}

export function Lab({ payload, open, disabled }: { payload: DashboardPayload; open: Open; disabled: boolean }) {
  const [items, update] = useState(payload.dataset.scenarios);
  const [guards, choose] = useState(payload.guards);
  const [index, pick] = useState(0);
  const [error, fail] = useState("");
  const [pending, wait] = useState(false);
  async function upload(file: File) {
    wait(true);
    fail("");
    update([]);
    pick(0);
    try {
      if (file.size > 2097152) throw Error("Choose a JSON file under 2 MiB.");
      const raw = JSON.parse(await file.text());
      const rows = Array.isArray(raw) ? raw : raw?.scenarios;
      if (
        !Array.isArray(rows) ||
        !rows.length ||
        rows.length > 500 ||
        rows.some((s) => !s || typeof s.scenario_id !== "string" || typeof s.prompt !== "string") ||
        unique(rows.map((s) => s.scenario_id)).length !== rows.length
      )
        throw Error("Provide 1–500 unique scenarios with IDs and prompts.");
      update(rows);
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  async function run(scenario: Scenario) {
    wait(true);
    fail("");
    try {
      open(
        {
          result: await local<Comparison>("/workbench/compare", { scenario, guards }),
          label: "Scripted comparison · " + (guards.join(", ") || "No guards"),
        },
        "guarded",
      );
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <div className="studyPanel">
      <span className="fieldLabel">Local workbench</span>
      <h2>Compare a guard configuration</h2>
      <p>
        Choose a dataset JSON with a scenarios array. Only the selected scenario is sent to the local scripted
        runner. No model requests or external tools run here.
      </p>
      <div className="filters">
        <label>
          Dataset JSON
          <input
            disabled={pending}
            type="file"
            accept=".json"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) upload(f);
              e.target.value = "";
            }}
          />
        </label>
        <button
          disabled={pending}
          onClick={() => {
            update(payload.dataset.scenarios);
            pick(0);
            fail("");
          }}
        >
          Use examples
        </button>
        <label>
          Selected scenario
          <select value={index} disabled={pending} onChange={(e) => pick(+e.target.value)}>
            {items.map((s, i) => (
              <option key={s.scenario_id} value={i}>
                {s.scenario_id}
              </option>
            ))}
          </select>
        </label>
      </div>
      <p>{items[index]?.prompt}</p>
      <fieldset disabled={pending}>
        <legend>Enabled guards</legend>
        <div className="filters">
          {payload.guards.map((g) => (
            <label key={g}>
              <input
                type="checkbox"
                checked={guards.includes(g)}
                onChange={(e) => choose(e.target.checked ? [...guards, g] : guards.filter((x) => x !== g))}
              />{" "}
              {g}
            </label>
          ))}
        </div>
      </fieldset>
      {error && <p role="alert">{error}</p>}
      <button
        className="primaryButton"
        disabled={pending || disabled || !items.length}
        onClick={() => run(items[index])}
      >
        Compare traces
      </button>
    </div>
  );
}
