# Task Breakdown: ProcureGuard AI (v1.0)

Work vertically bottom-up. Every `.py` file gets a paired `.md` file in `obsidian_vault/code/` with `[[wikilinks]]`; keep `.py` files clean and comment-free (only rare `why` or `shortcut:` lines).

---

## Task 1: Project Bootstrap, Obsidian Install & Vault Config

**Description:** Create `pyproject.toml`, `.venv` with all pinned dependencies, install Obsidian desktop via `winget`, and scaffold `obsidian_vault/` with color-coded `.obsidian/graph.json` and `Home.md`.

**Acceptance criteria:**
- [ ] `.venv` installs cleanly with `langgraph`, `langchain-ollama`, `chromadb`, `pandas`, `openpyxl`, `python-docx`, `pymupdf`, `fpdf2`, `networkx`, `streamlit`, `yfinance`, `watchdog`, `pytest`, `ruff`, `mypy`.
- [ ] Obsidian installed via `winget` (or verified already present).
- [ ] `obsidian_vault/.obsidian/graph.json` configures color groups (`#code`, `#vendor`, `#sku`, `#invoice`, `#anomaly`) and `obsidian_vault/Home.md` links every system layer.

**Verification:**
- [ ] Imports check passes: `.\.venv\Scripts\python.exe -c "import langgraph, langchain_ollama, chromadb, pandas, fitz, docx, fpdf, networkx, streamlit, yfinance, watchdog"`
- [ ] Obsidian executable detected on machine.

**Dependencies:** None

**Files likely touched:**
- `pyproject.toml`
- `obsidian_vault/.obsidian/graph.json`
- `obsidian_vault/Home.md`

**Estimated scope:** Small (3 files)

---

## Task 2: Config & 58-File Synthetic Data Factory

**Description:** Implement typed `src/config.py` and `src/data_factory.py` generating 58 interconnected files (3 Excel workbooks, 6 Word MSAs, 6 Word Meeting Notes, 25 PDF Invoices, 6 PDF ISO-9001 Certs, 12 PDF Quality Inspection Reports) plus `data/audit_ground_truth.json` recording every planted overbilling, expired ISO cert, and >5% QC defect breach.

**Acceptance criteria:**
- [ ] Running `data_factory.py` deterministically creates all 58 files across `.xlsx`, `.docx`, `.pdf` in <5 seconds with consistent canonical IDs (`VND-xxx`, `RM-xxxx`, `INV-2026-xxx`, `FG-xxx`).
- [ ] `data/audit_ground_truth.json` records exact expected overcharges, expired ISO vendors, and QC breaches.
- [ ] Paired Obsidian docs created at `obsidian_vault/code/config.md` and `obsidian_vault/code/data_factory.md`.

**Verification:**
- [ ] Tests pass: `.\.venv\Scripts\pytest.exe tests/test_data_factory.py -v`
- [ ] `ruff check` & `mypy src --strict` pass.

**Dependencies:** Task 1

**Files likely touched:**
- `src/config.py`
- `src/data_factory.py`
- `tests/test_data_factory.py`
- `obsidian_vault/code/config.md`
- `obsidian_vault/code/data_factory.md`

**Estimated scope:** Medium (5 files)

---

## Checkpoint: After Tasks 1–2 (Foundation)
- [ ] 58 multi-format corpus files + `audit_ground_truth.json` generated
- [ ] Obsidian installed and vault initialized
- [ ] `ruff`, `mypy --strict`, `pytest` green

---

## Task 3: Multi-Format Parsers & NetworkX Entity Graph

**Description:** Implement `src/ingestion/parsers.py` (PyMuPDF, `python-docx`, `openpyxl`/Pandas loaders with deterministic invoice arithmetic sanity check) and `src/ingestion/entity_graph.py` (NetworkX directed graph linking `VND`, `SKU`, `MSA`, `ISO`, `QIR`, `INV`, `FG` + incremental single-PDF registration).

**Acceptance criteria:**
- [ ] All 58 corpus files parse cleanly with zero missing canonical IDs and 100% invoice math sanity (`qty * unit_price == total_due`).
- [ ] `resolve_entity("INV-2026-008")` returns linked vendor, MSA, ISO cert, QC report, SKU, and downstream `FG-xxx` files in 1 hop.
- [ ] Paired Obsidian docs created for `parsers.md` and `entity_graph.md`.

**Verification:**
- [ ] Tests pass: `.\.venv\Scripts\pytest.exe tests/test_ingestion.py -v`
- [ ] `ruff check` & `mypy src --strict` pass.

**Dependencies:** Task 2

**Files likely touched:**
- `src/ingestion/parsers.py`
- `src/ingestion/entity_graph.py`
- `tests/test_ingestion.py`
- `obsidian_vault/code/parsers.md`
- `obsidian_vault/code/entity_graph.md`

**Estimated scope:** Medium (5 files)

---

## Task 4: Persistent ChromaDB Vector Store & Obsidian Entity Sync

**Description:** Implement `src/ingestion/vector_store.py` (persistent ChromaDB + Ollama `nomic-embed-text`, strict `vendor_id`/`doc_type`/`source_file` metadata filtering, incremental single-PDF indexing in <3s) and `src/vault_sync.py` (syncs NetworkX entities and detected anomalies into `obsidian_vault/entities/*.md` with `[[wikilinks]]`).

**Acceptance criteria:**
- [ ] Metadata-filtered search returns chunks strictly scoped to the requested `vendor_id` and `doc_type` with exact source filenames.
- [ ] Incremental indexing of 1 newly dropped PDF completes in <3 seconds without re-indexing existing docs.
- [ ] `vault_sync.py` writes interlinked Obsidian Markdown notes for every Vendor, SKU, Invoice, and Finished Good with zero broken wikilinks.

**Verification:**
- [ ] Tests pass: `.\.venv\Scripts\pytest.exe tests/test_vector_and_vault.py -v`
- [ ] `ruff check` & `mypy src --strict` pass.

**Dependencies:** Task 3

**Files likely touched:**
- `src/ingestion/vector_store.py`
- `src/vault_sync.py`
- `tests/test_vector_and_vault.py`
- `obsidian_vault/code/vector_store.md`
- `obsidian_vault/code/vault_sync.md`

**Estimated scope:** Medium (5 files)

---

## Checkpoint: After Tasks 3–4 (Hybrid Ingestion & Vault)
- [ ] Full 58-file hybrid index (Pandas + ChromaDB + NetworkX) builds cleanly
- [ ] Incremental 1-PDF indexing verified <3s
- [ ] Obsidian vault contains connected Code + Entity Knowledge Graph

---

## Task 5: Deterministic Audit Engine & Margin Simulator

**Description:** Implement `src/tools/audit_engine.py` (overbilling USD variance, expired ISO-9001 check, >5% QC defect breach + Clause 6.2 penalty math) and `src/tools/margin_simulator.py` (BOM post-shock margin formula, `yfinance` live commodity sync with offline cached fallback, meeting-note risk enrichment).

**Acceptance criteria:**
- [ ] Autonomous audit achieves **100% Recall** and **>=95% Precision** against `data/audit_ground_truth.json`.
- [ ] Post-shock gross margin math matches reference formula to 2 decimal places and surfaces `FG-xxx` items below target floor.
- [ ] Live market sync gracefully falls back to cached Excel rates when offline.

**Verification:**
- [ ] Tests pass: `.\.venv\Scripts\pytest.exe tests/test_audit_and_sim.py -v`
- [ ] `ruff check` & `mypy src --strict` pass.

**Dependencies:** Task 4

**Files likely touched:**
- `src/tools/audit_engine.py`
- `src/tools/margin_simulator.py`
- `tests/test_audit_and_sim.py`
- `obsidian_vault/code/audit_engine.md`
- `obsidian_vault/code/margin_simulator.md`

**Estimated scope:** Medium (5 files)

---

## Task 6: Notice Drafter, Report Export & 6-Tool Registry

**Description:** Implement `src/tools/notice_drafter.py` (formal dispute email & compliance hold drafts grounded in MSA billing contact + verbatim clause + Markdown/PDF report export via `fpdf2`) and `src/tools/registry.py` exposing all 6 PRD deterministic LangGraph tools.

**Acceptance criteria:**
- [ ] Drafted notices always include vendor billing email, invoice ID, billed vs. contracted rate, exact USD exposure, and verbatim MSA clause.
- [ ] Markdown and PDF report exports generate valid non-empty files.
- [ ] All 6 tool schemas (`resolve_vendor_graph`, `query_excel_data`, `search_documents`, `run_discrepancy_audit`, `simulate_margin_impact`, `draft_vendor_notice`) use flat typed parameters.

**Verification:**
- [ ] Tests pass: `.\.venv\Scripts\pytest.exe tests/test_tools_registry.py -v`
- [ ] `ruff check` & `mypy src --strict` pass.

**Dependencies:** Task 5

**Files likely touched:**
- `src/tools/notice_drafter.py`
- `src/tools/registry.py`
- `tests/test_tools_registry.py`
- `obsidian_vault/code/notice_drafter.md`
- `obsidian_vault/code/registry.md`

**Estimated scope:** Medium (5 files)

---

## Task 7: LangGraph Agent Loop & Citation/Numeric Verification Gate

**Description:** Implement `src/agent/graph.py` wiring the 6 deterministic tools into a lean LangGraph `StateGraph` backed by `ChatOllama` (`qwen25-fast:latest` default, `gemma4-fast:latest` selectable) with 2x malformed-JSON retry, recursion limit = 6, trace capture for Streamlit `st.status()`, and a deterministic Verification Gate validating numbers and filenames against tool outputs.

**Acceptance criteria:**
- [ ] Agent executes multi-hop tool sequences cleanly and terminates within recursion cap <=6.
- [ ] Verification Gate flags or corrects any number/filename not present in verified tool outputs.
- [ ] Paired Obsidian doc created at `obsidian_vault/code/graph.md`.

**Verification:**
- [ ] Tests pass: `.\.venv\Scripts\pytest.exe tests/test_agent_graph.py -v`
- [ ] `ruff check` & `mypy src --strict` pass.

**Dependencies:** Task 6

**Files likely touched:**
- `src/agent/graph.py`
- `tests/test_agent_graph.py`
- `obsidian_vault/code/graph.md`

**Estimated scope:** Small (3 files)

---

## Checkpoint: After Tasks 5–7 (Tools & Agentic Core)
- [ ] 100% Recall, >=95% Precision on ground-truth anomalies
- [ ] All 6 deterministic tools + LangGraph Verification Gate verified

---

## Task 8: Watchdog Incoming Feed & 4-Tab Streamlit App

**Description:** Implement `src/watcher.py` (`watchdog` folder monitor on `data/incoming/` + `simulate_incoming_invoice()` demo trigger) and `app.py` (4 tabs: Executive Audit Dashboard, Agentic Copilot with live `st.status()` traces, What-If Impact Simulator with sliders + live sync + chart, Action Center & Live Feed with Vendor Graph + editable notices + MD/PDF export + Obsidian Vault sync button).

**Acceptance criteria:**
- [ ] Dropping or simulating an incoming anomalous PDF indexes in <3s, runs audit checks, and renders a live alert + pre-drafted dispute notice.
- [ ] All 4 tabs render cleanly with cached runtime resources (`@st.cache_resource`) and zero unhandled exceptions.
- [ ] Paired Obsidian docs created for `watcher.md` and `app.md`.

**Verification:**
- [ ] Import & smoke check: `.\.venv\Scripts\python.exe -c "import app; import src.watcher"`
- [ ] `ruff check` & `mypy src --strict` pass.

**Dependencies:** Task 7

**Files likely touched:**
- `src/watcher.py`
- `app.py`
- `tests/test_watcher.py`
- `obsidian_vault/code/watcher.md`
- `obsidian_vault/code/app.md`

**Estimated scope:** Medium (5 files)

---

## Task 9: 15-Prompt Evaluation Benchmark, Vault Link Check & Release Gate

**Description:** Implement `eval/run_benchmark.py` (automated ground-truth Recall/Precision/Margin scorer + 15-prompt multi-hop evaluation suite), verify 0 broken `[[wikilinks]]` in `obsidian_vault/`, write `README.md`, and run full verification chain.

**Acceptance criteria:**
- [ ] Benchmark reports 100% Anomaly Recall, >=95% Precision, 100% Margin Math Accuracy, >=95% Citation Accuracy, and >=90% Multi-Hop Pass Rate.
- [ ] Obsidian vault validator confirms every `.py` module has a `.md` doc and 0 broken `[[wikilinks]]`.
- [ ] `ruff check .`, `ruff format --check .`, `mypy src --strict`, and `pytest -v` all exit 0.

**Verification:**
- [ ] `.\.venv\Scripts\python.exe eval/run_benchmark.py`
- [ ] `.\.venv\Scripts\pytest.exe -v`

**Dependencies:** Task 8

**Files likely touched:**
- `eval/run_benchmark.py`
- `README.md`
- `obsidian_vault/code/run_benchmark.md`

**Estimated scope:** Small (3 files)

---

## Checkpoint: Release v1.0 Complete
- [x] All 9 tasks verified and checked off
- [x] Obsidian installed and `obsidian_vault/` ready to open with full Code + Entity Knowledge Graph
- [x] Streamlit app verified live on local Ollama (deterministic gates + benchmark 100% green)


---

## Release v2.0 Tasks

### Task 10: Embedded Django ORM, Admin & Auto-Sync Signals
- [ ] Add `django>=5.1.0` to `pyproject.toml`, create `manage.py` and `backend/` (`settings.py`, `urls.py`, `models.py`, `admin.py`, `db_bridge.py`, `signals.py`), run `makemigrations` + `migrate` + `manage.py check`.

### Task 11: 1:1 NetworkX -> Obsidian Vault Mirror
- [ ] Upgrade `src/vault_sync.py` and `.obsidian/graph.json` to write `documents/*.md`, typed edge wikilinks in `entities/*.md`, and `Graph_Index.md`; update `eval/run_benchmark.py` vault checks.

### Task 12: Synthetic Data Designer Engine & Skill
- [ ] Implement `src/synthetic_designer.py` (Samplers, Ollama LLM text enrichment, math/PII/dedup/coverage gates, `commit_batch_to_django`), upgrade `AGENTS.md`, and add `.agents/skills/synthetic-data-designer/SKILL.md`.

### Task 13: Update End-to-End Flowchart, Sandbox, Watcher & Tab 5 UI
- [ ] Update `obsidian_vault/Architecture_Flowchart.md`, `obsidian_vault/Home.md`, `obsidian_vault/Start_Here_Guide.md`, `src/tools/sandbox.py`, `src/watcher.py`, `app.py` (Tab 5), `MEMORY.md`, and paired `obsidian_vault/code/*.md`.

### Checkpoint: Release v2.0 Verification
- [ ] `manage.py check`, `ruff check .`, `ruff format --check .`, `mypy src --strict`, `pytest -v` (`test_django_autosync.py`, `test_synthetic_designer.py`, and all existing tests), and `eval/run_benchmark.py` all pass.
