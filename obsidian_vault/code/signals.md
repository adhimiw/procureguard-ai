---
tags: [code, django]
module: backend/procurement/signals.py
---
# signals

Django `post_save` and `post_delete` signal handlers that keep Hybrid RAG, NetworkX, and the 1:1 Obsidian Vault automatically updated whenever DB rows change.

## Key Responsibilities
- `pause_auto_sync()` prevents signal storms during bulk imports (`import_corpus_to_db`, `commit_batch_to_django`).
- `sync_runtime_from_db()` reloads `StructuredCorpus`, exports Excel snapshots, rebuilds [[entity_graph]], incrementally embeds into [[vector_store]], runs [[audit_engine]], saves `AuditAnomaly` rows, and commits a 1:1 [[vault_sync]] snapshot.

## Connected Modules
- Depends on: [[models]], [[db_bridge]], [[audit_engine]], [[vault_sync]]
- Used by: [[sandbox]], [[watcher]], [[synthetic_designer]], [[app]]
- Back to [[Home]]
