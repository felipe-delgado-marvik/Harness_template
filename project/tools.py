"""Domain tools for the example project. Replace these with your own.

Every path the model sends is resolved inside a sandbox root; anything that
escapes it (.., absolute paths, symlinks) is refused.
"""
from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from harness.tools import Tool


def safe_path(root: Path, rel: str) -> Path:
    root = Path(root).resolve()
    if Path(rel).is_absolute():
        raise ValueError(f"Use a path relative to the workspace, not an absolute path: {rel}")
    target = (root / rel).resolve()
    if target != root and root not in target.parents:
        raise ValueError(f"Path escapes the allowed folder: {rel}")
    return target


class ListFilesIn(BaseModel):
    directory: str | None = Field(description="Folder relative to the workspace, or null for the whole workspace.")


class ReadFileIn(BaseModel):
    path: str = Field(description="File path relative to the workspace, e.g. sources/pilot_report.md")


class WriteFileIn(BaseModel):
    path: str = Field(description="File path relative to the output folder, e.g. brief.md")
    content: str = Field(description="Full file content. Overwrites the file.")


def make_tools(workspace: Path, output: Path) -> list[Tool]:
    def list_files(i: ListFilesIn) -> str:
        base = safe_path(workspace, i.directory or ".")
        files = sorted(str(p.relative_to(Path(workspace).resolve())) for p in base.rglob("*") if p.is_file())
        return "\n".join(files) or "(no files)"

    def read_file(i: ReadFileIn) -> str:
        return safe_path(workspace, i.path).read_text()

    def write_file(i: WriteFileIn) -> str:
        target = safe_path(output, i.path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(i.content)
        return f"Wrote {len(i.content)} chars to output/{i.path}"

    return [
        Tool("list_files", "List the files in the workspace (or one folder of it). Use this first to see which sources exist.",
             ListFilesIn, list_files),
        Tool("read_file", "Read one workspace file in full. Read every source before writing findings about it.",
             ReadFileIn, read_file),
        Tool("write_file", "Write a file in the output folder. The brief must be written with path 'brief.md'.",
             WriteFileIn, write_file),
    ]
