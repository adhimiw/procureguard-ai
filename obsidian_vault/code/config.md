---
tags: [code, foundation]
module: src/config.py
---
# config

Typed runtime settings loaded via `pydantic-settings` (`PROCUREGUARD_` env prefix).

## Key Responsibilities
- Centralizes Ollama host, default chat model (`qwen25-fast:latest`), alternate model (`gemma4-fast:latest`), embedding model (`qwen3-embedding:0.6b`), timeouts, and LangGraph recursion limit (`6`).
- Computes canonical paths for `data/supply_chain_dataset/`, `data/incoming/`, `data/chroma/`, `exports/`, and `obsidian_vault/`.
- `ensure_dirs()` creates all storage and vault directories idempotently.

## Connected Modules
- Used by: [[data_factory]], [[parsers]], [[vector_store]], [[vault_sync]], [[audit_engine]], [[margin_simulator]], [[notice_drafter]], [[graph]], [[watcher]], [[app]]
- Back to [[Home]]
