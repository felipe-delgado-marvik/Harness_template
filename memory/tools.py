"""Memory exposed to agents as tools.

Accepts one store, or several scoped stores {"personal": ..., "shared:<name>": ...}.
With several stores, view takes a `scope`; search covers all of them. Write tools exist
only for a read_write personal store.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, create_model

from harness.tools import Tool
from memory.store import MemoryStore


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


def _view_model(scopes: list[str]) -> type[BaseModel]:
    fields: dict = {"path": (str | None, Field(
        description="Memory file to read, e.g. 'rules/escalation.md', or null to list all files."))}
    if len(scopes) > 1:
        fields = {"scope": (Literal[tuple(scopes)], Field(  # type: ignore[valid-type]
            description="Which memory to read: 'personal' (yours) or a shared store.")), **fields}
    return create_model("ViewIn", **fields)


def memory_tools(stores: MemoryStore | dict[str, MemoryStore]) -> list[Tool]:
    if isinstance(stores, MemoryStore):
        stores = {"personal": stores}
    scopes = list(stores)
    multi = len(scopes) > 1
    ViewIn = _view_model(scopes)

    def view(i) -> str:
        store = stores[getattr(i, "scope", scopes[0])]
        if i.path is None:
            files = store.list()
            return "\n".join(files) if files else "(memory is empty)"
        return f"{store.read(i.path)}\n\n[sha256: {store.sha(i.path)}]"

    def search(i: SearchIn) -> str:
        lines = []
        for scope, store in stores.items():
            prefix = f"{scope}/" if multi else ""
            lines += [f"{prefix}{p}:{n}: {line}" for p, n, line in store.search(i.query)]
        return "\n".join(lines) or "(no matches)"

    tools = [
        Tool("memory_view", "Read a memory file, or list all memory files when path is null.", ViewIn, view),
        Tool("memory_search", "Search all memory files for a phrase; returns [scope/]file:line: text.", SearchIn, search),
    ]
    personal = stores.get("personal")
    if personal is not None and personal.access == "read_write":
        def write(i: WriteIn) -> str:
            personal.write(i.path, i.content, expected_sha256=i.expected_sha256)
            return f"Wrote {i.path} ({len(i.content)} chars). New sha256: {personal.sha(i.path)}"

        def append(i: AppendIn) -> str:
            personal.append(i.path, i.text)
            return f"Appended to {i.path}."

        tools += [
            Tool("memory_write", "Create or replace a memory file. Pass the sha256 from your latest memory_view of it "
                 "(null for a new file); the write is refused if another agent changed it meanwhile.", WriteIn, write),
            Tool("memory_append", "Append lines to a memory file without rewriting it.", AppendIn, append),
        ]
    return tools
