"""Deterministic consolidation rules (Anthropic dreaming cookbook), as code.

The analyzer/organizer prompts tell agents to use these exact formats; the lint
report gives them (and you) a checkable picture of store health.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from memory.store import INDEX, MemoryStore

LINK = re.compile(r"\[\[([^\[\]]+?)\]\]")


@dataclass
class Claim:
    text: str
    source: str
    date: str


def extract_links(text: str) -> set[str]:
    return {m.strip() for m in LINK.findall(text)}


def _slugs(store: MemoryStore) -> dict[str, str]:
    """slug -> file. A file answers to its full path and to its stem (both without .md)."""
    out: dict[str, str] = {}
    for path in store.list():
        full = path[:-3]
        out[full] = path
        out.setdefault(full.rsplit("/", 1)[-1], path)
    return out


def find_broken_links(store: MemoryStore) -> list[tuple[str, str]]:
    slugs = _slugs(store)
    return [(p, link) for p in store.list() for link in sorted(extract_links(store.read(p))) if link not in slugs]


def find_orphans(store: MemoryStore) -> list[str]:
    slugs = _slugs(store)
    linked = {slugs[l] for p in store.list() for l in extract_links(store.read(p)) if l in slugs and slugs[l] != p}
    return [p for p in store.list() if p != INDEX and p not in linked]


def moved_stub(target_slug: str, date: str) -> str:
    return f"MOVED TO [[{target_slug}]] ({date})\n"


def conflict_block(a: Claim, b: Claim) -> str:
    return (f"CONFLICT: sources disagree; do not rely on either until verified.\n"
            f"- {a.text} (source: {a.source}, {a.date})\n"
            f"- {b.text} (source: {b.source}, {b.date})\n")


def superseded_line(old: str, new_source: str, date: str) -> str:
    return f"~~{old}~~ (superseded {date} by {new_source})"


@dataclass
class LintReport:
    file_count: int
    total_bytes: int
    broken_links: list[tuple[str, str]] = field(default_factory=list)
    orphans: list[str] = field(default_factory=list)

    def to_text(self) -> str:
        lines = [f"files: {self.file_count}, bytes: {self.total_bytes}"]
        lines += [f"broken link in {p}: [[{l}]]" for p, l in self.broken_links] or ["broken links: none"]
        lines += [f"orphan (not linked from any file): {p}" for p in self.orphans] or ["orphans: none"]
        return "\n".join(lines)


def lint_report(store: MemoryStore) -> LintReport:
    files = store.list()
    return LintReport(
        file_count=len(files),
        total_bytes=sum(len(store.read(p).encode()) for p in files),
        broken_links=find_broken_links(store),
        orphans=find_orphans(store),
    )
