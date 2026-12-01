---
tags: [code, django]
module: backend/procurement/db_bridge.py
---
# db_bridge

Dual-Sync bridge converting between `StructuredCorpus` (Pandas/`ParsedDocument`) and Django ORM QuerySets (`data/procureguard.sqlite3`).

## Key Functions
- `ensure_django_ready()` — Configures Django settings, supports isolated SQLite test DBs, and runs migrations idempotently.
- `import_corpus_to_db()` / `load_corpus_from_db()` — Populates Django ORM or reconstructs typed Pandas DataFrames + `ParsedDocument` rows.
- `export_db_to_excel_snapshots()` & `save_anomalies_to_db()` — Keeps `.xlsx` workbooks and `AuditAnomaly` table synchronized.

## Connected Modules
- Depends on: [[models]], [[config]], [[data_factory]], [[parsers]]
- Used by: [[signals]], [[synthetic_designer]], [[app]]
- Back to [[Home]]
