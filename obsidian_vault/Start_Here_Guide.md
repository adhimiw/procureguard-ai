---
tags: [moc, guide]
---
# Start Here — Plain-English Guide to ProcureGuard AI (v2.0)

Welcome! Here is how ProcureGuard AI works in everyday human language, and how to demo every feature in 5 minutes.

## How It Works (The 5-Part Local Team)

1. **The Synthetic Data Designer (`[[synthetic_designer]]` + `[[data_factory]]`)** creates realistic contracts, invoices, and QA eval sets using deterministic Samplers + optional local Ollama text + math/zero-PII/dedup quality gates.
2. **The Django Database (`[[models]]` + `[[db_bridge]]` + `[[signals]]`)** stores everything in SQLite (`data/procureguard.sqlite3`). Whenever you add or edit a record in Streamlit, Synthetic Data Studio, or Django Admin, Django signals **automatically** update Pandas, ChromaDB, NetworkX, and Obsidian!
3. **The Accountant (`[[audit_engine]]` + `[[margin_simulator]]`)** uses Pandas for **100% exact math** (never LLM guesswork).
4. **The 1:1 Map Maker (`[[entity_graph]]` + `[[visualize_graph]]` + `[[vault_sync]]`)** connects every Vendor, SKU, Invoice, Finished Good, and Document in a **3D WebGL Graph** and mirrors every node + typed edge 1:1 inside `obsidian_vault/` (with Git version history in `[[CHANGELOG]]`).
5. **The Investigator (`[[graph]]` + Ollama)** streams live tool calls inside `st.status()` and checks every dollar figure and filename in a Verification Gate.

## 5-Minute Live Demo Script

1. **Launch the App**:
   ```powershell
   cd "c:\PROJECT\procureguard-ai"
   .\.venv\Scripts\streamlit.exe run app.py
   ```
2. **Tab 1 — Executive Audit**: See total USD exposure across all records and export `.md`/`.pdf`.
3. **Tab 2 — Live Tool Tracing**: Ask `"Audit INV-2026-008 and draft a dispute email"` and watch LangGraph stream each tool call live with millisecond timings.
4. **Tab 3 — What-If Simulator**: Pick `VND-001`, set **Price Shock = +12%**, and view breached Finished Goods + meeting-note surcharge warnings.
5. **Tab 4 — 3D Graph, Sandbox & Action Center**: Orbit the 3D NetworkX graph, click **Explain Graph Like a Human**, renew `VND-003`'s ISO cert (watch the red node clear live!), or click **Simulate Incoming Invoice**.
6. **Tab 5 — Synthetic Data Studio & Django DB**: Preview a sampler batch with quality gates, click **Commit Batch to Django DB**, and watch Django auto-update RAG, the 3D graph, and `[[Graph_Index]]`.

Back to [[Home]] | [[Graph_Index]] | [[Architecture_Flowchart]]
