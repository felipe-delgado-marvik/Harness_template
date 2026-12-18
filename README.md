# harness-template

A reusable Python template for building LLM agents. It has a generic, research-backed **harness**
(the code around the model), **file-based memory** with offline **dreaming**, and an **eval harness**.
It runs on **Anthropic, OpenAI or Gemini**, and you pick the provider per role in one config file.

It puts two research reports into code:

- **Harness optimization:** what an agent achieves depends heavily on the code around the model, meaning
  what it sees, which tools it has, how calls run and when it stops. Deterministic mechanisms (validation,
  repair, landing the deliverable) often give gains comparable to switching models.
- **Agent memory:** memory isn't written once, it is consolidated. Sessions read a small, curated store.
  An offline *dreaming* pass rereads finished transcripts with hindsight to correct and reorganize that store.

To adapt it to a new project, you edit **one folder (`project/`) and one file (`config/harness.yaml`)**.
The core (`harness/`, `memory/`, `dreaming/`, `evals/`) stays untouched.

---

## What's inside

```
harness-template/
├── config/harness.yaml        ← EDIT: models per role, budgets, paths, on/off switch for every mechanism
├── project/                   ← EDIT: everything domain-specific
│   ├── __init__.py            get_project(cfg): deliverable path, tools, validators, prompt
│   ├── tools.py               domain tools (sandboxed file access in the example)
│   ├── validators.py          deterministic checks on the deliverable
│   └── prompts/system.md      the agent's system prompt
├── workspace/                 ← EDIT: sample inputs the agent works on
│
├── harness/                   generic core: never imports your domain code
│   ├── loop.py                agent loop, stop conditions, run_session()
│   ├── gates.py               landing gate + validation gate
│   ├── context.py             append-only context, tool-output clipping, memory injection
│   ├── tracing.py             full per-run traces
│   ├── config.py              typed config (pydantic)
│   ├── project.py             the Project / TaskSpec contract
│   ├── tools/                 tool registry (strict schemas) + JSON repair + loop detector
│   └── llm/                   provider-neutral types, model factory, adapters:
│       ├── anthropic_provider.py   Messages API
│       ├── openai_provider.py      Responses API
│       └── gemini_provider.py      google-genai
├── memory/                    file-based memory store + memory tools + memory guidance prompt
├── memory_store/              the memory itself (markdown files + _index.md)
├── dreaming/                  offline consolidation: analyzer per transcript, organizer, rules
├── evals/                     dev/test datasets, fixtures, runner, independent judge
├── docs/                      architecture, adapting, prompting, providers
└── tests/                     139 tests; no API credentials needed
```

### The mechanisms and where they come from

| Mechanism | Code | Source |
|---|---|---|
| **Landing gate.** The deliverable must exist at the exact path and be written during this run. If one candidate file is misplaced, it is moved there. | `harness/gates.py` | Niklaus 2026, *Don't Train the Model, Evolve the Harness* (the biggest single gain, at zero extra tokens) |
| **Validation gate.** Project validators return specific errors, and the model gets them back as a numbered list. | `harness/gates.py`, `project/validators.py` | aicertguides 4.4 (retry with the specific error); Niklaus |
| **Tool-call repair.** Broken JSON gets fixed, and repeated identical calls are detected and interrupted. | `harness/tools/repair.py` | Niklaus (`toolcall_json_repair`, loop breaking) |
| **Code over prompt tweaks.** Every mechanism is deterministic and can be switched off. | core + `config/harness.yaml` | Niklaus (code transfers across models); RRSI (prune what doesn't pay) |
| **Full raw traces per run.** No summaries. | `harness/tracing.py` | Meta-Harness (summaries scored worse than raw traces) |
| **Append-only history.** Long tool output is clipped before it enters the context, and the full text is saved to disk. | `harness/context.py`, `harness/loop.py` | ACE (full rewrites collapse context); provider rules on preserved reasoning |
| **Strict tool schemas.** Optional fields are nullable. | `harness/tools/registry.py` | aicertguides 4.3 |
| **Memory store.** Small linked markdown files plus an index, mounted read-only in sessions, with version history and conflict-safe writes. | `memory/` | Claude Managed Agents memory stores; Karpathy's LLM wiki |
| **Memory prompt.** It explains *what memory is for* instead of giving fixed rules. | `memory/prompts/guidance.md` | Anthropic, *The components of agent memory* |
| **Dreaming.** One analyzer per transcript, then one organizer over the store. Duplicate, conflict and staleness rules are enforced in code. | `dreaming/` | Anthropic cookbook, *Dreaming with a dynamic workflow* |
| **Untrusted transcripts.** Dreaming agents have no shell, network or project tools. | `dreaming/` | Managed Agents security notes |
| **Locked test split.** Each eval task runs in an isolated workspace, and cost is recorded per run. | `evals/` | Meta-Harness; RRSI |
| **Independent judge.** It runs as a fresh instance and must quote evidence. | `evals/judge.py` | aicertguides 4.6 |
| **Model factory.** Neutral types, with each provider's native reasoning payload replayed back to that provider. | `harness/llm/` | `docs/providers.md` |

The prompts follow the aicertguides *Prompt engineering* practices: explicit criteria, few-shot examples
with reasoning, structured output, and retries carrying the specific error. They also use XML-sectioned
structure. See `docs/prompting.md`.

### The example project

The template ships with a working example. The agent reads the documents in `workspace/sources/` and writes
`output/brief.md`, a research brief with four required sections. Every key finding must cite a source file.
Contradictions between sources go under *Open questions*. Swap it for your own domain (see
[Adapting](#adapting-it-to-your-project)).

---

## How to use it

### 1. Install

Requires Python ≥ 3.11 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync                      # Anthropic only
uv sync --extra openai       # + OpenAI
uv sync --extra gemini       # + Gemini
uv sync --extra all          # all three
```

### 2. Set credentials

```bash
ant auth login               # Anthropic (or: export ANTHROPIC_API_KEY=...)
export OPENAI_API_KEY=...    # only if a role uses OpenAI
export GEMINI_API_KEY=...    # only if a role uses Gemini
```

### 3. Run a session

```bash
uv run python -m harness run "Write a brief on the sources in the workspace."
```

It prints a summary with the status, number of turns, token usage, estimated cost and run directory. The
deliverable lands in `output/brief.md`, and everything that happened is saved in `runs/<run-id>/`:

| File | Contents |
|---|---|
| `trace.jsonl` | every model response, tool call, gate result and error, timestamped |
| `transcript.json` | the full conversation in provider-neutral form (dreaming reads this) |
| `result.json` | status, turns, usage, cost, deliverable path |
| `tool_outputs/` | full text of any tool output that was clipped |

Possible statuses:

| Status | Meaning |
|---|---|
| `done` | The gates passed. |
| `gate_failed` | The feedback rounds ran out. |
| `loop_detected` | The model repeated the same call. |
| `refusal` | The model refused. |
| `context_exceeded` | The context window filled up. |
| `max_turns` | The turn limit was reached. |
| `error` | A model call failed. The trace is still saved. |

### 4. Consolidate memory (dreaming)

```bash
uv run python -m dreaming --dry-run    # list pending transcripts + memory lint, no model calls
uv run python -m dreaming              # analyze new transcripts and reorganize memory_store/
```

Run it after sessions, or nightly with cron:

```
0 1 * * *  cd /path/to/harness-template && uv run python -m dreaming
```

Regular sessions only read memory (`memory.access: read_only`). Dreaming is the only writer. The next
session sees the updated `_index.md` in its system prompt and can open files with `memory_view` and
`memory_search`.

### 5. Evaluate

```bash
uv run python -m evals --split dev                 # tune against this
uv run python -m evals --split dev --no-judge      # validators only, cheaper
uv run python -m evals --split test --unlock-test  # final check only; locked by default
```

Results go to `evals/results/<run-id>/`. That folder holds `summary.json` (landed rate, validator pass
rate, judge mean, cost), `results.jsonl` (one row per task, with the judge's per-criterion verdicts and
quoted evidence), a config snapshot, and every task's full trace.

### 6. Switch models or providers

Edit `config/harness.yaml`. Each role is independent:

```yaml
models:
  agent:  {provider: openai,    model: gpt-6.3-astra,    effort: high}
  worker: {provider: gemini,    model: gemini-3.8-flash, effort: low}    # dreaming
  judge:  {provider: anthropic, model: claude-haiku-5-5, effort: low}    # evals
```

`effort` (`low`/`medium`/`high`) is translated for each provider. Provider-specific options live under
`provider_options.<provider>`, for example Anthropic's server-side refusal `fallbacks` and `context_editing`.
Check model ids and prices against each vendor's docs; see `docs/providers.md`.

### 7. Switch mechanisms on or off

Every mechanism has a switch in `config/harness.yaml`: `gates.landing`, `gates.validation`,
`gates.max_feedback_rounds`, `memory.enabled`, `memory.inject_index`, `loop_repeat_limit`,
`tool_result_max_chars`, `max_turns`. Measure with `python -m evals --split dev` before and after each change.

### 8. Run the tests

```bash
uv run pytest
```

All tests use fake model clients, so they need no credentials and cost nothing.

---

## Adapting it to your project

1. **Deliverable.** In `project/__init__.py`, set the exact output path (`TaskSpec.deliverable`) and where
   misplaced drafts might land (`search_roots`). Build everything from `cfg.paths` so evals can redirect it.
2. **Tools.** In `project/tools.py`, write one pydantic input model per tool (optional fields as `X | None`).
   Descriptions should say *when* to use the tool. Sandbox every path.
3. **Validators.** In `project/validators.py`, write functions `Path -> list[str]` that return specific,
   fixable errors such as *"missing section '## Sources'"*.
4. **Prompt.** Write `project/prompts/system.md` with role, context, deliverable, explicit include/skip
   criteria, 2–4 examples each with a `Reasoning:` line, and tool guidance (see `docs/prompting.md`).
5. **Evals.** Add tasks to `evals/datasets/dev.jsonl` and `test.jsonl`, each with a fixture folder and a
   rubric of independently checkable criteria. Record a baseline before changing anything.

Full checklist: [`docs/adapting.md`](docs/adapting.md).

## Extending it

- **Outer optimization loop (Meta-Harness style).** Everything a proposer agent needs is already on disk:
  code, eval summaries, per-task results and full traces. A proposer can edit `project/` and the config,
  run the dev split, and keep a candidate only if it beats the current best. The test split stays locked
  until the end.
- **Hosted memory.** Implement `memory.store.MemoryBackend` for Claude Managed Agents memory stores or any
  other backend.
- **Another model provider.** Write a class with `create()` and `parse()` and decorate it with
  `@register_provider("name")` (see `docs/providers.md`).

## Limitations

- The provider adapters are unit-tested against the SDKs' request and response shapes. Run one real
  session per provider before relying on them.
- Model ids and prices in the config were taken from vendor pages in December 2026 and will change.
- The memory store uses `fcntl` file locks, so it runs on macOS and Linux but not on Windows.
- Dreaming turns untrusted transcripts into memory. Prompts, tool restrictions and read-only sessions
  reduce the risk, but they don't remove it. Review `memory_store/` if sessions process untrusted input.

## Documentation

- [`docs/architecture.md`](docs/architecture.md): data flow, layer boundaries, why history is append-only
- [`docs/adapting.md`](docs/adapting.md): step-by-step adaptation and checklist
- [`docs/prompting.md`](docs/prompting.md): which prompt rule comes from which source
- [`docs/providers.md`](docs/providers.md): neutral contract, per-provider mapping, adding a provider
