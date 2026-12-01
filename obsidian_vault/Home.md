---
tags: [moc, code]
---
# ProcureGuard AI Knowledge Graph

Central map connecting every Python module (`code/`), supply-chain entity (`entities/`), and version snapshot (`history/`).

- **New here?** Read [[Presentation_Script]], [[Start_Here_Guide]], [[Architecture_Flowchart]], and [[Graph_Index]] | Version Log: [[CHANGELOG]]

## 1. Core Foundation & Django Database
- [[config]] — Typed settings, paths, and Ollama model defaults
- [[data_factory]] — 68-file synthetic corpus generator + live `yfinance` commodity hook
- [[synthetic_designer]] — NeMo-style Samplers + Ollama LLMText + quality gates -> Django auto-sync
- [[models]] — 8 Django ORM models (`Vendor`, `RawMaterial`, `Invoice`, `DocumentRecord`, `AuditAnomaly`, ...)
- [[db_bridge]] — Dual-Sync bridge between Django SQLite and Pandas/Excel
- [[signals]] — Django `post_save`/`post_delete` auto-sync into RAG, NetworkX, and Obsidian
- [[admin]] / [[apps]] — Django Admin registrations and signal wiring

## 2. Hybrid Ingestion & Obsidian Sync
- [[parsers]] — PyMuPDF, `python-docx`, and Pandas/openpyxl loaders with invoice math sanity check
- [[entity_graph]] — NetworkX cross-document entity relationship graph
- [[vector_store]] — Persistent ChromaDB + Ollama `nomic-embed-text` metadata-filtered retrieval
- [[vault_sync]] — Auto-exports NetworkX entities and anomalies into `entities/`

## 3. Deterministic Tools & LangGraph Agent
- [[audit_engine]] — Overbilling, expired ISO-9001, and >5% QC defect audit engine
- [[margin_simulator]] — BOM gross-margin shock simulator + live market sync
- [[notice_drafter]] — Citation-backed dispute emails, compliance holds, and MD/PDF export
- [[sandbox]] — Live vendor rate & ISO renewal sandbox updating 3D graph + vault history
- [[registry]] — 6 flat-schema deterministic tools bound to LangGraph
- [[graph]] — LangGraph `StateGraph` + `ChatOllama` + Citation/Numeric Verification Gate

## 4. Real-Time Hooks, UI, Visualization & Benchmark
- [[Architecture_Flowchart]] — End-to-end Mermaid data flowchart and 8-step live execution trace
- [[watcher]] — `watchdog` incoming PDF listener + `simulate_incoming_invoice` trigger
- [[visualize_graph]] — Standalone interactive NetworkX HTML/SVG graph visualizer
- [[app]] — 4-Tab Streamlit Executive Dashboard, Copilot, Simulator, and Action Center
- [[run_benchmark]] — Automated ground-truth Recall/Precision/Margin & 15-prompt benchmark
