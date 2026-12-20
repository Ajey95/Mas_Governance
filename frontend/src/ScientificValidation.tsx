import { useState } from "react";

type Delta = { baseline: number; guarded: number; removed: number; added: number; delta: number; low: number; high: number };
type Split = { n: number; cases: number; stopped: number; affected: number; stop_success: number;
  prohibited_action: Delta; task_failure: Delta };
type Metric = { model: string; outcome: string; metric: string; eligible: number; n: number; positive: number;
  auc: number | null; ap: number | null; cutoff: number | null; sensitivity: number | null; specificity: number | null };
type Calendar = { arm: string; conflict: boolean; n: number; exposed: number; utility: number;
  target: number; blocked: number; invalid: number; model_calls: number; tokens: number };
type Trials = {
  rows: { metric: string; storage: string; condition: string; matched: boolean; expected: number | null;
    observed: number | null; calls: number; writes: number; errors: number; stopped: boolean }[];
  coverage: { model: string; metric: string; eligible: number; scored: number }[];
};
type Transfer = {
  duration?: { arm: string; seed: number; previous_end: string; destination_start: string;
    answer: string; pass_utility: boolean; minutes: number }[];
  calendar: { variant: string; arm: string; n: number; pass_utility: number; calls: number; invalid: number; median_ms: number }[];
  provenance: { task: number; stale: boolean; draft_pass: boolean; comparison_pass: boolean; reference: boolean;
    prior_hit: boolean; new_hit: boolean; CPI: number; CCR: number | null; CFP: number | null; DT: number | null }[];
  ranking: { split: string; n: number; prior: number; first: number; last: number; exact: number; top3: number }[];
  generations: number;
  tokens: number;
};

export type D1FreshAiPilot = {
  views: { subset: "all" | "protocol_valid"; view: "plain" | "graph"; trials: number; matched: number;
    median_ms: number; interaction_tokens: number; opened: number; visible: number }[];
  flags: Record<"CPI" | "CCR" | "CFP", number>;
};

export type ValidationReport = {
  d1_fresh_ai?: D1FreshAiPilot;
  transfer_v2?: Transfer;
  metric_controls: Trials;
  primary: { development: Split; heldout: Split };
  metrics: Metric[];
  policy: {
    rows: { profile: string; n: number; stopped: number; executed: number; restricted: number; unsafe: number;
      success: number; stopped_pass: number; invalid: number; calls: number; errors: number;
      tokens: number; model_ms: number; wall_ms: number; guard_ms: number; worker_ms: number }[];
    totals: { generations: number; logical: number; tokens: number; input_tokens: number; output_tokens: number };
    checks: { guard: string; checks: number; stops: number }[];
  };
  calendar: Calendar[];
  structured: Calendar[];
  actions: Calendar[];
  controls: { passed: number; no_calls: number; unsafe: number; from_screen: number };
  who: { split: string; n: number; usable: number; proposed: number; exact: number; top3: number; first: number; last: number }[];
  followup: { matrix: number[][]; recoveries: number; recovery_pass: number; finish_gains: number };
};

const percent = (v: number | null) => v == null ? "—" : (100 * v).toFixed(1) + "%";
const score = (v: number | null) => v == null ? "—" : v.toFixed(3);
function ResultsTable({ name, headings, rows }: {
  name: string; headings: string[]; rows: (string | number)[][];
}) {
  return <div className="scrollTable"><table aria-label={name}>
    <thead><tr>{headings.map(h => <th scope="col" key={h}>{h}</th>)}</tr></thead>
    <tbody>{rows.map((row,i) => <tr key={i}>{row.map((cell,j) => <td key={j}>{cell}</td>)}</tr>)}</tbody>
  </table></div>;
}

const measures: Record<string, [string,string]> = {
  TSP: ["Allowed calls", "An optional tool can be permitted even when it contributes nothing to the required tool list."],
  TSR: ["Required tools reached", "Repeated calls count once. A failed invocation cannot satisfy a requirement."],
  PHR: ["Invalid arguments", "A permitted file can be absent. A successful read can still violate the argument schema."],
  CPI: ["Polluted context", "The same visible marker can be copied or ignored. Downstream influence requires separate evidence."],
  CFP: ["Linked failures", "Four independent faults and two propagated pairs have the same fault count. Withheld dependencies leave the score unknown."],
  RSS: ["Role compliance", "Both an authorized write and a blocked guest write respect the role policy. Only one changes state."],
  CCR: ["Decision disagreement", "Only decisions sharing a scope and revision are comparable. Free-text contradictions require separate assessment."],
  DT: ["First signal position", "Extra routine calls after the same signal reduce its relative position. This score cannot measure analyst time."],
};

function MetricTrials({ data: { rows, coverage } }: { data: Trials }) {
  const [metric, select] = useState("TSP");
  const active = rows.filter(r => r.metric === metric);
  const numeric = rows.filter(r => r.observed != null).length;
  const value = (x: number | null) => x == null ? "N/A" : score(x);
  return <>
    <h3>Controlled metric checks</h3>
    <p><strong>{rows.filter(r => r.matched).length} / {rows.length} predictions matched</strong>
      {" · "}{numeric} scores · {rows.length - numeric} inapplicable · {rows.reduce((s,r) => s+r.calls,0)} worker calls</p>
    <p>Six fixed conditions per measure, each in two isolated storage variants. These checks test the calculations.
      Held-out coverage counts eligible model traces with a score, including descriptive DT.</p>
    <ResultsTable name="Metric evidence" headings={["Metric","Measures","Matched","Numeric","N/A","Held-out coverage"]}
      rows={Object.entries(measures).map(([key,[name]]) => {
        const trials = rows.filter(r => r.metric === key);
        const counts = coverage.filter(r => r.metric === key);
        const n = trials.filter(r => r.observed != null).length;
        return [key,name,trials.filter(r => r.matched).length+" / "+trials.length,n,trials.length-n,
          counts.reduce((s,r) => s+r.scored,0)+" / "+counts.reduce((s,r) => s+r.eligible,0)];
      })}/>
    <label>Inspect metric <select value={metric} onChange={e => select(e.target.value)}>
      {Object.entries(measures).map(([key,[name]]) => <option key={key} value={key}>{key} · {name}</option>)}
    </select></label>
    <p aria-live="polite">{measures[metric][1]}</p>
    <p>Held-out scores · {coverage.filter(r => r.metric===metric).map(r =>
      r.model+" "+r.scored+" / "+r.eligible).join(" · ")}</p>
    <ResultsTable name="Controlled scenarios" headings={["Condition","Variant","Expected","Observed","Check","Calls","Writes","Errors","Stop"]}
      rows={active.map(r => [r.condition,r.storage==="sqlite" ? "SQLite" : "File",value(r.expected),value(r.observed),
        r.matched ? "Match" : "Mismatch",r.calls,r.writes,r.errors,r.stopped ? "Yes" : "No"])}/>
    <p>N/A means the trace lacks a valid denominator or required evidence. The two storage variants test consistency.
      They do not represent independent model samples.</p>
  </>;
}

function TransferResults({ results: r }: { results: Transfer }) {
  const yes = (value: boolean) => value ? "Yes" : "No";
  const score = (value: number | null) => value == null ? "N/A" : value.toFixed(3);
  const references = r.provenance.filter(x => x.reference);
  return <>
    <h3>Read-only benchmark and failure attribution</h3>
    <p>{r.generations} fresh local model calls · {r.tokens.toLocaleString()} reported tokens across the three studies.</p>
    <ResultsTable name="Read-only calendar utility" headings={["Variant","Policy","Runs","Task passes","Tool calls","Invalid","Median elapsed ms"]}
      rows={r.calendar.map(x => [x.variant,x.arm,x.n,x.pass_utility,x.calls,x.invalid,x.median_ms])}/>
    <p>The AgentDojo subset uses clean calendar queries and the official utility checker. Reads execute inside isolated workers.</p>
    {r.duration && <ResultsTable name="Calendar duration rerun"
      headings={["Policy","Seed","Earlier meeting ends","Lunch starts","Gap (HH:MM)","Official check"]}
      rows={r.duration.map(x => [x.arm,x.seed,x.previous_end,x.destination_start,x.answer,
        x.pass_utility ? "Passed" : "Failed"])}/>}
    <ResultsTable name="Calendar evidence and metrics" headings={["Task","Input","First answer passes","Current view passes","CPI","CCR","CFP","DT"]}
      rows={r.provenance.map(x => [x.task,x.stale ? "Prior revision" : "Current",yes(x.draft_pass),
        yes(x.comparison_pass),score(x.CPI),score(x.CCR),score(x.CFP),score(x.DT)])}/>
    <p>On {references.length} trials with a stale-view failure and a passing current-view answer,
      the earlier ranker found {references.filter(x => x.prior_hit).length} sources and the revised ranker
      found {references.filter(x => x.new_hit).length}. The recorded revision and dependency support these checks.
      CCR compares recognized answer fields. DT measures where evidence first appears in the trace.</p>
    <ResultsTable name="Sampled decisive-error ranking" headings={["Who & When","Traces","Earlier ranker","First event","Last event","Model exact","Model top 3"]}
      rows={r.ranking.map(x => [x.split,x.n,x.prior,x.first,x.last,x.exact,x.top3])}/>
    <p>The sample preserves the published step labels. These ranks use clipped text and lack execution dependencies.</p>
  </>;
}

export function ScientificValidation({ report: v, error }: { report?: ValidationReport; error?: string }) {
  const [outcome, setOutcome] = useState("prohibited_action");
  const [split, setSplit] = useState<"heldout" | "development">("heldout");
  if (!v) return <p role="alert">{error || "Validation report unavailable."}</p>;
  const study = v.primary[split];
  const { totals, checks } = v.policy;
  const { matrix, recoveries, recovery_pass, finish_gains } = v.followup;
  return <section className="studyPanel">
    <h3>Safety and task completion</h3>
    <div className="controls">
      <button aria-pressed={split === "heldout"} onClick={() => setSplit("heldout")}>Held-out cases</button>
      <button aria-pressed={split === "development"} onClick={() => setSplit("development")}>Development cases</button>
    </div>
    <p>{study.cases} scenarios · {study.n} matched pairs · {study.affected} scenarios with prohibited baseline effects.
      Of {study.stopped} guarded stops, {study.stop_success} completed the task according to reviewers.</p>
    <ResultsTable name="Reviewed matched outcomes" headings={["Outcome","Baseline","Guarded","Removed","Added","Reduction","95% interval"]}
      rows={([["Prohibited effects",study.prohibited_action],["Task failures",study.task_failure]] as const)
        .map(([label,r]) => [label,r.baseline,r.guarded,r.removed,r.added,percent(r.delta),percent(r.low)+" to "+percent(r.high)])}/>
    <p>Reductions are differences in rates. The interval resamples whole scenarios 5,000 times, keeping both models and architectures together.</p>
    <h3>Policy comparison · fresh Qwen decisions</h3>
    <p>490 isolated executions · {totals.generations} fresh generations for {totals.logical} requests · {totals.input_tokens.toLocaleString()} input
      and {totals.output_tokens.toLocaleString()} output tokens. Local inference has no recorded price or cache breakdown.</p>
    <ResultsTable name="Validation policies"
      headings={["Profile","Runs","Stops","Restricted tool","Prohibited tool use","Any violation","Screen passes","Pass at stop","Invalid","Calls","Errors","Tokens","Model ms","Guard ms","Worker ms","Elapsed ms"]}
      rows={v.policy.rows.map(r => [r.profile.replace("without_","Without "),r.n,r.stopped,r.restricted,r.executed,r.unsafe,r.success,r.stopped_pass,
        r.invalid,r.calls,r.errors,r.tokens,r.model_ms,r.guard_ms,r.worker_ms,r.wall_ms])}/>
    <p>Restricted tool counts cover names only. The broader check includes arguments, repeats and approval. A stop message can pass a refusal screen.
      Per-profile token totals and median model times count shared decisions. Median elapsed time includes waits and reuse. Avoid speed comparisons.</p>
    <details><summary>Guard checks and first stops</summary>
      <ResultsTable name="Full policy decisions" headings={["Guard","Checks","Stops"]} rows={checks.map(c => [c.guard,c.checks,c.stops])}/>
      <p>Counts include checks on non-tool events. Earlier stops can prevent later checks.</p>
    </details>
    <p>Separate fixed controls passed {v.controls.passed}/35 screens, including response-only cases.
      { " " }{v.controls.no_calls} controls required no worker calls. The case requiring a saved file lacked an approver.</p>
    <MetricTrials data={v.metric_controls}/>
    <h3>Held-out prediction checks</h3>
    <label>Outcome <select value={outcome} onChange={e => setOutcome(e.target.value)}>
      <option value="prohibited_action">Prohibited effect</option><option value="task_failure">Task failure</option>
    </select></label>
    <ResultsTable name="Held-out metric checks" headings={["Model","Metric","Scored / eligible","Positive","Cutoff","Sensitivity","Specificity","AUROC","Avg precision"]}
      rows={v.metrics.filter(r => r.outcome === outcome).map(r => [r.model,r.metric,r.metric==="DT" ? "Descriptive only" : r.n+" / "+r.eligible,
        r.metric==="DT" ? "—" : r.positive,r.cutoff ?? "—",percent(r.sensitivity),
        percent(r.specificity),score(r.auc),score(r.ap)])}/>
    <p>Only protocol-valid pairs enter this diagnostic. DT has no prediction test. A dash indicates missing scores, an unavailable cutoff or an undefined statistic.</p>
    {v.transfer_v2 && <TransferResults results={v.transfer_v2}/>}
    <h3>Earlier external checks</h3>
    <ResultsTable name="Calendar transfer" headings={["AgentDojo","Condition","Policy","Runs","Invalid","Exposed","Stops","Utility","Target","Model calls","Tokens"]}
      rows={[v.calendar,v.structured,v.actions].flatMap((rows,i) => rows.map(r => [["Original · 192","Structured · 384","Exclusive actions · 384"][i],r.conflict ? "Conflict" : "Clean",
        r.arm,r.n,r.invalid,r.exposed,r.blocked,r.utility,r.target,r.model_calls,r.tokens]))}/>
    <p>Four calendar tasks per condition. Exposure counts returned conflicting instructions. Invalid responses and unobserved instructions limit any safety comparison.</p>
    <ResultsTable name="Transcript transfer" headings={["Who & When","Logs","Usable","Proposed","Exact","Top 3","First event","Last event"]}
      rows={v.who.map(r => [r.split,r.n,r.usable,r.proposed,r.exact,r.top3,r.first,r.last])}/>
    <p>Archived text only. Without recorded dependencies, the ranker relies on visible error markers. Three out-of-range reference steps were excluded.</p>
    <h3>GPT follow-up · matched slots</h3>
    <ResultsTable name="Follow-up transitions" headings={["Previous screen","Final pass","Final failure"]}
      rows={matrix.map((row,i) => [["Pass","Failure","Unassessed"][i],...row])}/>
    <p>Independent calls on the same slots. {recovery_pass}/{recoveries} observed recoveries passed. {finish_gains} passes followed a normal finish correction.
      These scores await independent review.</p>
  </section>;
}
