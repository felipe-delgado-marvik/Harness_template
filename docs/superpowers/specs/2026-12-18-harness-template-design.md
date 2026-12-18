# Diseño: harness-template (harness genérico optimizado + memoria con dreaming)

Fecha: 2026-12-18 · Estado: borrador para aprobación

## Intención y por qué

Repo template que acompaña dos informes técnicos (*Harness optimization* y *Agent memory*) en una presentación.
Tiene que mostrar en código los hallazgos de los informes y servir de punto de partida reutilizable:
adaptarlo a otro proyecto debe requerir tocar **una sola carpeta** (`project/`) y un archivo de config.

"Optimizado" = opción A: el harness ya trae los mecanismos que la investigación mostró que funcionan
(no incluye el loop externo tipo Meta-Harness que reescribe el harness).

## Objetivos

1. Harness agéntico genérico en Python con capas separadas: loop, contexto, tools, gates, trazas.
2. Mecanismos deterministas de los informes:
   - **Landing gate**: el entregable debe existir en la ruta/nombre exactos antes de terminar (Niklaus 2026).
   - **Validation gate + retry con feedback**: validadores semánticos del dominio; si fallan, se devuelve al modelo el error concreto (guía 4.4).
   - **Tool-call repair**: reparación de JSON roto y detección de loops (llamadas idénticas repetidas).
   - **Context management**: presupuesto de tokens, truncado/compactación de resultados de tools viejos, inyección del `_index.md` de memoria.
   - **Trazas completas** JSONL por run (no resúmenes: Meta-Harness muestra que los resúmenes empeoran el diagnóstico).
3. Memoria persistente en filesystem estilo Managed Agents memory stores: archivos chicos enlazados con `[[slug]]`, `_index.md`, versionado, modo `read_only` por defecto en sesiones normales.
4. **Dreaming** offline (cookbook de Anthropic): fase 1, un analyzer por transcript (en grupos ~20, en paralelo); fase 2, un organizer sobre todo el store. Reglas de consolidación implementadas en código donde se puede:
   - escrituras concurrentes: releer antes de editar, append, read-back, merge;
   - duplicados → se fusionan en el archivo mejor nombrado, el otro queda como stub `MOVED TO [[slug]]`;
   - conflictos → se conserva la corrección más reciente anotando qué reemplazó, o `CONFLICT:` con ambas fuentes y fechas; nunca adivinar;
   - staleness → hechos fechados y marcados como superseded, no copiados;
   - lint: links rotos, páginas huérfanas, tamaño del store.
   - Transcripts tratados como datos no confiables (sin shell ni red para los agentes de dreaming).
5. Harness de evaluación: `dev` y `test` separados (test bloqueado), scoring por validadores deterministas + juez LLM con rúbrica opcional, resultados por run con código/config, score, costo y trazas, en carpetas que un agente pueda inspeccionar.
6. Prompts escritos según la guía aicertguides Domain 4 (criterios explícitos en vez de calificativos vagos; few-shot de 2–4 ejemplos con razonamiento; salida estructurada vía tool_use con campos nullable / `"unclear"`; retry con error específico; revisión con instancia independiente) y, para lo que esa guía no cubre (estructura del system prompt, etiquetas XML, rol), la guía oficial de Anthropic. El prompt de memoria explica **para qué** sirve la memoria, sin reglas fijas de cómo usarla (informe *Agent memory*).
7. Un dominio de ejemplo funcionando en `project/`, para que el template corra de punta a punta.

## No-objetivos

- Loop externo de optimización (proposer que reescribe el harness) — queda como extensión documentada.
- Integración real con Claude Managed Agents (se deja una interfaz `MemoryBackend` para enchufarla).
- RAG / vector DB, UI, orquestación multi-agente compleja.

## Anti-objetivos (fallaría aunque funcione)

- Que adaptar el template obligue a editar el core (`harness/`, `memory/`, `dreaming/`).
- Prompts con instrucciones vagas ("sé cuidadoso", "solo alta confianza").
- Memoria escrita desde input no confiable que las sesiones siguientes confíen sin control.
- Un harness inflado con módulos que no aportan: cada mecanismo se puede apagar por config.

## Restricciones

- Python ≥ 3.11, SDK oficial `anthropic`, dependencias mínimas (`pyyaml`, `pydantic`, `pytest`).
- Modelos configurables; defaults: `claude-sonnet-5-5` (agente), `claude-haiku-5-5` (analyzer/organizer/juez).
- Tests de las partes deterministas corren sin API key (LLM mockeado).

## Enfoques considerados

| Enfoque | Trade-off | Decisión |
|---|---|---|
| **A. Harness pre-optimizado + evals** | Simple, adaptable, muestra los mecanismos | **Elegido por el usuario** |
| B. A + loop Meta-Harness | Muestra la tesis central pero pesado y caro de correr | Descartado (extensión futura) |
| Lenguaje: Python + SDK Anthropic | Ecosistema de los papers/cookbooks | Decisión de Claude, aceptada |

## Arquitectura

```
harness-template/
├── config/harness.yaml        # modelos, presupuestos, rutas, gates on/off   ← se adapta
├── project/                   # ← LO ÚNICO QUE SE ADAPTA
│   ├── domain.py              # TaskSpec: entregable (ruta exacta), criterios de éxito
│   ├── tools.py               # tools del dominio (decorador @tool)
│   ├── validators.py          # validadores semánticos del entregable
│   └── prompts/system.md, examples.md
├── harness/                   # core genérico
│   ├── loop.py                # llamada → ejecución de tools → condiciones de stop
│   ├── llm.py                 # wrapper fino del cliente Anthropic
│   ├── context.py             # presupuesto, compactación, inyección de memoria
│   ├── tools/registry.py      # schemas desde funciones, strict
│   ├── tools/repair.py        # reparación JSON, detección de loops
│   ├── gates.py               # landing gate, validation gate + retry feedback
│   └── tracing.py             # trazas JSONL
├── memory/                    # store en filesystem, tools de memoria, prompt de guía
├── dreaming/                  # run.py (CLI), analyzer, organizer, rules.py (determinista), prompts
├── evals/                     # datasets dev/test, run_eval.py, judge.py + rúbrica
├── tests/                     # unit tests sin API
└── docs/architecture.md       # diagrama + mapa mecanismo → informe/paper
```

Flujo: `python -m harness run "<tarea>"` → sesión con memoria read_only → traza en `runs/`.
`python -m dreaming.run` → lee transcripts nuevos de `runs/`, consolida en `memory_store/` (read_write).
`python -m evals.run_eval --split dev` → scores + costo + trazas en `evals/results/<run_id>/`.

## Decisiones de Claude (revisables)

- Dominio de ejemplo: "research brief" — el agente lee documentos en `workspace/` y escribe `output/brief.md`; validadores chequean que existan secciones requeridas y que cada afirmación cite una fuente del workspace. Elegido porque ejercita landing gate, validación, memoria y dreaming sin depender de nada externo.
- Repo en inglés (código, prompts, README) para que sea reutilizable; si se prefiere español, cambiar.
- Versionado del store: snapshot del archivo previo en `.versions/` (equivalente local a `memver_`).
- Concurrencia en dreaming: `asyncio` con semáforo; escrituras atómicas con re-read/read-back.

## Proveedor de modelo intercambiable (pedido del usuario, 2026-12-18)

El modelo se crea con una **factory** y puede ser Anthropic, OpenAI o Gemini, elegido por config y **por rol**
(agente, worker de dreaming, juez), sin tocar el core.

- `harness/llm/base.py`: tipos neutrales (bloques `text`, `tool_call`, `tool_result`; `LLMResponse` con
  `stop_reason` normalizado `end_turn | tool_use | max_tokens | refusal | pause`; `usage` normalizado) y el
  protocolo `LLMClient` con `create(...)` y `parse(...)` (salida estructurada con un modelo pydantic).
- `harness/llm/factory.py`: `make_llm(role_cfg)` + registro `@register_provider("name")` para sumar proveedores.
- Adaptadores: `anthropic_provider.py` (Messages API), `openai_provider.py` (Responses API),
  `gemini_provider.py` (SDK `google-genai`). SDKs de OpenAI/Gemini como extras opcionales, importados lazy.
- Historial: cada turno del asistente guarda los bloques neutrales **y** el payload nativo del proveedor
  (firmas de thinking de Anthropic, reasoning items de OpenAI, thought signatures de Gemini). Al reenviar al
  mismo proveedor se usa el nativo (append-only, sin perder razonamiento); los transcripts guardados son
  neutrales, así dreaming o el juez pueden usar otro proveedor.
- Opciones específicas (fallbacks y context editing de Anthropic, etc.) viven en `provider_options` del rol;
  `effort: low|medium|high` se traduce en cada adaptador.
- Los ids de modelo y precios de OpenAI/Gemini los define el usuario en la config (se dejan ejemplos a verificar).

## Lo que queda al implementador

Detalles internos de compactación, formato exacto de trazas, y estructura interna de cada módulo, siempre que respeten la separación `project/` vs core.
