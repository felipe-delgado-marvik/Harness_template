"""The agent loop: model call -> tool execution -> stop conditions -> gates.

Provider-agnostic and domain-agnostic. History is append-only.
"""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

from harness.config import HarnessConfig
from harness.context import ContextManager
from harness.gates import GateResult, Validator, landing_gate, validation_gate
from harness.llm import LLMClient, ToolSpec, Turn, Usage, make_llm
from harness.llm.base import text_block, tool_result_block
from harness.llm.cost import estimate_cost
from harness.principal import Principal, for_principal
from harness.project import TaskSpec, load_project
from harness.tools import ToolRegistry
from harness.tools.repair import LoopDetector
from harness.tracing import Tracer, new_run_dir
from harness.validators import ResponseValidator
from memory import MemoryStore, memory_tools

MEMORY_GUIDANCE = Path(__file__).resolve().parent.parent / "memory" / "prompts" / "guidance.md"

Status = Literal["done", "gate_failed", "max_turns", "loop_detected", "refusal", "context_exceeded", "error"]

LOOP_MESSAGE = ("You have made this identical call {n} times in a row; the result will not change. "
                "Try a different approach or a different tool.")
MALFORMED_MESSAGE = ("Your last tool call was malformed and was not executed. Re-issue it as one valid function call "
                     "whose arguments are a JSON object matching the tool's schema.")


@dataclass
class RunResult:
    status: Status
    turns: int
    usage: Usage
    cost_usd: float
    deliverable: Path | None
    run_dir: Path
    history: list[Turn] = field(default_factory=list, repr=False)
    error: str | None = None
    reply: str = ""

    def summary(self) -> dict:
        return {"status": self.status, "error": self.error, "turns": self.turns, "usage": asdict(self.usage),
                "cost_usd": round(self.cost_usd, 6), "deliverable": str(self.deliverable) if self.deliverable else None,
                "run_dir": str(self.run_dir)}


def _response_gate(reply: str, validators: list[ResponseValidator], tracer: Tracer) -> GateResult:
    errors: list[str] = []
    for v in validators:
        try:
            errors.extend(v(reply))
        except Exception as e:  # noqa: BLE001
            errors.append(f"validator {getattr(v, '__name__', v)} crashed: {type(e).__name__}: {e}")
    ok = not errors
    message = "" if ok else "Your reply fails these checks. Fix every item and answer again:\n" + \
        "\n".join(f"{i}. {e}" for i, e in enumerate(errors, 1))
    tracer.event("gate", name="response", ok=ok, message=message)
    return GateResult(ok, message)


def _gates(spec: TaskSpec, validators: list[Validator], cfg: HarnessConfig, tracer: Tracer,
           since: float, reply: str = "", response_validators: list[ResponseValidator] | None = None) -> GateResult:
    if response_validators and cfg.gates.validation:
        resp_gate = _response_gate(reply, response_validators, tracer)
        if not resp_gate.ok:
            return resp_gate
    if spec.deliverable is None:
        return GateResult(True)
    if cfg.gates.landing:
        landed = landing_gate(spec.deliverable, spec.search_roots, since=since)
        tracer.event("gate", name="landing", ok=landed.ok, message=landed.message, actions=landed.actions)
        if not landed.ok:
            return landed
    if cfg.gates.validation and validators and spec.deliverable.exists():
        valid = validation_gate(spec.deliverable, validators)
        tracer.event("gate", name="validation", ok=valid.ok, message=valid.message)
        return valid
    return GateResult(True)


def run_agent(task: str, *, system: str, memory_context: str | None, registry: ToolRegistry, spec: TaskSpec,
              validators: list[Validator], llm: LLMClient, cfg: HarnessConfig, tracer: Tracer,
              history: list[Turn] | None = None,
              response_validators: list[ResponseValidator] | None = None) -> RunResult:
    """Run the agent on `task` (a new user message), optionally continuing an earlier conversation."""
    ctx = ContextManager(cfg)
    tools = [ToolSpec(s["name"], s["description"], s["input_schema"]) for s in registry.schemas()]
    turns: list[Turn] = list(history or []) + [Turn("user", [text_block(task)])]
    reply = ""
    detector = LoopDetector(cfg.loop_repeat_limit)
    usage = Usage()
    status: Status = "max_turns"
    error: str | None = None
    feedback_rounds = 0
    turn_no = 0
    started = time.time()

    try:
        for turn_no in range(1, cfg.max_turns + 1):
            resp = llm.create(system=system, turns=list(turns), tools=tools, memory_context=memory_context)
            usage.add(resp.usage)
            tracer.event("model_response", turn=turn_no, stop_reason=resp.stop_reason, blocks=resp.blocks,
                         usage=asdict(resp.usage), model=resp.model)
            if resp.blocks or resp.native:  # empty assistant turns are rejected by providers on replay
                turns.append(resp.turn())
            texts = [b["text"] for b in resp.blocks if b["type"] == "text"]
            if texts:
                reply = "\n".join(texts)

            if resp.stop_reason == "refusal":
                status = "refusal"
                break
            if resp.stop_reason == "context_full":
                status = "context_exceeded"
                break

            if resp.tool_calls:
                results, looping = [], False
                for i, tc in enumerate(resp.tool_calls):
                    key_input = tc["input"] if isinstance(tc["input"], dict) else {"raw": str(tc["input"])}
                    n = detector.record(tc["name"], key_input)
                    if n >= cfg.loop_repeat_limit:
                        content, is_error = LOOP_MESSAGE.format(n=n), True
                        looping = looping or n >= 2 * cfg.loop_repeat_limit
                    else:
                        r = registry.execute(tc["name"], tc["input"])
                        content = ctx.clip(r.content, tracer.run_dir / "tool_outputs" / f"{turn_no}-{i}.txt")
                        is_error = r.is_error
                    tracer.event("tool_call", turn=turn_no, name=tc["name"], input=tc["input"],
                                 is_error=is_error, result=content)
                    results.append(tool_result_block(tc["id"], tc["name"], content, is_error))
                turns.append(Turn("user", results))  # all results of one turn in ONE user message
                if looping:
                    status = "loop_detected"
                    break
                continue

            if resp.stop_reason == "malformed":
                turns.append(Turn("user", [text_block(MALFORMED_MESSAGE)]))
                continue
            if resp.stop_reason == "max_tokens":
                turns.append(Turn("user", [text_block("Continue from where you stopped.")]))
                continue
            if resp.stop_reason == "pause":
                continue

            gate = _gates(spec, validators, cfg, tracer, since=started, reply=reply,
                          response_validators=response_validators)
            if gate.ok:
                status = "done"
                break
            if feedback_rounds < cfg.gates.max_feedback_rounds:
                feedback_rounds += 1
                turns.append(Turn("user", [text_block(f"<harness_feedback>\n{gate.message}\n</harness_feedback>")]))
                continue
            status = "gate_failed"
            break
    except Exception as e:  # noqa: BLE001 - a failed model call must not lose the trace
        status, error = "error", f"{type(e).__name__}: {e}"
        tracer.event("error", turn=turn_no, error=error)

    deliverable = spec.deliverable if status == "done" and spec.deliverable else None
    result = RunResult(status, turn_no, usage, estimate_cost(usage, llm.model, cfg.prices), deliverable,
                       tracer.run_dir, turns, error, reply)
    tracer.save_transcript([t.to_dict() for t in turns])
    tracer.save_result(result.summary())
    tracer.event("run_end", **result.summary())
    return result


def open_memory(cfg: HarnessConfig, personal_access: str, write_filter=None) -> dict[str, MemoryStore]:
    """Personal store (given access) + shared stores (always read-only). Paths must be resolved."""
    stores = {"personal": MemoryStore(cfg.memory.path, personal_access, write_filter=write_filter)}
    for i, path in enumerate(cfg.memory.shared_paths):
        name = Path(path).name or f"shared{i}"
        key = f"shared:{name}" if f"shared:{name}" not in stores else f"shared:{name}{i}"
        stores[key] = MemoryStore(path, "read_only")
    return stores


def prepare(cfg: HarnessConfig, principal: Principal, chat: bool = False):
    """Resolve paths for a principal and assemble project, tools, system prompt and memory context."""
    cfg = for_principal(cfg, principal)
    project = load_project(cfg)
    ctx = ContextManager(cfg)
    tools = list(project.tools)
    guidance, indexes = None, None
    if cfg.memory.enabled:
        stores = open_memory(cfg, cfg.memory.access)
        tools += memory_tools(stores)
        guidance = MEMORY_GUIDANCE.read_text()
        indexes = {scope: store.index() for scope, store in stores.items()}
    base = (project.chat_system_prompt or project.system_prompt) if chat else project.system_prompt
    return cfg, project, ToolRegistry(tools), ctx.system_text(base, guidance), ctx.memory_context(indexes)


def run_session(task: str, cfg: HarnessConfig, llm: LLMClient | None = None,
                principal: Principal = Principal()) -> RunResult:
    """One task session: project tools, read-only memory, gates, full trace."""
    cfg, project, registry, system, memory_context = prepare(cfg, principal)
    llm = llm or make_llm(cfg.models.agent, cfg.max_tokens)
    tracer = Tracer(new_run_dir(Path(cfg.paths.runs)))
    tracer.event("session_start", task=task, project=project.name, provider=llm.provider, model=llm.model,
                 principal=str(principal))
    return run_agent(task, system=system, memory_context=memory_context, registry=registry, spec=project.spec,
                     validators=project.validators, llm=llm, cfg=cfg, tracer=tracer)
