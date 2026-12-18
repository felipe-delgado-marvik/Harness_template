from harness.config import HarnessConfig
from harness.llm.base import Turn, text_block
from harness.loop import run_agent
from harness.project import TaskSpec
from harness.tools import ToolRegistry
from harness.tracing import Tracer
from tests.fakes import FakeLLM, reply


def _run(tmp_path, llm, history=None, response_validators=()):
    return run_agent("new question", history=history, system="s", memory_context=None, registry=ToolRegistry([]),
                     spec=TaskSpec(None), validators=[], response_validators=list(response_validators),
                     llm=llm, cfg=HarnessConfig(), tracer=Tracer(tmp_path / "run"))


def test_history_is_prefixed_and_unchanged(tmp_path):
    history = [Turn("user", [text_block("hi")]), Turn("assistant", [text_block("hello")], provider="fake")]
    snapshot = [t.to_dict() for t in history]
    llm = FakeLLM([reply("answer")])
    r = _run(tmp_path, llm, history=history)
    sent = llm.calls[0]["turns"]
    assert sent[:2] == snapshot and sent[2]["blocks"][0]["text"] == "new question"
    assert [t.to_dict() for t in history] == snapshot
    assert r.reply == "answer" and r.status == "done"


def test_response_validator_feedback_then_success(tmp_path):
    v = lambda text: [] if "[source:" in text else ["every claim needs a [source: ...] citation"]
    llm = FakeLLM([reply("uncited"), reply("cited [source: a.md]")])
    r = _run(tmp_path, llm, response_validators=[v])
    fb = llm.calls[1]["turns"][-1]["blocks"][0]["text"]
    assert "<harness_feedback>" in fb and "citation" in fb
    assert r.status == "done" and r.reply == "cited [source: a.md]"


def test_response_validator_exhausted(tmp_path):
    llm = FakeLLM(default=reply("uncited"))
    r = _run(tmp_path, llm, response_validators=[lambda t: ["bad"]])
    assert r.status == "gate_failed"
