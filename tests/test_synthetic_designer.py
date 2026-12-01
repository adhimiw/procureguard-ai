from __future__ import annotations

import json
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
from src.synthetic_designer import (
    DesignerRunConfig,
    SyntheticInvoiceDraft,
    apply_quality_gates,
    commit_batch_to_django,
    preview_batch,
)
from src.tools.registry import ProcureGuardRuntime
from tests.test_vector_and_vault import FakeEmbedder


def test_quality_gates_filter_bad_math_pii_and_duplicates() -> None:
    drafts = [
        SyntheticInvoiceDraft(
            invoice_id="INV-2026-801",
            vendor_id="VND-001",
            vendor_name="Acme Metals",
            sku="RM-AL6061",
            material_name="Aluminum 6061 (kg)",
            invoice_date="2026-11-30",
            quantity=100,
            contracted_rate=2.85,
            billed_unit_price=3.00,
            total_amount_due=999.00,
            is_overbilled=True,
            persona="AP Auditor",
            scenario_note="Bad math row",
            qa_question="Audit INV-2026-801 math check?",
            qa_answer="Invalid",
        ),
        SyntheticInvoiceDraft(
            invoice_id="INV-2026-802",
            vendor_id="VND-001",
            vendor_name="Acme Metals",
            sku="RM-AL6061",
            material_name="Aluminum 6061 (kg)",
            invoice_date="2026-11-30",
            quantity=100,
            contracted_rate=2.85,
            billed_unit_price=2.85,
            total_amount_due=285.00,
            is_overbilled=False,
            persona="AP Auditor",
            scenario_note="Contact SSN 123-45-6789 for billing",
            qa_question="Audit INV-2026-802 PII check?",
            qa_answer="Has PII",
        ),
        SyntheticInvoiceDraft(
            invoice_id="INV-2026-803",
            vendor_id="VND-002",
            vendor_name="Beta Metals",
            sku="RM-CU110",
            material_name="Copper Wire C110 (kg)",
            invoice_date="2026-11-30",
            quantity=200,
            contracted_rate=9.60,
            billed_unit_price=9.60,
            total_amount_due=1920.00,
            is_overbilled=False,
            persona="Ops Analyst",
            scenario_note="Standard shipment",
            qa_question="Audit INV-2026-803 from VND-002 for Copper Wire C110?",
            qa_answer="Compliant",
        ),
        SyntheticInvoiceDraft(
            invoice_id="INV-2026-804",
            vendor_id="VND-002",
            vendor_name="Beta Metals",
            sku="RM-CU110",
            material_name="Copper Wire C110 (kg)",
            invoice_date="2026-11-30",
            quantity=200,
            contracted_rate=9.60,
            billed_unit_price=9.60,
            total_amount_due=1920.00,
            is_overbilled=False,
            persona="Ops Analyst",
            scenario_note="Duplicate wording",
            qa_question="Audit INV-2026-803 from VND-002 for Copper Wire C110?",
            qa_answer="Duplicate",
        ),
    ]
    kept, report = apply_quality_gates(drafts)
    assert len(kept) == 1
    assert report.dropped_math == 1
    assert report.dropped_pii == 1
    assert report.dropped_dedup == 1


def test_synthetic_designer_preview_and_commit_to_django(tmp_path: Path) -> None:
    db_path = tmp_path / "sdg_pg.sqlite3"
    os.environ["PROCUREGUARD_DB_PATH"] = str(db_path)
    ensure_django_ready(db_path=db_path)
    from backend.procurement.models import Invoice
    from backend.procurement.signals import register_live_runtime

    settings = Settings(
        project_root=tmp_path,
        data_dir=tmp_path / "data",
        exports_dir=tmp_path / "exports",
        vault_dir=tmp_path / "obsidian_vault",
    )
    generate_dataset(settings, seed=42, offline_only=True, reference_date=date(2026, 11, 30))
    import_corpus_to_db(load_corpus(settings))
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
        batch = preview_batch(
            runtime,
            DesignerRunConfig(num_invoices=4, overbill_rate=0.5, use_llm_text=False, seed=7),
        )
        assert batch.quality_report.passed_count == 4

        result = commit_batch_to_django(runtime, batch)
        assert result["inserted_invoices"] == 4
        assert Invoice.objects.count() == 29

        jsonl_file = Path(result["jsonl_export"])
        assert jsonl_file.is_file()
        lines = jsonl_file.read_text(encoding="utf-8").strip().splitlines()
        assert len(lines) == 4
        first = json.loads(lines[0])
        assert len(first["messages"]) == 2
        assert (settings.vault_dir / "Graph_Index.md").is_file()
    finally:
        register_live_runtime(None)
