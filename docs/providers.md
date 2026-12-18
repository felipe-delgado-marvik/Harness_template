# Model providers

Models are built by `harness.llm.make_llm(role_cfg, max_tokens)` from the `models:` section of
`config/harness.yaml`. Each role (`agent`, `worker`, `judge`) picks its own provider, so you can run
the agent on one vendor and dreaming or the judge on another.

```yaml
models:
  agent:  {provider: openai,    model: gpt-6.3-astra,     effort: high}
  worker: {provider: gemini,    model: gemini-3.8-flash,  effort: low}
  judge:  {provider: anthropic, model: claude-haiku-5-5,  effort: low}
```

Install the SDK you need: `uv sync --extra openai`, `--extra gemini` or `--extra all`
(the Anthropic SDK is always installed).

## The neutral contract (`harness/llm/base.py`)

| Concept | Neutral form |
|---|---|
| text | `{"type": "text", "text"}` |
| tool call | `{"type": "tool_call", "id", "name", "input"}` |
| tool result | `{"type": "tool_result", "tool_call_id", "name", "content", "is_error"}` |
| stop reason | `end_turn`, `tool_use`, `max_tokens`, `refusal`, `pause`, `malformed`, `context_full` |
| usage | `input_tokens` (uncached), `output_tokens` (incl. reasoning), `cache_read_tokens`, `cache_write_tokens` |

Every assistant turn also stores `native`, the provider's raw payload. It is replayed verbatim to the
same provider (so thinking signatures, reasoning items and thought signatures survive and history stays
append-only), and ignored by other providers, which rebuild the turn from the neutral blocks.

## Mapping per provider

| | Anthropic (Messages API) | OpenAI (Responses API) | Gemini (`google-genai`) |
|---|---|---|---|
| system | `system` blocks, last one `cache_control` | `instructions` | `config.system_instruction` |
| tools | `tools[].input_schema`, `strict: true` | `{"type":"function", parameters, strict: true}` | `FunctionDeclaration(parameters_json_schema=...)` |
| tool call → | `tool_use` block | `function_call` item (`call_id`, JSON `arguments`) | `Part.function_call` (`id`, `args`) |
| tool result | `tool_result` (`tool_use_id`, `is_error`) | `function_call_output` (`call_id`, `output`) | `Part.function_response` (`id`, `name`, `{"result"\|"error": ...}`) |
| effort | `output_config.effort` | `reasoning.effort` | `ThinkingConfig(thinking_level=...)` |
| history | full messages, `native` = content blocks | `store=False`, `include=["reasoning.encrypted_content"]`, `native` = output items | `native` = model `Content` as JSON |
| refusal | `stop_reason == "refusal"` (+ server fallbacks) | `refusal` content part or `incomplete_details.reason == "content_filter"` | `finish_reason` in SAFETY/… or `prompt_feedback.block_reason` |
| truncation | `max_tokens` | `status == "incomplete"`, reason `max_output_tokens` | `finish_reason == MAX_TOKENS` |
| structured output | `messages.parse(output_format=Model)` | `responses.parse(text_format=Model)` | `response_schema=Model`, `response.parsed` |

`provider_options` are keyed by provider (`{anthropic: {...}, openai: {...}, gemini: {...}}`); each adapter
reads only its own block, so switching `provider:` never sends another vendor's options. Anthropic reads
`fallbacks` and `context_editing`; OpenAI and Gemini merge theirs into the request / `GenerateContentConfig`.

## Sources and verification (December 2026)

- Anthropic: claude-api reference bundled with Claude Code; signatures checked against `anthropic` 2.22.
- OpenAI: developers.openai.com guides (function calling, structured outputs, reasoning) and the
  Responses `create` reference; signature checked against `openai` 3.73.
- Gemini: aistudio.google.com docs (function calling, structured output, thinking) and the
  python-genai README; field names (`parameters_json_schema`, `FinishReason`, `ThinkingLevel`,
  usage metadata) checked against `google-genai` 1.x types.

Model ids and prices change. The ones in `config/harness.yaml` were read from each vendor's pricing page in
December 2026; check them before relying on cost reports.

## Adding a provider

```python
from harness.llm import register_provider

@register_provider("my-vendor")
class MyVendorLLM:
    provider = "my-vendor"
    def __init__(self, role_cfg, max_tokens, client=None): ...
    def create(self, *, system, turns, tools, memory_context=None) -> LLMResponse: ...
    def parse(self, *, system, user, output_model): ...
```

Import the module before `make_llm` runs (for example from your `project/__init__.py`).
