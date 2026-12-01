---
trigger: always_on
---

# Engineering Workflow & Production Guardrails

Follow these rules for every design, edit, test, and commit in this workspace.

## 1. Work-Unit Commits & Git Hygiene
- **One purpose per commit**: Bundle code, tests, and docs for one deliverable behavior together. Never split commits by file type.
- **Keep slices reviewable**: Target under 400 lines per commit/PR; split larger work into stacked PRs (`work-unit-commits`, `chained-pr`).
- **Conventional Commits**: Use `feat(...)`, `fix(...)`, `refactor(...)`, `docs(...)`, `test(...)`, `chore(...)`.

## 2. Python + Ollama + Streamlit Discipline
- **Layered separation**: Keep Streamlit UI (`ui/`), Ollama runtime (`llm/`), and Skills/MCP servers (`mcp_layer/`) strictly decoupled.
- **Typed contracts**: Use Python type hints and Pydantic v2 models at every boundary (config, LLM structured outputs, MCP tool schemas, task states, elicitation payloads).
- **Bounded loops & timeouts**: Always set explicit HTTP/Ollama timeouts and cap agent tool-calling steps.
- **No secrets in code or skills**: Keep credentials in environment variables only.
- **Progressive skill loading**: Never dump full skill documents or unused tool schemas into Ollama prompts up front; follow `skills-over-mcp` progressive disclosure.

## 3. Verification Before Done
- Locate and fix root causes rather than patching symptoms.
- Run `ruff check`, `mypy --strict`, and `pytest` after code changes and verify real behavior before marking work complete.
