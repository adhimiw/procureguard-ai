from __future__ import annotations

from datetime import date
from pathlib import Path

from src.config import Settings
from src.data_factory import generate_dataset
from src.ingestion.entity_graph import SupplyChainGraph
from src.ingestion.parsers import load_corpus
from src.ingestion.vector_store import DocumentVectorStore
from src.tools.registry import ProcureGuardRuntime
from src.watcher import simulate_incoming_invoice
from tests.test_vector_and_vault import FakeEmbedder


def test_simulate_incoming_invoice_detects_overbill_and_drafts_notice(tmp_path: Path) -> None:
    settings = Settings(
        project_root=tmp_path,
        data_dir=tmp_path / "data",
        exports_dir=tmp_path / "exports",
        vault_dir=tmp_path / "obsidian_vault",
    )
    generate_dataset(settings, seed=42, offline_only=True, reference_date=date(2026, 11, 30))
    corpus = load_corpus(settings)
    graph = SupplyChainGraph()
    graph.build_from_corpus(corpus)
    vstore = DocumentVectorStore(settings, embedder=FakeEmbedder())
    vstore.index_documents(corpus.documents)
    runtime = ProcureGuardRuntime(
        settings=settings, corpus=corpus, entity_graph=graph, vector_store=vstore
    )

    alert = simulate_incoming_invoice(runtime, vendor_id="VND-002", overbill=True)
    assert alert["has_anomaly"] is True
    assert alert["ingest_seconds"] < 3.0
    assert alert["draft_notice"] is not None
    assert "Clause 4.1" in alert["draft_notice"]["body"]
