# Architecture

```
                 config/harness.yaml (models per role, switches)        project/ (tools, validators,
                              │                                          deliverable, prompt)
                              ▼                                                   │
 task ──► run_session ──► run_agent loop ──────────────────────────────────────◄─┘
            │               │  1. llm.create(system, turns, tools, memory_index)    ◄── harness/llm factory
            │               │  2. tool calls → registry (repair, validate, never raise)
            │               │     → loop detector → clip long output → ONE user turn
            │               │  3. end of turn → landing gate → validation gate
            │               │     → <harness_feedback> with specific errors (bounded)
            │               ▼
            │           runs/<run-id>/  trace.jsonl · transcript.json · result.json
            │                                │
            │   memory_store/ (read_only) ◄──┼── dreaming (nightly)
            └── _index.md in system prompt   │     phase 1: analyzer per transcript (parallel, worker model)
                                             │     phase 2: organizer: merge, MOVED stubs, links, _index.md
                                             ▼     rules.py: CONFLICT / superseded / lint (deterministic)
                                     next session reads the improved memory

 evals/: dev.jsonl ─► copy fixture → run_session → landed? validators? judge (fresh instance)
                       → evals/results/<run-id>/{results.jsonl, summary.json, config.snapshot.yaml, traces}
         test.jsonl is locked (--unlock-test for the final check only)
```

## Chat mode, principals and memory scopes

```
 authenticated request ─► Principal(org, user) ─► for_principal(cfg): fills {org}/{user} in every path
        │
        ▼
 chat_turn(message, session_id) ─► SessionStore.load ─► run_agent(history + message, chat prompt)
        │                                                  end of turn ─► response gate (e.g. verify_quotes)
        ▼                                                  ─► <harness_feedback> with specific errors
 SessionStore.save (version check) ─► runs/<org>/<user>/chat-*/ {transcript.json, session.json, trace.jsonl}

 memory_store/<org>/users/<user>/   personal: read_only in sessions, written only by that user's dream
 memory_store/<org>/shared/         shared:   read_only for every agent, curated by people

 dreaming, per principal:  newest transcript per session (earlier turns = context only)
                           analyzer prompt + <memory_policy> (project) ─► memory tools ─► redact() ─► personal store
```

Task mode (`run_session`) uses the same principal scoping; single-user projects run as `default/default`.

## Boundaries

| Layer | Knows about | Never knows about |
|---|---|---|
| `harness/` | neutral turns, tools, gates, config | the domain, any provider SDK (outside `harness/llm/*_provider.py`) |
| `harness/llm/` | provider SDKs, translation to/from neutral types | tools' meaning, memory, the domain |
| `project/` | the domain: tools, validators, deliverable, prompt | providers, memory internals |
| `memory/` | files, locks, versions, scopes | who writes or why |
| `harness/principal.py`, `sessions.py`, `chat.py` | principals, path templates, session records | authentication (the caller builds the principal) |
| `dreaming/` | transcripts, memory, consolidation rules | the project's tools (dreaming agents never get them) |
| `evals/` | datasets, fixtures, judge | how the agent works inside |

## Why history is append-only

Current reasoning models attach signed reasoning to their turns (Anthropic thinking signatures, OpenAI
reasoning items, Gemini thought signatures). Editing or dropping earlier turns breaks them, and full
rewrites of context lose detail (ACE's "context collapse"). So the loop only appends; long tool output is
clipped *before* it enters history, with the full text saved to `runs/<id>/tool_outputs/`. Server-side
clearing (Anthropic `context_editing`) is available as an opt-in.

## Stop conditions

`done` (gates passed: deliverable written during this run, and/or the reply passed the response validators) · `gate_failed` (feedback rounds exhausted) ·
`loop_detected` (same call 2 × `loop_repeat_limit` times) · `refusal` · `context_exceeded` · `max_turns` ·
`error` (a model call failed; the trace and transcript are still saved).

Anthropic requests use automatic prompt caching of the growing history (`cache_control` at the top level),
so a long session pays the cached rate for earlier turns.
