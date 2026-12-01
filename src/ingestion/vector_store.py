from __future__ import annotations

import hashlib
from collections.abc import Sequence
from typing import Any, Protocol

import chromadb
import ollama

from src.config import Settings
from src.ingestion.parsers import ParsedDocument


class EmbedderProtocol(Protocol):
    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class OllamaEmbedder:
    def __init__(self, settings: Settings) -> None:
        self._model = settings.embed_model
        self._client = ollama.Client(host=settings.ollama_host, timeout=settings.request_timeout_s)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        resp = self._client.embed(model=self._model, input=list(texts))
        raw = (
            resp.get("embeddings") if isinstance(resp, dict) else getattr(resp, "embeddings", None)
        )
        if not isinstance(raw, list):
            raise RuntimeError("Ollama embed response missing embeddings")
        return [[float(v) for v in vec] for vec in raw]


def _chunk_text(text: str, max_chars: int = 900, overlap: int = 120) -> list[str]:
    clean = text.strip()
    if len(clean) <= max_chars:
        return [clean] if clean else []
    chunks: list[str] = []
    start = 0
    while start < len(clean):
        end = min(start + max_chars, len(clean))
        piece = clean[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(clean):
            break
        start = max(end - overlap, start + 1)
    return chunks


class DocumentVectorStore:
    def __init__(
        self,
        settings: Settings,
        embedder: EmbedderProtocol | None = None,
        collection_name: str = "procureguard_docs",
    ) -> None:
        self._settings = settings
        self._settings.ensure_dirs()
        self._embedder: EmbedderProtocol = embedder or OllamaEmbedder(settings)
        self._client: Any = chromadb.PersistentClient(path=str(settings.chroma_dir))
        self._col: Any = self._client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def count(self) -> int:
        return int(self._col.count())

    def index_documents(
        self,
        docs: Sequence[ParsedDocument],
        *,
        batch_size: int = 32,
        prune_stale: bool = False,
    ) -> int:
        unique_docs: dict[str, ParsedDocument] = {doc.rel_path: doc for doc in docs}
        ids: list[str] = []
        texts: list[str] = []
        metas: list[dict[str, str]] = []
        rel_to_ids: dict[str, set[str]] = {}

        for doc in unique_docs.values():
            doc_hash = hashlib.sha256(f"{doc.rel_path}:{doc.text}".encode()).hexdigest()[:12]
            doc_ids: set[str] = set()
            for idx, chunk in enumerate(_chunk_text(doc.text)):
                cid = f"{doc_hash}_{idx}"
                ids.append(cid)
                doc_ids.add(cid)
                texts.append(chunk)
                metas.append(
                    {
                        "source_file": doc.source_file,
                        "rel_path": doc.rel_path,
                        "doc_type": doc.doc_type,
                        "vendor_id": doc.vendor_id or "UNKNOWN",
                        "sku": doc.sku or "UNKNOWN",
                        "invoice_id": doc.invoice_id or "",
                    }
                )
            rel_to_ids[doc.rel_path] = doc_ids

        if prune_stale and self.count() > 0:
            stored = self._col.get(include=["metadatas"])
            stale_ids = [
                str(cid)
                for cid, meta in zip(
                    stored.get("ids", []), stored.get("metadatas", []), strict=True
                )
                if str((meta or {}).get("rel_path", "")) not in unique_docs
            ]
            if stale_ids:
                self._col.delete(ids=stale_ids)

        if not ids:
            return 0

        existing = set(self._col.get(ids=ids).get("ids", []))
        new_indices = [i for i, cid in enumerate(ids) if cid not in existing]
        if not new_indices:
            return 0

        # Remove older versions of any updated rel_path before upserting its new chunks.
        changed_rels = {metas[i]["rel_path"] for i in new_indices}
        for rel_path in changed_rels:
            old = self._col.get(where={"rel_path": rel_path}, include=[])
            obsolete = [
                str(cid) for cid in old.get("ids", []) if str(cid) not in rel_to_ids[rel_path]
            ]
            if obsolete:
                self._col.delete(ids=obsolete)

        for pos in range(0, len(new_indices), batch_size):
            slice_idx = new_indices[pos : pos + batch_size]
            batch_texts = [texts[i] for i in slice_idx]
            vectors = self._embedder.embed(batch_texts)
            self._col.upsert(
                ids=[ids[i] for i in slice_idx],
                embeddings=vectors,
                documents=batch_texts,
                metadatas=[metas[i] for i in slice_idx],
            )
        return len(new_indices)

    def index_single_document(self, doc: ParsedDocument) -> int:
        return self.index_documents([doc], batch_size=8)

    def search(
        self,
        query: str,
        *,
        vendor_id: str | None = None,
        doc_type: str | None = None,
        top_k: int = 5,
    ) -> list[dict[str, Any]]:
        if self.count() == 0:
            return []
        clauses: list[dict[str, str]] = []
        if vendor_id:
            clauses.append({"vendor_id": vendor_id})
        if doc_type:
            clauses.append({"doc_type": doc_type})

        where: dict[str, Any] | None = None
        if len(clauses) == 1:
            where = clauses[0]
        elif len(clauses) > 1:
            where = {"$and": clauses}

        vec = self._embedder.embed([query])
        n_results = min(top_k, self.count())
        raw = self._col.query(query_embeddings=vec, n_results=n_results, where=where)
        docs = (raw.get("documents") or [[]])[0]
        metas = (raw.get("metadatas") or [[]])[0]
        dists = (raw.get("distances") or [[]])[0]

        results: list[dict[str, Any]] = []
        for text, meta, dist in zip(docs, metas, dists, strict=True):
            results.append(
                {
                    "source_file": str(meta.get("source_file", "")),
                    "doc_type": str(meta.get("doc_type", "")),
                    "vendor_id": str(meta.get("vendor_id", "")),
                    "sku": str(meta.get("sku", "")),
                    "score": round(1.0 - float(dist), 4),
                    "text": str(text),
                }
            )
        return results
