import threading

import pytest

from memory.store import MemoryStore
from memory.tools import memory_tools


@pytest.fixture
def rw(tmp_path):
    return MemoryStore(tmp_path / "mem", "read_write")


def test_read_only_rejects_write(tmp_path):
    ro = MemoryStore(tmp_path / "mem", "read_only")
    with pytest.raises(PermissionError):
        ro.write("a.md", "x")
    with pytest.raises(PermissionError):
        ro.append("a.md", "x")


def test_write_read_list(rw):
    rw.write("topics/a.md", "hello")
    assert rw.read("topics/a.md") == "hello"
    assert rw.list() == ["topics/a.md"]


def test_path_traversal_rejected(rw):
    for bad in ("../x.md", "/abs.md", "a/../../x.md"):
        with pytest.raises(ValueError):
            rw.write(bad, "x")


def test_non_md_rejected(rw):
    with pytest.raises(ValueError):
        rw.write("a.txt", "x")


def test_size_limit(rw):
    with pytest.raises(ValueError):
        rw.write("big.md", "x" * 100_001)


def test_write_creates_version_snapshot(rw):
    rw.write("a.md", "v1")
    rw.write("a.md", "v2")
    versions = list((rw.root / ".versions" / "a.md").iterdir())
    assert len(versions) == 1 and versions[0].read_text() == "v1"
    assert ".versions" not in "".join(rw.list())


def test_concurrent_appends_not_lost(rw):
    threads = [threading.Thread(target=rw.append, args=("log.md", f"line {i}")) for i in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    lines = rw.read("log.md").splitlines()
    assert sorted(lines) == sorted(f"line {i}" for i in range(20))


def test_search_finds_line(rw):
    rw.write("a.md", "alpha\nBeta rule\n")
    assert rw.search("beta") == [("a.md", 2, "Beta rule")]


def test_index_empty_when_missing(rw):
    assert rw.index() == ""
    rw.write("_index.md", "- [[a]]")
    assert rw.index() == "- [[a]]"


def test_read_missing_is_clear_error(rw):
    with pytest.raises(FileNotFoundError):
        rw.read("nope.md")


def test_tools_read_only_has_no_write_tools(tmp_path):
    names = {t.name for t in memory_tools(MemoryStore(tmp_path / "m", "read_only"))}
    assert names == {"memory_view", "memory_search"}
    names_rw = {t.name for t in memory_tools(MemoryStore(tmp_path / "m", "read_write"))}
    assert names_rw == {"memory_view", "memory_search", "memory_write", "memory_append"}


def test_memory_view_listing_and_file(rw):
    rw.write("a.md", "content")
    view = {t.name: t for t in memory_tools(rw)}["memory_view"]
    assert "a.md" in view.fn(view.input_model(path=None))
    assert view.fn(view.input_model(path="a.md")).startswith("content\n\n[sha256: ")
