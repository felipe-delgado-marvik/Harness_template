"""Full, per-run traces. Raw traces beat summaries for diagnosing failures (Meta-Harness)."""
from __future__ import annotations

import json
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def new_run_dir(runs_root: Path, prefix: str = "run") -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    path = Path(runs_root) / f"{prefix}-{stamp}-{secrets.token_hex(2)}"
    path.mkdir(parents=True, exist_ok=False)
    return path


class Tracer:
    def __init__(self, run_dir: Path):
        self.run_dir = Path(run_dir)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self._trace = self.run_dir / "trace.jsonl"

    def event(self, kind: str, **data: Any) -> None:
        record = {"ts": time.time(), "kind": kind, **data}
        with self._trace.open("a") as f:
            f.write(json.dumps(record, default=str) + "\n")

    def _dump(self, name: str, obj: Any) -> Path:
        path = self.run_dir / name
        path.write_text(json.dumps(obj, indent=2, default=str))
        return path

    def save_transcript(self, messages: list[dict]) -> Path:
        return self._dump("transcript.json", messages)

    def save_result(self, result: dict) -> Path:
        return self._dump("result.json", result)
