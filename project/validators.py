"""Deterministic checks on the deliverable. Each returns specific, fixable errors."""
from __future__ import annotations

import re
from pathlib import Path

from harness.gates import Validator
from project.tools import safe_path

SECTIONS = ["## Summary", "## Key findings", "## Open questions", "## Sources"]
CITATION = re.compile(r"\[source:\s*([^\]]+?)\s*\]\s*$")


def required_sections(path: Path) -> list[str]:
    lines = [l.strip() for l in Path(path).read_text().splitlines()]
    errors, last = [], -1
    for heading in SECTIONS:
        if heading not in lines:
            errors.append(f"missing section heading '{heading}' (exact text, on its own line)")
            continue
        idx = lines.index(heading)
        if idx < last:
            errors.append(f"section '{heading}' is out of order; required order: {', '.join(SECTIONS)}")
        last = max(last, idx)
    return errors


def _section(text: str, heading: str) -> list[str]:
    out, inside = [], False
    for line in text.splitlines():
        if line.strip().startswith("## "):
            inside = line.strip() == heading
            continue
        if inside:
            out.append(line)
    return out


def findings_cited(workspace: Path) -> Validator:
    def findings_cited(path: Path) -> list[str]:
        bullets = [l.strip() for l in _section(Path(path).read_text(), "## Key findings") if l.strip().startswith("- ")]
        if not bullets:
            return ["'## Key findings' has no bullet points ('- ...')"]
        errors = []
        for b in bullets:
            m = CITATION.search(b)
            if not m:
                errors.append(f"finding has no citation at the end, add '[source: <workspace path>]': {b[:80]}")
                continue
            try:
                exists = safe_path(workspace, m.group(1)).is_file()
            except ValueError:
                exists = False
            if not exists:
                errors.append(f"citation points to a file that is not in the workspace: {m.group(1)}")
        return errors
    return findings_cited


def make_validators(workspace: Path) -> list[Validator]:
    return [required_sections, findings_cited(workspace)]
