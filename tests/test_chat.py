import json

from harness.chat import chat_turn
from harness.config import HarnessConfig
from harness.principal import Principal
from tests.fakes import FakeLLM, call, reply

A = Principal("acme", "alice")


def _cfg(tmp_path):
    cfg = HarnessConfig()
    ws = tmp_path / "workspace" / "sources"
    ws.mkdir(parents=True)
    (ws / "a.md").write_text("The pilot ran for six weeks with the Tier-1 team.")
    cfg.paths.workspace, cfg.paths.output = str(tmp_path / "workspace"), str(tmp_path / "output")
    cfg.paths.runs = str(tmp_path / "runs/{org}/{user}")
    cfg.memory.path = str(tmp_path / "mem/{org}/users/{user}")
    cfg.memory.shared_paths = []
    cfg.sessions.path = str(tmp_path / "sessions/{org}/{user}")
    return cfg


def test_chat_persists_and_resumes(tmp_path):
    cfg = _cfg(tmp_path)
    llm = FakeLLM([reply("first answer"), reply("second answer")])
    r1 = chat_turn("first question", cfg, principal=A, llm=llm)
    assert r1.reply == "first answer" and r1.status == "done"
    r2 = chat_turn("second question", cfg, principal=A, session_id=r1.session_id, llm=llm)
    texts = [b.get("text") for t in llm.calls[1]["turns"] for b in t["blocks"]]
    assert texts == ["first question", "first answer", "second question"]
    assert r2.session_id == r1.session_id


def test_chat_uses_chat_prompt_and_no_deliverable_gate(tmp_path):
    cfg = _cfg(tmp_path)
    llm = FakeLLM([reply('It ran "for six weeks with the Tier-1 team" [source: sources/a.md].')])
    r = chat_turn("how long?", cfg, principal=A, llm=llm)
    assert r.status == "done"
    assert "verbatim" in llm.calls[0]["system"]


def test_chat_response_validator_rejects_bad_quote(tmp_path):
    cfg = _cfg(tmp_path)
    llm = FakeLLM([reply('It ran "for ten weeks with the team" [source: sources/a.md].'),
                   reply('It ran "for six weeks with the Tier-1 team" [source: sources/a.md].')])
    r = chat_turn("how long?", cfg, principal=A, llm=llm)
    assert "quote not found" in llm.calls[1]["turns"][-1]["blocks"][0]["text"]
    assert r.status == "done" and "six weeks" in r.reply


def test_run_meta_written(tmp_path):
    cfg = _cfg(tmp_path)
    r = chat_turn("q", cfg, principal=A, llm=FakeLLM([reply("a")]))
    meta = json.loads((r.run_dir / "session.json").read_text())
    assert meta == {"session_id": r.session_id, "principal": "acme/alice", "history_len": 0, "saved": True}
    assert str(r.run_dir).startswith(str(tmp_path / "runs/acme/alice"))
