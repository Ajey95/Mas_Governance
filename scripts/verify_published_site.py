"""Read-only checks for the public container or the deployed Render revision."""
import argparse
import json
import re
import time
import tomllib
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "backend/pyproject.toml").read_text(encoding="utf8"))["project"]["version"]


def read(base, path):
    request = Request(base + path, headers={"Cache-Control": "no-cache"})
    with urlopen(request, timeout=25) as response:
        if response.status != 200 or response.url != request.full_url:
            raise ValueError(f"Unexpected response for {path}")
        return response.read().decode("utf8")


def check(base, revision):
    health = json.loads(read(base, "/health"))
    if health.get("surface") != "official_site" or health.get("status") != "ok":
        raise ValueError("Expected the public site")
    if health.get("version") != VERSION or (revision and health.get("revision") != revision):
        raise ValueError(f"Waiting for {VERSION} at {revision}, observed {health.get('version')} at {health.get('revision')}")
    for slug, count in (("stable", 3), ("sdk", 1)):
        page = read(base, f"/docs/{slug}/")
        if re.findall(r"masguardeval==([0-9.]+)", page) != [VERSION] * count:
            raise ValueError(f"Wrong install instructions in {slug}")
    index = json.loads(read(base, "/docs/search.json"))
    if not any(e["slug"] == "stable" and f"masguardeval=={VERSION}" in e["text"] for e in index):
        raise ValueError("Install command missing from the search index")
    if json.loads(read(base, "/docs/api/openapi.json"))["info"]["version"] != VERSION:
        raise ValueError("Outdated OpenAPI contract")
    if json.loads(read(base, "/traces.json")) != json.loads((ROOT / "website/traces.json").read_bytes()):
        raise ValueError("Different public trace archive")
    for path in ("/dashboard", "/openapi.json", "/runs", "/approvals", "/scenarios"):
        try:
            read(base, path)
        except HTTPError as exc:
            if exc.code == 404:
                continue
            raise
        raise SystemExit(f"Unexpected public route {path}")
    print(f"Verified {base} version {VERSION}, revision {health.get('revision', 'local')}, guides, traces and isolation")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--container", action="store_true")
    target.add_argument("--revision", type=str)
    args = parser.parse_args()
    if args.revision is not None and not re.fullmatch("[0-9a-f]{40}", args.revision):
        parser.error("Expected the full main commit SHA")
    if args.container:
        check("http://127.0.0.1:10000", None)
        return
    deadline = time.monotonic() + 600
    while True:
        try:
            check("https://masguardeval.onrender.com", args.revision)
            return
        except (ValueError, OSError) as exc:
            if time.monotonic() >= deadline:
                raise
            print(str(exc), flush=True)
            time.sleep(15)


if __name__ == "__main__":
    main()
