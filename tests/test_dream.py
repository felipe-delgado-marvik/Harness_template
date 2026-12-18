import json

from dreaming.run import dream
from harness.config import HarnessConfig
from tests.fakes import FakeLLM, reply
from tests.test_transcripts import TURNS, _run


def _cfg(tmp_path):
    cfg = HarnessConfig()
    cfg.paths.runs = str(tmp_path / "runs")
    cfg.memory.path = str(tmp_path / "mem")
    for n in ("run-a", "run-b"):
        _run(tmp_path / "runs", n, TURNS)
    return cfg


class PerRunFake(FakeLLM):
    """Analyzer for run-b refuses; everything else succeeds."""

    def create(self, *, system, turns, tools, memory_context=None):
        super().create(system=system, turns=turns, tools=tools, memory_context=memory_context)
        return reply("no", stop="refusal") if "run-b" in turns[0].blocks[0]["text"] else reply()


def test_dream_phase1_then_phase2(tmp_path):
    llm = FakeLLM(default=reply())
    report = dream(_cfg(tmp_path), llm=llm)
    assert report.analyzed == 2 and len(llm.calls) == 3
    assert "read_transcript" not in llm.calls[-1]["tools"]          # organizer last
    assert "Lint report" in llm.calls[-1]["turns"][0]["blocks"][0]["text"]
    assert (report.run_dir).name.startswith("dream-")


def test_dream_tools_exclude_project_and_shell(tmp_path):
    llm = FakeLLM(default=reply())
    dream(_cfg(tmp_path), llm=llm)
    allowed = {"read_transcript", "memory_view", "memory_search", "memory_write", "memory_append"}
    for c in llm.calls:
        assert set(c["tools"]) <= allowed
    assert "untrusted" in llm.calls[0]["system"].lower()


def test_only_done_transcripts_marked(tmp_path):
    cfg = _cfg(tmp_path)
    dream(cfg, llm=PerRunFake(default=reply()))
    state = json.loads((tmp_path / "runs" / ".dreaming_state.json").read_text())
    assert state["processed"] == ["run-a"]


def test_dry_run_calls_no_llm(tmp_path):
    llm = FakeLLM()
    report = dream(_cfg(tmp_path), llm=llm, dry_run=True)
    assert llm.calls == [] and report.pending == 2 and report.analyzed == 0


def test_dream_writes_to_store_even_if_sessions_read_only(tmp_path):
    from tests.fakes import call
    cfg = _cfg(tmp_path)
    assert cfg.memory.access == "read_only"

    class Writer(FakeLLM):
        def create(self, *, system, turns, tools, memory_context=None):
            super().create(system=system, turns=turns, tools=tools, memory_context=memory_context)
            if any(t.name == "memory_append" for t in tools) and len(turns) == 1 and "run-a" in turns[0].blocks[0]["text"]:
                return call(("memory_append", {"path": "rules/briefs.md", "text": "- learned"}))
            return reply()

    dream(cfg, llm=Writer(default=reply()))
    assert "learned" in (tmp_path / "mem" / "rules" / "briefs.md").read_text()
