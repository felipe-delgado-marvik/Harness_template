"""Find unprocessed session transcripts and render them as untrusted text."""
from __future__ import annotations

import json
import re
from pathlib import Path

MAX_RESULT_CHARS = 2000
CLOSE = "</untrusted_transcript>"


def load_state(state_file: Path) -> dict:
    if not Path(state_file).exists():
        return {"processed": [], "analyzed_turns": {}}
    state = json.loads(Path(state_file).read_text())
    state.setdefault("processed", [])
    state.setdefault("analyzed_turns", {})
    return state


def session_meta(transcript: Path) -> dict | None:
    meta = Path(transcript).parent / "session.json"
    return json.loads(meta.read_text()) if meta.is_file() else None


def session_of(transcript: Path) -> str | None:
    meta = session_meta(transcript)
    return meta.get("session_id") if meta else None


def find_new_transcripts(runs_root: Path, state_file: Path) -> list[Path]:
    done = set(load_state(state_file)["processed"])
    return sorted(
        p for p in Path(runs_root).glob("*/transcript.json")
        if not p.parent.name.startswith("dream-") and p.parent.name not in done
    )


def mark_processed(state_file: Path, transcripts: list[Path], analyzed_turns: dict[str, int] | None = None) -> None:
    state = load_state(state_file)
    state["processed"] = sorted(set(state["processed"]) | {p.parent.name for p in transcripts})
    state["analyzed_turns"].update(analyzed_turns or {})
    Path(state_file).parent.mkdir(parents=True, exist_ok=True)
    Path(state_file).write_text(json.dumps(state, indent=2))


def _render_turns(turns: list[dict]) -> list[str]:
    lines = []
    for t in turns:
        for b in t["blocks"]:
            if b["type"] == "text":
                lines.append(f"{t['role'].upper()}: {b['text']}")
            elif b["type"] == "tool_call":
                lines.append(f"TOOL CALL {b['name']}({json.dumps(b['input'], ensure_ascii=False)})")
            elif b["type"] == "tool_result":
                flag = " (error)" if b.get("is_error") else ""
                lines.append(f"TOOL RESULT{flag} {b.get('name', '')}: {b['content'][:MAX_RESULT_CHARS]}")
    return lines


def render_transcript(path: Path, start_turn: int = 0) -> str:
    """Readable, untrusted-wrapped transcript. Turns before `start_turn` were analyzed by an earlier
    dream: they are shown as context only, so their lessons are not stored twice."""
    turns = json.loads(Path(path).read_text())
    lines: list[str] = []
    if 0 < start_turn <= len(turns):
        lines += [f"--- turns 1-{start_turn}: already analyzed in an earlier dream; context only ---"]
        lines += _render_turns(turns[:start_turn])
        lines += ["--- new turns: analyze these ---"]
        lines += _render_turns(turns[start_turn:])
    else:
        lines += _render_turns(turns)
    body = re.sub(r"</\s*untrusted_transcript\s*>", "&lt;/untrusted_transcript&gt;", "\n".join(lines), flags=re.I)
    return f'<untrusted_transcript run="{Path(path).parent.name}">\n{body}\n{CLOSE}\n'
