"""Deterministic gates run before a run may finish.

landing_gate: the single biggest win in Niklaus (2026) — correct work saved under the
wrong name or folder scores zero, so the harness puts it where the grader looks.
validation_gate: semantic checks; failures go back to the model as a numbered list of
specific errors (a retry without the specific error tends to repeat the mistake).
"""
from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

Validator = Callable[[Path], list[str]]


@dataclass
class GateResult:
    ok: bool
    message: str = ""
    actions: list[str] = field(default_factory=list)


MTIME_SLACK = 2.0  # seconds; tolerates coarse filesystem timestamps


def landing_gate(expected: Path, search_roots: list[Path], since: float | None = None) -> GateResult:
    """`since` (run start time) rejects files left over from earlier runs."""
    expected = Path(expected)

    def fresh(p: Path) -> bool:
        return since is None or p.stat().st_mtime >= since - MTIME_SLACK

    if expected.exists():
        if expected.stat().st_size == 0:
            return GateResult(False, f"The deliverable at {expected} is empty. Write the full content to that exact path.")
        if fresh(expected):
            return GateResult(True)
        return GateResult(False, f"{expected} exists but was not written during this run (it is left over from an "
                                 "earlier run). Write this run's deliverable to that exact path.")
    candidates = sorted({
        p.resolve() for root in search_roots if Path(root).exists()
        for p in Path(root).rglob(f"*{expected.suffix}") if p.is_file() and p.stat().st_size > 0 and fresh(p)
    })
    if len(candidates) == 1:
        expected.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(candidates[0], expected)
        return GateResult(True, actions=[f"landed {candidates[0]} -> {expected}"])
    msg = f"The deliverable must be written to exactly {expected}, and that file does not exist."
    if candidates:
        listed = "\n".join(f"- {c}" for c in candidates[:10])
        msg += f"\nFound these {expected.suffix} files instead; write the final version to the exact path:\n{listed}"
    return GateResult(False, msg)


def validation_gate(path: Path, validators: list[Validator]) -> GateResult:
    errors: list[str] = []
    for v in validators:
        try:
            errors.extend(v(path))
        except Exception as e:  # noqa: BLE001
            errors.append(f"validator {getattr(v, '__name__', v)} crashed: {type(e).__name__}: {e}")
    if not errors:
        return GateResult(True)
    listed = "\n".join(f"{i}. {e}" for i, e in enumerate(errors, 1))
    return GateResult(False, f"The deliverable at {path} fails these checks. Fix every item:\n{listed}")
