"""File-based memory store, modelled on Managed Agents memory stores.

- path-addressed markdown files, small and linked with [[slug]], plus _index.md
- read_only by default for regular sessions (untrusted input cannot rewrite memory)
- every overwrite keeps the previous version under .versions/ (no silent loss)
- writes are locked and atomic; `write(..., expected_sha256=...)` rejects a write when the
  file changed since the writer read it, so parallel dreaming agents cannot silently
  overwrite each other (the cookbook's concurrent-writer rules, enforced in code)
"""
from __future__ import annotations

import fcntl
import hashlib
import os
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Literal, Protocol

MAX_BYTES = 100_000          # Managed Agents limit per memory (~25k tokens)
INDEX = "_index.md"
HIDDEN = (".versions", ".locks")


class ConflictError(Exception):
    """The file changed between the writer's read and its write."""


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


_ANY = object()


class MemoryBackend(Protocol):
    """Swap in another backend (e.g. Managed Agents memory stores) by implementing this."""

    def list(self) -> list[str]: ...
    def read(self, path: str) -> str: ...
    def write(self, path: str, content: str) -> None: ...
    def append(self, path: str, text: str) -> None: ...
    def index(self) -> str: ...
    def search(self, query: str, limit: int = 20) -> list[tuple[str, int, str]]: ...


class MemoryStore:
    def __init__(self, root: Path | str, access: Literal["read_only", "read_write"] = "read_only",
                 write_filter: Callable[[str], str] | None = None):
        self.root = Path(root)
        self.access = access
        self.write_filter = write_filter  # e.g. a project's redactor; applied to every write
        if access == "read_write":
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
        if self.write_filter is not None:
            content = self.write_filter(content)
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

    # -- API ---------------------------------------------------------------
    def list(self) -> list[str]:
        if not self.root.is_dir():
            return []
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

    def sha(self, path: str) -> str | None:
        target = self._resolve(path)
        return sha256(target.read_text()) if target.is_file() else None

    def write(self, path: str, content: str, expected_sha256: str | None | object = _ANY) -> None:
        """Overwrite a file. With `expected_sha256` (None = must not exist yet), the write is
        rejected if the file changed since it was read (optimistic concurrency)."""
        self._require_write()
        target = self._resolve(path)
        rel = str(target.relative_to(self.root.resolve()))
        with self._lock(rel):
            if expected_sha256 is not _ANY:
                current = sha256(target.read_text()) if target.is_file() else None
                if current != expected_sha256:
                    raise ConflictError(f"{path} changed since you read it (or already exists). Re-read it with "
                                        "memory_view, merge your change into the current content, and write again.")
            self._atomic_write(target, rel, content)

    def append(self, path: str, text: str) -> None:
        self._require_write()
        target = self._resolve(path)
        rel = str(target.relative_to(self.root.resolve()))
        with self._lock(rel):
            current = target.read_text() if target.exists() else ""
            sep = "" if not current or current.endswith("\n") else "\n"
            self._atomic_write(target, rel, f"{current}{sep}{text.rstrip(chr(10))}\n")

    def index(self) -> str:
        p = self.root / INDEX
        return p.read_text() if p.is_file() else ""

    def search(self, query: str, limit: int = 20) -> list[tuple[str, int, str]]:
        q, hits = query.lower(), []
        for rel in self.list():
            for n, line in enumerate(self._resolve(rel).read_text().splitlines(), 1):
                if q in line.lower():
                    hits.append((rel, n, line.strip()))
                    if len(hits) >= limit:
                        return hits
        return hits
