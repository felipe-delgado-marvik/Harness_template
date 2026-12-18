"""Memory exposed to agents as tools. Write tools exist only on read_write stores."""
from __future__ import annotations

from pydantic import BaseModel, Field

from harness.tools import Tool
from memory.store import MemoryStore


class ViewIn(BaseModel):
    path: str | None = Field(description="Memory file to read, e.g. 'rules/escalation.md', or null to list all files.")


class SearchIn(BaseModel):
    query: str = Field(description="Case-insensitive text to look for across all memory files.")


class WriteIn(BaseModel):
    path: str = Field(description="Memory file path (.md). Overwrites it; the previous version is kept.")
    content: str
    expected_sha256: str | None = Field(
        description="The sha256 that memory_view showed when you read this file; null when creating a new file.")


class AppendIn(BaseModel):
    path: str = Field(description="Memory file path (.md). Created if missing.")
    text: str = Field(description="Text appended as new line(s) at the end of the file.")


def memory_tools(store: MemoryStore) -> list[Tool]:
    def view(i: ViewIn) -> str:
        if i.path is None:
            files = store.list()
            return "\n".join(files) if files else "(memory is empty)"
        return f"{store.read(i.path)}\n\n[sha256: {store.sha(i.path)}]"

    def search(i: SearchIn) -> str:
        hits = store.search(i.query)
        return "\n".join(f"{p}:{n}: {line}" for p, n, line in hits) or "(no matches)"

    def write(i: WriteIn) -> str:
        store.write(i.path, i.content, expected_sha256=i.expected_sha256)
        return f"Wrote {i.path} ({len(i.content)} chars). New sha256: {store.sha(i.path)}"

    def append(i: AppendIn) -> str:
        store.append(i.path, i.text)
        return f"Appended to {i.path}."

    tools = [
        Tool("memory_view", "Read a memory file, or list all memory files when path is null.", ViewIn, view),
        Tool("memory_search", "Search all memory files for a phrase; returns file:line: text.", SearchIn, search),
    ]
    if store.access == "read_write":
        tools += [
            Tool("memory_write", "Create or replace a memory file. Pass the sha256 from your latest memory_view of it "
                 "(null for a new file); the write is refused if another agent changed it meanwhile.", WriteIn, write),
            Tool("memory_append", "Append lines to a memory file without rewriting it.", AppendIn, append),
        ]
    return tools
