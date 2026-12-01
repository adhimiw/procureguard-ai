---
tags: [code, realtime]
module: src/watcher.py
---
# watcher

Event-driven incoming invoice monitor (`watchdog`) plus on-demand `simulate_incoming_invoice()` demo generator.

## Key Responsibilities
- Watches `data/incoming/*.pdf` and runs `ingest_and_audit_incoming_pdf()` in <3s (parses PDF, updates DataFrames, registers in [[entity_graph]], indexes incrementally in [[vector_store]], runs [[audit_engine]], drafts [[notice_drafter]] if anomalous, and refreshes [[vault_sync]]).
- `simulate_incoming_invoice()` creates a fresh clean or 8–18% overbilled PDF on the fly for live Streamlit demos.

## Connected Modules
- Depends on: [[data_factory]], [[parsers]], [[audit_engine]], [[notice_drafter]], [[registry]], [[vault_sync]]
- Used by: [[app]], [[run_benchmark]]
- Back to [[Home]]
