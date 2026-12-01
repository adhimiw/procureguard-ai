---
name: skills-over-mcp
description: >-
  Design, build, and integrate MCP servers and Python clients using Anthropic's
  Skills over MCP architecture (progressive skill disclosure, MCP Tasks,
  Elicitation, and File Uploads) alongside local Ollama models. Use when
  building an MCP server that publishes modular skills, wiring a Python/Ollama
  agent to discover and load skills dynamically from MCP servers, or adding
  async tasks and human-in-the-loop confirmations.
---

# Skills over MCP (Production Pattern for Python + Ollama)

Implement the **Skills over MCP** architecture (SEP-2640 / `io.modelcontextprotocol/skills` + MCP Tasks + Elicitation + File Uploads) so MCP servers ship **both executable tools and operational playbooks** without flooding the LLM context window.

---

## Core Architecture: 3 Layers + Progressive Disclosure

Never dump all tool schemas and long instructions into a small local model's context window (e.g., `qwen2.5:3b-instruct` or `gemma4:latest`). Load in three progressive stages:

1. **Discovery (`skills/list`)**: Fetch lightweight catalog entries (`name`, `description`, file list, SHA-256 digests). Inject **only names + one-line descriptions** into the system prompt.
2. **Activation (`skills/get`)**: When the user prompt or router matches a skill, fetch its `SKILL.md` instructions and bind only the tools declared for that skill.
3. **Targeted Reference Fetch (`resources/read`)**: Pull supporting `references/*.md`, `templates/*`, or schemas **only** when the active skill instructs it.

```text
mcp_server/
├── server.py               # MCP server exposing Tools + Skills + Resources
└── skills/
    └── <skill-name>/
        ├── SKILL.md        # Required entry point (YAML frontmatter: name, description)
        ├── references/     # On-demand docs/policies fetched via resources/read
        └── templates/      # Output templates or schemas
```

---

## The 4 Capabilities to Design For

### 1. Skills over MCP (Zero-Config Playbooks)
- **Server-side**: Auto-discover every `skills/<name>/SKILL.md` on startup, compute SHA-256 digests for every file in the skill directory, and expose:
  - `skills/list` (or MCP resource catalog `skill://catalog`) returning `{name, description, files: [{path, sha256, bytes}]}`.
  - `skills/get` (or `skill://<name>/SKILL.md`) returning the skill manifest and instructions.
  - `resources/read` (`skill://<name>/<relative_path>`) restricted strictly inside the skill's root directory (prevent path traversal with `Path.resolve().is_relative_to(skill_root)`).
- **Client-side (Ollama host)**:
  - Verify SHA-256 digests when loading remote or cached skills.
  - Present a compact skill index (`server:skill — description`) to Ollama, letting the model request `load_skill(server, skill_name)` before calling domain tools.
  - Unload or summarize completed skill instructions to protect context budgets on local models.

### 2. MCP Tasks (Async Long-Running Jobs)
- Use when an operation takes >3–5 seconds (batch ingestion, multi-step research, local RAG indexing, multi-call workflows).
- Return a typed `TaskHandle(task_id, status="running", progress=0.0)` immediately instead of blocking the Streamlit UI thread or timing out an Ollama tool call.
- Expose `tasks/get(task_id)` and `tasks/cancel(task_id)` so the UI can poll or stream progress cleanly while the user keeps interacting.

### 3. Elicitation (Human-in-the-Loop Safety & Clarification)
- Before destructive, irreversible, or costly actions (file deletion, DB writes, external API mutations, pulling large Ollama models), return a structured **Elicitation request** (`prompt`, `schema`, `action_summary`) rather than executing blindly.
- In Streamlit, render the elicitation payload as an explicit confirmation form (`st.form` / approve-deny controls) and resume the tool call only with the user's verified response.

### 4. File Uploads (Context-Safe Binary/Large Payload Handling)
- Never stuff raw PDFs, CSVs, or large documents directly into the LLM prompt.
- Pass a file handle/URI or upload directly to the MCP server's staging store; let server tools parse, chunk, or summarize and return compact structured results to Ollama.

---

## Production Checklist

- [ ] **Path Traversal Guard**: All `resources/read` paths resolved and verified inside `skills/<name>/`.
- [ ] **Digest Integrity**: SHA-256 hash calculated for each skill file and verified on load.
- [ ] **Strict Context Budget**: Only active skill + its declared tools are injected into Ollama's `tools=` parameter.
- [ ] **Typed Schemas**: Every tool input/output, task state, and elicitation request uses Pydantic v2 models.
- [ ] **No Secrets in Skills**: Never embed API keys, tokens, or PII in `SKILL.md` or `references/`; pass via environment variables.
- [ ] **Graceful Fallback**: If an MCP server is unreachable, surface a structured error and keep local non-MCP chat operational.

---

## Verification Steps

1. Unit-test skill discovery, frontmatter validation (`name == folder`), SHA-256 digest generation, and path traversal rejection (`../` must raise `ValueError`).
2. Integration-test the 3-stage loop: `list_skills -> load_skill -> call_tool` against a mock or local MCP server.
3. Verify elicitation pauses execution until explicit user approval is provided.
4. Verify an async MCP task returns a `task_id` immediately and reaches `completed` without blocking the caller.
