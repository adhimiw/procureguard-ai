# ProcureGuard AI — Project Memory & Live State

*Last updated: 2026-11-30 (Release v2.0)*  
*Workspace:* `c:\PROJECT\procureguard-ai`  
*Status:* **v2.0 Built & Verified (Django Auto-Sync DB + Synthetic Data Designer + 1:1 Obsidian NetworkX Vault + 5-Tab UI)**

---

## 1. What Exists & Works Right Now

1. **Django Relational Source of Truth (`backend/procurement/`)**:
   - SQLite DB (`data/procureguard.sqlite3`) with 8 models (`RawMaterial`, `Vendor`, `FinishedGood`, `Invoice`, `ComplianceCert`, `QCReport`, `DocumentRecord`, `AuditAnomaly`) and full Django Admin (`/admin/`).
   - `post_save`/`post_delete` signals (`signals.py`) + Dual-Sync Bridge (`db_bridge.py`) automatically refresh Excel snapshots, Pandas DataFrames, NetworkX graph, ChromaDB vectors, `AuditAnomaly` rows, and the 1:1 Obsidian Vault on any DB edit.
2. **NeMo/FutureAGI-Style Synthetic Data Designer (`src/synthetic_designer.py`)**:
   - Deterministic `SamplerColumnConfig` + optional local Ollama `LLMTextColumn` + math/zero-PII/Jaccard dedup/coverage quality gates.
   - Commits clean batches into Django SQLite, writes `.pdf` artifacts, exports `exports/synthetic_eval_sft.jsonl`, and syncs RAG + Obsidian.
   - Backed by high-signal [AGENTS.md](file:///c:/PROJECT/procureguard-ai/AGENTS.md) and skill [synthetic-data-designer](file:///c:/PROJECT/procureguard-ai/.agents/skills/synthetic-data-designer/SKILL.md).
3. **1:1 NetworkX -> Obsidian Knowledge Graph (`obsidian_vault/`)**:
   - Mirrors every entity (`entities/*.md`), every source document (`documents/*.md`), typed relationship wikilinks (`SUPPLIES::`, `HAS_MSA::`, `DOCUMENTED_BY::`, etc.), `Graph_Index.md`, code notes (`code/*.md`), and Git-versioned snapshots (`history/CHANGELOG.md` + `obsidian_vault/.git`).
   - Standalone interactive 3D Plotly WebGL graph (`src/visualize_graph.py` -> `exports/network_graph_3d.html`).
4. **5-Tab Streamlit UI (`app.py`)**:
   - **Tab 1**: Executive Audit Dashboard + `.md`/`.pdf` exports
   - **Tab 2**: Agentic Copilot with live `st.status()` LangGraph `.stream()` tool traces + Verification Gate
   - **Tab 3**: What-If Commodity & Margin Simulator (`yfinance` with offline fallback)
   - **Tab 4**: 3D NetworkX Graph + Explain Like a Human + Live Data Sandbox + `watchdog` Incoming Invoice Simulator + Notice Drafter
   - **Tab 5**: Synthetic Data Studio & Live Django DB Inspector

---

## 2. Locked Decisions & Hardware Constraints

- **Hardware**: Windows, 15.7 GB RAM, NVIDIA RTX 4050 -> defaults to `qwen25-fast:latest` (1.9 GB), selectable `gemma4-fast:latest` (6.6 GB), embeddings via `qwen3-embedding:0.6b` (1024-dim, 32K context).
- **Rules**: Principle 0 truthfulness, Django ORM single source of truth, Ponytail minimalism, zero narrative comments inside `.py` files (all code docs in `obsidian_vault/code/`).

---

## 3. Exact Runbook Commands

```powershell
cd "c:\PROJECT\procureguard-ai"

# Launch 5-Tab Streamlit App (auto-creates & syncs Django SQLite + RAG + Obsidian)
.\.venv\Scripts\streamlit.exe run app.py

# Optional: Launch Django Admin UI on http://127.0.0.1:8000/admin
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py runserver

# Quality & Verification Gates
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
.\.venv\Scripts\mypy.exe src --strict
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\python.exe eval\run_benchmark.py
```

---

## 4. Next Up / Optional Backlog

- [ ] Run `.\.venv\Scripts\python.exe eval\run_benchmark.py --live-agent` to log live 15-prompt multi-hop pass rate.
- [ ] Open `c:\PROJECT\procureguard-ai\obsidian_vault` in Obsidian and press `Ctrl+G` to see the 1:1 NetworkX graph (`entities/` + `documents/` + `code/` + `history/`).
- [ ] Follow [Presentation_Script.md](file:///c:/PROJECT/procureguard-ai/obsidian_vault/Presentation_Script.md) for tomorrow's 5–7 minute live demo.
- [ ] Stage and create clean work-unit git commits when ready to push.
