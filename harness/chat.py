"""Chat mode: one user message in, one validated reply out, conversation persisted.

Same loop as task mode; differences: history is loaded from the session, there is no
deliverable, and the project's response validators gate the reply.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from harness.config import HarnessConfig
from harness.llm import LLMClient, make_llm
from harness.loop import prepare, run_agent
from harness.principal import Principal
from harness.project import TaskSpec
from harness.sessions import FileSessionStore, SessionStore
from harness.tracing import Tracer, new_run_dir


UNVERIFIED_REPLY = ("I couldn't produce an answer that passes the checks for this question "
                    "(status: {status}). Please rephrase it or narrow it down.")


@dataclass
class ChatResult:
    """`reply` is what to show the user. If the reply did not pass the gates (`verified` is False),
    it is a fixed fallback; the rejected text stays in the run trace and the session history."""
    session_id: str
    reply: str
    status: str
    run_dir: Path
    cost_usd: float = 0.0
    verified: bool = True


def chat_turn(message: str, cfg: HarnessConfig, principal: Principal = Principal(), session_id: str | None = None,
              llm: LLMClient | None = None, store: SessionStore | None = None) -> ChatResult:
    rcfg, project, registry, system, memory_context = prepare(cfg, principal, chat=True)
    store = store or FileSessionStore(cfg)
    record = store.load(principal, session_id) if session_id else store.create(principal)
    llm = llm or make_llm(rcfg.models.agent, rcfg.max_tokens)
    tracer = Tracer(new_run_dir(Path(rcfg.paths.runs), prefix="chat"))
    meta = {"session_id": record.id, "principal": str(principal), "history_len": len(record.turns), "saved": False}
    (tracer.run_dir / "session.json").write_text(json.dumps(meta))
    tracer.event("session_start", task=message, project=project.name, provider=llm.provider, model=llm.model,
                 principal=str(principal), session_id=record.id, mode="chat")
    result = run_agent(message, history=record.turns, system=system, memory_context=memory_context,
                       registry=registry, spec=TaskSpec(None), validators=[],
                       response_validators=project.response_validators, llm=llm, cfg=rcfg, tracer=tracer)
    record.turns = result.history
    store.save(record)  # raises SessionConflict if another request saved this session meanwhile
    # only a saved turn is part of the conversation; dreaming ignores runs that lost a conflict
    (tracer.run_dir / "session.json").write_text(json.dumps({**meta, "saved": True}))
    verified = result.status == "done"
    shown = result.reply if verified else UNVERIFIED_REPLY.format(status=result.status)
    return ChatResult(record.id, shown, result.status, result.run_dir, result.cost_usd, verified)
