---
tags: [code, tools]
module: src/tools/sandbox.py
---
# sandbox

Interactive live data manipulation helpers for demonstrating how edits immediately update the 3D NetworkX graph and Obsidian vault version history.

## Functions
- `update_vendor_contracted_rate()` — Updates `master_vendor_pricing.xlsx`, recalculates audits via [[audit_engine]], and commits a new Obsidian vault snapshot via [[vault_sync]].
- `renew_vendor_iso_cert()` — Extends an expired vendor's ISO-9001 expiry by 365 days so its red `#anomaly` node turns clean live in [[visualize_graph]].

## Connected Modules
- Depends on: [[data_factory]], [[audit_engine]], [[registry]], [[vault_sync]]
- Used by: [[app]]
- Back to [[Home]]
