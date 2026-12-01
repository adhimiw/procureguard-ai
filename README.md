# ProcureGuard AI

**100% Local-First Cross-Document Agentic RAG Platform for Manufacturing Procurement Auditing, Commodity Margin-Shock Simulation, and Citation-Backed Dispute Drafting.**

ProcureGuard AI combines **Django ORM (SQLite)** as a reactive single source of truth, a **3-Engine Hybrid RAG layer** (Pandas + ChromaDB + NetworkX), **LangGraph + local Ollama** (`gemma4-fast` / `qwen25-fast` + `qwen3-embedding:0.6b`), a **NeMo/FutureAGI-style Synthetic Data Studio**, an **offline Obsidian-style Three.js 3D Force Graph**, and a **1:1 Git-versioned Obsidian Knowledge Vault** — running completely locally with zero cloud API costs and zero sensitive contract data leaving your machine.

---

## Table of Contents

1. [Complete End-to-End Architecture Flowchart](#1-complete-end-to-end-architecture-flowchart)
2. [How the Hybrid RAG System Works](#2-how-the-hybrid-rag-system-works)
3. [Key Features (5-Tab Explainable UI)](#3-key-features-5-tab-explainable-ui)
4. [Interactive HTML Presentation (`html-ppt-skill`)](#4-interactive-html-presentation-html-ppt-skill)
5. [Complete Installation & Setup Guide](#5-complete-installation--setup-guide)
6. [Agentic Coding Tools Used](#6-agentic-coding-tools-used)
7. [Skills & Rules Used (Committed in `.agents/`)](#7-skills--rules-used-committed-in-agents)
8. [Verified Benchmarks & Quality Gates](#8-verified-benchmarks--quality-gates)
9. [Repository Structure](#9-repository-structure)

---

## 1. Complete End-to-End Architecture Flowchart

```mermaid
flowchart LR
    subgraph S1["1. Data Inputs & Generation"]
        A1["Synthetic Data Studio<br/>(NeMo Samplers + Ollama Text<br/>+ 4 Quality Gates)"]
        A2["68-File Supply Chain Corpus<br/>(3 Excel · 20 Word · 45 PDF)"]
        A3["Live PDF Watchdog<br/>(data/incoming/*.pdf)"]
        A4["Live Market Index<br/>(yfinance ALI=F, HG=F<br/>+ Offline Fallback)"]
    end

    subgraph S2["2. Parsers & Django Single Source of Truth"]
        B1["Document Parsers<br/>(PyMuPDF · python-docx · openpyxl)<br/>Regex IDs + Invoice Math Sanity"]
        B2[("Django ORM SQLite<br/>8 Relational Tables<br/>Admin UI :8000/admin")]
        B3["Django Auto-Sync Signals<br/>(post_save / post_delete<br/>+ pause_auto_sync batching)"]
    end

    subgraph S3["3. Hybrid RAG & Knowledge Layer"]
        C1["Pandas Math Engine<br/>(Exact Audits & BOM Margins)"]
        C2["ChromaDB Vector Store<br/>(qwen3-embedding:0.6b 1024-dim<br/>Metadata Filters + Stale Pruning)"]
        C3["NetworkX Entity Graph<br/>(117 Nodes · 239 Edges<br/>< 1 ms Multi-Hop Resolution)"]
        C4["1:1 Obsidian Vault<br/>(167 Linked MD Notes<br/>+ Git Snapshot History)"]
    end

    subgraph S4["4. Agentic Reasoning & Safety"]
        D1["LangGraph StateGraph + Ollama<br/>(gemma4-fast / qwen25-fast<br/>7 Tools · 8-Turn Memory · Cap 6)"]
        D2["Verification Gate<br/>(Checks every $ within $0.01<br/>& every cited filename)"]
    end

    subgraph S5["5. 5-Tab Streamlit UI (:8501)"]
        E1["Tab 1: Executive Audit + PDF/MD"]
        E2["Tab 2: Copilot + Live Traces + Charts"]
        E3["Tab 3: What-If Simulator + Ollama Briefing"]
        E4["Tab 4: Offline 3D Force Graph + Sandbox"]
        E5["Tab 5: Synthetic Studio + Django Inspector"]
    end

    A1 --> B1
    A2 --> B1
    A3 --> B1
    A4 --> C1
    B1 --> B2
    B2 --> B3
    B3 --> C1
    B3 --> C2
    B3 --> C3
    B3 --> C4
    C1 --> D1
    C2 --> D1
    C3 --> D1
    D1 --> D2
    D2 --> E2
    C1 --> E1
    C1 --> E3
    D1 --> E3
    C3 --> E4
    B2 --> E5
```

---

## 2. How the Hybrid RAG System Works

Instead of dumping mixed spreadsheets, Word contracts, and PDFs into one flat vector store and hoping an LLM guesses spreadsheet math, ProcureGuard AI routes every document and query through a **5-stage Hybrid RAG pipeline**:

```mermaid
flowchart TD
    IN["New or Edited PDF / DOCX / XLSX<br/>(Watchdog · Synthetic Studio · Django Admin)"]
    P1["Stage 1: Parse & Math Sanity (src/ingestion/parsers.py)<br/>PyMuPDF / python-docx / pandas<br/>Extract VND-xxx, RM-xxxx, INV-xxxx + check |qty × rate - total| <= 0.05"]
    DB[("Stage 2: Persist in Django ORM (backend/procurement/)<br/>Save Invoice / Vendor / Cert / QC + DocumentRecord<br/>Fire post_save signal -> sync_runtime_from_db()")]

    subgraph FAN["Stage 3: 3-Way Hybrid Indexing (0.585s per new PDF)"]
        F1["Pandas DataFrames<br/>Typed tables for 100%<br/>deterministic arithmetic"]
        F2["ChromaDB + qwen3-embedding:0.6b<br/>~900-char chunks (120 overlap)<br/>SHA-256 IDs + prune_stale=True<br/>1024-dim local cosine vectors<br/>Metadata: {vendor_id, doc_type, sku}"]
        F3["NetworkX DiGraph<br/>Invoice -> Vendor -> MSA / ISO / QC<br/>Vendor -> SKU -> Finished Good<br/>(< 1 ms entity resolution)"]
    end

    Q["User Prompt in Tab 2 Copilot<br/>(with 8-Turn Sliding Window Memory)"]
    LG["Stage 4: LangGraph + Ollama Tool Routing (src/agent/graph.py)<br/>1. resolve_vendor_graph (NetworkX)<br/>2. query_excel_data / run_discrepancy_audit_tool (Pandas)<br/>3. search_documents where={vendor_id, doc_type} (ChromaDB)<br/>4. simulate_margin_impact_tool / draft_vendor_notice_tool<br/>5. visualize_data_tool (Inline Plotly or Focused 3D Graph)"]
    VG["Stage 5: Verification Gate (verify_response_against_tools)<br/>Cross-checks every USD amount (<= $0.01) & cited filename<br/>against tool JSON + prior context -> PASSED / FLAGGED"]
    OUT["Grounded Answer + Live st.status() Trace + Inline Charts/3D Graph"]

    IN --> P1 --> DB
    DB --> F1
    DB --> F2
    DB --> F3
    F1 --> LG
    F2 --> LG
    F3 --> LG
    Q --> LG --> VG --> OUT
```

### Why This Beats Plain Vector RAG

| Weakness of Plain Chatbot RAG | How ProcureGuard AI Solves It |
|---|---|
| Hallucinates multi-row invoice totals and margin percentages | Offloads all math to deterministic **Pandas** tools (`audit_engine.py`, `margin_simulator.py`) |
| Mixes legal clauses from different suppliers | Attaches strict metadata (`vendor_id`, `doc_type`, `sku`) and queries ChromaDB with `where` filters |
| Misses multi-hop entity relationships | Uses **NetworkX** to resolve `INV -> VND -> MSA / ISO / QC -> SKU -> FG` in `< 1 ms` |
| Stale or duplicate chunks when files change | Uses deterministic SHA-256 chunk IDs + `index_documents(..., prune_stale=True)` to replace updated `rel_path` chunks and delete orphans |
| Unverified LLM dollar claims | Runs **Verification Gate** checking every cited `$` amount (within `$0.01`) and filename before rendering |

---

## 3. Key Features (5-Tab Explainable UI)

1. **Tab 1 — Executive Audit Dashboard**: Displays live financial exposure (`$3,255.33` baseline across 5 overbilled invoices, 2 expired ISO-9001 certificates, and 2 QC defect breaches `> 5%`), filterable discrepancy tables, and one-click `.md` / `.pdf` executive report exports.
2. **Tab 2 — Agentic Multi-Hop Copilot**: Streams every LangGraph tool call live via `st.status()`, maintains **8-turn conversation memory** with a Clear Chat button, renders **inline Plotly charts** (`bar`/`line`/`pie`) and **focused 3D Obsidian subgraphs** directly inside chat bubbles (`visualize_data_tool`), and stamps every reply with `Verification Gate: PASSED`.
3. **Tab 3 — What-If Commodity & Margin Simulator**: Syncs live Aluminum (`ALI=F`) and Copper (`HG=F`) futures via `yfinance` (with automatic `offline_baseline_fallback`), lets you toggle live market moves or slide custom price shocks (`-20%` to `+50%`), surfaces unstructured Word meeting-note surcharge warnings, and generates a one-click **Agentic Briefing (Ollama)** grounded through the Verification Gate.
4. **Tab 4 — Offline Obsidian 3D Force Graph, Sandbox & Action Center**:
   - **Offline Three.js 3D Force Graph** (`assets/vendor/3d-force-graph.min.js`, 0 external CDN calls): drag nodes in 3D physics space, click to fly camera + glow 1-hop directional particles + open floating **Obsidian Inspector Card** (audit findings, metadata, clickable neighbor jump chips), search HUD, and legend filter pills.
   - **Live Data Sandbox**: Edit vendor rates or renew expired ISO certs in Django SQLite and watch Pandas, ChromaDB, NetworkX, and Obsidian auto-sync instantly.
   - **Watchdog Incoming Invoice Simulator & Formal Dispute Notice Drafter**: Drops a fresh PDF into `data/incoming/`, audits it in `0.585s`, and pre-drafts a citation-backed dispute email.
5. **Tab 5 — Synthetic Data Studio & Django DB Inspector**: NeMo Data Designer / FutureAGI-style generator (`SamplerColumnConfig` + optional Ollama `LLMTextColumn` + 4 quality gates: math sanity, zero PII, Jaccard dedup `< 0.88`, coverage) that renders PDFs, commits to Django SQLite, exports `exports/synthetic_eval_sft.jsonl`, and lets you inspect all 8 live Django tables.

---

## 4. Interactive HTML Presentation (`html-ppt-skill`)

A complete **12-slide static HTML presentation** built with [`lewislulu/html-ppt-skill`](https://github.com/lewislulu/html-ppt-skill) is included in [`presentation/index.html`](presentation/index.html) (100% offline-capable, zero build step):

- **Open locally:** Double-click `presentation/index.html` in Chrome, Edge, or Firefox (or serve via `py -m http.server 8080 -d presentation`).
- **Keyboard Controls:**
  - `←` / `→` / `Space` — Navigate slides
  - `S` — Open **Presenter View** (live Current Slide + Next Slide preview + full spoken script + timer)
  - `T` — Cycle 5 built-in themes (`tokyo-night`, `catppuccin-mocha`, `dracula`, `nord`, `corporate-clean`)
  - `O` — Slide Overview Grid
  - `F` — Fullscreen · `N` — Speaker Notes Drawer

---

## 5. Complete Installation & Setup Guide

### Prerequisites
- **Python 3.12+** (tested on Windows 11 with `py -3.12`)
- **Ollama** installed locally ([ollama.com](https://ollama.com))
- **Git** (optional: **Obsidian** for native Vault Graph View)

### Step 1 — Clone & Create Virtual Environment

```powershell
git clone https://github.com/adhimiw/procureguard-ai.git
cd procureguard-ai

# Windows PowerShell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\pip.exe install -e ".[dev]"
```

*(macOS / Linux: replace `py -3.12` with `python3.12` and `.\.venv\Scripts\` with `.venv/bin/`.)*

### Step 2 — Start Ollama & Pull Local Models

```powershell
# Start Ollama server (if not already running in background)
ollama serve

# Pull the 1024-dim local embedding model (required)
ollama pull qwen3-embedding:0.6b

# Pull local chat/tool-calling models
ollama pull gemma4:latest
ollama pull qwen2.5:3b-instruct
```

> **Model Configuration Note:** By default, `src/config.py` targets `gemma4-fast:latest` (primary) and `qwen25-fast:latest` (fast fallback). If you use the standard Ollama tags above, create a `.env` file in the project root:
> ```env
> PROCUREGUARD_DEFAULT_CHAT_MODEL=gemma4:latest
> PROCUREGUARD_ALT_CHAT_MODEL=qwen2.5:3b-instruct
> PROCUREGUARD_EMBED_MODEL=qwen3-embedding:0.6b
> ```

### Step 3 — Initialize Django SQLite Database & Baseline Dataset

```powershell
# Apply Django migrations (creates data/procureguard.sqlite3)
.\.venv\Scripts\python.exe manage.py migrate

# Optional: Create a Django Admin superuser for http://127.0.0.1:8000/admin
.\.venv\Scripts\python.exe manage.py createsuperuser

# Generate the 68-file corpus, index ChromaDB, verify Obsidian vault & run benchmark
.\.venv\Scripts\python.exe eval\run_benchmark.py
```

### Step 4 — Launch the Application

```powershell
# Terminal 1: Launch 5-Tab Streamlit UI -> http://localhost:8501
.\.venv\Scripts\streamlit.exe run app.py --server.port 8501

# Terminal 2 (Optional): Launch Django Admin -> http://127.0.0.1:8000/admin
.\.venv\Scripts\python.exe manage.py runserver
```

### Step 5 — Open the Connected Obsidian Knowledge Graph & HTML PPT
- **Obsidian Vault:** Open **Obsidian** → **Open folder as vault** → select `obsidian_vault/` → press `Ctrl+G` (Graph View).
- **HTML Presentation:** Open `presentation/index.html` in your browser and press `S` for Presenter Mode or `F` for Fullscreen.

### Step 6 — Run All Verification Gates

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\mypy.exe src --strict
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\python.exe eval\run_benchmark.py
```

---

## 6. Agentic Coding Tools Used

ProcureGuard AI was architected, implemented, debugged, and verified end-to-end using modern agentic software engineering tools:

| Tool / Workflow | Role in Building ProcureGuard AI |
|---|---|
| **Google Antigravity IDE** | Primary agentic coding environment managing multi-turn planning, file editing, terminal verification, browser UI testing, and skill loading. |
| **Multi-Model Reasoning (Gemini 4 & Claude Opus 5.5)** | Used for architecture planning, parallel implementation, code review, live browser inspection, and refactoring. |
| **`/grill-me` Design Interview** | Structured one-question-at-a-time decision alignment before coding (locking offline Three.js bundling, smart inline chat visualizations, and 8-turn memory scope). |
| **`/swarm` Multi-Agent Orchestration** | Spawned isolated specialist agents working in parallel over a shared message board: `graph-3d` (Three.js offline graph), `chat-agent` (memory + verification gate + visualizer tool), `ui-wiring` (Streamlit integration), `verifier` (ruff/mypy/pytest + live Ollama + Firefox WebGL screenshots), and `monitor` (stall recovery). |
| **Ponytail Plugin** | Enforced minimal-diff senior developer discipline — zero unnecessary abstractions, mandatory checks for non-trivial logic, and explicit risk reporting. |
| **Repo Operating Contract ([`AGENTS.md`](AGENTS.md) & [`GEMINI.md`](GEMINI.md))** | Enforced Principle 0 radical truthfulness, Django ORM single source of truth, quality-gated synthetic data rules, and paired Obsidian code documentation. |

---

## 7. Skills & Rules Used (Committed in `.agents/`)

All agent skills and engineering guardrails used to build and present this project are committed directly inside [`.agents/skills/`](.agents/skills/) and [`.agents/rules/`](.agents/rules/) for full reproducibility:

### Core Stack & Custom Project Skills
| Skill | File | How It Was Used |
|---|---|---|
| **`ollama-streamlit-production`** | [`.agents/skills/ollama-streamlit-production/SKILL.md`](.agents/skills/ollama-streamlit-production/SKILL.md) | Layered `ui/` vs `llm/` separation, cached resource lifecycle, `st.status()` streaming, bounded tool loops, and local Ollama hardening. |
| **`synthetic-data-designer`** | [`.agents/skills/synthetic-data-designer/SKILL.md`](.agents/skills/synthetic-data-designer/SKILL.md) | NeMo Data Designer + FutureAGI sampler/LLM-text pipeline and 4 quality gates (math, zero PII, Jaccard dedup, coverage). |
| **`skills-over-mcp`** | [`.agents/skills/skills-over-mcp/SKILL.md`](.agents/skills/skills-over-mcp/SKILL.md) | Progressive skill loading and lean prompt context discipline for local LLMs. |
| **`html-ppt`** | [`.agents/skills/html-ppt/SKILL.md`](.agents/skills/html-ppt/SKILL.md) | Authored the complete 12-slide offline HTML presentation with Presenter Mode, 5 switchable themes, and canvas FX ([`lewislulu/html-ppt-skill`](https://github.com/lewislulu/html-ppt-skill)). |
| **`ponytail`** | [`.agents/skills/ponytail/SKILL.md`](.agents/skills/ponytail/SKILL.md) | Kept changes minimal, eliminated dead bloat, and paired every feature with targeted tests. |
| **`i-have-adhd`** | [`.agents/skills/i-have-adhd/SKILL.md`](.agents/skills/i-have-adhd/SKILL.md) | Action-first, concise, scannable responses and stage coaching scripts. |

### Architecture, Verification, Testing & Shipping Skills
| Group | Included Skills in `.agents/skills/` |
|---|---|
| **Discovery & Architecture** | [`idea-refine`](.agents/skills/idea-refine/SKILL.md) · [`spec-driven-development`](.agents/skills/spec-driven-development/SKILL.md) · [`planning-and-task-breakdown`](.agents/skills/planning-and-task-breakdown/SKILL.md) · [`agent-designer`](.agents/skills/agent-designer/SKILL.md) · [`api-and-interface-design`](.agents/skills/api-and-interface-design/SKILL.md) · [`context-engineering`](.agents/skills/context-engineering/SKILL.md) |
| **Python Reliability & QA** | [`gravitas`](.agents/skills/gravitas/SKILL.md) · [`gravitas-python`](.agents/skills/gravitas-python/SKILL.md) · [`test-driven-development`](.agents/skills/test-driven-development/SKILL.md) · [`debugging-and-error-recovery`](.agents/skills/debugging-and-error-recovery/SKILL.md) · [`code-review-and-quality`](.agents/skills/code-review-and-quality/SKILL.md) · [`security-and-hardening`](.agents/skills/security-and-hardening/SKILL.md) |
| **Shipping, Git & Ops** | [`observability-and-instrumentation`](.agents/skills/observability-and-instrumentation/SKILL.md) · [`performance-optimization`](.agents/skills/performance-optimization/SKILL.md) · [`ship-gate`](.agents/skills/ship-gate/SKILL.md) · [`shipping-and-launch`](.agents/skills/shipping-and-launch/SKILL.md) · [`ci-cd-and-automation`](.agents/skills/ci-cd-and-automation/SKILL.md) · [`git-workflow`](.agents/skills/git-workflow/SKILL.md) · [`work-unit-commits`](.agents/skills/work-unit-commits/SKILL.md) · [`branch-pr`](.agents/skills/branch-pr/SKILL.md) · [`chained-pr`](.agents/skills/chained-pr/SKILL.md) · [`pr`](.agents/skills/pr/SKILL.md) · [`handoff`](.agents/skills/handoff/SKILL.md) · [`wizard`](.agents/skills/wizard/SKILL.md) |
| **Skill & MCP Authoring** | [`mcp-server-builder`](.agents/skills/mcp-server-builder/SKILL.md) · [`skill-creator`](.agents/skills/skill-creator/SKILL.md) · [`skill-tester`](.agents/skills/skill-tester/SKILL.md) |
| **Always-On Rules** | [`.agents/rules/engineering-workflow.md`](.agents/rules/engineering-workflow.md) · [`.agents/rules/ponytail.md`](.agents/rules/ponytail.md) |

---

## 8. Verified Benchmarks & Quality Gates

All metrics below were measured locally on Windows 11 (Python 3.12, 15.7 GB RAM, NVIDIA RTX 4050):

| Metric | Verified Result |
|---|---|
| Audit Discrepancy Recall / Precision (`eval/run_benchmark.py`) | **100.0% / 100.0%** (`$3,255.33` exposure, 5 overbills, 2 ISO, 2 QC) |
| Incremental New PDF → Parsed → DB → ChromaDB → Graph | **0.585 seconds** |
| Vector Store Deduplication Parity (Django Docs vs ChromaDB) | **65 / 65** (0 duplicates, 0 stale orphans) |
| Automated Test Suite (`pytest -v`) | **21 / 21 passed** |
| Static Analysis (`ruff check .` & `mypy src --strict`) | **0 errors** across 20 source files |
| Obsidian Vault Integrity (`obsidian_vault/`) | **167 notes · 0 broken wikilinks · 0 missing code docs** |
| Live Multi-Turn Ollama Test (`gemma4-fast:latest`) | Turn 1 (`query_excel_data`) + Turn 2 (`visualize_data_tool` bar chart) **Verification Gate: PASSED** |

---

## 9. Repository Structure

```text
procureguard-ai/
├── app.py                          # 5-Tab Streamlit application
├── manage.py                       # Django CLI entry point (migrations, admin, runserver)
├── pyproject.toml                  # Dependencies, ruff, mypy --strict, pytest config
├── AGENTS.md / GEMINI.md / MEMORY.md
├── .agents/
│   ├── rules/                      # engineering-workflow.md, ponytail.md
│   └── skills/                     # All 34 skills used (including html-ppt, synthetic-data-designer, ponytail)
├── assets/vendor/
│   └── 3d-force-graph.min.js       # Offline Three.js + 3D Force Graph bundle (zero CDN)
├── backend/
│   ├── pg_db/                      # Django settings & URLs
│   └── procurement/                # 8 ORM models, db_bridge.py, auto-sync signals.py, admin.py
├── src/
│   ├── config.py                   # Pydantic Settings (env prefix PROCUREGUARD_)
│   ├── data_factory.py             # 68-file baseline generator + yfinance hook
│   ├── synthetic_designer.py       # NeMo/FutureAGI synthetic data engine + 4 quality gates
│   ├── visualize_graph.py          # Offline Obsidian 3D Force Graph HTML builder
│   ├── vault_sync.py               # 1:1 NetworkX -> Obsidian Vault + Git history sync
│   ├── watcher.py                  # watchdog incoming PDF monitor + instant audit
│   ├── ingestion/                  # parsers.py, entity_graph.py, vector_store.py
│   ├── tools/                      # audit_engine.py, margin_simulator.py, notice_drafter.py,
│   │                               # visualizer.py, sandbox.py, registry.py
│   └── agent/graph.py              # LangGraph + Ollama agent, 8-turn memory, Verification Gate
├── presentation/                   # Complete 12-slide offline HTML PPT (html-ppt-skill)
│   ├── index.html
│   ├── style.css
│   └── assets/                     # base.css, runtime.js, 5 themes, animations & FX
├── obsidian_vault/                 # 1:1 Obsidian Knowledge Graph (entities/, documents/, code/, guides)
├── eval/run_benchmark.py           # Automated Recall/Precision/Latency/Obsidian validator
└── tests/                          # 21 pytest unit & integration tests
```

---

## License

Built for local-first procurement AI research and demonstration. Bundled `html-ppt` skill assets are MIT-licensed by [lewislulu/html-ppt-skill](https://github.com/lewislulu/html-ppt-skill).
