# Design: chat mode, sessions, principals, project memory policy, quote verification

Date: 2026-12-18 · Status: approved in conversation ("dale, avanzá con esas cinco")

## Intent

The template is a starting point, not a framework. Add only the seams that almost every project needs,
that are expensive to retrofit, and that are cheap to delete or ignore. A legal chatbot for several
lawyers at once (private memory per lawyer, storing only what is needed) is the driving example, but every
change is generic. The example project must keep working unchanged in task mode for a single default user.

## Goals (the five)

1. **Chat mode in the core.** `run_agent` can continue from earlier turns. Gates split into *artifact*
   validators (`Path -> list[str]`, today's) and *response* validators (`str -> list[str]`) on the final
   assistant text. The feedback mechanism is the same.
2. **Sessions.** `SessionStore` interface plus a JSON file implementation. Sessions are scoped per
   principal and use optimistic concurrency (a version check), so two requests on one session cannot
   silently overwrite each other. `chat_turn(principal, session_id, message)` loads, runs, saves and
   replies. `python -m harness chat` is a minimal REPL.
3. **Principal.** `Principal(org, user)` is passed through every run. The org and user values are validated
   slugs (path-safe). Config paths are templates (`memory_store/{org}/users/{user}`,
   `runs/{org}/{user}`, `sessions/{org}/{user}`). Memory is layered: the personal store (only dreaming
   writes it) plus shared stores (read-only, human-curated). The default principal `default/default` keeps
   single-user projects unchanged.
4. **Project-owned memory policy.** `project/memory_policy.md` says what to store and what never to
   store; it is injected into the dreaming analyzer prompt. An optional `redact(text) -> text` hook is
   applied deterministically to every memory write made by dreaming. `python -m harness forget --org --user`
   deletes a principal's memory (including versions), sessions, runs and dreaming state.
5. **Quote verification validator.** `harness/validators.py` provides
   `verify_quotes(text, sources_root) -> list[str]`, which checks that each `"quote" [source: path]` exists
   verbatim (whitespace-normalised) in the cited file. The example's chat prompt uses it as a response
   validator.

## Non-goals

These are listed in `docs/extending.md` with where they plug in: retrieval/embeddings, streaming,
budgets/rate limits, human approval of tools, dreaming review/staging, web API and auth,
OpenTelemetry, conversational evals with simulated users, and a Meta-Harness outer loop.

## Anti-goals

- Making the adaptation surface bigger than `project/` + `config/harness.yaml`.
- Any path where user A can read or write user B's memory, sessions or runs.
- Memory content that does not pass the project's policy and redaction.

## Decisions (Claude's calls)

- **Dreaming per principal.** Principals are discovered from the runs template. Chat runs store the
  full session transcript plus `session_id`. Dreaming analyzes only the latest pending transcript of each
  session; turns already analyzed are marked as earlier context, so their lessons are not stored twice.
- **Memory tools take a scope.** `memory_view(scope: personal|shared:<name>, path)`. `memory_search`
  searches all scopes. The system prompt gets one `<memory_index scope="...">` block per store.
- **Separate chat prompt.** Projects may provide a `chat_system_prompt`; it falls back to `system_prompt`.
- **Best practices kept:**
  - Code over prompts.
  - Append-only history.
  - Untrusted data delimited.
  - Explicit criteria plus examples with reasoning in prompts.
  - The memory prompt says what memory is for.
  - A minimal-retention policy: only what a future session needs.
