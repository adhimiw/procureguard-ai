from __future__ import annotations

import hashlib
import random
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
from watchdog.events import FileCreatedEvent, FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from src.data_factory import write_simple_pdf
from src.ingestion.parsers import parse_invoice_pdf
from src.tools.audit_engine import run_discrepancy_audit
from src.tools.notice_drafter import draft_vendor_notice
from src.tools.registry import ProcureGuardRuntime
from src.vault_sync import sync_entities_to_vault


def _django_bound(runtime: ProcureGuardRuntime) -> bool:
    from django.apps import apps

    if not apps.ready:
        return False
    from backend.procurement.signals import is_runtime_django_bound

    return is_runtime_django_bound(runtime)


def ingest_and_audit_incoming_pdf(
    runtime: ProcureGuardRuntime,
    pdf_path: Path,
) -> dict[str, Any]:
    start = time.perf_counter()
    doc, row = parse_invoice_pdf(pdf_path, runtime.settings.data_dir)
    inv_id = str(row["invoice_id"])

    existing_ids = set(runtime.corpus.invoices_df["invoice_id"].astype(str).tolist())
    if inv_id not in existing_ids:
        if _django_bound(runtime):
            from backend.procurement.models import DocumentRecord, Invoice
            from backend.procurement.signals import pause_auto_sync, sync_runtime_from_db

            with pause_auto_sync():
                Invoice.objects.update_or_create(
                    invoice_id=inv_id,
                    defaults={
                        "vendor_id": str(row["vendor_id"]),
                        "sku_id": str(row["sku"]),
                        "invoice_date": str(row["invoice_date"]),
                        "quantity": int(row["quantity"]),
                        "billed_unit_price": float(row["billed_unit_price"]),
                        "total_amount_due": float(row["total_amount_due"]),
                        "math_valid": bool(row.get("math_valid", True)),
                        "source_file": str(row["source_file"]),
                        "rel_path": str(row["rel_path"]),
                    },
                )
                DocumentRecord.objects.update_or_create(
                    rel_path=doc.rel_path,
                    defaults={
                        "source_file": doc.source_file,
                        "doc_type": doc.doc_type,
                        "vendor_id": doc.vendor_id,
                        "sku_id": doc.sku,
                        "invoice_id": doc.invoice_id or "",
                        "content_text": doc.text,
                        "sha256": hashlib.sha256(f"{doc.rel_path}:{doc.text}".encode()).hexdigest(),
                    },
                )
            full_audit = sync_runtime_from_db(f"Watchdog incoming invoice: {inv_id}")
        else:
            runtime.corpus.invoices_df = pd.concat(
                [runtime.corpus.invoices_df, pd.DataFrame([row])],
                ignore_index=True,
            )
            runtime.corpus.documents.append(doc)
            runtime.entity_graph.register_document(doc)
            runtime.vector_store.index_single_document(doc)
            full_audit = run_discrepancy_audit(
                runtime.corpus,
                qc_threshold_pct=runtime.settings.qc_defect_threshold_pct,
            )
            sync_entities_to_vault(
                runtime.settings,
                runtime.corpus,
                anomalies=full_audit,
                entity_graph=runtime.entity_graph,
                reason=f"Watchdog incoming invoice: {inv_id}",
            )
    else:
        full_audit = run_discrepancy_audit(
            runtime.corpus,
            qc_threshold_pct=runtime.settings.qc_defect_threshold_pct,
        )

    audit = run_discrepancy_audit(
        runtime.corpus,
        scope=inv_id,
        qc_threshold_pct=runtime.settings.qc_defect_threshold_pct,
    )
    elapsed_s = round(time.perf_counter() - start, 3)

    draft: dict[str, Any] | None = None
    if audit["overbilled_invoices"]:
        draft = draft_vendor_notice(
            runtime.corpus,
            vendor_id=str(row["vendor_id"]),
            violation_type="overbilling",
            invoice_id=inv_id,
            audit_result=audit,
        )
    elif audit["expired_certs"]:
        draft = draft_vendor_notice(
            runtime.corpus,
            vendor_id=str(row["vendor_id"]),
            violation_type="expired_iso",
            audit_result=audit,
        )

    return {
        "invoice_id": inv_id,
        "vendor_id": str(row["vendor_id"]),
        "source_file": str(row["source_file"]),
        "ingest_seconds": elapsed_s,
        "has_anomaly": audit["critical_anomaly_count"] > 0,
        "audit": audit,
        "full_exposure_usd": full_audit["total_exposure_usd"] if full_audit else 0.0,
        "draft_notice": draft,
    }


def simulate_incoming_invoice(
    runtime: ProcureGuardRuntime,
    *,
    vendor_id: str | None = None,
    overbill: bool = True,
) -> dict[str, Any]:
    runtime.settings.ensure_dirs()
    vendors = runtime.corpus.vendors_df.to_dict(orient="records")
    if vendor_id:
        match = [v for v in vendors if str(v["vendor_id"]) == vendor_id.upper()]
        vendor = match[0] if match else vendors[0]
    else:
        vendor = random.choice(vendors)

    existing_ids = set(runtime.corpus.invoices_df["invoice_id"].astype(str).tolist())
    next_num = len(runtime.corpus.invoices_df) + 1
    while f"INV-2026-{next_num:03d}" in existing_ids:
        next_num += 1
    inv_id = f"INV-2026-{next_num:03d}"

    qty = random.randint(300, 1200)
    contracted = float(vendor["contracted_rate"])
    billed = round(contracted * random.uniform(1.08, 1.18), 2) if overbill else contracted
    total = round(qty * billed, 2)

    pdf_path = runtime.settings.incoming_dir / f"{inv_id}_{vendor['vendor_id']}.pdf"
    write_simple_pdf(
        pdf_path,
        f"COMMERCIAL SHIPPING INVOICE - {inv_id}",
        [
            f"Invoice ID: {inv_id}",
            f"Invoice Date: {date.today().isoformat()}",
            f"Vendor: {vendor['vendor_name']} (Vendor ID: {vendor['vendor_id']})",
            f"SKU: {vendor['primary_sku']} - {vendor['material_name']}",
            f"Quantity Shipped: {qty} units",
            f"Billed Unit Price: ${billed:.2f}",
            f"Total Amount Due: ${total:,.2f}",
            f"Payment Terms: {vendor['payment_terms']}",
        ],
    )
    return ingest_and_audit_incoming_pdf(runtime, pdf_path)


class _IncomingPDFHandler(FileSystemEventHandler):
    def __init__(
        self,
        runtime: ProcureGuardRuntime,
        on_alert: Callable[[dict[str, Any]], None],
    ) -> None:
        self._runtime = runtime
        self._on_alert = on_alert

    def on_created(self, event: FileSystemEvent) -> None:
        if not isinstance(event, FileCreatedEvent) or event.is_directory:
            return
        path = Path(str(event.src_path))
        if path.suffix.lower() != ".pdf":
            return
        time.sleep(0.2)
        alert = ingest_and_audit_incoming_pdf(self._runtime, path)
        self._on_alert(alert)


class IncomingInvoiceWatcher:
    def __init__(
        self,
        runtime: ProcureGuardRuntime,
        on_alert: Callable[[dict[str, Any]], None],
    ) -> None:
        self._runtime = runtime
        self._observer: Any = Observer()
        self._handler = _IncomingPDFHandler(runtime, on_alert)

    def start(self) -> None:
        self._runtime.settings.ensure_dirs()
        self._observer.schedule(
            self._handler, str(self._runtime.settings.incoming_dir), recursive=False
        )
        self._observer.start()

    def stop(self) -> None:
        self._observer.stop()
        self._observer.join(timeout=3.0)
