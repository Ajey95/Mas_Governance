
from __future__ import annotations

import argparse
import json
import os
from tempfile import TemporaryDirectory
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "openapi.json"


def main() -> None:
    parser = argparse.ArgumentParser(description="Export or verify the workbench's OpenAPI contract.")
    parser.add_argument("--check", action="store_true", help="Validate the specification and fail on drift.")
    args = parser.parse_args()

    with TemporaryDirectory() as tmp:
        # The HTTP shape does not depend on local deployments or databases.
        os.environ.pop("MASGUARDEVAL_DATABASE_URL", None)
        os.environ["MASGUARDEVAL_DATASET_PATH"] = str(ROOT / "datasets" / "golden_scenarios.json")
        os.environ["MASGUARDEVAL_APPROVAL_DB"] = str(Path(tmp) / "approvals.sqlite3")
        os.environ["MASGUARDEVAL_TRACE_DB"] = str(Path(tmp) / "openapi.sqlite3")
        from masguardeval.api import app

        schema = app.openapi()
    payload = json.dumps(schema, indent=2, ensure_ascii=False) + "\n"
    if args.check:
        from openapi_spec_validator import validate

        validate(schema)
        if not OUT.is_file() or OUT.read_text(encoding="utf-8") != payload:
            raise SystemExit("OpenAPI changed. Run python scripts/export_openapi.py and commit docs/openapi.json.")
        print(f"OpenAPI is valid and current ({sum(map(len, schema['paths'].values()))} operations).")
    else:
        OUT.write_text(payload, encoding="utf-8")
        print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
