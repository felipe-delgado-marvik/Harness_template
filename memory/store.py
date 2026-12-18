"""File-based memory store, modelled on Managed Agents memory stores.

- path-addressed markdown files, small and linked with [[slug]], plus _index.md
- read_only by default for regular sessions (untrusted input cannot rewrite memory)
- every overwrite keeps the previous version under .versions/ (no silent loss)
- writes are locked, atomic and read back, so concurrent dreaming agents do not
  overwrite each other (the cookbook's concurrent-writer rules, enforced in code)
"""
from __future__ import annotations

import fcntl
import os
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Protocol

MAX_BYTES = 100_000          # Managed Agents limit per memory (~25k tokens)
INDEX = "_index.md"
HIDDEN = (".versions", ".locks")


class MemoryBackend(Protocol):
    """Swap in another backend (e.g. Managed Agents memory stores) by implementing this."""

    def list(self) -> list[str]: ...
    def read(self, path: str) -> str: ...
    def write(self, path: str, content: str) -> None: ...
    def append(self, path: str, text: str) -> None: ...
    def index(self) -> str: ...
    def search(self, query: str, limit: int = 20) -> list[tuple[str, int, str]]: ...


class MemoryStore:
    def __init__(self, root: Path | str, access: Literal["read_only", "read_write"] = "read_only"):
        self.root = Path(root)
        self.access = access
        self.root.mkdir(parents=True, exist_ok=True)

    # -- helpers -----------------------------------------------------------
    def _resolve(self, path: str) -> Path:
        if not path or Path(path).is_absolute():
            raise ValueError(f"Memory paths are relative to the store root: {path!r}")
        if not path.endswith(".md"):
            raise ValueError(f"Memory files must be markdown (.md): {path}")
        root = self.root.resolve()
        target = (root / path).resolve()
        if root not in target.parents or any(part in HIDDEN for part in target.relative_to(root).parts):
            raise ValueError(f"Path escapes the memory store: {path}")
        return target

    def _require_write(self) -> None:
        if self.access != "read_write":
            raise PermissionError("This memory store is mounted read_only in this session.")

    @contextmanager
    def _lock(self, rel: str):
        lock_path = self.root / ".locks" / (rel + ".lock")
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        with open(lock_path, "w") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)

    def _atomic_write(self, target: Path, rel: str, content: str) -> None:
        if len(content.encode()) > MAX_BYTES:
            raise ValueError(f"Memory file {rel} would exceed {MAX_BYTES} bytes; split it into smaller linked files.")
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            snap = self.root / ".versions" / rel / f"{stamp}.md"
            snap.parent.mkdir(parents=True, exist_ok=True)
            snap.write_text(target.read_text())
        fd, tmp = tempfile.mkstemp(dir=target.parent, suffix=".tmp")
        with os.fdopen(fd, "w") as f:
            f.write(content)
        os.replace(tmp, target)
        if target.read_text() != content:  # read back
            raise RuntimeError(f"Read-back mismatch after writing {rel}; another writer may have interfered.")

    # -- API ---------------------------------------------------------------
    def list(self) -> list[str]:
        root = self.root.resolve()
        return sorted(
            str(p.relative_to(root)) for p in root.rglob("*.md")
            if p.is_file() and not any(part in HIDDEN for part in p.relative_to(root).parts)
        )

    def read(self, path: str) -> str:
        target = self._resolve(path)
        if not target.is_file():
            raise FileNotFoundError(f"No memory file at {path}. Use memory_view with no path to list files.")
        return target.read_text()

    def write(self, path: str, content: str) -> None:
        self._require_write()
        target = self._resolve(path)
        with self._lock(path):
            self._atomic_write(target, path, content)

    def append(self, path: str, text: str) -> None:
        self._require_write()
        target = self._resolve(path)
        with self._lock(path):
            current = target.read_text() if target.exists() else ""
            sep = "" if not current or current.endswith("\n") else "\n"
            self._atomic_write(target, path, f"{current}{sep}{text.rstrip(chr(10))}\n")

    def index(self) -> str:
        p = self.root / INDEX
        return p.read_text() if p.is_file() else ""

    def search(self, query: str, limit: int = 20) -> list[tuple[str, int, str]]:
        q, hits = query.lower(), []
        for rel in self.list():
            for n, line in enumerate((self.root / rel).read_text().splitlines(), 1):
                if q in line.lower():
                    hits.append((rel, n, line.strip()))
                    if len(hits) >= limit:
                        return hits
        return hits
