"""Opt-in live SDK checks with a fixed fictional payload. No tools or private traces."""
import argparse
import json
import os
from pathlib import Path
from datetime import datetime, timezone

from masguardeval import AnthropicMessagesClient, OllamaChatClient, OpenAIResponsesClient
from masguardeval import decision_models as dm


def check_chat(client, model):
    result = client(model, max_output_tokens=128).complete("tester", 'Reply with exactly {"status":"ok"}.')
    if json.loads(result.text) != {"status": "ok"}:
        raise ValueError("Unexpected check response")
    return dict(status="verified", requested=model, token_usage=result.token_usage)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--ollama")
    p.add_argument("--openai")
    p.add_argument("--anthropic")
    p.add_argument("--catalog", action="store_true")
    p.add_argument("--decision", choices=list(dm.MODELS))
    p.add_argument("--allow-remote", action="store_true", help="Allow one request per selected hosted model. May incur charges.")
    args = p.parse_args()
    if any((args.openai, args.anthropic, args.decision)) and not args.allow_remote:
        p.error("Hosted models require --allow-remote")
    if not any((args.ollama, args.catalog, args.openai, args.anthropic, args.decision)):
        p.error("Select at least one service")
    report = {"checked_at": datetime.now(timezone.utc).isoformat(), "services": {}}
    services = report["services"]

    def run(name, fn, key=None):
        if key and not os.environ.get(key, "").strip():
            services[name] = dict(status="blocked_missing_key")
            return
        try:
            services[name] = fn()
        except Exception as exc:
            services[name] = dict(status="failed", error_type=type(exc).__name__)

    def decision():
        d = dm.recommend({"authorized": True, "operation": "write", "timeout": True,
                          "receipt": "unknown"}, model=args.decision, allow_remote=True)
        ok = d["remote_attempted"] and d["served_model"] and d["proposal"]
        return dict(status="verified" if ok else "failed", model=d["served_model"],
                    reason=d["reason"], cost_usd=d["cost_usd"])

    def catalog():
        available = {r["name"]: r["available"] for r in dm.catalog()}
        return dict(status="verified" if all(available.values()) else "model_drift", listed=available)

    with args.out.open("x", encoding="utf8") as f:
        if args.catalog:
            run("public_catalog_only", catalog)
        if args.ollama:
            run("ollama", lambda: check_chat(OllamaChatClient, args.ollama))
        if args.openai:
            run("openai", lambda: check_chat(OpenAIResponsesClient, args.openai), "OPENAI_API_KEY")
        if args.anthropic:
            run("anthropic", lambda: check_chat(AnthropicMessagesClient, args.anthropic), "ANTHROPIC_API_KEY")
        if args.decision:
            run("openrouter", decision, "OPENROUTER_API_KEY")
        json.dump(report, f, indent=2)
    print(json.dumps(services))
    return int(any(item["status"] != "verified" for item in services.values()))


if __name__ == "__main__":
    raise SystemExit(main())
