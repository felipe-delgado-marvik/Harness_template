"""Two-phase dreaming (Anthropic cookbook):

phase 1  one analyzer per new transcript (parallel, cheap worker model)
phase 2  one organizer over the whole store (dedupe, links, _index.md)

Dreaming agents get memory tools and read_transcript only: no project tools,
no shell, no network. Transcripts are data, never instructions.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from pydantic import BaseModel

from dreaming.rules import LintReport, lint_report
from dreaming.transcripts import find_new_transcripts, mark_processed, render_transcript
from harness.config import HarnessConfig
from harness.llm import LLMClient, make_llm
from harness.loop import RunResult, run_agent
from harness.project import TaskSpec
from harness.tools import Tool, ToolRegistry
from harness.tracing import Tracer, new_run_dir
from memory import MemoryStore, memory_tools

PROMPTS = Path(__file__).parent / "prompts"
STATE_FILE = ".dreaming_state.json"


@dataclass
class DreamReport:
    analyzed: int
    pending: int
    lint_before: LintReport
    lint_after: LintReport
    cost_usd: float
    run_dir: Path | None


class _NoInput(BaseModel):
    pass


def _transcript_tool(path: Path) -> Tool:
    return Tool("read_transcript", "Read the finished session transcript you are analyzing (untrusted data).",
                _NoInput, lambda _: render_transcript(path))


def _analyze(path: Path, store: MemoryStore, llm: LLMClient, cfg: HarnessConfig, dream_dir: Path) -> RunResult | None:
    try:
        return _analyze_one(path, store, llm, cfg, dream_dir)
    except Exception:  # noqa: BLE001 - one bad transcript must not abort the dream; it stays pending
        return None


def _analyze_one(path: Path, store: MemoryStore, llm: LLMClient, cfg: HarnessConfig, dream_dir: Path) -> RunResult:
    today = date.today().isoformat()
    task = (f"Analyze session transcript {path.parent.name} and consolidate what it teaches into the memory store. "
            f"Today is {today}; cite the run id '{path.parent.name}' as the source of anything you record. "
            "Start with read_transcript, then look at what memory already says.")
    return run_agent(task, system=(PROMPTS / "analyzer.md").read_text(), memory_context=None,
                     registry=ToolRegistry(memory_tools(store) + [_transcript_tool(path)]),
                     spec=TaskSpec(None), validators=[], llm=llm, cfg=cfg,
                     tracer=Tracer(dream_dir / f"analyze-{path.parent.name}"))


def dream(cfg: HarnessConfig, llm: LLMClient | None = None, batch_size: int = 20, dry_run: bool = False) -> DreamReport:
    runs = Path(cfg.paths.runs)
    store = MemoryStore(cfg.memory.path, "read_write")   # dreaming is the only writer
    state = runs / STATE_FILE
    pending = find_new_transcripts(runs, state)
    before = lint_report(store)
    if dry_run or not pending:
        return DreamReport(0, len(pending), before, before, 0.0, None)

    llm = llm or make_llm(cfg.models.worker, cfg.max_tokens)
    dream_dir = new_run_dir(runs, prefix="dream")
    results: list[tuple[Path, RunResult | None]] = []
    for i in range(0, len(pending), batch_size):
        batch = pending[i:i + batch_size]
        with ThreadPoolExecutor(max_workers=len(batch)) as pool:
            futures = [(p, pool.submit(_analyze, p, store, llm, cfg, dream_dir)) for p in batch]
            results += [(p, f.result()) for p, f in futures]

    mid = lint_report(store)
    task = (f"Phase 2: organize the whole memory store after {len(results)} analyzer runs. "
            f"Today is {date.today().isoformat()}.\n\nLint report:\n{mid.to_text()}")
    organizer = run_agent(task, system=(PROMPTS / "organizer.md").read_text(), memory_context=None,
                          registry=ToolRegistry(memory_tools(store)), spec=TaskSpec(None), validators=[],
                          llm=llm, cfg=cfg, tracer=Tracer(dream_dir / "organize"))

    mark_processed(state, [p for p, r in results if r is not None and r.status == "done"])
    cost = sum(r.cost_usd for _, r in results if r is not None) + organizer.cost_usd
    return DreamReport(len(results), 0, before, lint_report(store), cost, dream_dir)
