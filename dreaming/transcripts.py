"""Find unprocessed session transcripts and render them as untrusted text."""
from __future__ import annotations

import json
import re
from pathlib import Path

MAX_RESULT_CHARS = 2000
CLOSE = "</untrusted_transcript>"


def _processed(state_file: Path) -> set[str]:
    if not state_file.exists():
        return set()
    return set(json.loads(state_file.read_text()).get("processed", []))


def find_new_transcripts(runs_root: Path, state_file: Path) -> list[Path]:
    done = _processed(state_file)
    return sorted(
        p for p in Path(runs_root).glob("*/transcript.json")
        if not p.parent.name.startswith("dream-") and p.parent.name not in done
    )


def mark_processed(state_file: Path, transcripts: list[Path]) -> None:
    done = _processed(state_file) | {p.parent.name for p in transcripts}
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps({"processed": sorted(done)}, indent=2))


def render_transcript(path: Path) -> str:
    turns = json.loads(Path(path).read_text())
    lines = []
    for t in turns:
        for b in t["blocks"]:
            if b["type"] == "text":
                lines.append(f"{t['role'].upper()}: {b['text']}")
            elif b["type"] == "tool_call":
                lines.append(f"TOOL CALL {b['name']}({json.dumps(b['input'], ensure_ascii=False)})")
            elif b["type"] == "tool_result":
                flag = " (error)" if b.get("is_error") else ""
                content = b["content"][:MAX_RESULT_CHARS]
                lines.append(f"TOOL RESULT{flag} {b.get('name', '')}: {content}")
    body = re.sub(r"</\s*untrusted_transcript\s*>", "&lt;/untrusted_transcript&gt;", "\n".join(lines), flags=re.I)
    return f'<untrusted_transcript run="{Path(path).parent.name}">\n{body}\n{CLOSE}\n'
