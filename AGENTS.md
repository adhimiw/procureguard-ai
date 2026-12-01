# ProcureGuard AI — Agent Operating Contract

High-signal engineering rules for coding agents working in `c:\PROJECT\procureguard-ai`.

---

## 1. Principle 0 — Radical Truthfulness (Zero Hallucinations)
- State only verified facts observed in files, tool outputs, or test runs.
- Never fabricate numbers, file citations, test passes, or simulated integrations.
- If a check or model endpoint cannot run, report the exact failure and stop instead of guessing.

## 2. Django ORM Single Source of Truth
- **Never** mutate `data/procureguard.sqlite3`, `data/chroma/`, `data/supply_chain_dataset/01_excel_sheets/`, or `obsidian_vault/entities/` by hand out of band.
- Always create or update procurement entities through **Django ORM** (`backend.procurement.models`), `src/tools/sandbox.py`, `src/watcher.py`, or `src/synthetic_designer.py` so `post_save`/`post_delete` signals automatically refresh Excel snapshots, ChromaDB vectors, NetworkX graph, `AuditAnomaly` rows, and the 1:1 Obsidian vault.
- Wrap multi-row imports in `pause_auto_sync()` + `transaction.atomic()`, followed by one `sync_runtime_from_db()` call.

## 3. Quality-Gated Synthetic Data (NeMo + FutureAGI + AI-Dataset-Generator)
- Use `src/synthetic_designer.py` (or skill `.agents/skills/synthetic-data-designer/SKILL.md`) for synthetic records:
  1. **Deterministic Samplers first** (`SamplerColumnConfig`) for IDs, rates, and controlled anomaly ratios.
  2. **Local Ollama LLM-Text** (`qwen25-fast:latest` / `gemma4-fast:latest`) only for natural-language memos/clauses.
  3. **Mandatory Quality Gates** before committing: math sanity (`abs(qty * rate - total) <= 0.05`), zero-PII regex check, Jaccard deduplication, and vendor/anomaly coverage reporting.

## 4. Code & Knowledge Graph Discipline (Ponytail + Obsidian)
- Keep `.py` files lean, typed (`mypy --strict`), and comment-free (only rare `why` or `shortcut:` lines).
- For every `.py` module, maintain a paired note in `obsidian_vault/code/<module>.md` linked to `[[Home]]` and its dependencies.
- Keep `MEMORY.md` current after milestones or bug fixes.

## 5. Mandatory Verification Before Done
```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
.\.venv\Scripts\mypy.exe src --strict
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\python.exe eval\run_benchmark.py
```
