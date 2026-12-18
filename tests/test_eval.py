import json
import shutil
from pathlib import Path

import pytest

from evals.judge import CriterionVerdict, JudgeVerdict, judge
from evals.run_eval import run_eval
from harness.config import HarnessConfig
from tests.fakes import FakeLLM, call, reply

BRIEF = "## Summary\ns\n\n## Key findings\n- f [source: sources/a.md]\n\n## Open questions\n- q\n\n## Sources\n- a\n"


@pytest.fixture
def evalroot(tmp_path):
    root = tmp_path / "evals"
    (root / "datasets").mkdir(parents=True)
    fx = root / "fixtures" / "t1" / "sources"
    fx.mkdir(parents=True)
    (fx / "a.md").write_text("fact")
    for split in ("dev", "test"):
        (root / "datasets" / f"{split}.jsonl").write_text(json.dumps(
            {"id": "t1", "task": "Write the brief.", "fixture": "t1", "rubric": ["Cites a.md", "Has summary"]}) + "\n")
    cfg = HarnessConfig()
    cfg.memory.path = str(tmp_path / "mem")
    return root, cfg


def _verdict(*passed):
    return JudgeVerdict(criteria=[CriterionVerdict(criterion=f"c{i}", passed=p, evidence="quote" if p else None,
                                                   reasoning="r") for i, p in enumerate(passed)])


def _run(root, cfg, split="dev", **kw):
    llm = FakeLLM([call(("write_file", {"path": "brief.md", "content": BRIEF})), reply()])
    judge_llm = FakeLLM(parsed=[_verdict(True, False)])
    return run_eval(split, cfg, llm=llm, judge_llm=judge_llm, datasets_dir=root / "datasets",
                    fixtures_dir=root / "fixtures", results_root=root / "results", **kw), judge_llm


def test_test_split_locked(evalroot):
    root, cfg = evalroot
    with pytest.raises(PermissionError):
        _run(root, cfg, split="test")
    summary, _ = _run(root, cfg, split="test", unlock_test=True)
    assert summary.n == 1


def test_results_and_summary_written(evalroot):
    root, cfg = evalroot
    summary, judge_llm = _run(root, cfg)
    assert summary.n == 1 and summary.landed_rate == 1.0 and summary.validators_pass_rate == 1.0
    assert summary.judge_mean == pytest.approx(0.5)
    d = summary.results_dir
    row = json.loads((d / "results.jsonl").read_text().splitlines()[0])
    assert row["task_id"] == "t1" and row["status"] == "done" and row["validator_errors"] == []
    assert json.loads((d / "summary.json").read_text())["n"] == 1
    assert (d / "config.snapshot.yaml").exists()
    assert "<deliverable>" in judge_llm.parse_calls[0]["user"]


def test_eval_isolated_workspaces(evalroot):
    root, cfg = evalroot
    summary, _ = _run(root, cfg)
    assert not (root / "fixtures" / "t1" / "brief.md").exists()
    assert (summary.results_dir / "t1" / "output" / "brief.md").exists()
    assert list((root / "fixtures" / "t1").rglob("*")) == [root / "fixtures/t1/sources", root / "fixtures/t1/sources/a.md"]


def test_judge_score_fraction():
    assert _verdict(True, True, False, False).score == 0.5


def test_judge_null_evidence_counts_as_fail():
    v = JudgeVerdict(criteria=[CriterionVerdict(criterion="c", passed=True, evidence=None, reasoning="r")])
    assert v.score == 0.0


def test_judge_uses_parse_with_rubric():
    llm = FakeLLM(parsed=[_verdict(True)])
    v = judge("the text", ["Cites sources"], llm)
    assert v.score == 1.0 and "Cites sources" in llm.parse_calls[0]["user"]
