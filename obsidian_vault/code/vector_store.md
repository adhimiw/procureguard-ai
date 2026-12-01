---
tags: [code, ingestion, rag]
module: src/ingestion/vector_store.py
---
# vector_store

Persistent local ChromaDB vector store backed by Ollama `qwen3-embedding:0.6b` embeddings with strict metadata filtering.

## Key Responsibilities
- Indexes `.docx` MSAs, meeting notes, and `.pdf` narratives with SHA-256 deterministic chunk IDs so re-runs skip already indexed chunks.
- `index_single_document()` enables <3s incremental indexing for newly dropped incoming invoices.
- `search(query, vendor_id, doc_type, top_k)` applies Chroma `where` filters to prevent cross-vendor retrieval contamination.

## Connected Modules
- Depends on: [[config]], [[parsers]]
- Used by: [[registry]], [[margin_simulator]], [[watcher]], [[app]]
- Back to [[Home]]
