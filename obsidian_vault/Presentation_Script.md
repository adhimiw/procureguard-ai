---
tags: [moc, guide]
---
# ProcureGuard AI — Tomorrow's Presentation Script & Demo Crib Sheet

Use this 5–7 minute walkthrough tomorrow. Every number below comes from verified live runs of your local stack.

---

## 1. 60-Second Pre-Demo Checklist (Before You Present)

Run these commands once before stepping up:

```powershell
cd "c:\PROJECT\procureguard-ai"

# 1. Make sure Ollama is running (or open the Ollama desktop app)
ollama list

# 2. Launch the 5-Tab Streamlit app
.\.venv\Scripts\streamlit.exe run app.py
```

1. Open `http://localhost:8501` in your browser (zoom to `100%` so all 4 KPI cards and the 3D graph fit cleanly).
2. Open **Obsidian** -> vault `c:\PROJECT\procureguard-ai\obsidian_vault` -> press `Ctrl+G` (Graph View) in a second window ready to Alt+Tab to.
3. Keep `qwen25-fast:latest` selected in the Streamlit sidebar (fast GPU responses: `2.7s–11.3s`).

---

## 2. Exact 5–7 Minute Spoken Script

### Minute 0:00–1:00 — The Hook & Problem
> "In manufacturing procurement, supplier data never lives in one PDF. Pricing caps live in Excel, legal penalty clauses live in Word MSAs, and invoices, ISO safety certificates, and quality reports arrive as separate PDFs.
>
> Standard RAG chatbots fail here for two reasons: first, vector search splits tables and misses multi-hop links across files; second, LLMs hallucinate spreadsheet arithmetic.
>
> So I built **ProcureGuard AI** — a 100% local, privacy-preserving Agentic RAG system running on Ollama, Django, Pandas, ChromaDB, NetworkX, LangGraph, and Streamlit."

### Minute 1:00–2:00 — Architecture (Show `[[Architecture_Flowchart]]` or explain the 4 layers)
> "Instead of dumping 65+ files into one vector store, ProcureGuard splits the work across four deterministic layers:
> 1. **Django SQLite + Signals**: Our single source of truth. Any new invoice, rate change, or synthetic batch automatically updates Excel, Pandas, ChromaDB, NetworkX, and Obsidian.
> 2. **Pandas**: Handles 100% of dollar overcharges and profit margin math deterministically — zero LLM arithmetic.
> 3. **ChromaDB (`qwen3-embedding:0.6b`) + NetworkX**: ChromaDB filters legal text strictly by `vendor_id` and `doc_type`, while NetworkX maps `Vendor <-> SKU <-> Contract <-> Invoice <-> Finished Good` in under 1 millisecond.
> 4. **LangGraph + Verification Gate**: Calls 6 deterministic tools and verifies every dollar figure and filename before showing the answer."

### Minute 2:00–3:00 — Tab 1: Executive Audit Dashboard
> *(Click **Tab 1**)*  
> "With one click, the deterministic audit scans all 65 documents across 10 vendors and surfaces **$3,255.33 USD** in total exposure: **5 overbilled invoices** violating Clause 4.1, **2 expired ISO-9001 certificates** (`[[VND-003]]`, `VND-007`), and **2 quality failures** above the 5% defect cap (`VND-004`, `[[VND-008]]`). We can export this entire briefing to Markdown or PDF immediately."

### Minute 3:00–4:15 — Tab 2: Live LangGraph Tool Tracing
> *(Click **Tab 2** and paste Prompt 1)*  
> "Procurement teams don't trust black-box answers. Watch what happens when I ask the agent to audit `[[INV-2026-008]]`."
>
> **Prompt to paste:**  
> `Audit INV-2026-008: state the billed vs contracted unit price, exact overcharge USD, and draft a formal dispute notice citing Clause 4.1.`
>
> *(Point at the expanding `st.status()` box)*  
> "You can watch LangGraph stream each tool call live — `resolve_vendor_graph`, `run_discrepancy_audit_tool`, `draft_vendor_notice_tool` — catching the **$3.89 vs $3.26** overbill (**$780.57 USD**) and passing the **Verification Gate** with zero unverified numbers."

### Minute 4:15–5:15 — Tab 3: What-If Commodity & Margin Simulator
> *(Click **Tab 3**)*  
> "Now let's test supply-chain risk. With `[[VND-001]]` selected and a **+12% Aluminum price shock**, Pandas immediately recalculates our Bill of Materials: **3 finished goods** (`FG-101`, `FG-102`, `FG-108`) drop below our 15% margin floor, putting **$99,712.16** of inventory at risk — and ChromaDB automatically pulls the yellow warning from `Meeting_Notes_VND-001.docx` showing `VND-001` already hinted at a 12% freight surcharge."

### Minute 5:15–6:30 — Tab 4 & Tab 5 + Obsidian 1:1 Knowledge Graph
> *(Click **Tab 4**)*  
> "Here is the **3D NetworkX Knowledge Graph** — red nodes are flagged anomalies. I can click **Explain Graph Like a Human** for a 5-bullet executive summary, or **Renew ISO Cert (+365d)** on `[[VND-003]]` and watch the red node clear live while Django logs a new Git snapshot in Obsidian.
>
> Clicking **Simulate Incoming Invoice** generates a brand-new overbilled PDF into `data/incoming/`, indexes it in **<1 second**, and pops up a pre-drafted dispute email.
>
> Finally, in **Tab 5 (Synthetic Data Studio)**, we use NVIDIA NeMo-style samplers + math/zero-PII/dedup quality gates to generate new realistic test batches straight into Django SQLite — which auto-updates RAG and our 1:1 Git-versioned Obsidian vault (`[[Graph_Index]]`)."

*(Alt+Tab to **Obsidian** `Ctrl+G` for 10 seconds to show the connected code + entity + document + history graph.)*

---

## 3. Verified Backup Prompts (Tested Live on `qwen25-fast:latest`)

1. **Multi-Hop Audit & Dispute (`~11.3s`, `ver_passed=True`)**:  
   `Audit INV-2026-008: state the billed vs contracted unit price, exact overcharge USD, and draft a formal dispute notice citing Clause 4.1.`
2. **Compliance & Quality Sweep (`~10.9s`, `ver_passed=True`)**:  
   `Which vendors have an expired ISO-9001 certificate and which failed quality inspection above 5%?`
3. **Margin Shock + Meeting Notes (`~2.7s`, `ver_passed=True`)**:  
   `If VND-001 raises Aluminum prices by 12%, which finished goods drop below a 15% profit margin, and did VND-001 warn about a surcharge in meeting notes?`

---

## 4. Top 6 Judge Questions & Crisp Answers

1. **"Why not just put all 68 files into one vector database?"**  
   *Answer:* Vector search breaks tabular row alignment and causes LLMs to guess arithmetic. We route numbers to Pandas, relationships to NetworkX, and legal text to metadata-filtered ChromaDB.
2. **"How do you stop the local LLM from hallucinating dollar figures?"**  
   *Answer:* Two safeguards: all calculations happen inside deterministic Python tools, and our LangGraph Verification Gate checks every `$USD` amount and filename in the reply against real tool outputs.
3. **"Is any company contract data sent to OpenAI/cloud APIs?"**  
   *Answer:* Zero. Chat (`qwen25-fast` / `gemma4-fast`) and 1024-dim embeddings (`qwen3-embedding:0.6b`) run 100% locally via Ollama.
4. **"How do you evaluate accuracy without real proprietary contracts?"**  
   *Answer:* Our Data Factory + NeMo-style Synthetic Data Studio plant known anomalies alongside an `audit_ground_truth.json` key, achieving **100% Recall** and **100% Precision** on automated benchmarks.
5. **"What happens when new invoices arrive or prices change?"**  
   *Answer:* Django ORM signals (`post_save`/`post_delete`) and `watchdog` automatically re-index ChromaDB (<1s per PDF), rebuild NetworkX, re-run audits, and commit a new snapshot to the Obsidian vault.
6. **"What if the presentation hall Wi-Fi drops?"**  
   *Answer:* Everything — Ollama, Django SQLite, ChromaDB, 3D Plotly WebGL, and Obsidian — works **100% offline**. Even `Sync Live Market Index (yfinance)` falls back seamlessly to cached baseline commodity prices.

Back to [[Home]] | [[Start_Here_Guide]] | [[Architecture_Flowchart]] | [[Graph_Index]]
