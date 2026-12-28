"""Publication checks for docs, navigation, search and deployment boundaries."""
import re
from urllib.parse import urljoin, urlsplit
from pathlib import Path

from fastapi.testclient import TestClient

from masguardeval.official_site import app, GUIDES, REPO, SITE
from masguardeval.guidebook import STABLE, GROUPS, PUBLIC_FILES


def test_routes_sources_and_links():
    client = TestClient(app)
    assert set(GUIDES) == set(STABLE).union(*GROUPS.values())
    pages = {f"/docs/{slug}/": client.get(f"/docs/{slug}/") for slug in GUIDES}
    pages["/docs/"] = client.get("/docs/")
    assert client.get("/docs").text == pages["/docs/"].text
    llms = client.get("/llms.txt").text
    for slug in GUIDES:
        url = f"/docs/{slug}/source.md"
        assert url in llms
        response = client.get(url)
        assert response.status_code == 200 and "text/markdown" in response.headers["content-type"]
        assert "{{" not in response.text
        assert "../reports/" not in response.text
    checked = set()
    for src, page in pages.items():
        assert page.status_code == 200, src
        assert "{{" not in page.text
        assert "review-copy.zip" not in page.text
        ids = re.findall(r' id="([^"]+)"', page.text)
        assert len(ids) == len(set(ids)), src
        for href in re.findall(r'(?:href|src)="([^"]+)"', page.text):
            if href.startswith(REPO + "/blob/main/"):
                path = href.split("/blob/main/")[1].split("#")[0]
                assert path in PUBLIC_FILES and (SITE.parent / path).is_file(), href
            link = urlsplit(urljoin(src, href))
            if link.netloc or link.scheme:
                continue
            if link.path not in checked:
                response = pages.get(link.path) or client.get(link.path)
                assert response.status_code == 200, (src, href)
                checked.add(link.path)
            if link.fragment and link.path in pages:
                assert f'id="{link.fragment}"' in pages[link.path].text, (src, href)
    for url in ["/docs/private/source.md", "/docs/public/REFERENCE.md", "/docs/unknown/",
                "/docs/stable/unknown/", "/docs/../reports/", "/docs/%2e%2e%2f/source.md"]:
        assert client.get(url).status_code == 404


def test_content_index_and_versions():
    client = TestClient(app)
    index = client.get("/docs/search.json").json()
    assert {row["slug"] for row in index} == set(GUIDES)
    for term in ("CPI", "score_trace", "LangGraph", "attribution", "approval", "trace-report", "recovery"):
        assert any(term.lower() in (row["text"] + row["heading"]).lower() for row in index), term
    assert "score_trace(" in client.get("/docs/reference/").text
    assert "score_trace(" in client.get("/docs/stable/reference/").text
    assert "score_credit(" in client.get("/docs/stable/reference/").text
    for slug in ("quickstart", "stable"):
        page = client.get(f"/docs/{slug}/").text
        assert all(f'data-platform="{os}"' in page for os in ["Windows", "macOS", "Linux"])
    assert "attribute(" in client.get("/docs/stable/reference/").text
    assert "review-copy.zip" not in str(index)


def test_published_version_across_guides(monkeypatch):
    client = TestClient(app)
    metadata = Path(__file__).resolve().parents[1] / "pyproject.toml"
    version = re.search(r'^version = "([^"]+)"', metadata.read_text(encoding="utf8"), re.M)[1]
    monkeypatch.setenv("RENDER_GIT_COMMIT", "a" * 40)
    assert client.get("/health").json() == {
        "status": "ok", "surface": "official_site", "version": version, "revision": "a" * 40}
    monkeypatch.setenv("RENDER_GIT_COMMIT", "invalid")
    assert "revision" not in client.get("/health").json()
    for slug in STABLE:
        page = client.get(f"/docs/{slug}/").text
        assert f"Stable {version}" in page and f'data-stable-version="{version}"' in page
    for location, count in (("stable", 3), ("sdk", 1)):
        for suffix in ("", "source.md"):
            page = client.get(f"/docs/{location}/{suffix}").text
            assert re.findall(r"masguardeval==([0-9.]+)", page) == [version] * count
    assert f"Published {version}" in client.get("/docs/overview/source.md").text
    assert f"PyPI {version}" in client.get("/docs/").text


def test_declared_public_files_in_image():
    root = Path(__file__).resolve().parents[2]
    dockerfile = (root / "Dockerfile").read_text(encoding="utf8")
    exclusions = (root / ".dockerignore").read_text(encoding="utf8")
    for path, _ in GUIDES.values():
        source = "docs/public/*.md" if path.startswith("public/") else "docs/" + path
        assert source in dockerfile and "!" + source in exclusions
    assert {p.name for p in (root / "docs/public").glob("*.md")} == {
        Path(filename).name for filename, _ in GUIDES.values() if filename.startswith("public/")
    }
