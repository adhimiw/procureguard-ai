---
tags: [moc, code]
---
# ProcureGuard AI — v2.0 End-to-End Pipeline Flowchart

Complete data flow from the **Synthetic Data Designer** through **Django ORM Auto-Sync**, **3-Tier Hybrid RAG**, **LangGraph Verification**, and the **1:1 Obsidian Knowledge Graph**.

## 1. End-to-End Architecture Flowchart

```mermaid
flowchart TD
    subgraph SDG["1. Synthetic Data Designer (synthetic_designer.py / data_factory.py)"]
        SAMP["Sampler Columns\n(Vendor, SKU, Qty, Anomaly %)"]
        OLL_TXT["Local Ollama LLM-Text\n(qwen25-fast / gemma4-fast)"]
        GATE["Quality Gates\n(Math + Zero-PII + Jaccard Dedup + Coverage)"]
        FILES["Dual-Sync Artifacts\n(.xlsx / .docx / .pdf + SFT JSONL)"]
    end

    subgraph DJ["2. Django Source of Truth (backend/procurement/)"]
        ORM["Django ORM + SQLite\n(8 Models + Django Admin)"]
        SIG["post_save / post_delete Signals\n(signals.py + db_bridge.py)"]
    end

    subgraph LIVE["3. Live Real-Time Hooks"]
        WATCH["watchdog Folder Watcher\n(data/incoming/*.pdf)"]
        YF["yfinance Metal Futures\n(ALI=F, HG=F -> Offline Fallback)"]
        SB["Streamlit Live Data Sandbox\n(Edit Rate / Renew ISO Cert)"]
    end

    subgraph HYBRID["4. Auto-Synced Hybrid Retrieval & Reasoning"]
        PD["Pandas DataFrames\n(100% Exact Math)"]
        CH["ChromaDB + qwen3-embedding:0.6b\n(vendor_id + doc_type Filters)"]
        NX["NetworkX DiGraph\n(VND <-> SKU <-> Docs <-> INV <-> FG)"]
        LG["LangGraph StateGraph\n(6 Tools + Recursion Cap 6 + Verification Gate)"]
    end

    subgraph OUT["5. Interactive UI & 1:1 Versioned Obsidian Vault"]
        UI["5-Tab Streamlit App\n(Audit, Live Trace Copilot, Simulator, 3D Graph, SDG Studio)"]
        VIZ["Plotly 3D WebGL Graph\n(exports/network_graph_3d.html)"]
        OBS["1:1 Obsidian Vault + Git History\n(entities/ + documents/ + code/ + history/)"]
    end

    SAMP --> OLL_TXT --> GATE --> ORM
    GATE --> FILES
    WATCH --> ORM
    YF --> ORM
    SB --> ORM

    ORM --> SIG
    SIG --> PD
    SIG --> CH
    SIG --> NX
    SIG --> OBS

    PD <--> LG
    CH <--> LG
    NX <--> LG
    LG --> UI
    NX --> VIZ
```

## 2. Why Auto-Sync Works Without Manual Re-Indexing

1. Any change in **Synthetic Data Studio (Tab 5)**, **Live Sandbox (Tab 4)**, **Watchdog (`data/incoming/`)**, or **Django Admin (`/admin`)** writes to Django SQLite.
2. Django `post_save` / `post_delete` signals ([[signals]]) automatically call `sync_runtime_from_db()`:
   - Refreshes Excel snapshots via [[db_bridge]]
   - Reloads Pandas DataFrames + rebuilds [[entity_graph]] (NetworkX)
   - Incrementally indexes new text in [[vector_store]] (ChromaDB)
   - Re-runs [[audit_engine]] and saves `AuditAnomaly` rows
   - Re-exports the **1:1 Obsidian Vault** (`entities/`, `documents/`, `Graph_Index.md`) and commits a new Git snapshot (`history/CHANGELOG.md`).

Back to [[Home]] | [[Graph_Index]] | [[Start_Here_Guide]]
