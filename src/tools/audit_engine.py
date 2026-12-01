from __future__ import annotations

from datetime import date
from typing import Any

from src.ingestion.parsers import StructuredCorpus


def run_discrepancy_audit(
    corpus: StructuredCorpus,
    *,
    scope: str = "all",
    qc_threshold_pct: float = 5.0,
    reference_date: date | None = None,
) -> dict[str, Any]:
    today = (reference_date or date.today()).isoformat()
    vendor_map: dict[str, dict[str, Any]] = {
        str(row["vendor_id"]): row for row in corpus.vendors_df.to_dict(orient="records")
    }

    invoices_df = corpus.invoices_df
    if scope != "all":
        invoices_df = invoices_df[invoices_df["invoice_id"] == scope]

    overbilled: list[dict[str, Any]] = []
    for row in invoices_df.to_dict(orient="records"):
        vid = str(row["vendor_id"])
        vendor = vendor_map.get(vid)
        if not vendor:
            continue
        contracted = float(vendor["contracted_rate"])
        billed = float(row["billed_unit_price"])
        qty = int(row["quantity"])
        if billed > contracted + 0.005:
            overcharge = round((billed - contracted) * qty, 2)
            pct_over = round(((billed - contracted) / contracted) * 100.0, 2) if contracted else 0.0
            overbilled.append(
                {
                    "invoice_id": str(row["invoice_id"]),
                    "vendor_id": vid,
                    "vendor_name": str(vendor["vendor_name"]),
                    "sku": str(row["sku"]),
                    "quantity": qty,
                    "contracted_rate": contracted,
                    "billed_rate": billed,
                    "pct_over_contract": pct_over,
                    "overcharge_usd": overcharge,
                    "clause": "Clause 4.1",
                    "source_files": [
                        str(row["source_file"]),
                        f"MSA_{vid}.docx",
                        "master_vendor_pricing.xlsx",
                    ],
                }
            )

    expired_certs: list[dict[str, Any]] = []
    target_vendors = (
        {str(r["vendor_id"]) for r in invoices_df.to_dict(orient="records")}
        if scope != "all"
        else None
    )
    for row in corpus.certs_df.to_dict(orient="records"):
        vid = str(row["vendor_id"])
        if target_vendors is not None and vid not in target_vendors:
            continue
        valid_until = str(row["valid_until"])
        if valid_until and valid_until < today:
            vendor = vendor_map.get(vid, {})
            penalty_pct = float(vendor.get("late_penalty_pct", 0.0))
            v_invs = corpus.invoices_df[corpus.invoices_df["vendor_id"] == vid]
            inv_ids = [str(i) for i in v_invs["invoice_id"].tolist()]
            inv_total = (
                round(float(v_invs["total_amount_due"].sum()), 2) if not v_invs.empty else 0.0
            )
            penalty_usd = round(inv_total * (penalty_pct / 100.0), 2)
            expired_certs.append(
                {
                    "vendor_id": vid,
                    "vendor_name": str(vendor.get("vendor_name", "")),
                    "cert_id": str(row["cert_id"]),
                    "valid_until": valid_until,
                    "penalty_pct": penalty_pct,
                    "linked_invoices": inv_ids,
                    "penalty_deduction_usd": penalty_usd,
                    "clause": "Clause 6.2",
                    "source_files": [str(row["source_file"]), f"MSA_{vid}.docx"],
                }
            )

    qc_failures: list[dict[str, Any]] = []
    for row in corpus.qc_df.to_dict(orient="records"):
        vid = str(row["vendor_id"])
        if target_vendors is not None and vid not in target_vendors:
            continue
        defect_rate = float(row["defect_rate_pct"])
        if defect_rate > qc_threshold_pct:
            vendor = vendor_map.get(vid, {})
            penalty_pct = float(vendor.get("late_penalty_pct", 0.0))
            v_invs = corpus.invoices_df[corpus.invoices_df["vendor_id"] == vid]
            inv_ids = [str(i) for i in v_invs["invoice_id"].tolist()]
            inv_total = (
                round(float(v_invs["total_amount_due"].sum()), 2) if not v_invs.empty else 0.0
            )
            penalty_usd = round(inv_total * (penalty_pct / 100.0), 2)
            qc_failures.append(
                {
                    "vendor_id": vid,
                    "vendor_name": str(vendor.get("vendor_name", "")),
                    "batch_id": str(row["batch_id"]),
                    "sku": str(row["sku"]),
                    "defect_rate_pct": defect_rate,
                    "penalty_pct": penalty_pct,
                    "linked_invoices": inv_ids,
                    "penalty_deduction_usd": penalty_usd,
                    "clause": "Clause 6.2",
                    "source_files": [str(row["source_file"]), f"MSA_{vid}.docx"],
                }
            )

    overcharge_total = round(sum(float(x["overcharge_usd"]) for x in overbilled), 2)
    penalty_total = round(
        sum(float(x["penalty_deduction_usd"]) for x in expired_certs)
        + sum(float(x["penalty_deduction_usd"]) for x in qc_failures),
        2,
    )
    affected_vendors = sorted(
        {str(x["vendor_id"]) for x in overbilled}
        | {str(x["vendor_id"]) for x in expired_certs}
        | {str(x["vendor_id"]) for x in qc_failures}
    )

    return {
        "scope": scope,
        "audit_date": today,
        "total_overcharge_usd": overcharge_total,
        "total_penalty_deduction_usd": penalty_total,
        "total_exposure_usd": round(overcharge_total + penalty_total, 2),
        "critical_anomaly_count": len(overbilled) + len(expired_certs) + len(qc_failures),
        "affected_vendors": affected_vendors,
        "overbilled_invoices": overbilled,
        "expired_certs": expired_certs,
        "qc_failures": qc_failures,
    }
