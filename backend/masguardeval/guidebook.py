"""Navigation and rendering helpers for the allowlisted public guides."""
from html import escape, unescape
import re

STABLE_VERSION = "0.4.0"

GROUPS = {
    "Get started": ("overview", "quickstart", "versions"),
    "Trace and diagnose": ("attribution", "graph", "architecture", "observability", "model-cost"),
    "Evaluate": ("metrics", "recovery", "experiments", "examples", "integrations"),
    "Reference": ("sdk", "reference", "cli", "cli-api", "api", "operations"),
    "Research": ("study-explorer", "root-cause-study", "research-status", "followup", "related-work"),
    "Study design": ("study-authoring", "task-review", "study-protocol"),
}
STABLE = {
    "stable": ("public/STABLE.md", "First evaluation"),
    "stable/cli": ("public/STABLE_CLI.md", "CLI walkthrough"),
    "stable/reference": ("public/STABLE_REFERENCE.md", "Python reference"),
}
STABLE_GROUPS = {"Published SDK": tuple(STABLE)}
PUBLIC_FILES = {
    "examples/README.md", "examples/cli_agent_factory.py", "examples/langgraph_react.py",
    "CONTRIBUTING.md", "LICENSE", "docs/DEPLOY_RENDER_SUPABASE.md",
    "deploy/supabase/bootstrap.sql", "reports/local_model_pilot_summary.json",
    "supabase/migrations/20261015085327_masguardeval_bootstrap.sql",
    "supabase/migrations/20261015120855_trace_ownership.sql",
}


def install(stable):
    command = f"masguardeval=={STABLE_VERSION}" if stable else "-e ./backend"
    platforms = {
        "Windows": "python -m venv .venv\n.\\.venv\\Scripts\\Activate.ps1",
        "macOS": "python3 -m venv .venv\nsource .venv/bin/activate",
        "Linux": "python3 -m venv .venv\nsource .venv/bin/activate",
    }
    blocks = ""
    for name, setup in platforms.items():
        blocks += (f'<div data-platform="{name}"><strong>{name}</strong><pre><code>{setup}\n'
                   f'python -m pip install {command}\nmasguardeval --version</code></pre></div>')
    return f'<div class="install">{blocks}</div>'


def widgets(body):
    for key, html in {
        "stable-install": install(True),
        "development-install": install(False),
        "experiment": '<div class="experiment"><div id="experiment" class="sheet" aria-label="Recorded component comparison">Loading executions…</div></div>',
        "replay": '<div class="sheet" id="replay" aria-label="Paired tool calls">Loading calls…</div>',
    }.items():
        body = body.replace("<p>{{" + key + "}}</p>", html)
    return body


def sections(body):
    pieces = re.split(r'<h[23] id="([^"]+)">(.*?)</h[23]>', body)
    def plain(s):
        return " ".join(unescape(re.sub("<[^>]+>", " ", s)).split())
    yield "", "", plain(pieces[0])
    for pos in range(1, len(pieces), 3):
        yield pieces[pos], plain(pieces[pos+1]), plain(pieces[pos+2])


def tools(stable):
    options = [("Development", "/docs/quickstart/"), (f"Stable {STABLE_VERSION}", "/docs/stable/")]
    links = "".join(f'<a href="{url}"' + (' aria-current="true"' if bool(i) == stable else '') +
                    f'>{name}</a>' for i, (name, url) in enumerate(options))
    version = "stable" if stable else "development"
    return f"""<div class="guide-tools">
    <div class="searchbox" data-version="{version}" data-stable-version="{STABLE_VERSION}">
      <label class="guide-search"><span class="visually-hidden">Search documentation</span>
      <input type="search" placeholder="Search guides, commands, metrics…" aria-controls="results" autocomplete="off">
      <kbd>Ctrl K</kbd></label>
      <div id="results" class="matches" aria-live="polite" hidden></div>
    </div><nav class="versions" aria-label="Documentation version">{links}</nav></div>"""


def guide_content(slug, body, guides, groups, repo):
    sidebar = ""
    order = []
    for title, keys in groups.items():
        links = ""
        for key in keys:
            order.append(key)
            current = ' aria-current="page"' if key == slug else ""
            links += f'<a href="/docs/{key}/"{current}>{escape(guides[key][1])}</a>'
        sidebar += f'<details{" open" if slug in keys else ""}><summary>{title}</summary>{links}</details>'
    index = order.index(slug)
    pager = ""
    for label, dest in (("← Previous", index-1), ("Next →", index+1)):
        if 0 <= dest < len(order):
            key = order[dest]
            pager += f'<a href="/docs/{key}/"><small>{label}</small>{escape(guides[key][1])}</a>'
    toc = "".join(f'<a href="#{anchor}">{name}</a>' for anchor, name in
                  re.findall(r'<h2 id="([^"]+)">(.*?)</h2>', body))
    edition = f"Stable {STABLE_VERSION}" if slug in STABLE else "Development"
    return f"""{tools(slug in STABLE)}
    <main class="guide-layout"><aside class="guide-sidebar">
    <a class="guide-back" href="/docs/">← All documentation</a>
    <nav aria-label="Guide contents">{sidebar}</nav></aside>
    <article class="guide-body"><div class="guide-meta"><span>{edition} / {escape(guides[slug][1])}</span>
    <a href="/docs/{slug}/source.md">Markdown ↗</a></div>
    {widgets(body)}
    <div class="feedback"><strong>Was this useful?</strong>
    <a href="{repo}/issues/new?title=Docs%20feedback%20%2F{slug}">Suggest a correction ↗</a>
    <span>Include the step and version. Remove private data first.</span></div>
    <nav class="pager" aria-label="Adjacent guides">{pager}</nav></article>
    <aside class="outline"><strong>On this page</strong>{toc}</aside></main>"""


def catalogue(guides):
    groups = ""
    for title, keys in GROUPS.items():
        links = "".join(f'<a href="/docs/{k}/">{escape(guides[k][1])}</a>' for k in keys)
        groups += f'<section><h3>{title}</h3>{links}</section>'
    return f"""<main class="library">
    <div class="page-intro"><div class="kicker">Developer guides</div><h1>Documentation</h1>
    <p class="lede">Start with a local evaluation or follow a recorded tool call through a guard decision.</p></div>
    {tools(False)}
    <div class="entry-points">
    <a href="/docs/stable/"><small>01 / PyPI {STABLE_VERSION}</small><h2>Run a first test →</h2><p>Use the published Python package in an empty directory.</p></a>
    <a href="/docs/attribution/"><small>02 / Interactive tutorial</small><h2>Who gets the credit? →</h2><p>Remove a component and compare recorded outcomes in your browser.</p></a>
    <a href="/docs/graph/"><small>03 / Trace explorer</small><h2>Inspect a blocked write →</h2><p>Follow a real guard decision at step 35 of 36.</p></a></div>
    <h2>Development guides</h2><div class="doc-catalog">{groups}</div>
    <p><a href="/llms.txt">Machine-readable guide index ↗</a></p></main>"""
