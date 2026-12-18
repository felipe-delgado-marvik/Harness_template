"""Run the harness over an eval split and record everything an optimizer needs:
per-task status, landing, validator errors, judge verdict, cost, and full traces.

The test split is locked: the loop you tune on must never see it.
"""
from __future__ import annotations

import json
import shutil
import secrets
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel

from evals.judge import judge
from harness.config import HarnessConfig
from harness.llm import LLMClient, make_llm
from harness.loop import run_session
from harness.project import load_project

ROOT = Path(__file__).parent


class EvalTask(BaseModel):
    id: str
    task: str
    fixture: str
    rubric: list[str]
    fixture_dir: str | None = None


@dataclass
class EvalSummary:
    run_id: str
    split: str
    n: int
    landed_rate: float
    validators_pass_rate: float
    judge_mean: float | None
    cost_usd: float
    results_dir: Path


def load_tasks(path: Path) -> list[EvalTask]:
    return [EvalTask.model_validate_json(l) for l in Path(path).read_text().splitlines() if l.strip()]


def _mean(xs: list[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def _run_task(t: EvalTask, cfg: HarnessConfig, out_dir: Path, llm: LLMClient | None,
              judge_llm: LLMClient | None, use_judge: bool) -> dict:
    task_dir = out_dir / t.id
    shutil.copytree(Path(t.fixture_dir), task_dir / "workspace")
    tcfg = cfg.model_copy(deep=True)
    tcfg.paths.workspace = str(task_dir / "workspace")
    tcfg.paths.output = str(task_dir / "output")
    tcfg.paths.runs = str(task_dir / "runs")
    row = {"task_id": t.id, "status": "error", "landed": False, "validator_errors": [],
           "judge_score": 0.0 if use_judge else None, "judge": None, "cost_usd": 0.0, "turns": 0,
           "run_dir": None, "error": None}
    try:
        result = run_session(t.task, tcfg, llm=llm)
        row.update(status=result.status, error=result.error, cost_usd=result.cost_usd, turns=result.turns,
                   run_dir=str(result.run_dir))
        project = load_project(tcfg)
        deliverable = project.spec.deliverable
        row["landed"] = bool(deliverable and deliverable.exists() and deliverable.stat().st_size > 0)
        if row["landed"]:
            for v in project.validators:
                row["validator_errors"].extend(v(deliverable))
            if use_judge:
                verdict = judge(deliverable.read_text(), t.rubric, judge_llm)
                row.update(judge_score=verdict.score, judge=verdict.model_dump())
    except Exception as e:  # noqa: BLE001 - one failing task must not discard the others
        row["error"] = f"{type(e).__name__}: {e}"
    return row


def run_eval(split: Literal["dev", "test"], cfg: HarnessConfig, llm: LLMClient | None = None,
             judge_llm: LLMClient | None = None, use_judge: bool = True, unlock_test: bool = False,
             datasets_dir: Path = ROOT / "datasets", fixtures_dir: Path = ROOT / "fixtures",
             results_root: Path = ROOT / "results") -> EvalSummary:
    if split == "test" and not unlock_test:
        raise PermissionError("The test split is locked. Tune on dev; pass --unlock-test only for the final check.")
    tasks = load_tasks(Path(datasets_dir) / f"{split}.jsonl")
    for t in tasks:
        t.fixture_dir = str(Path(fixtures_dir) / t.fixture)
    run_id = f"{split}-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(2)}"
    out_dir = Path(results_root) / run_id
    out_dir.mkdir(parents=True)
    (out_dir / "config.snapshot.yaml").write_text(yaml.safe_dump(cfg.model_dump(), sort_keys=False))
    if use_judge and judge_llm is None:
        judge_llm = make_llm(cfg.models.judge, cfg.max_tokens)

    rows = []
    results_file = out_dir / "results.jsonl"
    for t in tasks:
        row = _run_task(t, cfg, out_dir, llm, judge_llm, use_judge)
        rows.append(row)
        with results_file.open("a") as f:  # written per task: a crash keeps finished rows
            f.write(json.dumps(row) + "\n")

    summary = EvalSummary(
        run_id=run_id, split=split, n=len(rows),
        landed_rate=_mean([float(r["landed"]) for r in rows]),
        validators_pass_rate=_mean([float(r["landed"] and not r["validator_errors"]) for r in rows]),
        judge_mean=_mean([r["judge_score"] for r in rows]) if use_judge else None,
        cost_usd=sum(r["cost_usd"] for r in rows),
        results_dir=out_dir,
    )
    (out_dir / "summary.json").write_text(json.dumps(asdict(summary), indent=2, default=str))
    return summary
