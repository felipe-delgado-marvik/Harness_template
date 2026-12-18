# Chat, sessions, principals, memory policy, quote verification — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkbox syntax.

**Goal:** Add the five generic seams from the spec without growing the adaptation surface.

**Architecture:** `Principal` scopes every path. `run_agent` gains `history` and response validators.
A `SessionStore` plus `chat_turn` sits beside `run_session`. Memory tools address several scoped stores.
Dreaming iterates principals and applies the project's memory policy and redaction.

**Tech Stack:** unchanged (Python ≥ 3.11, pydantic, pyyaml, pytest; provider SDKs).

**Spec:** `docs/superpowers/specs/2026-12-18-chat-multiuser-design.md`

## Global Constraints

- All existing tests keep passing. Task mode with the default principal behaves as before.
- Org and user ids match `^[a-z0-9][a-z0-9_-]{0,63}$`; anything else raises `ValueError`.
- History stays append-only. Tool and validator failures never raise into the loop.
- The only places a user adapts are `project/` and `config/harness.yaml`.

## Review Focus

1. Principal ids with `..`, `/`, uppercase or empty values are rejected before any path is built. (Task 1)
2. User A's tools, memory index, sessions and runs never include user B's. (Tasks 3, 4)
3. Two concurrent `chat_turn` calls on one session: the second save fails clearly and loses nothing. (Task 4)
4. Dreaming for user A writes only into A's personal store, never into shared stores. (Task 5)
5. `forget` without `--yes` deletes nothing, and never touches other principals or shared memory. (Task 6)

---

### Task 1: Principal and scoped paths
Files: `harness/principal.py`, `harness/config.py`, `config/harness.yaml`, `tests/test_principal.py`
- `Principal(org="default", user="default")`: frozen dataclass that validates slugs.
  `scoped(template: str, p: Principal) -> Path` calls `template.format(org=..., user=...)`.
- Config: `memory.path` default `memory_store/{org}/users/{user}`; `memory.shared_paths: list[str]`
  default `["memory_store/{org}/shared"]`; `paths.runs` default `runs/{org}/{user}`;
  `sessions: SessionsCfg(path="sessions/{org}/{user}")`.
- `discover_principals(template: str) -> list[Principal]`: globs `{org}`/`{user}` as `*`, then parses and
  validates the matches.
- Tests:
  - rejects bad ids
  - formats templates
  - templates without placeholders pass through
  - discover finds and skips invalid directory names

### Task 2: Conversation-capable loop and validator library
Files: `harness/loop.py`, `harness/project.py`, `harness/validators.py`, `tests/test_loop_chat.py`, `tests/test_validators.py`
- `run_agent(message, *, history: list[Turn] | None = None, response_validators: list[Callable[[str], list[str]]] = [], ...)`.
  Turns are `history + [user message]`. Response validators run on the final assistant text when the model
  ends its turn, after the artifact gates. `RunResult.reply` holds the final assistant text.
- `Project` gains `response_validators: list = []`, `chat_system_prompt: str | None = None`,
  `memory_policy: str | None = None` and `redact: Callable[[str], str] | None = None`.
  All default, so existing projects are unaffected.
- `verify_quotes(text: str, sources_root: Path) -> list[str]` with
  `QUOTE = r'"([^"\n]{12,})"\s*\[source:\s*([^\]]+?)\s*\]'`. Matching normalises whitespace and curly quotes.
  Errors name the quote and the file. Citations that escape the root are errors.
  `quotes_verified(root) -> Callable[[str], list[str]]`.
- Tests:
  - history is prefixed and the original turns are unchanged
  - response-validator feedback, then success
  - `reply` is set
  - verify_quotes: ok, missing quote, missing file, escape, whitespace-normalised match

### Task 3: Layered memory, principal-aware sessions in run_session
Files: `memory/tools.py`, `memory/store.py`, `harness/context.py`, `harness/loop.py`, `tests/test_memory_layers.py`
- `memory_tools(stores: dict[str, MemoryStore])`. Keys are `"personal"` and `"shared:<name>"`. Inputs take
  `scope` (an enum of the keys). Write tools exist only for read_write stores and only for scope `personal`.
- `MemoryStore(..., write_filter: Callable[[str], str] | None)` is applied to the content of write and append.
- `ContextManager.memory_context(indexes: dict[str, str])` returns one `<memory_index scope="...">` block per
  non-empty index, with the close tag escaped.
- `run_session(task, cfg, llm=None, principal=Principal())` uses scoped paths. It also exports
  `open_memory(cfg, principal, personal_access) -> dict[str, MemoryStore]`.
- Tests:
  - shared stores are always read-only
  - scope enum, view and search across scopes
  - sessions for A and B see only their own index
  - runs land under `runs/{org}/{user}`

### Task 4: Sessions and chat_turn
Files: `harness/sessions.py`, `harness/chat.py`, `harness/__main__.py`, `tests/test_sessions.py`, `tests/test_chat.py`
- `SessionRecord(id, principal, turns: list[Turn], version: int, created, updated)`.
- `SessionStore` Protocol: `create(p) -> SessionRecord`, `load(p, id) -> SessionRecord`,
  `save(rec) -> SessionRecord` (raises `SessionConflict` if the stored version differs; increments the version),
  `list(p) -> list[str]`.
- `FileSessionStore(cfg)` stores `scoped(cfg.sessions.path, p)/<id>.json`, with a flock and an atomic write.
  Ids are `uuid4().hex`, validated as hex.
- `chat_turn(message, cfg, principal=Principal(), session_id=None, llm=None, store=None) -> ChatResult(session_id, reply, status, run_dir)`.
  It loads or creates the session and runs the agent with `history` and the chat prompt. There is no
  deliverable; the project's response validators apply. It saves the session, writes the run transcript and
  `session.json` meta (`session_id`, `principal`, `history_len`).
- CLI `python -m harness chat [--org --user --session]`: a REPL.
- Tests:
  - create, load and save versions
  - conflict raised
  - A cannot load B's session (not found)
  - chat_turn persists and resumes (second call sees the first exchange in history)
  - run meta written

### Task 5: Dreaming per principal with project memory policy
Files: `dreaming/run.py`, `dreaming/transcripts.py`, `dreaming/prompts/analyzer.md`, `dreaming/prompts/default_policy.md`, `tests/test_dream_principals.py`
- `dream(cfg, llm=None, principal: Principal | None = None, ...)`. With None, it covers every discovered
  principal. Each principal gets its own personal store, opened read_write with `write_filter=project.redact`,
  plus its own state file inside its runs directory.
- Session-aware pending: per session, only the newest pending transcript is analyzed. The state records
  `analyzed_turns[session_id]`. `render_transcript(path, start_turn=0)` marks earlier turns as
  "already analyzed".
- The analyzer system prompt is `analyzer.md` + `<memory_policy>` (the project policy, or the default).
- Tests:
  - writes go only to A's store
  - shared stores are untouched
  - redaction applied
  - two runs of one session produce one analyzer call
  - the policy text is in the system prompt
  - the earlier-turns marker is present

### Task 6: forget
Files: `harness/lifecycle.py`, `harness/__main__.py`, `tests/test_forget.py`
- `forget(cfg, principal, dry_run=True) -> list[Path]` covers the personal memory dir, the sessions dir and the
  runs dir (which includes the dreaming state).
- The CLI requires `--yes` to delete; otherwise it prints what would be deleted.
- Tests:
  - a dry run deletes nothing
  - only the target principal is deleted
  - shared memory is untouched

### Task 7: Example project and docs
Files: `project/__init__.py`, `project/prompts/chat.md`, `project/memory_policy.md`, `README.md`, `docs/*.md` (+ `docs/extending.md`)
- Example: a chat prompt for Q&A over the workspace sources that quotes verbatim, plus
  `response_validators=[quotes_verified(workspace)]`. Add the memory policy and an email/phone redactor.
- Docs: chat usage, principals, sessions, `forget`, memory layers, and `extending.md` with the non-goals and
  where each plugs in.
- Verify: `uv run pytest`.
