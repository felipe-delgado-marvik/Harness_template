from harness.config import HarnessConfig
from harness.loop import run_session
from tests.fakes import FakeLLM, call, reply


def _cfg(tmp_path, access="read_only"):
    cfg = HarnessConfig()
    ws = tmp_path / "workspace" / "sources"
    ws.mkdir(parents=True)
    (ws / "a.md").write_text("fact")
    cfg.paths.workspace, cfg.paths.output, cfg.paths.runs = str(tmp_path / "workspace"), str(tmp_path / "output"), str(tmp_path / "runs")
    cfg.memory.path, cfg.memory.access = str(tmp_path / "mem"), access
    (tmp_path / "mem").mkdir()
    (tmp_path / "mem" / "_index.md").write_text("- [[rules]] how briefs fail")
    return cfg


BRIEF = "## Summary\ns\n\n## Key findings\n- f [source: sources/a.md]\n\n## Open questions\n- q\n\n## Sources\n- a\n"


def test_session_uses_read_only_memory(tmp_path):
    llm = FakeLLM([call(("write_file", {"path": "brief.md", "content": BRIEF})), reply()])
    r = run_session("brief", _cfg(tmp_path), llm=llm)
    assert r.status == "done"
    first = llm.calls[0]
    assert "rules" in first["memory_context"] and "<memory_guidance>" in first["system"]
    assert "memory_view" in first["tools"] and "memory_write" not in first["tools"]
    assert (r.run_dir / "transcript.json").exists()


def test_session_memory_disabled(tmp_path):
    cfg = _cfg(tmp_path)
    cfg.memory.enabled = False
    llm = FakeLLM([call(("write_file", {"path": "brief.md", "content": BRIEF})), reply()])
    run_session("brief", cfg, llm=llm)
    assert llm.calls[0]["memory_context"] is None and "memory_view" not in llm.calls[0]["tools"]
