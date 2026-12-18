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
   validation gates feed back to the model.
4. **Write the system prompt** in `project/prompts/system.md` following `docs/prompting.md`: role, context,
   deliverable, explicit include/skip criteria, 2–4 examples each with a `Reasoning:` line, tool guidance.
5. **Write eval tasks**: a few `dev` tasks and at least one `test` task, each with a fixture folder and a
   rubric of independently checkable criteria. Run `python -m evals --split dev` before and after every change.

Then choose models per role in `config/harness.yaml`, and switch off any mechanism you don't want.

## Checklist

- [ ] The deliverable path in the prompt matches `TaskSpec.deliverable`.
- [ ] Every tool rejects paths outside its sandbox.
- [ ] Every validator error tells the model exactly what to change.
- [ ] The prompt has no vague qualifiers ("be careful", "high quality only").
- [ ] `uv run pytest` passes; `python -m evals --split dev` gives a baseline you record.
- [ ] Sessions keep memory `read_only`; only `python -m dreaming` writes to it.
