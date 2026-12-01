# Implementation Plan: ProcureGuard AI (v1.0)

## Overview

ProcureGuard AI is a 100% local-first, cross-document Agentic RAG platform for manufacturing procurement auditing, commodity margin-shock simulation, and citation-backed vendor dispute drafting across 58 interconnected `.xlsx`, `.docx`, and `.pdf` files. Code follows **Ponytail** minimalism (smallest complete implementation, zero narrative comments inside `.py` files); every Python module has a paired Markdown note in `obsidian_vault/code/` linked via `[[wikilinks]]` alongside auto-synced supply-chain entity notes (`obsidian_vault/entities/`) for Obsidian Graph View.

---

## Locked Architecture Decisions

1. **Project Directory**: `c:\PROJECT\procureguard-ai\` (renamed from `new-project`, preserving the 31 workspace skills and git repo).
2. **Local Ollama Models (RTX 4050 + 15.7 GB RAM)**: Default to `qwen25-fast:latest` (1.9 GB, fast GPU tool-calling), selectable `gemma4-fast:latest` (6.6 GB) in Streamlit UI, and `nomic-embed-text:latest` (274 MB) for ChromaDB embeddings.
3. **Agent Orchestration**: Lean **LangGraph `StateGraph`** + `ChatOllama` in one compact file (`src/agent/graph.py`) with 6 deterministic tools, recursion cap = 6, 2x JSON retry, and a deterministic Citation & Numeric Verification Gate.
4. **Obsidian Knowledge Graph**: Install Obsidian via `winget` (`Obsidian.Obsidian`) and maintain `obsidian_vault/` with color-coded `.obsidian/graph.json`:
   - `obsidian_vault/code/*.md` — 1 Markdown file per Python module documenting responsibilities, data flow, formulas, and `[[wikilinks]]` to imported modules (keeps `.py` files clean and comment-free).
   - `obsidian_vault/entities/*.md` — Auto-synced `VND-xxx`, `RM-xxxx`, `INV-xxxx`, `FG-xxx`, and anomaly notes exported directly from NetworkX.
5. **Full PRD v1.0 Scope**: 58 interconnected multi-format files + `audit_ground_truth.json`, PyMuPDF/python-docx/openpyxl parsers, ChromaDB + Pandas + NetworkX hybrid retrieval, `yfinance` live market sync with offline fallback, `watchdog` + Simulate Incoming Invoice trigger, 4-tab Streamlit UI, Markdown/PDF exports, and automated 15-prompt benchmark.

---

## Dependency Graph

```text
Task 1: Project Env + Obsidian Install + Vault Config
  └── Task 2: config.py + data_factory.py (58 files + ground truth)
        └── Task 3: ingestion/parsers.py + ingestion/entity_graph.py (NetworkX)
              ├── Task 4: ingestion/vector_store.py (ChromaDB) + vault_sync.py (Obsidian Entities)
              └── Task 5: tools/audit_engine.py + tools/margin_simulator.py
                    └── Task 6: tools/notice_drafter.py + tools/registry.py (6 LangGraph Tools)
                          └── Task 7: agent/graph.py (LangGraph + Ollama + Verification Gate)
                                ├── Task 8: watcher.py + app.py (4-Tab Streamlit UI)
                                └── Task 9: eval/run_benchmark.py + README.md + Final Gate
```

---

## Task List Summary

### Phase 1: Environment, Obsidian & Data Factory
- [ ] **Task 1 (S)**: Bootstrap `pyproject.toml`, `.venv`, install Obsidian via `winget`, initialize `obsidian_vault/` + `.obsidian/graph.json`.
- [ ] **Task 2 (M)**: Build `src/config.py` and `src/data_factory.py` (58 interconnected `.xlsx`/`.docx`/`.pdf` files + `audit_ground_truth.json`) + paired Obsidian code notes + unit tests.
- [ ] **Checkpoint 1**: 58 corpus files generated cleanly, Obsidian installed, `ruff` + `pytest` pass.

### Phase 2: Hybrid Ingestion, Entity Graph & Obsidian Entity Sync
- [ ] **Task 3 (M)**: Build `src/ingestion/parsers.py` and `src/ingestion/entity_graph.py` (NetworkX graph + incremental single-PDF updates) + paired Obsidian code notes + tests.
- [ ] **Task 4 (M)**: Build `src/ingestion/vector_store.py` (ChromaDB + `nomic-embed-text`) and `src/vault_sync.py` (auto-export NetworkX entities to `obsidian_vault/entities/`) + paired Obsidian code notes + tests.
- [ ] **Checkpoint 2**: Full 58-file hybrid index builds cleanly, 1-PDF incremental ingest runs in <3s, Obsidian vault contains linked Code + Entity notes.

### Phase 3: 6 Deterministic Tools & LangGraph Agent
- [ ] **Task 5 (M)**: Build `src/tools/audit_engine.py` and `src/tools/margin_simulator.py` (100% deterministic Pandas math + `yfinance` offline fallback) + paired Obsidian code notes + ground-truth tests.
- [ ] **Task 6 (S)**: Build `src/tools/notice_drafter.py` (dispute/hold notices + MD/PDF export) and `src/tools/registry.py` (6 deterministic tools) + paired Obsidian code notes + tests.
- [ ] **Task 7 (M)**: Build `src/agent/graph.py` (LangGraph `StateGraph` + `ChatOllama` + JSON retry + recursion cap 6 + Verification Gate) + paired Obsidian code note + tests.
- [ ] **Checkpoint 3**: 100% Recall & >=95% Precision against `audit_ground_truth.json`, 100% exact margin math, LangGraph agent + Verification Gate pass.

### Phase 4: Watchdog, 4-Tab Streamlit UI & Benchmark
- [ ] **Task 8 (M)**: Build `src/watcher.py` (`watchdog` + `simulate_incoming_invoice`) and `app.py` (4-tab Streamlit UI with live traces, margin charts, entity graph, action center, MD/PDF export) + paired Obsidian code notes.
- [ ] **Task 9 (S)**: Build `eval/run_benchmark.py` (15-prompt cross-document scorer + ground-truth audit scorecard), `README.md`, and Obsidian wikilink integrity check.
- [ ] **Checkpoint 4**: All quality gates (`ruff`, `mypy --strict`, `pytest`, benchmark scorecard, UI smoke check, Obsidian vault link check) green.

---

## Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Local 3B/7B tool-calling JSON drift | High | Flat tool argument schemas (str/float/dict), 2x retry loop, recursion cap = 6, deterministic fallback execution. |
| PDF table parsing mismatch | Medium | Structured regex extraction on PyMuPDF text + arithmetic sanity check (`qty * rate == total_due`). |
| Offline / rate-limited `yfinance` | Low | Persist baseline prices in `raw_material_sku_index.xlsx` and fall back cleanly with status indicator. |
| `winget` Obsidian installer prompts or UAC | Low | Run non-interactive `--accept-package-agreements --accept-source-agreements`; if UAC blocks, surface one-line install command while keeping `obsidian_vault/` ready to open. |
| Code comments sneaking into `.py` files | Low | Enforce comment-free code rule (only rare `why` or `shortcut:` lines); put all explanations in `obsidian_vault/code/<module>.md`. |

---

## Open Questions

None — all 5 design decisions locked via `/grill-me`.


---

## Release v2.0: Django Auto-Sync DB, Synthetic Data Designer & 1:1 Obsidian NetworkX Vault

### Architecture Upgrades
1. **Embedded Django ORM (`backend/`)**: SQLite DB (`data/procureguard.sqlite3`) as single source of truth, Django Admin CRUD, and `post_save`/`post_delete` signals that automatically refresh Excel snapshots, `StructuredCorpus`, NetworkX graph, ChromaDB vectors, `AuditAnomaly` table, and Obsidian vault.
2. **1:1 Obsidian NetworkX Mirror (`src/vault_sync.py`)**: Mirrors every NetworkX node (entities + `documents/*.md`) and typed edge (`SUPPLIES:: [[RM-AL6061]]`, `DOCUMENTED_BY::`, etc.) plus `Graph_Index.md`.
3. **Synthetic Data Designer (`src/synthetic_designer.py`)**: NeMo-style `SamplerColumnConfig` + optional local Ollama `LLMTextColumn` + math/zero-PII/Jaccard dedup/coverage quality gates + `commit_batch_to_django()` + SFT/eval JSONL export.
4. **High-Signal `AGENTS.md` + Skill**: Tight contract with Principle 0 truthfulness, Django-first invariant, and `.agents/skills/synthetic-data-designer/SKILL.md`.
5. **5-Tab Streamlit UI (`app.py`)**: Adds Tab 5 (`5. Synthetic Data Studio & Django DB`) alongside live `sandbox.py` and `watcher.py` DB persistence.
