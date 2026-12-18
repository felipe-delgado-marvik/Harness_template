import json

import pytest

from harness.config import HarnessConfig
from harness.loop import open_memory, run_session
from harness.principal import Principal, for_principal
from harness.tools import ToolRegistry
from memory.store import MemoryStore
from memory.tools import memory_tools
from tests.fakes import FakeLLM, call, reply
from tests.test_session import BRIEF


def _cfg(tmp_path):
    cfg = HarnessConfig()
    ws = tmp_path / "workspace" / "sources"
    ws.mkdir(parents=True)
    (ws / "a.md").write_text("fact")
    cfg.paths.workspace, cfg.paths.output = str(tmp_path / "workspace"), str(tmp_path / "output")
    cfg.paths.runs = str(tmp_path / "runs/{org}/{user}")
    cfg.memory.path = str(tmp_path / "mem/{org}/users/{user}")
    cfg.memory.shared_paths = [str(tmp_path / "mem/{org}/shared")]
    cfg.sessions.path = str(tmp_path / "sessions/{org}/{user}")
    for user, note in (("alice", "alice prefers short answers"), ("bob", "bob drafts in Spanish")):
        MemoryStore(tmp_path / f"mem/acme/users/{user}", "read_write").write("_index.md", note)
    MemoryStore(tmp_path / "mem/acme/shared", "read_write").write("_index.md", "firm style guide")
    return cfg


def test_for_principal_resolves_all_templates(tmp_path):
    cfg = for_principal(_cfg(tmp_path), Principal("acme", "alice"))
    assert cfg.memory.path.endswith("mem/acme/users/alice") and cfg.paths.runs.endswith("runs/acme/alice")
    assert cfg.sessions.path.endswith("sessions/acme/alice") and cfg.memory.shared_paths[0].endswith("mem/acme/shared")


def test_shared_stores_always_read_only(tmp_path):
    cfg = for_principal(_cfg(tmp_path), Principal("acme", "alice"))
    stores = open_memory(cfg, "read_write")
    assert stores["personal"].access == "read_write" and stores["shared:shared"].access == "read_only"


def test_scoped_view_and_search(tmp_path):
    stores = open_memory(for_principal(_cfg(tmp_path), Principal("acme", "alice")), "read_only")
    reg = ToolRegistry(memory_tools(stores))
    assert "firm style guide" in reg.execute("memory_view", {"scope": "shared:shared", "path": "_index.md"}).content
    assert "alice prefers" in reg.execute("memory_view", {"scope": "personal", "path": "_index.md"}).content
    assert reg.execute("memory_view", {"scope": "nope", "path": None}).is_error
    hits = reg.execute("memory_search", {"query": "style"}).content
    assert hits.startswith("shared:shared/_index.md:1")
    assert "memory_write" not in reg.names


def test_single_store_tools_have_no_scope(tmp_path):
    reg = ToolRegistry(memory_tools(MemoryStore(tmp_path / "m", "read_write")))
    schema = {s["name"]: s for s in reg.schemas()}["memory_view"]["input_schema"]
    assert "scope" not in schema["properties"]


def test_write_filter_applied(tmp_path):
    s = MemoryStore(tmp_path / "m", "read_write", write_filter=lambda t: t.replace("555-1234", "[phone]"))
    s.write("a.md", "call 555-1234")
    s.append("a.md", "or 555-1234")
    assert "555-1234" not in s.read("a.md") and s.read("a.md").count("[phone]") == 2


def test_sessions_see_only_own_memory_and_runs(tmp_path):
    cfg = _cfg(tmp_path)
    seen = {}
    for user in ("alice", "bob"):
        llm = FakeLLM([call(("write_file", {"path": "brief.md", "content": BRIEF})), reply()])
        r = run_session("brief", cfg, llm=llm, principal=Principal("acme", user))
        seen[user] = llm.calls[0]["memory_context"]
        assert str(r.run_dir).startswith(str(tmp_path / "runs/acme" / user))
    assert "alice prefers" in seen["alice"] and "bob drafts" not in seen["alice"]
    assert "bob drafts" in seen["bob"] and "alice prefers" not in seen["bob"]
    assert 'scope="shared:shared"' in seen["alice"] and "firm style guide" in seen["bob"]


def test_read_only_store_does_not_create_dirs(tmp_path):
    s = MemoryStore(tmp_path / "nope", "read_only")
    assert not (tmp_path / "nope").exists()
    assert s.list() == [] and s.index() == "" and s.search("x") == []
