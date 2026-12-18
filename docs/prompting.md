# How the prompts are written

Every prompt in the template follows the same rules. Follow them when you write your own prompts in
`project/prompts/` or `project/memory_policy.md`.

| Rule | Applied in |
|---|---|
| Explicit categorical criteria: say what to include, what to put elsewhere, what to skip; no vague qualifiers | `project/prompts/system.md` `<criteria>`, analyzer `<what_to_store>`, judge `passed` definition |
| 2–4 targeted few-shot examples, each with its reasoning, covering the cases that fail | `<examples>` in the system, chat, analyzer and judge prompts |
| Structured output via schemas; nullable fields where the source may lack data | strict tool schemas; judge `evidence: str \| None` |
| Retry with the specific validation error, not "try again" | `<harness_feedback>` numbered errors from the gates |
| An independent instance reviews; no self-review in the same session | `evals/judge.py` |
| Clear sections in XML tags: role, context, deliverable, criteria, examples, tool guidance | all prompts |
| Say why, and give context about the reader and the stakes | `<role>` and `<context>` sections |
| Untrusted content clearly delimited and named as data | `<untrusted_transcript>`, `<deliverable>` |
| Tell the model what memory is *for*, not fixed procedures | `memory/prompts/guidance.md` |
| Consolidation rules: re-read before editing, prefer appending, read back; never guess at conflicts; date facts | `dreaming/prompts/analyzer.md`, `organizer.md`, `dreaming/rules.py` |
| What to remember is a domain decision: the project's policy is injected as `<memory_policy>` and overrides the general guidance; when unsure, don't store it | `project/memory_policy.md`, `dreaming/prompts/default_policy.md` |
| Grounded answers: quote verbatim and cite, or say the sources don't cover it; the quotes are checked in code | `project/prompts/chat.md` `<answer_rules>`, `harness/validators.py` |

## Things the harness does in code instead of in prompts

A prompt playbook tuned for one model often hurts another, while code mechanisms carry over between
models. So these are enforced in code:

- deliverable location
- output validation
- quote verification
- JSON repair
- loop breaking
- memory-write safety
- redaction
- user isolation

The prompts only describe the task.

## Model-specific notes

- No assistant prefill and no forced `tool_choice` (current Claude models reject both). The output format
  comes from strict schemas and structured outputs.
- `effort` is set per role in the config and translated for each provider. Prompts don't say "think step
  by step".
