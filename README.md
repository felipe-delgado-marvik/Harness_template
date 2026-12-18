# harness-template

A reusable Python template for building LLM agents. It has a generic, research-backed **harness**
(the code around the model), **file-based memory** with offline **dreaming**, and an **eval harness**.
It runs on **Anthropic, OpenAI or Gemini**, and you pick the provider per role in one config file.
It works in **task mode** (produce a deliverable file) and **chat mode** (multi-turn conversations with
persistent sessions). Several users can use it at once, each with **private memory**.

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
├── config/harness.yaml        ← EDIT: models per role, limits, paths, on/off switch for every mechanism
├── project/                   ← EDIT: everything domain-specific
│   ├── __init__.py            get_project(cfg): deliverable, tools, validators, prompts, memory policy
│   ├── tools.py               domain tools (sandboxed file access in the example)
│   ├── validators.py          deterministic checks on the deliverable
│   ├── memory_policy.md       what dreaming may (and must never) remember about a user
│   ├── redact.py              deterministic filter on every memory write (emails, phones...)
│   └── prompts/
│       ├── system.md          task-mode system prompt
│       └── chat.md            chat-mode system prompt
├── workspace/                 ← EDIT: sample inputs the agent works on
│
├── harness/                   generic core: never imports your domain code
│   ├── loop.py                agent loop, stop conditions, run_session()
│   ├── chat.py                chat_turn(): load session → run → validate reply → save
│   ├── sessions.py            SessionStore interface + JSON file implementation
│   ├── principal.py           Principal(org, user) and {org}/{user} path templates
│   ├── lifecycle.py           forget(): delete one user's memory, sessions and runs
│   ├── validators.py          reusable validators, e.g. verify_quotes (quotes must exist verbatim)
│   ├── gates.py               landing gate + validation gate + response gate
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
├── memory_store/              the memory: {org}/users/{user}/ (private) and {org}/shared/ (read-only)
├── dreaming/                  offline consolidation: analyzer per transcript, organizer, rules
├── evals/                     dev/test datasets, fixtures, runner, independent judge
├── docs/                      architecture, adapting, prompting, providers, extending
└── tests/                     190+ tests; no API credentials needed
```

### The mechanisms and where they come from

| Mechanism | Code | Source |
|---|---|---|
| **Landing gate.** The deliverable must exist at the exact path and be written during this run. If one candidate file is misplaced, it is moved there. | `harness/gates.py` | Niklaus, *Don't Train the Model, Evolve the Harness* |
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
| **Locked test split.** Each eval task runs in an isolated workspace, and usage is recorded per run. | `evals/` | Meta-Harness; RRSI |
| **Independent judge.** It runs as a fresh instance and must quote evidence. | `evals/judge.py` | aicertguides 4.6 |
| **Model factory.** Neutral types, with each provider's native reasoning payload replayed back to that provider. | `harness/llm/` | `docs/providers.md` |
| **Response gate.** In chat mode the final reply goes through project validators, such as `verify_quotes`, which rejects any quoted passage that isn't in the cited file word for word. | `harness/gates.py` via `loop.py`, `harness/validators.py` | aicertguides 4.4; Niklaus (deterministic checks beat prompt rules) |
| **Isolation by path.** Every per-user path is built from a validated `Principal`. A user's tools, memory index, sessions and runs can't reach another user's. | `harness/principal.py` | Managed Agents memory stores (one store per scope, shared stores read-only) |
| **Minimal retention.** The project's memory policy goes into the dreaming prompt, a redactor filters every write in code, and `forget` deletes everything stored about a user. | `project/memory_policy.md`, `project/redact.py`, `harness/lifecycle.py` | *Agent memory* report (memory is curated, not logged) |

The prompts follow the aicertguides *Prompt engineering* practices: explicit criteria, few-shot examples
with reasoning, structured output, and retries carrying the specific error. They also use XML-sectioned
structure. See `docs/prompting.md`.

### The example project

The template ships with a working example. The agent reads the documents in `workspace/sources/` and writes
`output/brief.md`, a research brief with four required sections. Every key finding must cite a source file.
Contradictions between sources go under *Open questions*. In chat mode it answers questions about the same
documents with verbatim, verified quotes. Swap it for your own domain (see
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

It prints a summary with the status, number of turns, token usage and run directory. The
deliverable lands in `output/<org>/<user>/brief.md`, and everything that happened is saved in
`runs/<org>/<user>/<run-id>/` (`runs/default/default/...` unless you pass `--org`/`--user`):

| File | Contents |
|---|---|
| `trace.jsonl` | every model response, tool call, gate result and error, timestamped |
| `transcript.json` | the full conversation in provider-neutral form (dreaming reads this) |
| `result.json` | status, turns, usage, deliverable path |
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

### 4. Chat

```bash
uv run python -m harness chat --org acme --user alice               # new session
uv run python -m harness chat --org acme --user alice --session <id> # resume one
```

Each message is one `chat_turn`. It loads the session, runs the agent with the earlier turns and the chat
prompt, checks the reply with the project's response validators (and sends specific errors back when a
check fails), then saves the session. Sessions live in `sessions/<org>/<user>/<id>.json`. Saves use a
version check, so two requests on the same session can't silently overwrite each other; the second gets
`SessionConflict`.

If the reply still fails the checks once the feedback rounds run out, `chat_turn` doesn't return it:
`reply` holds a fixed "couldn't verify" message and `verified` is `False`. The rejected text stays in the
trace for debugging.

In code (for a web API, a Slack bot, etc.):

```python
from harness.chat import chat_turn
from harness.config import load_config
from harness.principal import Principal

cfg = load_config("config/harness.yaml")
r = chat_turn("What did the pilot measure?", cfg, principal=Principal("acme", "alice"))
r2 = chat_turn("And the error rate?", cfg, principal=Principal("acme", "alice"), session_id=r.session_id)
print(r2.reply, r2.status)
```

Take the principal from authentication, never from user input. Org and user ids must match
`[a-z0-9][a-z0-9_-]{0,63}`; anything else is rejected before a path is built.

### 5. Consolidate memory (dreaming)

```bash
uv run python -m dreaming --dry-run                 # pending transcripts per user, no model calls
uv run python -m dreaming                           # every user with new runs
uv run python -m dreaming --org acme --user alice   # one user
```

Run it after sessions, or on a schedule with whatever job runner you already use.

Regular sessions only read memory (`memory.access: read_only`). Dreaming is the only writer, and it only
writes each user's **personal** store (`memory_store/<org>/users/<user>/`). The **shared** store
(`memory_store/<org>/shared/`) is always read-only for agents: people curate it (firm conventions,
glossary, style rules). Sessions see both indexes in the system prompt and open files with `memory_view`
(`scope: personal | shared:...`) and `memory_search`.

What dreaming may keep is set by the project, not the core:

- `project/memory_policy.md` is injected into the analyzer prompt as `<memory_policy>`. It says what to
  store and what never to store, and it overrides the general guidance.
- `project/redact.py` runs in code on every memory write (emails, phone numbers; add your own patterns).
- For chat sessions, dreaming analyzes only the newest transcript of each session. Turns it already
  analyzed are shown as context only, so the same lesson isn't stored twice.

### 6. Forget a user

```bash
uv run python -m harness forget --org acme --user alice        # dry run: lists what would be deleted
uv run python -m harness forget --org acme --user alice --yes  # deletes it
```

This deletes the user's personal memory (with its version history), sessions and runs (traces,
transcripts, dreaming state). Shared memory and other users are never touched. Paths whose template has
no `{user}` are skipped, because they are shared.

### 7. Evaluate

```bash
uv run python -m evals --split dev                 # tune against this
uv run python -m evals --split dev --no-judge      # validators only, no judge model
uv run python -m evals --split test --unlock-test  # final check only; locked by default
```

Results go to `evals/results/<run-id>/`. That folder holds `summary.json` (landed rate, validator pass
rate, judge mean), `results.jsonl` (one row per task, with the judge's per-criterion verdicts and
quoted evidence), a config snapshot, and every task's full trace.

### 8. Switch models or providers

Edit `config/harness.yaml`. Each role is independent:

```yaml
models:
  agent:  {provider: openai,    model: gpt-6.3-astra,    effort: high}
  worker: {provider: gemini,    model: gemini-3.8-flash, effort: low}    # dreaming
  judge:  {provider: anthropic, model: claude-haiku-5-5, effort: low}    # evals
```

`effort` (`low`/`medium`/`high`) is translated for each provider. Provider-specific options live under
`provider_options.<provider>`, for example Anthropic's server-side refusal `fallbacks` and `context_editing`.
Check model ids against each vendor's current docs; see `docs/providers.md`.

### 9. Switch mechanisms on or off

Every mechanism has a switch in `config/harness.yaml`: `gates.landing`, `gates.validation`,
`gates.max_feedback_rounds`, `memory.enabled`, `memory.inject_index`, `loop_repeat_limit`,
`tool_result_max_chars`, `max_turns`. Measure with `python -m evals --split dev` before and after each change.

### 10. Run the tests

```bash
uv run pytest
```

All tests use fake model clients, so they need no credentials or network access.

---

## Adapting it to your project

1. **Deliverable.** In `project/__init__.py`, set the exact output path (`TaskSpec.deliverable`) and where
   misplaced drafts might land (`search_roots`). Build everything from `cfg.paths` so evals can redirect it.
2. **Tools.** In `project/tools.py`, write one pydantic input model per tool (optional fields as `X | None`).
   Descriptions should say *when* to use the tool. Sandbox every path.
3. **Validators.** In `project/validators.py`, write functions `Path -> list[str]` that return specific,
   fixable errors such as *"missing section '## Sources'"*. For chat, write `str -> list[str]` response
   validators, or reuse `harness.validators.quotes_verified(root)`.
4. **Prompts.** Write `project/prompts/system.md` (task) and/or `chat.md` (chat) with role, context,
   explicit include/skip criteria, 2–4 examples each with a `Reasoning:` line, and tool guidance (see
   `docs/prompting.md`).
5. **Memory policy.** Write `project/memory_policy.md` for your domain (what a future session with this
   user needs; what must never be stored). Add domain patterns to `project/redact.py`.
6. **Evals.** Add tasks to `evals/datasets/dev.jsonl` and `test.jsonl`, each with a fixture folder and a
   rubric of independently checkable criteria. Record a baseline before changing anything.

Full checklist: [`docs/adapting.md`](docs/adapting.md).

## Extending it

The template stays small on purpose. [`docs/extending.md`](docs/extending.md) lists what was left out and
where each piece plugs in: document search and embeddings, streaming, per-user usage limits, human approval of
tools, staged memory review, a web API, database sessions, OpenTelemetry, conversational evals with a
simulated user, a Meta-Harness outer loop, more providers, and hosted memory.

## Limitations

- The provider adapters are unit-tested against the SDKs' request and response shapes. Run one real
  session per provider before relying on them.
- Model ids in the config are examples. Check them against each vendor's current docs.
- The memory store and session store use `fcntl` file locks, so they run on macOS and Linux but not on Windows.
- Dreaming turns untrusted transcripts into memory. Prompts, the memory policy, redaction, tool
  restrictions and read-only sessions reduce the risk, but they don't remove it. Review personal stores if
  sessions process untrusted input.
- Redaction is pattern-based. It catches what its patterns describe (emails and phone numbers in the
  example), not names or free-text identifiers. The memory policy is the first defence; extend
  `project/redact.py` for your domain's identifiers.
- The file stores suit one machine. For several servers, implement `SessionStore` and `MemoryBackend` on a
  database (see `docs/extending.md`).

## Documentation

- [`docs/architecture.md`](docs/architecture.md): data flow, layer boundaries, why history is append-only
- [`docs/adapting.md`](docs/adapting.md): step-by-step adaptation and checklist
- [`docs/prompting.md`](docs/prompting.md): the rules every prompt follows, and what is enforced in code instead
- [`docs/providers.md`](docs/providers.md): neutral contract, per-provider mapping, adding a provider
- [`docs/extending.md`](docs/extending.md): what was left out on purpose, and where it plugs in
