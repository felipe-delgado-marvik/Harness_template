import json
from pathlib import Path

from pydantic import BaseModel

from harness.config import HarnessConfig
from harness.loop import run_agent
from harness.project import TaskSpec
from harness.tools import Tool, ToolRegistry
from harness.tracing import Tracer
from tests.fakes import FakeLLM, call, reply


class WriteIn(BaseModel):
    content: str


class Noop(BaseModel):
    x: int


def _setup(tmp_path, script, validators=(), **cfg_kw):
    out = tmp_path / "output"
    out.mkdir()
    target = out / "brief.md"

    def write(i):
        target.write_text(i.content)
        return "written"

    registry = ToolRegistry([Tool("write", "Write the brief.", WriteIn, write),
                             Tool("noop", "Does nothing.", Noop, lambda i: "same")])
    cfg = HarnessConfig(**cfg_kw)
    llm = FakeLLM(script)
    tracer = Tracer(tmp_path / "run")
    result = run_agent("Write a brief.", system="sys", memory_context=None, registry=registry,
                       spec=TaskSpec(target, [out]), validators=list(validators), llm=llm, cfg=cfg, tracer=tracer)
    return result, llm, tracer


def test_done_when_deliverable_written(tmp_path):
    r, llm, _ = _setup(tmp_path, [call(("write", {"content": "hello"})), reply()])
    assert r.status == "done" and r.deliverable.read_text() == "hello" and r.turns == 2
    assert r.cost_usd == 0.0 and r.usage.input_tokens == 200


def test_tool_results_single_user_message(tmp_path):
    r, llm, _ = _setup(tmp_path, [call(("noop", {"x": 1}), ("write", {"content": "a"})), reply()])
    last = llm.calls[1]["turns"][-1]
    assert last["role"] == "user" and [b["type"] for b in last["blocks"]] == ["tool_result", "tool_result"]


def test_tool_error_is_reported_not_raised(tmp_path):
    r, llm, _ = _setup(tmp_path, [call(("write", {"wrong": 1})), call(("write", {"content": "a"})), reply()])
    first_result = llm.calls[1]["turns"][-1]["blocks"][0]
    assert first_result["is_error"] and r.status == "done"


def test_gate_feedback_then_success(tmp_path):
    r, llm, _ = _setup(tmp_path, [reply("I am done"), call(("write", {"content": "a"})), reply()])
    feedback = llm.calls[1]["turns"][-1]["blocks"][0]["text"]
    assert "<harness_feedback>" in feedback and "brief.md" in feedback
    assert r.status == "done"


def test_validation_feedback_lists_errors(tmp_path):
    validators = [lambda p: [] if "## Sources" in p.read_text() else ["missing section '## Sources'"]]
    script = [call(("write", {"content": "x"})), reply(), call(("write", {"content": "## Sources"})), reply()]
    r, llm, _ = _setup(tmp_path, script, validators)
    assert "missing section '## Sources'" in llm.calls[2]["turns"][-1]["blocks"][0]["text"]
    assert r.status == "done"


def test_gate_failed_after_max_rounds(tmp_path):
    r, llm, _ = _setup(tmp_path, [reply(), reply(), reply()])
    feedbacks = [t for t in llm.calls[-1]["turns"] if t["role"] == "user" and "<harness_feedback>" in json.dumps(t)]
    assert r.status == "gate_failed" and len(feedbacks) == 2


def test_loop_detected(tmp_path):
    script = [call(("noop", {"x": 1})) for _ in range(6)]
    r, llm, _ = _setup(tmp_path, script, loop_repeat_limit=3)
    assert r.status == "loop_detected"
    third = llm.calls[3]["turns"][-1]["blocks"][0]
    assert third["is_error"] and "identical call" in third["content"]


def test_refusal_stops(tmp_path):
    r, _, _ = _setup(tmp_path, [reply("no", stop="refusal")])
    assert r.status == "refusal"


def test_max_tokens_asks_to_continue(tmp_path):
    r, llm, _ = _setup(tmp_path, [reply("par", stop="max_tokens"), call(("write", {"content": "a"})), reply()])
    assert llm.calls[1]["turns"][-1]["blocks"][0]["text"].startswith("Continue")
    assert r.status == "done"


def test_max_turns(tmp_path):
    script = [call(("noop", {"x": i})) for i in range(5)]
    r, _, _ = _setup(tmp_path, script, max_turns=5)
    assert r.status == "max_turns" and r.turns == 5


def test_history_append_only(tmp_path):
    script = [call(("noop", {"x": 1})), reply(), call(("write", {"content": "a"})), reply()]
    r, llm, _ = _setup(tmp_path, script)
    final = llm.calls[-1]["turns"]
    for c in llm.calls:
        assert final[: len(c["turns"])] == c["turns"]


def test_long_tool_output_clipped(tmp_path):
    big = "y" * 50
    out = tmp_path / "output"
    out.mkdir()
    registry = ToolRegistry([Tool("big", "Big.", Noop, lambda i: big)])
    llm = FakeLLM([call(("big", {"x": 1})), reply()])
    run_agent("t", system="s", memory_context=None, registry=registry, spec=TaskSpec(None), validators=[],
              llm=llm, cfg=HarnessConfig(tool_result_max_chars=10), tracer=Tracer(tmp_path / "run"))
    content = llm.calls[1]["turns"][-1]["blocks"][0]["content"]
    assert "truncated 40 chars" in content and (tmp_path / "run" / "tool_outputs").exists()


def test_transcript_and_result_saved(tmp_path):
    r, _, tracer = _setup(tmp_path, [call(("write", {"content": "a"})), reply()])
    transcript = json.loads((tracer.run_dir / "transcript.json").read_text())
    result = json.loads((tracer.run_dir / "result.json").read_text())
    assert transcript[0]["role"] == "user" and result["status"] == "done"
    kinds = [json.loads(l)["kind"] for l in (tracer.run_dir / "trace.jsonl").read_text().splitlines()]
    assert "model_response" in kinds and "tool_call" in kinds and "gate" in kinds
