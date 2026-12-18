# How the prompts are written

Prompt rules come from two sources: the aicertguides *Domain 4: Prompt engineering* lessons, and, for what
those lessons don't cover (prompt structure, XML sections, role), Anthropic's prompting guidance. The
memory prompt follows the *Agent memory* report.

| Rule | Source | Applied in |
|---|---|---|
| Explicit categorical criteria: say what to include, what to put elsewhere, what to skip; no vague qualifiers | aicertguides 4.1 | `project/prompts/system.md` `<criteria>`, analyzer `<what_to_store>`, judge `passed` definition |
| 2–4 targeted few-shot examples, each with its reasoning, covering the cases that fail | aicertguides 4.2 | `<examples>` in system, analyzer and judge prompts |
| Structured output via schemas; nullable fields where the source may lack data | aicertguides 4.3 | strict tool schemas; judge `evidence: str \| None` |
| Retry with the specific validation error, not "try again" | aicertguides 4.4 | `<harness_feedback>` numbered errors from the gates |
| Independent instance for review, not self-review in the same session | aicertguides 4.6 | `evals/judge.py` |
| Clear sections in XML tags: role, context, deliverable, criteria, examples, tool guidance | Anthropic prompting guidance | all prompts |
| Say why, give context about the reader and the stakes | Anthropic prompting guidance | `<context>` sections |
| Untrusted content clearly delimited and named as data | Anthropic / Managed Agents security notes | `<untrusted_transcript>`, `<deliverable>` |
| Tell the model what memory is *for*, not fixed procedures ("record only failures" hurts frontier models) | *Agent memory* report | `memory/prompts/guidance.md` |
| Consolidation rules: re-read before edit, append, read back; conflicts never guessed; facts dated | Dreaming cookbook | `dreaming/prompts/analyzer.md`, `organizer.md`, `dreaming/rules.py` |
| What to remember is a domain decision: the project's policy is injected as `<memory_policy>` and overrides general guidance; "when unsure, don't store" | *Agent memory* report; aicertguides 4.1 (explicit criteria) | `project/memory_policy.md`, `dreaming/prompts/default_policy.md` |
| Grounded answers: quote verbatim and cite, or say the sources don't cover it; the claim is checked in code | aicertguides 4.1 + 4.4 | `project/prompts/chat.md` `<answer_rules>`, `harness/validators.py` |

## Things the harness does in code instead of in prompts

Prompt playbooks tuned for one model often hurt another; code mechanisms transfer (Niklaus 2026). So the
deliverable location, output validation, quote verification, JSON repair, loop breaking, memory-write safety,
redaction and user isolation are enforced
in code, and the prompts only describe the task.

## Model-specific notes

- No assistant prefill and no forced `tool_choice` (current Claude models reject them); format comes from
  strict schemas and structured outputs.
- `effort` is set per role in config and translated per provider; prompts don't say "think step by step".
