import pytest

from harness.config import HarnessConfig
from harness.llm.base import Turn, text_block
from harness.principal import Principal
from harness.sessions import FileSessionStore, SessionConflict

A, B = Principal("acme", "alice"), Principal("acme", "bob")


def _store(tmp_path):
    cfg = HarnessConfig()
    cfg.sessions.path = str(tmp_path / "sessions/{org}/{user}")
    return FileSessionStore(cfg)


def test_create_load_save_versions(tmp_path):
    s = _store(tmp_path)
    rec = s.create(A)
    assert rec.version == 0 and rec.turns == []
    rec.turns.append(Turn("user", [text_block("hi")]))
    saved = s.save(rec)
    assert saved.version == 1
    loaded = s.load(A, rec.id)
    assert loaded.version == 1 and loaded.turns[0].blocks[0]["text"] == "hi"
    assert s.list(A) == [rec.id]


def test_conflict_raised(tmp_path):
    s = _store(tmp_path)
    rec = s.create(A)
    first, second = s.load(A, rec.id), s.load(A, rec.id)
    first.turns.append(Turn("user", [text_block("one")]))
    s.save(first)
    second.turns.append(Turn("user", [text_block("two")]))
    with pytest.raises(SessionConflict):
        s.save(second)
    assert s.load(A, rec.id).turns[0].blocks[0]["text"] == "one"


def test_other_principal_cannot_load(tmp_path):
    s = _store(tmp_path)
    rec = s.create(A)
    with pytest.raises(KeyError):
        s.load(B, rec.id)
    assert s.list(B) == []


@pytest.mark.parametrize("bad", ["../x", "abc", "a" * 32 + "/", ""])
def test_bad_session_id_rejected(tmp_path, bad):
    with pytest.raises((KeyError, ValueError)):
        _store(tmp_path).load(A, bad)
