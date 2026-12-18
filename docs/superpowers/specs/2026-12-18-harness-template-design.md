# Design: harness-template (generic optimized harness + memory with dreaming)

Date: 2026-12-18 · Status: approved

## Intent and why

A template repo that goes with two technical reports (*Harness optimization* and *Agent memory*) in a
presentation. It has two jobs. It shows the reports' findings in code. It is also a reusable starting
point: adapting it to another project should mean editing **one folder** (`project/`) and one config file.

"Optimized" means option A: the harness ships with the mechanisms the research showed to work. It does not
include the Meta-Harness-style outer loop that rewrites the harness.

## Goals

1. A generic agentic harness in Python, with separate layers: loop, context, tools, gates, traces.
2. The deterministic mechanisms from the reports:
   - **Landing gate:** the deliverable must exist at the exact path and name before the run ends.
   - **Validation gate + retry with feedback:** domain validators check the deliverable. On failure, the
     model gets the specific error back.
   - **Tool-call repair:** broken JSON is repaired, and loops (identical repeated calls) are detected.
   - **Context management:** a token limit, truncation or compaction of old tool results, and injection of
     the memory `_index.md`.
   - **Full traces:** JSONL per run, not summaries. Summaries make diagnosis worse.
3. Persistent filesystem memory in the style of Managed Agents memory stores:
   - small files linked with `[[slug]]`, plus `_index.md`
   - versioning
   - `read_only` by default in regular sessions
4. Offline **dreaming**, following the Anthropic cookbook, in two phases:
   - phase 1: one analyzer per transcript, run in parallel groups of about 20
   - phase 2: one organizer over the whole store

   Consolidation rules are implemented in code where possible:
   - **Concurrent writes:** re-read before editing, append, read back, merge.
   - **Duplicates:** merged into the better-named file. The other file is left as a
     `MOVED TO [[slug]]` stub.
   - **Conflicts:** keep the most recent correction and note what it replaced, or write a `CONFLICT:`
     block with both sources and dates. Never guess.
   - **Staleness:** facts are dated and marked superseded, not copied.
   - **Lint:** broken links, orphan pages, store size.
   - **Untrusted data:** transcripts are treated as data. Dreaming agents get no shell and no network.
5. An eval harness with these properties:
   - separate `dev` and `test` splits, with `test` locked
   - scoring by deterministic validators, plus an optional LLM judge with a rubric
   - per-run results (code/config, score, usage and traces) in folders an agent can inspect
6. Prompts that follow the agreed practices:
   - explicit criteria instead of vague qualifiers
   - 2–4 few-shot examples, each with its reasoning
   - structured output via tool use, with nullable fields or an `"unclear"` value
   - retry with the specific error
   - review by an independent instance
   - XML-sectioned structure with a role

   The memory prompt explains **what memory is for**, without fixed rules on how to use it.
7. A working example domain in `project/`, so the template runs end to end.

## Non-goals

- An outer optimization loop (a proposer that rewrites the harness). It is left as a documented extension.
- Real integration with Claude Managed Agents. A `MemoryBackend` interface is left to plug it in.
- RAG or a vector DB, a UI, complex multi-agent orchestration.

## Anti-goals (a failure even if it works)

- Adapting the template requires editing the core (`harness/`, `memory/`, `dreaming/`).
- Prompts with vague instructions ("be careful", "high confidence only").
- Memory written from untrusted input that later sessions trust without checks.
- A bloated harness with modules that don't pay off. Every mechanism can be switched off in config.

## Constraints

- Python ≥ 3.11, the official `anthropic` SDK, minimal dependencies (`pyyaml`, `pydantic`, `pytest`).
- Configurable models. Defaults: `claude-sonnet-5-5` for the agent, `claude-haiku-5-5` for the analyzer,
  organizer and judge.
- Tests of the deterministic parts run without an API key (the LLM is mocked).

## Approaches considered

| Approach | Trade-off | Decision |
|---|---|---|
| **A. Pre-optimized harness + evals** | Simple, adaptable, shows the mechanisms | **Chosen by the user** |
| B. A + Meta-Harness loop | Shows the central thesis, but heavy to run | Dropped (future extension) |
| Language: Python + Anthropic SDK | The ecosystem of the papers and cookbooks | Claude's call, accepted |

## Architecture

```
harness-template/
├── config/harness.yaml        # models, limits, paths, gates on/off   ← adapted
├── project/                   # ← THE ONLY THING THAT IS ADAPTED
│   ├── domain.py              # TaskSpec: deliverable (exact path), success criteria
│   ├── tools.py               # domain tools (@tool decorator)
│   ├── validators.py          # semantic validators for the deliverable
│   └── prompts/system.md, examples.md
├── harness/                   # generic core
│   ├── loop.py                # call → tool execution → stop conditions
│   ├── llm.py                 # thin wrapper over the Anthropic client
│   ├── context.py             # limits, compaction, memory injection
│   ├── tools/registry.py      # schemas from functions, strict
│   ├── tools/repair.py        # JSON repair, loop detection
│   ├── gates.py               # landing gate, validation gate + retry feedback
│   └── tracing.py             # JSONL traces
├── memory/                    # filesystem store, memory tools, guidance prompt
├── dreaming/                  # run.py (CLI), analyzer, organizer, rules.py (deterministic), prompts
├── evals/                     # dev/test datasets, run_eval.py, judge.py + rubric
├── tests/                     # unit tests without the API
└── docs/architecture.md       # diagram + mechanism → report/paper map
```

Flow:
- `python -m harness run "<task>"` runs a session with read-only memory and writes a trace to `runs/`.
- `python -m dreaming.run` reads new transcripts from `runs/` and consolidates them into `memory_store/`
  (read_write).
- `python -m evals.run_eval --split dev` writes scores, usage and traces to `evals/results/<run_id>/`.

## Claude's calls (open to revision)

- **Example domain: "research brief".** The agent reads documents in `workspace/` and writes
  `output/brief.md`. Validators check that the required sections exist and that every claim cites a
  workspace source. Chosen because it exercises the landing gate, validation, memory and dreaming without
  depending on anything external.
- **Language:** the repo is in English (code, prompts, README) so it can be reused.
- **Store versioning:** the previous file is snapshotted into `.versions/` (a local equivalent of `memver_`).
- **Dreaming concurrency:** parallel analyzers with a concurrency limit, and atomic writes with re-read and
  read-back.

## Swappable model provider (user request)

The model is created by a **factory**. It can be Anthropic, OpenAI or Gemini, chosen in config and **per
role** (agent, dreaming worker, judge), without touching the core.

- `harness/llm/base.py` holds the neutral types:
  - `text`, `tool_call` and `tool_result` blocks
  - `LLMResponse`, with a normalized `stop_reason` (`end_turn | tool_use | max_tokens | refusal | pause`)
    and normalized `usage`
  - the `LLMClient` protocol, with `create(...)` and `parse(...)` (structured output via a pydantic model)
- `harness/llm/factory.py` provides `make_llm(role_cfg)`, plus a `@register_provider("name")` registry for
  adding providers.
- Adapters:
  - `anthropic_provider.py` (Messages API)
  - `openai_provider.py` (Responses API)
  - `gemini_provider.py` (`google-genai` SDK)

  The OpenAI and Gemini SDKs are optional extras, imported lazily.
- **History:** each assistant turn stores the neutral blocks **and** the provider's native payload
  (Anthropic thinking signatures, OpenAI reasoning items, Gemini thought signatures).
  - When resending to the same provider, the native payload is used. History stays append-only and no
    reasoning is lost.
  - Saved transcripts are neutral, so dreaming or the judge can use another provider.
- **Provider-specific options** (Anthropic fallbacks and context editing, etc.) live in the role's
  `provider_options`. `effort: low|medium|high` is translated by each adapter.
- **Model ids** for OpenAI and Gemini are set by the user in the config. The ones shipped are examples to
  verify.

## Left to the implementer

These are open, as long as they respect the `project/` vs core separation:
- internal details of compaction
- the exact trace format
- each module's internal structure
