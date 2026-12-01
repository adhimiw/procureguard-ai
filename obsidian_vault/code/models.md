---
tags: [code, django]
module: backend/procurement/models.py
---
# models

Eight Django ORM models serving as ProcureGuard AI's relational Source of Truth (`data/procureguard.sqlite3`).

## Models
- `RawMaterial`, `Vendor`, `FinishedGood`, `Invoice`, `ComplianceCert`, `QCReport`
- `DocumentRecord` (full text + SHA-256 of `.docx`/`.pdf` files)
- `AuditAnomaly` (persisted overbilling, expired ISO, and QC breaches)

## Connected Modules
- Used by: [[db_bridge]], [[signals]], [[admin]], [[synthetic_designer]], [[app]]
- Back to [[Home]]
