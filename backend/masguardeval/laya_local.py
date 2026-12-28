"""Lazy, local CPU inference. Only checkpoint files are downloaded on first use."""
from __future__ import annotations

from functools import lru_cache
import hashlib
import os
from pathlib import Path
from threading import Lock
import time

REPO = "convaiinnovations/laya-typed-decisions"
REVISION = "4d97aac55f30519d9a992818523e81cd33eedc94"
MODEL = REPO + "@" + REVISION
_FILES = {
    "model.safetensors": "4fa56de72383a9d3efa9cfa78955733c81b9fc8067a587ca4beb82c78107a24e",
    "config.json": "7add7c041b53f7091e65908553af79ab3f077946e5f2312d510ae13b17c7c134",
    "encoder/config.json": "5268d24ad3b77c8151de5dcb0762ba4391619aad9ab0bda33e36fb083cfeae6d",
    "rl_agent_config.json": "ebf0cd524d92342a6be5e48e9fca3d7c2babfb5a56ccd79d2171ef5d8c7f7be8",
    "tokenizer/tokenizer.json": "6c8aaa9a542084f2457eab775d4eeb51f92a70c0fd9de28d5edb0ddec3c08d30",
    "tokenizer/tokenizer_config.json": "08d4cf3ac4dca381759441b85b91a6d40e688471dcd33d15d6649eb0a9a854d1",
}
_LOCK = Lock()


def _verify(path: Path) -> None:
    for name, expected in _FILES.items():
        digest = hashlib.sha256()
        with (path / name).open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != expected:
            raise ValueError(f"Unexpected Laya checkpoint file: {name}")


@lru_cache(maxsize=1)
def _agent(folder: str):
    try:
        import laya
        from huggingface_hub import snapshot_download
    except ImportError as exc:
        raise RuntimeError("Install the optional SDK extra with pip install './backend[laya]'") from exc
    directory = Path(folder) if folder else Path(snapshot_download(
        repo_id=REPO, revision=REVISION, allow_patterns=list(_FILES), token=False))
    _verify(directory)
    return laya.Agent(str(directory.resolve()), device="cpu")


def predict(state: dict, questions: dict) -> tuple[dict, float]:
    # Serialize loading and execution so concurrent callers cannot duplicate model memory.
    with _LOCK:
        agent = _agent(os.getenv("MASGUARDEVAL_LAYA_PATH", ""))
        start = time.perf_counter()
        raw = agent.predict(state, questions)
        elapsed = round((time.perf_counter() - start) * 1000, 3)
    if raw["model"] != "laya-rl-agent":
        raise ValueError("Unexpected Laya response")
    usage = raw["usage"]
    if (usage.get("truncated") or usage.get("truncated_questions")
            or usage.get("state_tokens_dropped") or usage.get("options")):
        raise ValueError("Truncated Laya input")
    return {**raw, "model": MODEL}, elapsed
