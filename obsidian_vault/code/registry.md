---
tags: [code, tools]
module: src/tools/registry.py
---
# registry

Exposes all 6 deterministic LangChain/LangGraph tools with flat typed schemas so local Ollama models call them reliably.

## Registered Tools
1. `resolve_vendor_graph` -> [[entity_graph]]
2. `query_excel_data` -> [[parsers]] DataFrames
3. `search_documents` -> [[vector_store]]
4. `run_discrepancy_audit_tool` -> [[audit_engine]]
5. `simulate_margin_impact_tool` -> [[margin_simulator]]
6. `draft_vendor_notice_tool` -> [[notice_drafter]]

## Connected Modules
- Depends on: [[config]], [[entity_graph]], [[parsers]], [[vector_store]], [[audit_engine]], [[margin_simulator]], [[notice_drafter]]
- Used by: [[graph]], [[app]]
- Back to [[Home]]
