import json

from dreaming.run import dream
from dreaming.transcripts import render_transcript
from harness.config import HarnessConfig
from memory.store import MemoryStore
from tests.fakes import FakeLLM, call, reply

T1 = [{"role": "user", "blocks": [{"type": "text", "text": "q1"}]},
      {"role": "assistant", "blocks": [{"type": "text", "text": "a1"}]}]
T2 = T1 + [{"role": "user", "blocks": [{"type": "text", "text": "q2"}]},
           {"role": "assistant", "blocks": [{"type": "text", "text": "a2"}]}]


def _cfg(tmp_path):
    cfg = HarnessConfig()
    cfg.paths.runs = str(tmp_path / "runs/{org}/{user}")
    cfg.memory.path = str(tmp_path / "mem/{org}/users/{user}")
    cfg.memory.shared_paths = [str(tmp_path / "mem/{org}/shared")]
    cfg.paths.workspace = str(tmp_path / "ws")
    return cfg


def _chat_run(tmp_path, user, name, turns, session="a" * 32):
    d = tmp_path / "runs" / "acme" / user / name
    d.mkdir(parents=True)
    (d / "transcript.json").write_text(json.dumps(turns))
    (d / "session.json").write_text(json.dumps({"session_id": session, "principal": f"acme/{user}", "history_len": 0}))


class Writer(FakeLLM):
    """Each analyzer appends the user's name it saw in its task to rules/lessons.md."""

    def create(self, *, system, turns, tools, memory_context=None):
        super().create(system=system, turns=turns, tools=tools, memory_context=memory_context)
        first = turns[0].blocks[0]["text"]
        if len(turns) == 1 and "transcript" in first and any(t.name == "memory_append" for t in tools):
            return call(("memory_append", {"path": "rules/lessons.md", "text": f"lesson from {first.split()[3]} mail x@y.com"}))
        return reply()


def test_writes_only_to_own_store_and_never_shared(tmp_path):
    cfg = _cfg(tmp_path)
    _chat_run(tmp_path, "alice", "chat-1", T1)
    _chat_run(tmp_path, "bob", "chat-2", T1, session="b" * 32)
    report = dream(cfg, llm=Writer(default=reply()))
    assert report.analyzed == 2
    alice = (tmp_path / "mem/acme/users/alice/rules/lessons.md").read_text()
    bob = (tmp_path / "mem/acme/users/bob/rules/lessons.md").read_text()
    assert "chat-1" in alice and "chat-2" not in alice and "chat-2" in bob
    assert not (tmp_path / "mem/acme/shared").exists()


def test_redaction_applied(tmp_path, monkeypatch):
    import project
    real = project.get_project

    def with_redact(cfg):
        p = real(cfg)
        p.redact = lambda t: t.replace("x@y.com", "[email]")
        return p

    monkeypatch.setattr(project, "get_project", with_redact)
    cfg = _cfg(tmp_path)
    _chat_run(tmp_path, "alice", "chat-1", T1)
    dream(cfg, llm=Writer(default=reply()))
    text = (tmp_path / "mem/acme/users/alice/rules/lessons.md").read_text()
    assert "x@y.com" not in text and "[email]" in text


def test_one_analyzer_per_session_and_earlier_turns_marked(tmp_path):
    cfg = _cfg(tmp_path)
    _chat_run(tmp_path, "alice", "chat-20261218-000001-aaaa", T1)
    _chat_run(tmp_path, "alice", "chat-20261218-000002-bbbb", T2)
    llm = FakeLLM(default=reply())
    report = dream(cfg, llm=llm)
    analyzer_calls = [c for c in llm.calls if "read_transcript" in c["tools"]]
    assert report.analyzed == 1 and len(analyzer_calls) == 1
    assert "000002" in analyzer_calls[0]["turns"][0]["blocks"][0]["text"]
    # next session turn: only turns after the 4 already analyzed are new
    T3 = T2 + [{"role": "user", "blocks": [{"type": "text", "text": "q3"}]}]
    _chat_run(tmp_path, "alice", "chat-20261218-000003-cccc", T3)
    llm2 = FakeLLM(default=reply())
    dream(cfg, llm=llm2)
    state = json.loads((tmp_path / "runs/acme/alice/.dreaming_state.json").read_text())
    assert state["analyzed_turns"]["a" * 32] == 5


def test_render_marks_already_analyzed(tmp_path):
    _chat_run(tmp_path, "alice", "chat-1", T2)
    text = render_transcript(tmp_path / "runs/acme/alice/chat-1/transcript.json", start_turn=2)
    assert "already analyzed" in text and text.index("q1") < text.index("already analyzed") < text.index("q2") or \
        text.index("already analyzed") < text.index("q1") < text.index("new turns") < text.index("q2")


def test_policy_in_analyzer_prompt(tmp_path, monkeypatch):
    import project
    real = project.get_project

    def with_policy(cfg):
        p = real(cfg)
        p.memory_policy = "NEVER store client names."
        return p

    monkeypatch.setattr(project, "get_project", with_policy)
    cfg = _cfg(tmp_path)
    _chat_run(tmp_path, "alice", "chat-1", T1)
    llm = FakeLLM(default=reply())
    dream(cfg, llm=llm)
    assert "<memory_policy>" in llm.calls[0]["system"] and "NEVER store client names." in llm.calls[0]["system"]


def test_default_policy_when_project_has_none(tmp_path):
    cfg = _cfg(tmp_path)
    _chat_run(tmp_path, "alice", "chat-1", T1)
    llm = FakeLLM(default=reply())
    dream(cfg, llm=llm)
    assert "<memory_policy>" in llm.calls[0]["system"]
