from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from src.config import Settings
from src.data_factory import generate_dataset
from src.ingestion.entity_graph import SupplyChainGraph
from src.ingestion.parsers import load_corpus
from src.ingestion.vector_store import DocumentVectorStore
from src.tools.registry import ProcureGuardRuntime
from src.tools.sandbox import renew_vendor_iso_cert, update_vendor_contracted_rate
from src.vault_sync import get_vault_history, sync_entities_to_vault


class FakeEmbedder:
    def __init__(self, dim: int = 48) -> None:
        self._dim = dim

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for text in texts:
            vec = [0.0] * self._dim
            for tok in re.findall(r"[a-z0-9_-]+", text.lower()):
                idx = int(hashlib.md5(tok.encode()).hexdigest(), 16) % self._dim
                vec[idx] += 1.0
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            out.append([v / norm for v in vec])
        return out


def test_vector_store_metadata_filter_and_vault_sync(tmp_path: Path) -> None:
    settings = Settings(
        project_root=tmp_path,
        data_dir=tmp_path / "data",
        exports_dir=tmp_path / "exports",
        vault_dir=tmp_path / "obsidian_vault",
    )
    generate_dataset(settings, seed=42, offline_only=True, reference_date=date(2026, 11, 30))
    corpus = load_corpus(settings)

    store = DocumentVectorStore(settings, embedder=FakeEmbedder())
    added = store.index_documents(corpus.documents)
    assert added > 0
    assert store.index_documents(corpus.documents) == 0

    hits = store.search(
        "12% surcharge freight bottlenecks", vendor_id="VND-001", doc_type="meeting_notes", top_k=3
    )
    assert hits
    assert all(h["vendor_id"] == "VND-001" for h in hits)
    assert hits[0]["source_file"] == "Meeting_Notes_VND-001.docx"

    written = sync_entities_to_vault(settings, corpus, reason="Initial test sync")
    assert written == 5 + 10 + 12 + 25 + len(corpus.documents)
    assert (settings.vault_dir / "entities" / "VND-001.md").is_file()
    assert (settings.vault_dir / "entities" / "INV-2026-008.md").is_file()
    assert (settings.vault_dir / "documents" / "MSA_VND-001.md").is_file()
    assert (settings.vault_dir / "Graph_Index.md").is_file()
    assert (settings.vault_dir / "history" / "CHANGELOG.md").is_file()

    eg = SupplyChainGraph()
    eg.build_from_corpus(corpus)
    rt = ProcureGuardRuntime(settings=settings, corpus=corpus, entity_graph=eg, vector_store=store)
    res_iso = renew_vendor_iso_cert(rt, "VND-003")
    assert res_iso["remaining_expired_certs"] == 1
    res_rate = update_vendor_contracted_rate(rt, "VND-001", 3.50)
    assert res_rate["new_rate"] == 3.50

    history = get_vault_history(settings, limit=5)
    assert len(history) >= 2


def test_vector_store_replaces_updated_doc_and_prunes_stale(tmp_path: Path) -> None:
    from src.ingestion.parsers import ParsedDocument

    settings = Settings(
        project_root=tmp_path,
        data_dir=tmp_path / "data",
        exports_dir=tmp_path / "exports",
        vault_dir=tmp_path / "obsidian_vault",
    )
    store = DocumentVectorStore(settings, embedder=FakeEmbedder())
    doc_a = ParsedDocument(
        source_file="MSA_VND-001.docx",
        rel_path="02_word_msas/MSA_VND-001.docx",
        doc_type="msa",
        vendor_id="VND-001",
        text="Clause 4.1 cap is 5% annual escalation.",
    )
    doc_b = ParsedDocument(
        source_file="Temp_Doc.pdf",
        rel_path="incoming/Temp_Doc.pdf",
        doc_type="invoice",
        vendor_id="VND-002",
        text="Temporary invoice record.",
    )
    assert store.index_documents([doc_a, doc_a, doc_b]) == 2
    assert store.count() == 2

    doc_a_updated = ParsedDocument(
        source_file="MSA_VND-001.docx",
        rel_path="02_word_msas/MSA_VND-001.docx",
        doc_type="msa",
        vendor_id="VND-001",
        text="Clause 4.1 cap updated to 3% annual escalation.",
    )
    assert store.index_documents([doc_a_updated], prune_stale=True) == 1
    assert store.count() == 1
    hits = store.search("3% annual escalation", vendor_id="VND-001", top_k=2)
    assert len(hits) == 1
    assert "3%" in hits[0]["text"]
