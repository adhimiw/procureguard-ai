from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

import django
import pandas as pd
from django.apps import apps
from django.conf import settings as django_settings
from django.core.management import call_command
from django.db import connections, transaction

from src.config import Settings
from src.data_factory import SUBDIRS
from src.ingestion.parsers import ParsedDocument, StructuredCorpus


def ensure_django_ready(db_path: Path | None = None) -> None:
    if db_path is not None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        os.environ["PROCUREGUARD_DB_PATH"] = str(db_path)
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.pg_db.settings")

    if not apps.ready:
        django.setup()

    if db_path is not None:
        current = str(django_settings.DATABASES["default"].get("NAME", ""))
        if current != str(db_path):
            connections["default"].close()
            django_settings.DATABASES["default"]["NAME"] = str(db_path)

    conn = connections["default"]
    conn.ensure_connection()
    tables = conn.introspection.table_names()
    if "procurement_vendor" not in tables:
        call_command("migrate", verbosity=0)


def _doc_sha256(doc: ParsedDocument) -> str:
    return hashlib.sha256(f"{doc.rel_path}:{doc.text}".encode()).hexdigest()


def import_corpus_to_db(corpus: StructuredCorpus) -> dict[str, int]:
    from backend.procurement.models import (
        ComplianceCert,
        DocumentRecord,
        FinishedGood,
        Invoice,
        QCReport,
        RawMaterial,
        Vendor,
    )
    from backend.procurement.signals import pause_auto_sync

    counts = {"materials": 0, "vendors": 0, "bom": 0, "invoices": 0, "certs": 0, "qc": 0, "docs": 0}
    with pause_auto_sync(), transaction.atomic():
        for row in corpus.materials_df.to_dict(orient="records"):
            RawMaterial.objects.update_or_create(
                sku=str(row["sku"]),
                defaults={
                    "material_name": str(row["material_name"]),
                    "market_rate": float(row["market_rate"]),
                },
            )
            counts["materials"] += 1

        for row in corpus.vendors_df.to_dict(orient="records"):
            Vendor.objects.update_or_create(
                vendor_id=str(row["vendor_id"]),
                defaults={
                    "vendor_name": str(row["vendor_name"]),
                    "email": str(row["email"]),
                    "primary_sku_id": str(row["primary_sku"]),
                    "contracted_rate": float(row["contracted_rate"]),
                    "max_escalation_pct": float(row["max_escalation_pct"]),
                    "late_penalty_pct": float(row["late_penalty_pct"]),
                    "payment_terms": str(row["payment_terms"]),
                    "iso_expiry": str(row["iso_expiry"]),
                },
            )
            counts["vendors"] += 1

        for row in corpus.bom_df.to_dict(orient="records"):
            FinishedGood.objects.update_or_create(
                product_id=str(row["product_id"]),
                defaults={
                    "product_name": str(row["product_name"]),
                    "primary_vendor_id": str(row["primary_vendor_id"]),
                    "raw_material_id": str(row["raw_material_sku"]),
                    "material_qty_per_unit": float(row["material_qty_per_unit"]),
                    "other_mfg_cost_usd": float(row["other_mfg_cost_usd"]),
                    "unit_selling_price_usd": float(row["unit_selling_price_usd"]),
                    "current_stock_units": int(row["current_stock_units"]),
                },
            )
            counts["bom"] += 1

        for row in corpus.invoices_df.to_dict(orient="records"):
            Invoice.objects.update_or_create(
                invoice_id=str(row["invoice_id"]),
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
            counts["invoices"] += 1

        for row in corpus.certs_df.to_dict(orient="records"):
            ComplianceCert.objects.update_or_create(
                cert_id=str(row["cert_id"]),
                defaults={
                    "vendor_id": str(row["vendor_id"]),
                    "sku_id": str(row["sku"]),
                    "valid_until": str(row["valid_until"]),
                    "source_file": str(row["source_file"]),
                    "rel_path": str(row["rel_path"]),
                },
            )
            counts["certs"] += 1

        for row in corpus.qc_df.to_dict(orient="records"):
            QCReport.objects.update_or_create(
                batch_id=str(row["batch_id"]),
                defaults={
                    "vendor_id": str(row["vendor_id"]),
                    "sku_id": str(row["sku"]),
                    "defect_rate_pct": float(row["defect_rate_pct"]),
                    "verdict": str(row["verdict"]),
                    "source_file": str(row["source_file"]),
                    "rel_path": str(row["rel_path"]),
                },
            )
            counts["qc"] += 1

        for doc in corpus.documents:
            DocumentRecord.objects.update_or_create(
                rel_path=doc.rel_path,
                defaults={
                    "source_file": doc.source_file,
                    "doc_type": doc.doc_type,
                    "vendor_id": doc.vendor_id,
                    "sku_id": doc.sku,
                    "invoice_id": doc.invoice_id or "",
                    "content_text": doc.text,
                    "sha256": _doc_sha256(doc),
                },
            )
            counts["docs"] += 1

    return counts


def load_corpus_from_db() -> StructuredCorpus:
    from backend.procurement.models import (
        ComplianceCert,
        DocumentRecord,
        FinishedGood,
        Invoice,
        QCReport,
        RawMaterial,
        Vendor,
    )

    materials_rows = list(
        RawMaterial.objects.order_by("sku").values("sku", "material_name", "market_rate")
    )
    vendors_rows = [
        {
            "vendor_id": v.vendor_id,
            "vendor_name": v.vendor_name,
            "email": v.email,
            "primary_sku": v.primary_sku_id,
            "material_name": v.primary_sku.material_name,
            "contracted_rate": v.contracted_rate,
            "max_escalation_pct": v.max_escalation_pct,
            "late_penalty_pct": v.late_penalty_pct,
            "payment_terms": v.payment_terms,
            "iso_expiry": v.iso_expiry,
        }
        for v in Vendor.objects.select_related("primary_sku").order_by("vendor_id")
    ]
    bom_rows = [
        {
            "product_id": p.product_id,
            "product_name": p.product_name,
            "primary_vendor_id": p.primary_vendor_id,
            "raw_material_sku": p.raw_material_id,
            "material_qty_per_unit": p.material_qty_per_unit,
            "other_mfg_cost_usd": p.other_mfg_cost_usd,
            "unit_selling_price_usd": p.unit_selling_price_usd,
            "current_stock_units": p.current_stock_units,
        }
        for p in FinishedGood.objects.order_by("product_id")
    ]
    invoice_rows = [
        {
            "invoice_id": inv.invoice_id,
            "vendor_id": inv.vendor_id,
            "sku": inv.sku_id,
            "invoice_date": inv.invoice_date,
            "quantity": inv.quantity,
            "billed_unit_price": inv.billed_unit_price,
            "total_amount_due": inv.total_amount_due,
            "math_valid": inv.math_valid,
            "source_file": inv.source_file,
            "rel_path": inv.rel_path,
        }
        for inv in Invoice.objects.order_by("invoice_id")
    ]
    cert_rows = [
        {
            "cert_id": c.cert_id,
            "vendor_id": c.vendor_id,
            "sku": c.sku_id,
            "valid_until": c.valid_until,
            "source_file": c.source_file,
            "rel_path": c.rel_path,
        }
        for c in ComplianceCert.objects.order_by("cert_id")
    ]
    qc_rows = [
        {
            "batch_id": q.batch_id,
            "vendor_id": q.vendor_id,
            "sku": q.sku_id,
            "defect_rate_pct": q.defect_rate_pct,
            "verdict": q.verdict,
            "source_file": q.source_file,
            "rel_path": q.rel_path,
        }
        for q in QCReport.objects.order_by("batch_id")
    ]

    docs: list[ParsedDocument] = []
    for d in DocumentRecord.objects.order_by("rel_path"):
        docs.append(
            ParsedDocument(
                source_file=d.source_file,
                rel_path=d.rel_path,
                doc_type=d.doc_type,
                text=d.content_text,
                vendor_id=d.vendor_id,
                sku=d.sku_id,
                invoice_id=d.invoice_id or None,
                metadata={"source_file": d.source_file, "rel_path": d.rel_path, "sha256": d.sha256},
            )
        )

    return StructuredCorpus(
        vendors_df=pd.DataFrame(
            vendors_rows,
            columns=[
                "vendor_id",
                "vendor_name",
                "email",
                "primary_sku",
                "material_name",
                "contracted_rate",
                "max_escalation_pct",
                "late_penalty_pct",
                "payment_terms",
                "iso_expiry",
            ],
        ),
        materials_df=pd.DataFrame(materials_rows, columns=["sku", "material_name", "market_rate"]),
        bom_df=pd.DataFrame(
            bom_rows,
            columns=[
                "product_id",
                "product_name",
                "primary_vendor_id",
                "raw_material_sku",
                "material_qty_per_unit",
                "other_mfg_cost_usd",
                "unit_selling_price_usd",
                "current_stock_units",
            ],
        ),
        invoices_df=pd.DataFrame(
            invoice_rows,
            columns=[
                "invoice_id",
                "vendor_id",
                "sku",
                "invoice_date",
                "quantity",
                "billed_unit_price",
                "total_amount_due",
                "math_valid",
                "source_file",
                "rel_path",
            ],
        ),
        certs_df=pd.DataFrame(
            cert_rows,
            columns=["cert_id", "vendor_id", "sku", "valid_until", "source_file", "rel_path"],
        ),
        qc_df=pd.DataFrame(
            qc_rows,
            columns=[
                "batch_id",
                "vendor_id",
                "sku",
                "defect_rate_pct",
                "verdict",
                "source_file",
                "rel_path",
            ],
        ),
        documents=docs,
    )


def export_db_to_excel_snapshots(
    settings: Settings, corpus: StructuredCorpus | None = None
) -> None:
    snap = corpus or load_corpus_from_db()
    excel_dir = settings.dataset_dir / SUBDIRS["excel"]
    excel_dir.mkdir(parents=True, exist_ok=True)
    snap.vendors_df.to_excel(excel_dir / "master_vendor_pricing.xlsx", index=False)
    snap.materials_df.to_excel(excel_dir / "raw_material_sku_index.xlsx", index=False)
    snap.bom_df.to_excel(excel_dir / "inventory_and_bom_margins.xlsx", index=False)


def save_anomalies_to_db(audit: dict[str, Any]) -> int:
    from backend.procurement.models import AuditAnomaly

    rows: list[AuditAnomaly] = []
    for item in audit.get("overbilled_invoices", []):
        rows.append(
            AuditAnomaly(
                anomaly_key=f"overbilling:{item['invoice_id']}",
                category="overbilling",
                vendor_id=str(item["vendor_id"]),
                invoice_id=str(item["invoice_id"]),
                exposure_usd=float(item["overcharge_usd"]),
                details_json=json.dumps(item),
            )
        )
    for item in audit.get("expired_certs", []):
        rows.append(
            AuditAnomaly(
                anomaly_key=f"expired_iso:{item['vendor_id']}",
                category="expired_iso",
                vendor_id=str(item["vendor_id"]),
                invoice_id="",
                exposure_usd=float(item["penalty_deduction_usd"]),
                details_json=json.dumps(item),
            )
        )
    for item in audit.get("qc_failures", []):
        rows.append(
            AuditAnomaly(
                anomaly_key=f"qc_failure:{item['vendor_id']}:{item['batch_id']}",
                category="qc_failure",
                vendor_id=str(item["vendor_id"]),
                invoice_id="",
                exposure_usd=float(item["penalty_deduction_usd"]),
                details_json=json.dumps(item),
            )
        )

    with transaction.atomic():
        AuditAnomaly.objects.all().delete()
        if rows:
            AuditAnomaly.objects.bulk_create(rows)
    return len(rows)
