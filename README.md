# harness-template

A small, reusable agent harness that puts the findings of two research reports into code:

- **Harness optimization** — much of what an agent achieves depends on the code around the model:
  what it sees, which tools it has, how calls run, and when it stops.
- **Agent memory** — memory isn't written once, it is consolidated: sessions read a small curated store,
  and an offline *dreaming* pass rereads finished transcripts to correct and reorganize it.

It runs on **Anthropic, OpenAI or Gemini**, chosen per role in one config file. To use it for a new
project you change **one folder (`project/`) and one file (`config/harness.yaml`)**.

## Quickstart

```bash
uv sync                      # add --extra openai / --extra gemini / --extra all for other providers
ant auth login               # or set ANTHROPIC_API_KEY (OPENAI_API_KEY / GEMINI_API_KEY for the others)

uv run python -m harness run "Write a brief on the sources in the workspace."
uv run python -m dreaming    # consolidate memory from finished runs (cron it nightly)
uv run python -m evals --split dev
uv run pytest                # 120+ tests, no credentials needed
```

A session writes `output/brief.md` and a full trace to `runs/<run-id>/` (`trace.jsonl`,
`transcript.json`, `result.json`, clipped tool outputs).

Switch the agent to another vendor by editing two lines:

```yaml
models:
  agent: {provider: openai, model: gpt-6.3-astra, effort: high}
```

## Layout

```
config/harness.yaml   models per role, budgets, paths, every mechanism's on/off switch   ← edit
project/              tools, validators, deliverable, system prompt, sample workspace     ← edit
harness/              agent loop, gates, context, tool registry, tracing, LLM factory
  llm/                neutral types + adapters: anthropic, openai, gemini (+ register your own)
memory/               file-based memory store + memory tools + memory guidance prompt
dreaming/             analyzer (per transcript) + organizer (whole store) + deterministic rules
evals/                dev/test datasets, fixtures, isolated runs, independent judge
docs/                 architecture, adapting, prompting, providers
```

## What each mechanism is and where it comes from

| Mechanism | Where | Source |
|---|---|---|
| Landing gate: the deliverable must exist at the exact path; a single misplaced candidate is moved there | `harness/gates.py` | Niklaus 2026, *Don't Train the Model, Evolve the Harness* (largest single gain, zero tokens) |
| Validation gate returning a numbered list of specific errors | `harness/gates.py`, `project/validators.py` | aicertguides 4.4 (retry with the specific error); Niklaus (validate before finishing) |
| Tool-call JSON repair and repeated-call loop breaking | `harness/tools/repair.py`, `harness/loop.py` | Niklaus (`toolcall_json_repair`, loop fixes) |
| Code over prompt tweaks: deterministic mechanisms, each switchable | whole core, `config/harness.yaml` | Niklaus (code transfers across models); RRSI (prune what doesn't pay) |
| Full raw traces per run, never summaries | `harness/tracing.py` | Meta-Harness (summaries scored worse than raw traces) |
| Append-only history; tool output clipped before it enters context | `harness/context.py`, `harness/loop.py` | ACE (full rewrites collapse context); provider rules on preserved reasoning |
| Strict tool schemas, nullable optional fields | `harness/tools/registry.py` | aicertguides 4.3 |
| Memory as small linked files with an index, read-only in sessions | `memory/` | Anthropic memory stores docs; Karpathy's LLM wiki |
| Memory prompt explains *what memory is for*, not fixed rules | `memory/prompts/guidance.md` | Anthropic, *The components of agent memory* |
| Dreaming: analyzer per transcript, organizer over the store, conflict/staleness/duplicate rules | `dreaming/` | Anthropic cookbook, *Dreaming with a dynamic workflow* |
| Transcripts treated as untrusted data; dreaming agents have no shell or network | `dreaming/` | Managed Agents memory-store security notes |
| Locked test split, isolated workspaces, cost per run | `evals/` | Meta-Harness; RRSI |
| Independent judge (fresh instance) that must quote evidence | `evals/judge.py` | aicertguides 4.6 |
| Model factory with neutral types; native reasoning payloads replayed per provider | `harness/llm/` | see `docs/providers.md` |

## Adapting it

See [`docs/adapting.md`](docs/adapting.md). In short: replace the tools, validators, deliverable and
prompt in `project/`, put sample inputs in `workspace/`, write a few eval tasks, and run the evals before
and after every change.

## Extending it

- **Outer optimization loop (Meta-Harness style).** Everything a proposer agent needs is already on disk:
  code, `evals/results/<run>/summary.json`, `results.jsonl` and every trace. A proposer can edit
  `project/` and `config/harness.yaml`, run `python -m evals --split dev`, and keep a candidate only if it
  beats the current best; the test split stays locked until the end.
- **Hosted memory.** `memory.store.MemoryBackend` is the interface to implement for Claude Managed Agents
  memory stores or any other backend.
- **More providers.** `@register_provider("name")` — see `docs/providers.md`.
