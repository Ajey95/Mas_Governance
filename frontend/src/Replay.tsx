import { useEffect, useRef, useState, useContext, createContext } from "react";
import type { AgentToolGraph, Span } from "./types";

export const Scale = createContext(1);

export function Canvas({ children }: { children: React.ReactNode }) {
  const drag = useRef<{ x: number; y: number } | null>(null);
  const zoom = useContext(Scale);
  return (
    <div
      className="panViewport"
      tabIndex={0}
      aria-label="Graph canvas. Drag or use arrow keys to pan."
      onPointerDown={(e) => {
        if (e.pointerType !== "mouse" || e.button !== 0 || (e.target as Element).closest("button")) return;
        const el = e.currentTarget;
        drag.current = { x: el.scrollLeft + e.clientX, y: el.scrollTop + e.clientY };
        el.setPointerCapture(e.pointerId);
      }}
      onLostPointerCapture={() => {
        drag.current = null;
      }}
      onPointerMove={(e) => {
        if (!drag.current || !e.currentTarget.hasPointerCapture(e.pointerId)) return;
        e.currentTarget.scrollTo(drag.current.x - e.clientX, drag.current.y - e.clientY);
      }}
    >
      <div style={{ zoom, width: "max-content" }}>{children}</div>
    </div>
  );
}

export function Replay({
  graph,
  spans,
  selected,
  seek,
  zoom,
  scale,
  reset,
  playing,
  play,
}: {
  graph: AgentToolGraph;
  spans: Span[];
  selected: string;
  seek: (id: string) => void;
  zoom: number;
  scale: (z: number) => void;
  reset: () => void;
  playing: boolean;
  play: (p: boolean) => void;
}) {
  const [onlyEdges, filter] = useState(false);
  const [speed, setSpeed] = useState(1);
  const names = new Map(graph.nodes.map((n) => [n.id, n.label]));
  const ordinal = new Map(spans.map((s, i) => [s.span_id, i + 1]));
  const edges = graph.edges
    .filter((e) => ordinal.has(e.span_id))
    .sort((a, b) => ordinal.get(a.span_id)! - ordinal.get(b.span_id)!);
  const edgeIds = new Set(edges.map((e) => e.span_id));
  const steps = onlyEdges ? spans.filter((s) => edgeIds.has(s.span_id)) : spans;
  const pos = steps.findIndex((s) => s.span_id === selected);
  const next = steps[pos + 1]?.span_id;
  const current = spans.find((s) => s.span_id === selected);
  const list = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!playing) return;
    if (!next) {
      play(false);
      return;
    }
    const timer = window.setTimeout(() => seek(next), 1000 / speed);
    return () => clearTimeout(timer);
  }, [playing, next, speed, seek, play]);
  useEffect(() => {
    const row = list.current?.querySelector<HTMLElement>(".selected");
    if (row && list.current) list.current.scrollTop = row.offsetTop - list.current.clientHeight / 3;
  }, [selected]);
  function jump(id: string) {
    play(false);
    seek(id);
  }
  return (
    <div className="replay">
      {steps.length > 0 && (
        <>
          <div className="controls">
            <button onClick={() => jump(steps[0].span_id)}>Restart</button>
            <button disabled={pos <= 0} onClick={() => jump(steps[pos - 1].span_id)}>
              Previous
            </button>
            <button
              disabled={steps.length < 2}
              onClick={() => {
                if (!playing && (!next || pos < 0)) seek(steps[0].span_id);
                play(!playing);
              }}
            >
              {playing ? "Pause" : "Play"}
            </button>
            <button disabled={!next} onClick={() => next && jump(next)}>
              Next
            </button>
            <select aria-label="Playback speed" value={speed} onChange={(e) => setSpeed(+e.target.value)}>
              {[0.5, 1, 2, 4].map((x) => (
                <option key={x} value={x}>
                  {x}×
                </option>
              ))}
            </select>
            <select
              aria-label="Replay scope"
              value={onlyEdges ? "edges" : "all"}
              onChange={(e) => {
                filter(e.target.value === "edges");
                play(false);
                if (e.target.value === "edges" && !edgeIds.has(selected)) seek(edges[0].span_id);
              }}
            >
              <option value="all">All events</option>
              <option disabled={!edges.length} value="edges">
                Transitions only
              </option>
            </select>
          </div>
          <input
            type="range"
            min={1}
            max={steps.length}
            aria-label="Replay step"
            value={Math.max(pos + 1, 1)}
            onChange={(e) => jump(steps[+e.target.value - 1].span_id)}
          />
          <div className="stepReadout">
            <b>
              Step {pos + 1} of {steps.length}
            </b>{" "}
            · Event {ordinal.get(selected)} · {current?.agent} · {current?.span_type.replaceAll("_", " ")}{" "}
            {current?.tool} {current?.policy_decision}
          </div>
        </>
      )}
      {edges.length ? (
        <details>
          <summary>Individual transitions ({edges.length})</summary>
          <div className="stepList" ref={list}>
            {edges.map((edge, i) => (
              <button
                key={edge.id}
                className={edge.span_id === selected ? "selected" : ""}
                onClick={() => jump(edge.span_id)}
              >
                <b>
                  #{i + 1} · Event {ordinal.get(edge.span_id)}
                </b>{" "}
                {names.get(edge.source)} → {names.get(edge.target)} · {edge.kind.replaceAll("_", " ")}{" "}
                {edge.decision}
              </button>
            ))}
          </div>
        </details>
      ) : (
        <p>No connections recorded. Replay follows the event log.</p>
      )}
      {graph.nodes.length > 0 && (
        <div className="controls">
          <button aria-label="Zoom out" disabled={zoom <= 0.5} onClick={() => scale(zoom - 0.25)}>
            −
          </button>
          <output>{Math.round(zoom * 100)}%</output>
          <button aria-label="Zoom in" disabled={zoom >= 2.5} onClick={() => scale(zoom + 0.25)}>
            +
          </button>
          <button onClick={reset}>Reset view</button>
          <small>Drag the canvas to pan</small>
        </div>
      )}
    </div>
  );
}
