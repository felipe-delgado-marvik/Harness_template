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


def run_eval(split: Literal["dev", "test"], cfg: HarnessConfig, llm: LLMClient | None = None,
             judge_llm: LLMClient | None = None, use_judge: bool = True, unlock_test: bool = False,
             datasets_dir: Path = ROOT / "datasets", fixtures_dir: Path = ROOT / "fixtures",
             results_root: Path = ROOT / "results") -> EvalSummary:
    if split == "test" and not unlock_test:
        raise PermissionError("The test split is locked. Tune on dev; pass --unlock-test only for the final check.")
    tasks = load_tasks(Path(datasets_dir) / f"{split}.jsonl")
    run_id = f"{split}-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(2)}"
    out_dir = Path(results_root) / run_id
    out_dir.mkdir(parents=True)
    (out_dir / "config.snapshot.yaml").write_text(yaml.safe_dump(cfg.model_dump(), sort_keys=False))
    if use_judge and judge_llm is None:
        judge_llm = make_llm(cfg.models.judge, cfg.max_tokens)

    rows = []
    for t in tasks:
        task_dir = out_dir / t.id
        shutil.copytree(Path(fixtures_dir) / t.fixture, task_dir / "workspace")
        tcfg = cfg.model_copy(deep=True)
        tcfg.paths.workspace = str(task_dir / "workspace")
        tcfg.paths.output = str(task_dir / "output")
        tcfg.paths.runs = str(task_dir / "runs")
        result = run_session(t.task, tcfg, llm=llm)
        deliverable = load_project(tcfg).spec.deliverable
        landed = bool(deliverable and deliverable.exists() and deliverable.stat().st_size > 0)
        errors: list[str] = []
        verdict = None
        if landed:
            for v in load_project(tcfg).validators:
                errors.extend(v(deliverable))
            if use_judge:
                verdict = judge(deliverable.read_text(), t.rubric, judge_llm)
        rows.append({
            "task_id": t.id, "status": result.status, "landed": landed, "validator_errors": errors,
            "judge_score": verdict.score if verdict else (0.0 if use_judge else None),
            "judge": verdict.model_dump() if verdict else None,
            "cost_usd": result.cost_usd, "turns": result.turns, "run_dir": str(result.run_dir),
        })

    with (out_dir / "results.jsonl").open("w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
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
