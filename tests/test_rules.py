from dreaming.rules import (Claim, conflict_block, extract_links, find_broken_links, find_orphans, lint_report,
                            moved_stub, superseded_line)
from memory.store import MemoryStore


def _store(tmp_path, files):
    s = MemoryStore(tmp_path / "m", "read_write")
    for p, c in files.items():
        s.write(p, c)
    return s


def test_extract_links():
    assert extract_links("see [[a]] and [[rules/b]], not [c]") == {"a", "rules/b"}


def test_broken_links(tmp_path):
    s = _store(tmp_path, {"a.md": "[[b]] [[missing]]", "rules/b.md": "x"})
    assert find_broken_links(s) == [("a.md", "missing")]


def test_orphans_exclude_index(tmp_path):
    s = _store(tmp_path, {"_index.md": "[[a]]", "a.md": "x", "lonely.md": "y"})
    assert find_orphans(s) == ["lonely.md"]


def test_moved_stub_format():
    assert moved_stub("rules/escalation", "2026-12-18") == "MOVED TO [[rules/escalation]] (2026-12-18)\n"


def test_conflict_block_contains_both_sources_and_dates():
    text = conflict_block(Claim("error rate 3%", "run-a", "2026-12-01"), Claim("error rate 7%", "run-b", "2026-12-10"))
    assert text.startswith("CONFLICT:")
    for part in ("error rate 3%", "run-a", "2026-12-01", "error rate 7%", "run-b", "2026-12-10"):
        assert part in text


def test_superseded_line():
    assert superseded_line("Center is west of Mt. Moon", "run-c", "2026-12-18") == \
        "~~Center is west of Mt. Moon~~ (superseded 2026-12-18 by run-c)"


def test_lint_report(tmp_path):
    s = _store(tmp_path, {"_index.md": "[[a]]", "a.md": "[[ghost]]"})
    r = lint_report(s)
    assert r.file_count == 2 and r.broken_links == [("a.md", "ghost")] and r.orphans == []
    assert "ghost" in r.to_text()
