"""Persistent chat sessions, scoped per principal.

The interface is tiny on purpose: swap FileSessionStore for SQLite/Postgres by
implementing SessionStore. Saves use optimistic concurrency (a version number):
two requests on the same session cannot silently overwrite each other.
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import tempfile
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

from harness.config import HarnessConfig
from harness.llm.base import Turn
from harness.principal import Principal, scoped

SESSION_ID = re.compile(r"^[0-9a-f]{32}$")


class SessionConflict(Exception):
    """The session was saved by someone else since it was loaded."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class SessionRecord:
    id: str
    principal: Principal
    turns: list[Turn] = field(default_factory=list)
    version: int = 0
    created: str = field(default_factory=_now)
    updated: str = field(default_factory=_now)

    def to_dict(self) -> dict:
        return {"id": self.id, "principal": {"org": self.principal.org, "user": self.principal.user},
                "turns": [t.to_dict() for t in self.turns], "version": self.version,
                "created": self.created, "updated": self.updated}

    @classmethod
    def from_dict(cls, d: dict) -> "SessionRecord":
        return cls(id=d["id"], principal=Principal(**d["principal"]), turns=[Turn(**t) for t in d["turns"]],
                   version=d["version"], created=d["created"], updated=d["updated"])


class SessionStore(Protocol):
    def create(self, principal: Principal) -> SessionRecord: ...
    def load(self, principal: Principal, session_id: str) -> SessionRecord: ...
    def save(self, record: SessionRecord) -> SessionRecord: ...
    def list(self, principal: Principal) -> list[str]: ...


class FileSessionStore:
    """One JSON file per session at <sessions.path>/<id>.json."""

    def __init__(self, cfg: HarnessConfig):
        self.template = cfg.sessions.path

    def _path(self, principal: Principal, session_id: str) -> Path:
        if not isinstance(session_id, str) or not SESSION_ID.match(session_id):
            raise KeyError(f"No session {session_id!r}")
        return scoped(self.template, principal) / f"{session_id}.json"

    def _write(self, path: Path, record: SessionRecord) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        with os.fdopen(fd, "w") as f:
            json.dump(record.to_dict(), f)
        os.replace(tmp, path)

    def create(self, principal: Principal) -> SessionRecord:
        record = SessionRecord(id=uuid.uuid4().hex, principal=principal)
        self._write(self._path(principal, record.id), record)
        return record

    def load(self, principal: Principal, session_id: str) -> SessionRecord:
        path = self._path(principal, session_id)
        if not path.is_file():
            raise KeyError(f"No session {session_id!r} for {principal}")
        record = SessionRecord.from_dict(json.loads(path.read_text()))
        if record.principal != principal:  # also guards configs whose session path is shared
            raise KeyError(f"No session {session_id!r} for {principal}")
        return record

    def save(self, record: SessionRecord) -> SessionRecord:
        path = self._path(record.principal, record.id)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path.with_suffix(".lock"), "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                stored = json.loads(path.read_text())["version"] if path.is_file() else 0
                if stored != record.version:
                    raise SessionConflict(f"Session {record.id} changed since it was loaded "
                                          f"(version {record.version}, stored {stored}). Reload and retry.")
                record.version += 1
                record.updated = _now()
                self._write(path, record)
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)
        return record

    def list(self, principal: Principal) -> list[str]:
        d = scoped(self.template, principal)
        return sorted(p.stem for p in d.glob("*.json") if SESSION_ID.match(p.stem)) if d.is_dir() else []
