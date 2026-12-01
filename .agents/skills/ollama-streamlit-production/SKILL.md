---
name: ollama-streamlit-production
description: >-
  Production engineering standards for Python + Ollama (`ollama` SDK) +
  Streamlit applications. Covers layered architecture, cached Ollama client
  lifecycle, streaming UI (`st.write_stream`), Pydantic structured outputs,
  local tool-calling loops (`qwen2.5`, `gemma4`), timeouts/retries, session
  state hygiene, observability, and pytest verification. Use whenever designing,
  implementing, debugging, or hardening the Ollama + Streamlit application.
---

# Ollama + Streamlit Production Engineering

Build the local LLM application with strict separation between **UI (Streamlit)**, **LLM Runtime (`ollama` SDK)**, and **Capabilities (Skills / MCP servers)** so every layer is independently testable and production-safe.

---

## Recommended Layered Architecture

```text
project/
├── pyproject.toml              # ruff, mypy --strict, pytest config, dependencies
├── src/<pkg>/
│   ├── config.py               # Pydantic BaseSettings (OLLAMA_HOST, timeouts, defaults)
│   ├── llm/
│   │   ├── client.py           # Typed wrapper around ollama.Client (health, chat, stream, embed)
│   │   ├── schemas.py          # Pydantic v2 models for structured outputs & tool calls
│   │   └── agent_loop.py       # Bounded tool-calling + progressive skill-loading loop
│   ├── mcp_layer/
│   │   ├── registry.py         # Skills-over-MCP client/registry (list, get, read, tasks)
│   │   └── servers/            # Local Python MCP servers with bundled skills/
│   ├── telemetry.py            # Structured JSON logging (latency, model, tokens, tool calls)
│   └── ui/
│       ├── app.py              # Thin Streamlit entry point (zero business logic)
│       ├── state.py            # Typed session_state accessor helpers
│       └── components/         # Reusable chat, sidebar, elicitation modal, task monitor
└── tests/
    ├── unit/                   # Mocked Ollama + MCP tests (fast, deterministic)
    └── integration/            # Opt-in live Ollama tests (`@pytest.mark.live_ollama`)
```

---

## Production Rules for `ollama` Python SDK

1. **Explicit Client & Timeouts**: Never rely solely on module-level globals (`ollama.chat`). Instantiate `ollama.Client(host=settings.ollama_host, timeout=settings.request_timeout_s)` so host, headers, and timeouts are centrally controlled and mockable.
2. **Startup Health Check & Model Verification**: Check `client.list()` on startup/sidebar refresh. If Ollama is stopped or a model isn't pulled, show an actionable message (`ollama serve` / `ollama pull <model>`) instead of crashing with a raw traceback.
3. **Streaming First**: Use `client.chat(..., stream=True)` and yield text chunks to `st.write_stream(...)` for responsive UX on local hardware.
4. **Structured Outputs via Pydantic**: When deterministic JSON is required (routing, skill selection, extraction, elicitation forms), pass `format=MyModel.model_json_schema()` and validate with `MyModel.model_validate_json(content)`.
5. **Bounded Tool-Calling Loop**:
   - Always cap iterations (`max_tool_steps = 6` default) to prevent infinite loops on smaller local models (e.g., `qwen2.5:3b-instruct`).
   - Validate tool arguments against Pydantic schemas before execution; return concise, corrective error messages to the model on validation failure so it can self-correct.
   - Keep active tool definitions minimal (use **Skills over MCP** progressive disclosure rather than passing 30+ tools at once).
6. **Model-Aware Parameters**: Externalize `temperature`, `num_ctx`, and `keep_alive` in `config.py` / sidebar controls rather than hardcoding them in business logic.

---

## Production Rules for Streamlit

1. **Thin UI Layer**: Streamlit files only render state and dispatch to `llm/` and `mcp_layer/`. Never put raw prompt engineering, tool execution, or file I/O directly inside `app.py`.
2. **Resource Caching**: Cache stateless clients and registries with `@st.cache_resource` (e.g., `get_ollama_client()`, `get_mcp_registry()`). Never store live sockets or clients in `st.session_state`.
3. **Typed Session State**: Initialize all `st.session_state` keys in one place (`ui/state.py`) with explicit defaults (`messages`, `active_skills`, `pending_elicitation`, `active_tasks`, `selected_model`).
4. **Rerun Safety**: Remember every button click re-executes the script top-to-bottom. Guard side effects (tool calls, MCP writes, task submissions) behind callbacks or explicit state transitions so reruns never duplicate actions.
5. **Elicitation & Async Tasks UI**:
   - Render pending MCP elicitations as an explicit Approve / Reject card before resuming the agent loop.
   - Display running MCP tasks in a compact sidebar/status tray using `st.status(...)` without blocking chat input.

---

## Observability & Quality Gates

- Log every turn as structured JSON (no PII/secrets): `request_id`, `model`, `active_skills`, `tool_calls`, `prompt_eval_count`, `eval_count`, `duration_ms`, `status`.
- Verification chain before every commit (combine with `gravitas-python` and `ship-gate`):
  ```bash
  py -m ruff check .
  py -m ruff format --check .
  py -m mypy src --strict
  py -m pytest -m "not live_ollama" -v
  ```
- Keep an opt-in live smoke test (`py -m pytest -m live_ollama`) to validate real responses against locally installed models (`qwen2.5:3b-instruct`, `gemma4:latest`).
