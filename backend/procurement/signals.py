from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from backend.procurement.models import (
    ComplianceCert,
    DocumentRecord,
    FinishedGood,
    Invoice,
    QCReport,
    RawMaterial,
    Vendor,
)

if TYPE_CHECKING:
    from src.tools.registry import ProcureGuardRuntime

_STATE = threading.local()
_LIVE_RUNTIME: ProcureGuardRuntime | None = None
_SYNC_LOCK = threading.RLock()


def is_auto_sync_paused() -> bool:
    return bool(getattr(_STATE, "paused_depth", 0) > 0)


@contextmanager
def pause_auto_sync() -> Iterator[None]:
    depth = int(getattr(_STATE, "paused_depth", 0))
    _STATE.paused_depth = depth + 1
    try:
        yield
    finally:
        _STATE.paused_depth = depth


def register_live_runtime(runtime: ProcureGuardRuntime | None) -> None:
    global _LIVE_RUNTIME
    _LIVE_RUNTIME = runtime


def is_runtime_django_bound(runtime: object) -> bool:
    return _LIVE_RUNTIME is not None and _LIVE_RUNTIME is runtime


def sync_runtime_from_db(reason: str) -> dict[str, Any] | None:
    from backend.procurement.db_bridge import (
        export_db_to_excel_snapshots,
        load_corpus_from_db,
        save_anomalies_to_db,
    )
    from src.tools.audit_engine import run_discrepancy_audit
    from src.vault_sync import sync_entities_to_vault

    with _SYNC_LOCK:
        corpus = load_corpus_from_db()
        qc_floor = _LIVE_RUNTIME.settings.qc_defect_threshold_pct if _LIVE_RUNTIME else 5.0
        audit = run_discrepancy_audit(corpus, qc_threshold_pct=qc_floor)
        save_anomalies_to_db(audit)

        if _LIVE_RUNTIME is not None:
            export_db_to_excel_snapshots(_LIVE_RUNTIME.settings, corpus)
            _LIVE_RUNTIME.corpus = corpus
            _LIVE_RUNTIME.entity_graph.build_from_corpus(corpus)
            _LIVE_RUNTIME.vector_store.index_documents(corpus.documents, prune_stale=True)
            sync_entities_to_vault(
                _LIVE_RUNTIME.settings,
                corpus,
                anomalies=audit,
                entity_graph=_LIVE_RUNTIME.entity_graph,
                reason=reason,
            )
        return audit


def _on_model_changed(sender: type[Any], instance: Any, **kwargs: Any) -> None:
    if is_auto_sync_paused():
        return
    if sender is Invoice:
        # Ensure DocumentRecord exists when an Invoice is created directly via Django ORM/Admin
        from backend.procurement.models import DocumentRecord

        rel = str(
            instance.rel_path or f"04_pdf_invoices/{instance.invoice_id}_{instance.vendor_id}.pdf"
        )
        if not DocumentRecord.objects.filter(rel_path=rel).exists():
            text = (
                f"COMMERCIAL SHIPPING INVOICE - {instance.invoice_id}\n"
                f"Invoice Date: {instance.invoice_date}\n"
                f"Vendor ID: {instance.vendor_id}\n"
                f"SKU: {instance.sku_id}\n"
                f"Quantity Shipped: {instance.quantity} units\n"
                f"Billed Unit Price: ${instance.billed_unit_price:.2f}\n"
                f"Total Amount Due: ${instance.total_amount_due:,.2f}\n"
            )
            with pause_auto_sync():
                DocumentRecord.objects.update_or_create(
                    rel_path=rel,
                    defaults={
                        "source_file": instance.source_file
                        or f"{instance.invoice_id}_{instance.vendor_id}.pdf",
                        "doc_type": "invoice",
                        "vendor_id": instance.vendor_id,
                        "sku_id": instance.sku_id,
                        "invoice_id": instance.invoice_id,
                        "content_text": text,
                        "sha256": f"orm_{instance.invoice_id}",
                    },
                )
    sync_runtime_from_db(f"Django auto-sync: {sender.__name__} {instance.pk}")


for _model in (
    RawMaterial,
    Vendor,
    FinishedGood,
    Invoice,
    ComplianceCert,
    QCReport,
    DocumentRecord,
):
    receiver(post_save, sender=_model, weak=False)(_on_model_changed)
    receiver(post_delete, sender=_model, weak=False)(_on_model_changed)
