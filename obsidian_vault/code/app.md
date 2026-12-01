---
tags: [code, ui]
module: app.py
---
# app

Thin 4-tab Streamlit presentation layer backed by `@st.cache_resource` runtime services.

## Tabs
1. **Executive Audit Dashboard** — Risk KPIs, anomaly tables, Markdown/PDF executive report exports.
2. **Agentic Copilot** — Multi-hop LangGraph chat with live `st.status()` tool traces and Verification Gate status.
3. **What-If Simulator** — `yfinance` live market sync, Vendor/SKU price-shock sliders, margin comparison chart, and meeting-note warnings.
4. **Action Center & Live Feed** — Simulate Incoming Invoice trigger, editable dispute/hold notice drafter, and NetworkX Entity Graph explorer.

## Connected Modules
- Depends on: [[config]], [[data_factory]], [[parsers]], [[entity_graph]], [[vector_store]], [[audit_engine]], [[margin_simulator]], [[notice_drafter]], [[registry]], [[graph]], [[vault_sync]], [[watcher]]
- Back to [[Home]]
