from __future__ import annotations

import os
from datetime import date
from pathlib import Path

from backend.procurement.db_bridge import (
    ensure_django_ready,
    import_corpus_to_db,
    load_corpus_from_db,
)
from src.config import Settings
from src.data_factory import generate_dataset
from src.ingestion.entity_graph import SupplyChainGraph
from src.ingestion.parsers import load_corpus
from src.ingestion.vector_store import DocumentVectorStore
from src.tools.registry import ProcureGuardRuntime
from tests.test_vector_and_vault import FakeEmbedder


def test_django_post_save_signal_autosyncs_rag_graph_and_obsidian(tmp_path: Path) -> None:
    db_path = tmp_path / "test_pg.sqlite3"
    os.environ["PROCUREGUARD_DB_PATH"] = str(db_path)
    ensure_django_ready(db_path=db_path)
    from backend.procurement.models import AuditAnomaly, Invoice
    from backend.procurement.signals import register_live_runtime

    settings = Settings(
        project_root=tmp_path,
        data_dir=tmp_path / "data",
        exports_dir=tmp_path / "exports",
        vault_dir=tmp_path / "obsidian_vault",
    )
    ref_date = date(2026, 11, 30)
    generate_dataset(settings, seed=42, offline_only=True, reference_date=ref_date)
    disk_corpus = load_corpus(settings)
    import_corpus_to_db(disk_corpus)

    corpus = load_corpus_from_db()
    graph = SupplyChainGraph()
    graph.build_from_corpus(corpus)
    vstore = DocumentVectorStore(settings, embedder=FakeEmbedder())
    vstore.index_documents(corpus.documents)
    runtime = ProcureGuardRuntime(
        settings=settings, corpus=corpus, entity_graph=graph, vector_store=vstore
    )
    register_live_runtime(runtime)

    try:
        v1 = corpus.vendors_df[corpus.vendors_df["vendor_id"] == "VND-001"].iloc[0]
        over_rate = round(float(v1["contracted_rate"]) * 1.25, 2)
        qty = 500
        Invoice.objects.create(
            invoice_id="INV-2026-999",
            vendor_id="VND-001",
            sku_id=str(v1["primary_sku"]),
            invoice_date=ref_date.isoformat(),
            quantity=qty,
            billed_unit_price=over_rate,
            total_amount_due=round(qty * over_rate, 2),
            math_valid=True,
            source_file="INV-2026-999_VND-001.pdf",
            rel_path="04_pdf_invoices/INV-2026-999_VND-001.pdf",
        )

        assert "INV-2026-999" in runtime.corpus.invoices_df["invoice_id"].tolist()
        assert runtime.entity_graph.resolve_entity("INV-2026-999")["found"] is True
        assert AuditAnomaly.objects.filter(invoice_id="INV-2026-999").exists()
        assert (settings.vault_dir / "entities" / "INV-2026-999.md").is_file()
        assert (settings.vault_dir / "documents" / "INV-2026-999_VND-001.md").is_file()
        assert (settings.vault_dir / "Graph_Index.md").is_file()
    finally:
        register_live_runtime(None)
