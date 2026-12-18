"""Data lifecycle: delete everything stored for one principal.

Only per-user locations are touched: a configured path is deleted only if its template
contains {user}. Shared memory and shared run folders are never removed.
"""
from __future__ import annotations

import shutil
from pathlib import Path

from harness.config import HarnessConfig
from harness.principal import Principal, scoped


def forget(cfg: HarnessConfig, principal: Principal, dry_run: bool = True) -> list[Path]:
    """Personal memory (with version history), chat sessions, runs (traces, transcripts, dreaming state),
    and task-mode output."""
    templates = [cfg.memory.path, cfg.sessions.path, cfg.paths.runs, cfg.paths.output]
    targets = [scoped(t, principal) for t in templates if "{user}" in t]
    existing = [p for p in targets if p.exists()]
    if not dry_run:
        for p in existing:
            shutil.rmtree(p)
    return existing
