---
tags: [code, ingestion, graph]
module: src/ingestion/entity_graph.py
---
# entity_graph

In-memory NetworkX directed graph linking `VND-xxx`, `RM-xxxx`, `INV-xxxx`, `FG-xxx`, and every source document filename.

## Key Responsibilities
- `build_from_corpus()` wires `SUPPLIES`, `USED_IN`, `SUPPLIES_FOR`, `ISSUED`, `BILLS_SKU`, and `HAS_<DOC_TYPE>` edges across all 68+ files.
- `register_document()` supports incremental single-PDF registration without rebuilding the graph.
- `resolve_entity(entity_id)` returns all linked vendors, SKUs, invoices, finished goods, and source filenames in 1–2 hops.

## Connected Modules
- Depends on: [[parsers]]
- Used by: [[registry]], [[watcher]], [[app]]
- Back to [[Home]]
