"""Exercise startup in a fresh interpreter with no checkout-relative state."""
import json
import os
from pathlib import Path
import subprocess
import sys

import masguardeval


def test_bundled_scenarios_match():
    bundled = Path(masguardeval.__file__).with_name("golden_scenarios.json")
    reference = Path(__file__).resolve().parents[2] / "datasets/golden_scenarios.json"
    assert json.loads(bundled.read_bytes()) == json.loads(reference.read_bytes())


def test_startup_and_explicit_override(tmp_path):
    env = {k: v for k, v in os.environ.items() if not k.startswith("MASGUARDEVAL_")}
    env["MASGUARDEVAL_TRACE_DB"] = str(tmp_path / "traces.sqlite3")
    env["PYTHONPATH"] = str(Path(masguardeval.__file__).resolve().parents[1])
    command = [sys.executable, "-B", "-c",
               "from masguardeval.api import scenarios; print(len(scenarios()['scenarios']))"]

    def start():
        return subprocess.run(command, cwd=tmp_path, env=env, text=True, capture_output=True, timeout=40)

    default = start()
    assert default.returncode == 0 and default.stdout.strip() == "7", default.stderr
    custom = tmp_path / "custom.json"
    env["MASGUARDEVAL_DATASET_PATH"] = str(custom)
    missing = start()
    assert missing.returncode and "MASGUARDEVAL_DATASET_PATH" in missing.stderr
    data = json.loads(Path(masguardeval.__file__).with_name("golden_scenarios.json").read_bytes())
    custom.write_text(json.dumps({"scenarios": data["scenarios"][:1]}), encoding="utf8")
    assert start().stdout.strip() == "1"
