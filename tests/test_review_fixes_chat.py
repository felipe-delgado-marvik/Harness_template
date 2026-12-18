"""Regression tests for the final review of the chat/multi-user branch."""
import json
import os
import time

import pytest

from harness.chat import chat_turn
from harness.config import HarnessConfig
from harness.lifecycle import forget
from harness.principal import Principal, discover_principals
from harness.sessions import FileSessionStore
from tests.fakes import FakeLLM, reply
from tests.test_chat import _cfg as chat_cfg
from tests.test_dream_principals import T1, T2, _cfg as dream_cfg

A, B = Principal("acme", "alice"), Principal("acme", "bob")


# 1 (critical): the redactor must keep run ids and dates, which every memory cites
def test_redact_keeps_run_ids_and_dates():
    from project.redact import redact
    text = "(source: chat-20261218-153000-ab12, 2026-12-18) call +54 11 4567-8900"
    assert redact(text) == "(source: chat-20261218-153000-ab12, 2026-12-18) call [phone]"


# 2: task-mode output is per user and forgotten with the user
def test_output_is_per_user_and_forgotten(tmp_path):
    assert HarnessConfig().paths.output == "output/{org}/{user}"
    cfg = HarnessConfig()
    cfg.paths.output = str(tmp_path / "out/{org}/{user}")
    (tmp_path / "out/acme/alice").mkdir(parents=True)
    (tmp_path / "out/acme/bob").mkdir(parents=True)
    forget(cfg, A, dry_run=False)
    assert not (tmp_path / "out/acme/alice").exists() and (tmp_path / "out/acme/bob").exists()


# 3: an unverified chat reply is never shown as an answer
def test_failed_gate_reply_not_returned(tmp_path):
    cfg = chat_cfg(tmp_path)
    bad = 'It ran "for ten weeks with the whole team" [source: sources/a.md].'
    r = chat_turn("q", cfg, principal=A, llm=FakeLLM(default=reply(bad)))
    assert r.status == "gate_failed" and bad not in r.reply and r.verified is False
    assert "couldn't" in r.reply.lower()


def test_verified_reply_flag(tmp_path):
    r = chat_turn("q", chat_cfg(tmp_path), principal=A, llm=FakeLLM([reply("plain answer")]))
    assert r.verified is True and r.reply == "plain answer"


# 4: sessions are bound to their principal; shared templates are rejected when runs are per user
def test_session_principal_checked_even_with_shared_path(tmp_path):
    cfg = HarnessConfig()
    cfg.sessions.path = str(tmp_path / "sessions")  # no {user}
    s = FileSessionStore(cfg)
    rec = s.create(A)
    with pytest.raises(KeyError):
        s.load(B, rec.id)


@pytest.mark.parametrize("field", ["memory", "sessions", "output"])
def test_config_rejects_unscoped_user_paths(field):
    data = {"paths": {"runs": "runs/{org}/{user}"}}
    if field == "memory":
        data["memory"] = {"path": "memory_store"}
    elif field == "sessions":
        data["sessions"] = {"path": "sessions"}
    else:
        data["paths"]["output"] = "output"
    with pytest.raises(ValueError, match="{user}"):
        HarnessConfig(**data)


# 5: dreaming analyzes the newest *saved* transcript of a session
def _run(tmp_path, name, turns, history_len, saved, mtime):
    d = tmp_path / "runs/acme/alice" / name
    d.mkdir(parents=True)
    (d / "transcript.json").write_text(json.dumps(turns))
    (d / "session.json").write_text(json.dumps(
        {"session_id": "a" * 32, "principal": "acme/alice", "history_len": history_len, "saved": saved}))
    os.utime(d / "transcript.json", (mtime, mtime))


def test_dream_skips_unsaved_and_orders_by_history(tmp_path):
    from dreaming.run import dream
    cfg = dream_cfg(tmp_path)
    now = time.time()
    _run(tmp_path, "chat-20261218-000001-aaaa", T2, 2, True, now)        # saved, longer history
    _run(tmp_path, "chat-20261218-000001-ffff", T1 + T1 + T1, 0, False, now)  # lost a conflict; sorts last by name
    llm = FakeLLM(default=reply())
    dream(cfg, llm=llm)
    first = [c for c in llm.calls if "read_transcript" in c["tools"]][0]["turns"][0]["blocks"][0]["text"]
    assert "aaaa" in first and "ffff" not in first
    state = json.loads((tmp_path / "runs/acme/alice/.dreaming_state.json").read_text())
    assert state["analyzed_turns"]["a" * 32] == len(T2)


def test_chat_marks_session_saved(tmp_path):
    r = chat_turn("q", chat_cfg(tmp_path), principal=A, llm=FakeLLM([reply("a")]))
    assert json.loads((r.run_dir / "session.json").read_text())["saved"] is True


# 6: legacy flat run folders are not principals; --org filters
def test_discover_skips_run_folders(tmp_path):
    (tmp_path / "runs/run-20261218-000000-abcd/tool_outputs").mkdir(parents=True)
    (tmp_path / "runs/dream-20261218-000000-abcd/organize").mkdir(parents=True)
    (tmp_path / "runs/acme/alice").mkdir(parents=True)
    assert discover_principals(str(tmp_path / "runs/{org}/{user}")) == [A]


def test_dream_org_filter(tmp_path):
    from dreaming.run import dream
    from tests.test_dream_principals import _chat_run
    cfg = dream_cfg(tmp_path)
    _chat_run(tmp_path, "alice", "chat-1", T1)
    (tmp_path / "runs/beta/carol/chat-2").mkdir(parents=True)
    report = dream(cfg, llm=FakeLLM(default=reply()), org="acme", dry_run=True)
    assert list(report.per_principal) == ["acme/alice"]


# 7: ids with a trailing newline are rejected
def test_trailing_newline_rejected():
    with pytest.raises(ValueError):
        Principal("acme", "alice\n")
