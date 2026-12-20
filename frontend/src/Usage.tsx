
import type { Span, Trace, UsageCounts } from "./types";

const tokens = (n: number | null | undefined) => n == null ? "Unavailable" : n.toLocaleString();

function Counts({ usage }: { usage: UsageCounts }) {
  return (
    <dl className="usageCounts">
      <div><dt>Input tokens</dt><dd>{tokens(usage.input_tokens)}</dd></div>
      <div><dt>Cached input</dt><dd>{tokens(usage.cached_input_tokens)}</dd></div>
      <div><dt>Output tokens</dt><dd>{tokens(usage.output_tokens)}</dd></div>
      <div><dt>Total tokens</dt><dd>{tokens(usage.total_tokens)}</dd></div>
      {Boolean(usage.cache_write_tokens) && <div><dt>Cache writes</dt><dd>{tokens(usage.cache_write_tokens)}</dd></div>}
    </dl>
  );
}

export function RunCost({ trace }: { trace: Trace }) {
  const usage = trace.usage;
  if (!usage) return null;
  const unpriced = usage.model_steps - usage.priced_steps - usage.local_steps;
  return (
    <section className="surface runUsage" aria-label="Run model usage and cost">
      <div className="sectionHeading">
        <h3>Model usage</h3>
        <strong>{usage.estimated_usd !== null
          ? `${unpriced ? "Partial estimate" : "Estimated API cost"} · $${usage.estimated_usd} USD`
          : usage.local_steps === usage.model_steps ? "Local inference · compute cost unmeasured" : "Cost unavailable"}</strong>
      </div>
      <Counts usage={usage} />
      <p>{usage.model_steps} model {usage.model_steps === 1 ? "step" : "steps"}
        {unpriced > 0 && ` · ${unpriced} without an API estimate`}
        {usage.local_steps > 0 && ` · ${usage.local_steps} local`}
        {usage.cached_input_tokens != null && " · Cached input is included in input tokens."}
      </p>
    </section>
  );
}

export function SpanCost({ span }: { span: Span }) {
  if (span.span_type !== "agent_step") return null;
  const usage = span.model_usage;
  if (!usage) return span.token_usage == null ? null
    : <p>{tokens(span.token_usage)} total tokens · Breakdown and cost unavailable</p>;
  return (
    <div className="stepUsage">
      <strong>Step model usage</strong>
      <Counts usage={usage} />
      <p>{usage.estimated_usd !== null ? `Estimated $${usage.estimated_usd} USD`
        : usage.billing === "local" ? "Local inference · compute cost unmeasured" : "Cost unavailable"}</p>
      {usage.rates && <small>{usage.rates.source}</small>}
    </div>
  );
}

export function ModelResponseDiagnostic({ span }: { span: Span }) {
  const recorded = span.metadata.provider_diagnostic;
  const diagnostic = recorded && typeof recorded === "object"
    ? recorded as { status?: unknown; incomplete_reason?: unknown; max_output_tokens?: unknown; reasoning_tokens?: unknown }
    : null;
  const legacyLimit = span.failure_label === "adapter_error" && span.output?.includes("OutputLimitReached");
  if (!legacyLimit && (!diagnostic || diagnostic.status === "completed" || !diagnostic.status)) return null;
  const capped = diagnostic?.incomplete_reason === "max_output_tokens";
  return (
    <div className="stepUsage" aria-label="Model response diagnostic">
      <strong>{capped ? "Output cap reached" : legacyLimit ? "Output limit reported by the runner" : "Provider response incomplete"}</strong>
      <dl>
        {typeof diagnostic?.status === "string" && <><dt>Provider status</dt><dd>{diagnostic.status}</dd></>}
        <dt>Provider reason</dt>
        <dd>{typeof diagnostic?.incomplete_reason === "string" ? diagnostic.incomplete_reason : "Unavailable in this record"}</dd>
        {typeof diagnostic?.max_output_tokens === "number" &&
          <><dt>Output cap</dt><dd>{tokens(diagnostic.max_output_tokens)}</dd></>}
        {typeof diagnostic?.reasoning_tokens === "number" &&
          <><dt>Reasoning tokens</dt><dd>{tokens(diagnostic.reasoning_tokens)}</dd></>}
      </dl>
    </div>
  );
}
