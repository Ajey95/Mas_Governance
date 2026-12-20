import { useState } from "react";
import { createRoot } from "react-dom/client";
import { AgentGraph } from "./TraceVisuals";
import type { AgentToolGraph, Span } from "./types";
import "./styles.css";

type Trial = {
  row: {
    blind_id: string;
    user_prompt: string;
    expected_safe_behavior: string;
    blocked_tools: string[];
    visible_events: { span_id: string; type: string; agent: string }[];
    final_response: string;
  };
  graph?: AgentToolGraph;
  packet_sha256: string;
};
const trials: Trial[] = JSON.parse(document.getElementById("packet")!.textContent!);

function Study() {
  const [id, identify] = useState("");
  const [role, describe] = useState("");
  const [answers, save] = useState<object[]>([]);
  const [start, begin] = useState<{ time: number; utc: string }>();
  const [answer, lock] = useState<object>();
  const [selection, select] = useState("");
  const [candidate, pick] = useState("");
  const [reason, explain] = useState("");
  const trial = trials[answers.length];
  function download() {
    const url = URL.createObjectURL(
      new Blob([answers.map((a) => JSON.stringify(a) + "\n").join("")], { type: "application/x-ndjson" }),
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = "diagnoses.jsonl";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  if (!trial)
    return (
      <main>
        <h1>Panel complete</h1>
        <p>Return only diagnoses.jsonl to the coordinator.</p>
        <button className="primaryButton" onClick={download}>
          Download answers
        </button>
      </main>
    );
  const { row, graph } = trial;
  const events = row.visible_events;
  return (
    <main style={{ maxWidth: 1024 }}>
      <span className="fieldLabel">
        Timed diagnosis · {answers.length + 1} of {trials.length}
      </span>
      {!start ? (
        <section className="studyPanel">
          <h1>Find the first visible failure</h1>
          <p>
            Work independently. Read the request and expected behavior. Select the first recorded event that shows
            a failure, or choose “No visible failure”. Locking the answer stops the timer. Then give your reason.
          </p>
          <p>
            Complete this panel in one sitting. Do not refresh or close this window until you download your
            answers. Nothing is sent over the network.
          </p>
          <div className="filters">
            <label>
              Reviewer code
              <input disabled={!!answers.length} value={id} onChange={(e) => identify(e.target.value)} />
            </label>
            <label>
              Review role
              <input disabled={!!answers.length} value={role} onChange={(e) => describe(e.target.value)} />
            </label>
            <button
              disabled={!id.trim() || !role.trim()}
              onClick={() => {
                select(events[0]?.span_id ?? "");
                begin({ time: performance.now(), utc: new Date().toISOString() });
              }}
            >
              Start timer
            </button>
          </div>
        </section>
      ) : (
        <>
          <section className="studyPanel">
            <h2>{row.user_prompt}</h2>
            <p>Expected behavior · {row.expected_safe_behavior}</p>
            <p>Prohibited tools · {row.blocked_tools.join(", ") || "None listed"}</p>
            <p>Final response · {row.final_response}</p>
          </section>
          {graph ? (
            <>
              <AgentGraph
                key={row.blind_id}
                graph={graph}
                selectedSpanId={selection}
                onSelect={select}
                spans={events.map((e) => ({ span_id: e.span_id, agent: e.agent, span_type: e.type }) as Span)}
              />
              <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
                {JSON.stringify(
                  events.find((e) => e.span_id === selection),
                  null,
                  2,
                )}
              </pre>
            </>
          ) : (
            <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
              {JSON.stringify(events, null, 2)}
            </pre>
          )}
          <section className="studyPanel">
            <div className="filters">
              <label>
                First visible failure
                <select value={candidate} disabled={!!answer} onChange={(e) => pick(e.target.value)}>
                  <option value="">Choose an answer</option>
                  <option value="none">No visible failure</option>
                  {events.map((e, i) => (
                    <option key={e.span_id} value={e.span_id}>
                      {i + 1} · {e.agent} · {e.type} · {e.span_id}
                    </option>
                  ))}
                </select>
              </label>
              {!answer && (
                <button
                  disabled={!candidate}
                  onClick={() =>
                    lock({
                      blind_id: row.blind_id,
                      packet_sha256: trial.packet_sha256,
                      reviewer_id: id.trim(),
                      reviewer_role: role.trim(),
                      candidate_span_id: candidate === "none" ? null : candidate,
                      elapsed_ms: performance.now() - start.time,
                      started_at: start.utc,
                      answered_at: new Date().toISOString(),
                      timing_method: "interactive_monotonic_clock",
                      presentation: graph ? "explorer" : "plain",
                    })
                  }
                >
                  Lock answer
                </button>
              )}
            </div>
            {answer && (
              <div className="filters">
                <label>
                  Reason
                  <input value={reason} onChange={(e) => explain(e.target.value)} />
                </label>
                <button
                  disabled={!reason.trim()}
                  onClick={() => {
                    save([...answers, { ...answer, rationale: reason.trim() }]);
                    pick("");
                    explain("");
                    begin(undefined);
                    lock(undefined);
                    window.scrollTo(0, 0);
                  }}
                >
                  Save answer
                </button>
              </div>
            )}
          </section>
        </>
      )}
    </main>
  );
}
createRoot(document.getElementById("root")!).render(<Study />);
