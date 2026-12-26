# Official site and local workbench

The public Render service at `https://masguardeval.onrender.com` serves only
the MASGuardEval landing page, a navigable set of maintained guides, tutorials, examples, and method
overview. `masguardeval.official_site:app` has no evaluation, trace, login,
approval, or LangGraph execution routes. `Dockerfile` copies only the Python
package, `website/`, and an explicit allowlist of public Markdown guides; it does not ship the dashboard build, datasets,
reports, or Supabase credentials.

## Preview the public site

With the backend installed, run this from the repository root and open
`http://127.0.0.1:8857/`.

```powershell
python -m uvicorn masguardeval.official_site:app --app-dir backend --host 127.0.0.1 --port 8857
```

The execution graph compares recorded fixed schedules for four airline cases.
The step player shows 17 paired AgentDojo tasks. Both use the static
`website/traces.json` export. Keep prompts, tool arguments, outputs, raw
research files and private trace IDs out of the public directory.

Regenerate the export only from the reviewed local research files. Rebuild
the Looseleaf assets when the dashboard artwork changes. The Node commands
require the frontend dependencies, and the browser checks require Playwright
Chromium. Run from the repository root with the backend environment active.

```powershell
python scripts/export_public_traces.py
node frontend/build-public-ink.mjs
python -m pip install pytest httpx 'openapi-spec-validator>=0.9,<1'
python scripts/build_docs_reference.py --check
python scripts/verify_docs.py
python scripts/export_openapi.py --check
python -m pytest -q backend/tests/test_official_site.py backend/tests/test_guidebook.py backend/tests/test_cli_sdk.py
node frontend/qa-public.cjs
```

Run `python scripts/build_docs_reference.py` after changing SDK exports or the recorded case. The generated development reference and offline notebook are checked into the site. Generate the stable reference only in a separate environment with the pinned wheel. Use Python 3.12 for parity with CI.

```powershell
python -m venv .venv-docs-stable
.venv-docs-stable/Scripts/python.exe -m pip install masguardeval==0.3.0
.venv-docs-stable/Scripts/python.exe -I scripts/build_docs_reference.py --stable --check
.venv-docs-stable/Scripts/python.exe scripts/verify_docs.py --stable
```

Register new guides in `official_site.GUIDES` and `guidebook.GROUPS`. Only add files intended for public distribution to `docs/public/`. Confirm linked files are public before adding a GitHub target to `guidebook.PUBLIC_FILES`. Links to unreleased research material are rendered as local references. New content requires a server restart to refresh the search index. The feedback link opens GitHub without submitting anything.

The browser checks start a separate loopback server on port 8856 and save
desktop and mobile screenshots under `reports/website-observability/`.

## Local workbench

Run the evaluation workbench locally:

```powershell
python -m pip install -e "backend[langgraph]"
python scripts/start_local_dashboard.py
```

Open `http://127.0.0.1:8000`. The launcher builds the React frontend and
serves it and the API on loopback. It clears inherited hosted database and
authentication flags, uses a local SQLite trace store, and does not contact
Supabase for normal dashboard use. The optional model-driven LangGraph example
uses local Ollama and fictional mock tools:

```powershell
python examples/langgraph_react.py --model YOUR_INSTALLED_MODEL
```

Add `--team --max-rounds 2 --max-steps 2` to run the nested
Planner–Executor–Reviewer graph with a conditional review loop.

The former Render/Supabase private preview and its operational verification
are retained in [the historical deployment record](DEPLOY_RENDER_SUPABASE.md).
Its Supabase project and tables are not required to use the current local
workbench or public site.

## Deployment checks

After a public-site deployment, `GET /health` must identify
`official_site`; `/`, `/docs/`, `/docs/quickstart/`, `/tutorials/`,
`/examples/`, and `/method/` must return 200. `/dashboard`, `/runs`,
`/scenarios`, `/user-login`, and
`/openapi.json` must return 404. The local workbench has the opposite role:
it serves `/dashboard`, `/runs`, and the trace routes on `127.0.0.1`, plus
Swagger at `/docs` and its schema at `/openapi.json`. The old local
`/project-docs` viewer has been removed; the dashboard links only to Swagger.
