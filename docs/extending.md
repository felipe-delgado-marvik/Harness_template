# Extending the template

The template ships the seams that almost every project needs and that are expensive to retrofit:
principals, sessions, chat mode, layered memory, gates. Everything below was left out on purpose. Each
entry says where it plugs in, so adding it doesn't require touching the core in more than one place.

| Need | Where it plugs in | Notes |
|---|---|---|
| **Search over many documents (embeddings, BM25, hybrid)** | A project tool in `project/tools.py` (`search_documents(query) -> passages with file + line`) | Keep the passages citable as `[source: path]` so `verify_quotes` still works. Grep or ripgrep is enough for small corpora; add a vector index only when evals show recall problems. |
| **Memory search beyond substring match** | Implement `memory.store.MemoryBackend` or wrap `MemoryStore.search` | Memory stays small by design (dreaming consolidates it), so substring search usually holds longer than expected. |
| **Streaming replies** | A `create_stream()` method on the adapters in `harness/llm/*_provider.py`; `chat_turn` forwards text deltas to a callback | Run the gates on the final text as today. Show the streamed text as a draft until the response gate passes, because a failed gate means the model answers again. |
| **Budgets and rate limits per user** | Wrap `chat_turn` / `run_session`; the cost is in `RunResult.cost_usd` and `runs/<org>/<user>/*/result.json` | Check before the call (quota left?) and record after it. Add `max_cost_usd` to `HarnessConfig` if you want the loop itself to stop. |
| **Human approval of risky tools** | A wrapper around `Tool.fn` in `project/tools.py` that returns `ToolResult("pending approval", is_error=True)` and records a request | The loop already handles tool errors; the approval UI lives outside the harness. |
| **Review before memory changes go live (staging)** | Point dreaming at a staging store (`memory.path` → a `staging/` template) and promote with a copy after review | `MemoryStore` keeps versions under `.versions/`, so a diff tool only needs two folders. |
| **Web API / multi-tenant service** | A thin FastAPI (or similar) layer: authenticate → build `Principal(org, user)` → `chat_turn(...)` | The principal must come from authentication, never from the request body. Return 409 on `SessionConflict`. Swap `FileSessionStore` for a database by implementing `SessionStore`. |
| **Database sessions** | Implement the `SessionStore` protocol in `harness/sessions.py` | Keep the version check (`UPDATE ... WHERE version = ?`) so concurrent requests stay safe. |
| **OpenTelemetry / external tracing** | `harness/tracing.Tracer.event` is the one place every event goes through | Export the same events as spans; keep the raw JSONL, which dreaming and evals read. |
| **Conversational evals (simulated user)** | A new runner in `evals/` that drives `chat_turn` with a second model playing the user, then judges the whole conversation | Reuse `evals/judge.py` with a rubric over the transcript; keep the dev/test split and the test lock. |
| **Outer optimization loop (Meta-Harness)** | A proposer agent that edits `project/` and `config/harness.yaml`, runs `python -m evals --split dev`, and keeps a candidate only if it beats the best | Everything it needs is on disk: code, summaries, per-task results, full traces. Unlock the test split only at the end. |
| **Another model provider** | A class with `create()` and `parse()` decorated with `@register_provider("name")` | See `docs/providers.md`. |
| **Hosted memory (e.g. Claude Managed Agents memory stores)** | Implement `memory.store.MemoryBackend` | Keep personal and shared scopes as separate stores. |
| **Windows** | Replace the `fcntl` locks in `memory/store.py` and `harness/sessions.py` (e.g. `portalocker`) | Everything else is portable. |

## Rules of thumb

- Add a mechanism only when an eval shows it helps, and give it a switch in `config/harness.yaml`.
- Deterministic code beats prompt instructions for anything that can be checked: validators, redaction,
  path scoping and budgets all belong in code.
- Keep the adaptation surface at `project/` + `config/harness.yaml`. If a project needs to edit the core,
  that usually means a seam is missing; add the seam rather than the special case.
