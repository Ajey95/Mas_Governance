"""Run the checkout's local Laya decision CLI in its own offline environment."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "backend"))
from masguardeval.laya_local import REVISION


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("state", type=Path)
    p.add_argument("--task", choices=["priority", "recovery"], default="recovery")
    p.add_argument("--rules-first", action="store_true")
    p.add_argument("--laya-calibration", action="store_true")
    runtime = p.parse_args()
    directory = root / ".tools" / "laya"
    python = directory / "env" / ("Scripts/python.exe" if os.name=="nt" else "bin/python")
    if not python.exists():
        p.error("Prepare .tools/laya/env as described in docs/decision-models.md")
    env = dict(os.environ, HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
               OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", TORCH_DEVICE_BACKEND_AUTOLOAD="0",
               USE_TF="0", PYTHONPATH=str(root/"backend"))
    if (directory / REVISION).is_dir():
        env.setdefault("MASGUARDEVAL_LAYA_PATH", str(directory / REVISION))
    cmd = [str(python), "-m", "masguardeval.cli", "advise", "--model", "laya",
           "--task", runtime.task, "--state", str(runtime.state.resolve())]
    if runtime.rules_first:
        cmd.append("--rules-first")
    if runtime.laya_calibration:
        cmd.append("--laya-calibration")
    return subprocess.run(cmd,env=env,timeout=300).returncode


if __name__=="__main__":
    raise SystemExit(main())
