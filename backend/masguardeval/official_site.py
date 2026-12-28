"""Public documentation site. Evaluation data and agent APIs stay on localhost."""

import os
import re
from functools import lru_cache
from fastapi.responses import PlainTextResponse
from .guidebook import (GROUPS, STABLE, STABLE_GROUPS, STABLE_VERSION, PUBLIC_FILES, catalogue, guide_content, install, sections, widgets)
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from markdown_it import MarkdownIt


SITE = Path(__file__).resolve().parents[2] / "website"
DOCS = Path(__file__).resolve().parents[2] / "docs"
GUIDES = {
    **STABLE,
    "reference": ("public/REFERENCE.md", "SDK reference"),
    "graph": ("public/GRAPH.md", "Graph walkthrough"),
    "attribution": ("public/ATTRIBUTION.md", "Attribution tutorial"),
    "versions": ("public/VERSIONS.md", "Releases and migration"),
    "recovery": ("public/RECOVERY.md", "Guardrails and recovery"),
    "operations": ("public/OPERATIONS.md", "Deployment and troubleshooting"),
    "overview": ("README.md", "Overview"),
    "quickstart": ("QUICKSTART.md", "Quickstart"),
    "sdk": ("SDK.md", "Python SDK"),
    "cli-api": ("SDK_PUBLIC_API.md", "Package and CLI"),
    "integrations": ("INTEGRATIONS.md", "Integrations"),
    "api": ("API.md", "Local API"),
    "cli": ("CLI_REFERENCE.md", "CLI reference"),
    "observability": ("OBSERVABILITY.md", "OpenTelemetry"),
    "model-cost": ("MODEL_COST.md", "Model usage and cost"),
    "study-explorer": ("STUDY_EXPLORER.md", "Research explorer"),
    "root-cause-study": ("ROOT_CAUSE_STUDY.md", "Root cause analysis"),
    "followup": ("FOLLOWUP.md", "Study follow-up"),
    "examples": ("EXAMPLES.md", "Examples"),
    "architecture": ("ARCHITECTURE.md", "Architecture"),
    "metrics": ("METRICS.md", "Metrics"),
    "experiments": ("EXPERIMENTS.md", "Experiments"),
    "research-status": ("RESEARCH_STATUS.md", "Research status"),
    "study-authoring": ("STUDY_AUTHORING_GUIDE.md", "Study authoring"),
    "task-review": ("TASK_REVIEW_FORM.md", "Offline task review"),
    "study-protocol": ("PAPER_STUDY_PROTOCOL.md", "Study protocol"),
    "related-work": ("RELATED_WORK_AUDIT.md", "Related work"),
}
GUIDE_BY_FILE = {filename: slug for slug, (filename, _) in GUIDES.items()}
REPO = "https://github.com/Ajey95/Mas_Governance"
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/health", include_in_schema=False)
def health() -> dict[str, str]:
    info = {"status": "ok", "surface": "official_site", "version": STABLE_VERSION}
    revision = os.environ.get("RENDER_GIT_COMMIT", "")
    if re.fullmatch(r"[0-9a-f]{40}", revision):
        info["revision"] = revision
    return info


def _heading_id(value: str) -> str:
    return re.sub(r"-+", "-", re.sub(r"[^\w -]", "", value.lower()).replace(" ", "-")).strip("-")


def _target(href):
    parsed = urlsplit(href)
    if parsed.scheme or parsed.netloc or href.startswith(("#", "/")):
        return href
    filename = Path(parsed.path).name
    if parsed.path == "openapi.json":
        return "/docs/api/openapi.json"
    if filename in GUIDE_BY_FILE and not parsed.path.startswith("../"):
        dest = f"/docs/{GUIDE_BY_FILE[filename]}/"
    else:
        path = parsed.path.removeprefix("../") if parsed.path.startswith("../") else "docs/" + parsed.path
        if path not in PUBLIC_FILES:
            return None
        dest = f"{REPO}/blob/main/{path}"
    return dest + (f"#{parsed.fragment}" if parsed.fragment else "")


def _guide_html(source: str) -> str:
    markdown = MarkdownIt("commonmark", {"html": False}).enable("table")
    tokens = markdown.parse(source)
    headings: dict[str, int] = {}
    for index, token in enumerate(tokens):
        if token.type == "heading_open":
            label = tokens[index + 1].content
            stem = _heading_id(label)
            count = headings.get(stem, 0)
            headings[stem] = count + 1
            token.attrSet("id", stem if not count else f"{stem}-{count}")
        if token.type != "inline" or not token.children:
            continue
        local = False
        for child in token.children:
            if child.type == "link_close" and local:
                child.tag = "span"
                local = False
            if child.type != "link_open":
                continue
            target = _target(child.attrGet("href") or "")
            if target is None:
                local = True
                child.tag = "span"
                child.attrs = {"class": "local-source", "title": "Local study material"}
            else:
                child.attrSet("href", target)
    return markdown.renderer.render(tokens, markdown.options, {})


@app.get("/docs/api/openapi.json", include_in_schema=False)
def static_api_contract() -> FileResponse:
    return FileResponse(DOCS / "openapi.json", media_type="application/json")


def _read(slug):
    if slug not in GUIDES:
        raise HTTPException(404, "Unknown guide")
    path = DOCS / GUIDES[slug][0]
    if not path.is_file():
        raise HTTPException(404, "Guide unavailable")
    text = path.read_text(encoding="utf-8")
    return re.sub(r"<!-- development-install -->.*?<!-- end-install -->", "{{development-install}}", text, flags=re.S)


@app.get("/llms.txt", response_class=PlainTextResponse)
def index():
    lines = ["# MASGuardEval", "", "> Public guidance for inspecting agent executions and evaluating attribution.", ""]
    for title, names in {**STABLE_GROUPS, **GROUPS}.items():
        lines.extend([f"## {title}", ""])
        for key in names:
            lines.append(f"- [{GUIDES[key][1]}](https://masguardeval.onrender.com/docs/{key}/source.md)")
        lines.append("")
    return "\n".join(lines)


@app.get("/docs/search.json")
def search():
    return _search_index()


@lru_cache(maxsize=1)
def _search_index():
    entries = []
    for slug, (_, title) in GUIDES.items():
        for anchor, heading, content in sections(widgets(_guide_html(_read(slug)))):
            entries.append(dict(slug=slug, title=title, heading=heading, text=content, anchor=anchor))
    return entries


def _page(title, content, graph=False):
    head = '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(title)} — MASGuardEval</title><link rel="icon" href="/favicon.svg"><link rel="stylesheet" href="/site.css"><link rel="stylesheet" href="/docs.css"><link rel="stylesheet" href="/guide-tools.css"></head><body><div class="site-shell"><header class="site-header"><a class="wordmark" href="/"><img src="/favicon.svg" alt="" width="34" height="37">MASGuardEval</a><nav id="main-nav" aria-label="Main navigation"><a href="/">Overview</a><a href="/docs/" aria-current="page">Docs</a><a href="/tutorials/">Tutorials</a><a href="/examples/">Examples</a><a href="/method/">Method</a><a class="github-link" href="{REPO}">GitHub <svg class="icon" aria-hidden="true"><use href="/ink/icons.svg#arrow-up-right"/></svg></a></nav><button class="menu-toggle" aria-controls="main-nav" aria-expanded="false" type="button">Menu</button></header>'''
    tail = '''<footer><div><strong>MASGuardEval</strong><p>Agent observability and attribution</p></div><div><a href="/docs/">Documentation</a><a href="/method/">Research method</a><a href="{REPO}">Source code ↗</a></div><small>Local-first · Open research</small></footer></div><script src="/docs.js" defer></script><script src="/guide-tools.js" defer></script>'''
    scripts = '<script src="/graph.js" defer></script>' if graph else ""
    return HTMLResponse(head.replace("{escape(title)}", escape(title)).replace("{REPO}", REPO)
                        + content + tail.replace("{REPO}", REPO) + scripts + '</body></html>')


@app.get("/docs/index.html", response_class=HTMLResponse)
@app.get("/docs", response_class=HTMLResponse)
@app.get("/docs/", response_class=HTMLResponse)
def library():
    return _page("Documentation", catalogue(GUIDES))


@app.get("/docs/{slug:path}/source.md", response_class=PlainTextResponse)
def source(slug: str):
    text = _read(slug)
    for key in ("stable", "development"):
        markup = install(key == "stable")
        commands = re.findall(r'<strong>(.*?)</strong><pre><code>(.*?)</code>', markup, re.S)
        replacement = "\n\n".join(f"**{os}**\n\n```\n{cmd}\n```" for os, cmd in commands)
        text = text.replace("{{" + key + "-install}}", replacement)
    text = text.replace("{{experiment}}", "[Compare components](/docs/attribution/#4-test-necessity-by-removal)")
    text = text.replace("{{replay}}", "[Replay paired tasks](/docs/attribution/#5-replay-an-interruption)")
    def convert(m):
        label, href = m.groups()
        target = _target(href)
        return f"[{label}]({target})" if target else f"{label} (local study material)"
    return PlainTextResponse(re.sub(r"\[([^\]\n]+)\]\(([^()\s]+)\)", convert, text),
                             media_type="text/markdown")


@app.get("/docs/{slug:path}/", response_class=HTMLResponse)
def guide(slug: str):
    body = _guide_html(_read(slug))
    groups = STABLE_GROUPS if slug in STABLE else GROUPS
    return _page(GUIDES[slug][1], guide_content(slug, body, GUIDES, groups, REPO), slug == "attribution")


app.mount("/", StaticFiles(directory=SITE, html=True), name="official_site")
