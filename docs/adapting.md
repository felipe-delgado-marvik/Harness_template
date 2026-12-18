# Adapting the template to a new project

You edit `project/`, `workspace/`, `evals/datasets` + `evals/fixtures`, and `config/harness.yaml`.
You do not edit `harness/`, `memory/` or `dreaming/`.

1. **Define the deliverable** in `project/__init__.py`: its exact path (`TaskSpec.deliverable`) and where
   misplaced drafts might land (`search_roots`). Keep `get_project(cfg)` building everything from `cfg.paths`,
   so evals can point each task at its own workspace.
2. **Write the tools** in `project/tools.py`: one pydantic input model per tool (optional fields as
   `X | None`), descriptions that say *when* to use the tool, and a sandbox for every path.
3. **Write validators** in `project/validators.py`: functions `Path -> list[str]` that return specific,
   fixable errors ("missing section '## Sources'"), never "looks wrong". These are what the landing and
   validation gates feed back to the model. For chat mode, add `response_validators`: functions
   `str -> list[str]` over the reply. `harness.validators.quotes_verified(root)` is ready to use.
4. **Write the prompts** following `docs/prompting.md`: `project/prompts/system.md` for task mode and/or
   `chat.md` for chat mode (`chat_system_prompt`). Each has role, context, explicit include/skip criteria,
   2–4 examples each with a `Reasoning:` line, and tool guidance. If the project is chat-only, set
   `TaskSpec(deliverable=None)`.
5. **Set the memory policy** in `project/memory_policy.md`: what a future session with the same user
   needs, and what must never be stored (third-party personal data, document content, secrets). Add your
   domain's identifiers to `project/redact.py`. Put firm-wide knowledge in the shared store
   (`memory_store/<org>/shared/`), not in prompts.
6. **Write eval tasks**: a few `dev` tasks and at least one `test` task, each with a fixture folder and a
   rubric of independently checkable criteria. Run `python -m evals --split dev` before and after every change.

Then choose models per role in `config/harness.yaml`, and switch off any mechanism you don't want.

## Checklist

- [ ] The deliverable path in the prompt matches `TaskSpec.deliverable`.
- [ ] Every tool rejects paths outside its sandbox.
- [ ] Every validator error tells the model exactly what to change.
- [ ] The prompt has no vague qualifiers ("be careful", "high quality only").
- [ ] `uv run pytest` passes; `python -m evals --split dev` gives a baseline you record.
- [ ] Sessions keep memory `read_only`; only `python -m dreaming` writes to it.
- [ ] The principal comes from authentication, not from user input.
- [ ] Per-user paths in `config/harness.yaml` contain `{user}` (otherwise `forget` skips them as shared).
- [ ] `memory_policy.md` names what must never be stored in your domain, and `redact.py` catches the
      identifiers that can be matched by pattern.
