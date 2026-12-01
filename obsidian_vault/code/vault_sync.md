---
tags: [code, obsidian]
module: src/vault_sync.py
---
# vault_sync

Exports structured procurement entities and live audit anomalies into `obsidian_vault/entities/*.md` with Obsidian wikilinks.

## Key Responsibilities
- Writes one Obsidian Markdown note per Vendor (`#vendor`), Raw Material SKU (`#sku`), Finished Good (`#product`), and Invoice (`#invoice`), tagging flagged vendors and overbilled invoices with `#anomaly`.
- Connects entity notes directly to code notes (`[[audit_engine]]`, `[[margin_simulator]]`, `[[notice_drafter]]`) so Obsidian Graph View displays both code architecture and supply-chain anomalies together.

## Connected Modules
- Depends on: [[config]], [[parsers]]
- Triggered by: [[app]], [[run_benchmark]]
- Back to [[Home]]
