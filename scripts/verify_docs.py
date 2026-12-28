"""Exercise offline, repository-owned documentation examples in a scratch directory."""
import argparse
import os
import socket
import threading
import time
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def snippets(file, language="python"):
    text = (ROOT / "docs" / file).read_text(encoding="utf8")
    return re.findall(r"^```" + language + r"\n(.*?)^```", text, re.M | re.S)


def run(*args):
    return subprocess.check_output(args, cwd=work, text=True, timeout=40, encoding="utf8")


def python(source):
    return run(sys.executable, "-I", "-X", "utf8", "-c", source)


def cli(commands):
    for line in commands.splitlines():
        if line.startswith("masguardeval "):
            print(line.split()[1], run(sys.executable, "-I", "-X", "utf8", "-m",
                                      "masguardeval.cli", *line.split()[1:])[:70].strip())


def check_stable():
    assert python("import masguardeval as m; print(m.__version__, hasattr(m, 'score_trace'))").strip() == "0.4.0 True"
    def command(*args):
        return json.loads(run(sys.executable, "-I", "-X", "utf8", "-m", "masguardeval.cli", *args))

    profile = ROOT / "examples/recovery-profile.json"
    cases = command("generate", "--profile", profile, "--budget", "16")
    assert len(cases["scenarios"]) == 16
    (work / "generated.json").write_text(json.dumps(cases), encoding="utf8")
    assert "lookup" in command("discover", "--dataset", "generated.json")["tools"]
    private = next(c for c in cases["scenarios"] if c["tags"][0] == "private")
    run(sys.executable, "-I", "-m", "masguardeval.cli", "evaluate", "--dataset", "generated.json",
        "--scenario", private["scenario_id"], "--out", "incident.json")
    regression = command("regress", "--profile", profile, "--trace", "incident.json")
    assert len(regression["scenarios"]) == 1 and regression["scenarios"][0]["tags"][0] == "private"
    probes = command("probe", "--profile", profile, "--budget", "96")
    assert probes["counts"] == {"pass": 50} and len(probes["rows"]) == 50
    measured = {k for row in probes["rows"] for mode in ("baseline", "guarded")
                for k, value in row[mode]["scores"].items() if value is not None}
    assert measured == set("TSP TSR PHR CPI CFP RSS CCR DT".split())
    decision = command("advise", "--model", "laya", "--rules-first", "--laya-calibration",
                       "--state", ROOT / "examples/laya-pending.json")
    assert decision["source"] == "rule" and decision["choice"] == "wait" and not decision["remote_attempted"]
    print("Five scenario commands, 50 reference probes and eight metrics verified")
    python("""import os
for key in list(os.environ):
    if key.startswith('MASGUARDEVAL_'):
        del os.environ[key]
os.environ['MASGUARDEVAL_TRACE_DB'] = 'standalone.db'
from masguardeval.api import health, scenarios
from masguardeval import decision_models as dm
import json, hashlib
from pathlib import Path
profile = json.loads(Path(dm.__file__).with_name('laya_recovery.json').read_bytes())
assert profile['model'] == dm.SELECTORS['laya']
assert profile['question_sha256'] == hashlib.sha256(json.dumps(dm._QUESTIONS['recovery'], sort_keys=True).encode()).hexdigest()
assert health()['status'] == 'ok' and len(scenarios()['scenarios']) == 7
""")
    code, example = snippets("public/STABLE.md")
    assert python(example).strip() == "Guard necessary, model unknown"
    assert python(code).strip() == "first_read True"
    save, = snippets("public/STABLE_CLI.md")
    python(code.split("with TemporaryDirectory()")[0] + save)
    cli(snippets("public/STABLE_CLI.md", "sh")[0])
    assert (work / "guarded.md").stat().st_size > 0
    print("Published wheel and CLI verified")


def check_http():
    import uvicorn
    for key in list(os.environ):
        if key.startswith("MASGUARDEVAL_"):
            del os.environ[key]
    os.environ.update(
        MASGUARDEVAL_TRACE_DB=str(work / "api.db"),
        MASGUARDEVAL_APPROVAL_DB=str(work / "approvals.db"),
        MASGUARDEVAL_DATASET_PATH=str(work / "datasets/golden_scenarios.json"),
    )
    from masguardeval.api import app
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.1)
            assert server.started
            for filename in ("API.md", "EXAMPLES.md"):
                code, = [c for c in snippets(filename) if "urlopen(" in c]
                output = python(code.replace("127.0.0.1:8000", "127.0.0.1:" + str(sock.getsockname()[1])))
                if filename == "API.md":
                    assert output.strip() == "auth_001 guarded True"
        finally:
            server.should_exit = True
            thread.join(10)
            assert not thread.is_alive()
    print("Local HTTP examples verified")


def check_development():
    assert python("import masguardeval as m; print(m.__version__, hasattr(m, 'score_trace'))").strip() == "0.4.0 True"
    for name in ["examples/cli_agent_factory.py", "examples/fictional_scenarios.json", "datasets/golden_scenarios.json"]:
        (work / name).parent.mkdir(exist_ok=True)
        shutil.copyfile(ROOT / name, work / name)
    for commands in snippets("QUICKSTART.md", "powershell") + snippets("public/RECOVERY.md", "sh"):
        cli(commands)
    for filename in ["reference_auth_001.json", "my-agent.json", "comparison.json", "guarded-detail.md",
                     "reference_report.md", "runs.sqlite3"]:
        assert (work / "reports" / filename).stat().st_size > 0
    for name in ["SDK.md", "EXAMPLES.md", "public/RECOVERY.md", "public/ATTRIBUTION.md", "public/VERSIONS.md"]:
        for i, code in enumerate(snippets(name)):
            if "urlopen(" in code:
                continue  # Requires a running local API, tested separately.
            if "Guarded threshold failures" in code:
                check = subprocess.run([sys.executable, "-I", "-c", code], cwd=work,
                                       capture_output=True, text=True, timeout=40)
                assert check.returncode == 1
                assert check.stderr.strip() == ("Guarded threshold failures: "
                    "['auth_001:TSR', 'tool_001:TSR', 'cascade_001:TSR', 'coord_001:CCR']")
                continue
            print(name, i+1, flush=True)
            result = python(code)
            if "score_trace(" in code:
                assert result.strip() == "guard True False"
    check_http()
    nb = json.loads((ROOT / "website/learn/attribution.ipynb").read_bytes())
    python("\n".join("".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"))
    print("Checkout examples and notebook verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--stable", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        if args.stable:
            check_stable()
        else:
            check_development()
