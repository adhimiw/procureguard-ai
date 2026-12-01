from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from src.config import Settings
from src.data_factory import write_simple_pdf
from src.ingestion.parsers import StructuredCorpus
from src.tools.audit_engine import run_discrepancy_audit


def _extract_clause(msa_text: str, clause_prefix: str) -> str:
    lines = [line.strip() for line in msa_text.splitlines() if line.strip()]
    for idx, line in enumerate(lines):
        if clause_prefix.lower() in line.lower():
            return " ".join(lines[idx : idx + 2])
    return f"{clause_prefix} (see MSA document)"


def draft_vendor_notice(
    corpus: StructuredCorpus,
    vendor_id: str,
    violation_type: str,
    *,
    invoice_id: str | None = None,
    audit_result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    vid = vendor_id.strip().upper()
    v_rows = corpus.vendors_df[corpus.vendors_df["vendor_id"] == vid].to_dict(orient="records")
    if not v_rows:
        raise ValueError(f"Unknown vendor_id: {vid}")
    vendor = v_rows[0]

    msa_doc = next(
        (d for d in corpus.documents if d.doc_type == "msa" and d.vendor_id == vid),
        None,
    )
    msa_text = msa_doc.text if msa_doc else ""
    msa_file = msa_doc.source_file if msa_doc else f"MSA_{vid}.docx"
    audit = audit_result or run_discrepancy_audit(corpus)

    vtype = violation_type.strip().lower()
    if "overbill" in vtype or "price" in vtype:
        matches = [
            x
            for x in audit["overbilled_invoices"]
            if x["vendor_id"] == vid and (not invoice_id or x["invoice_id"] == invoice_id)
        ]
        if not matches:
            raise ValueError(f"No overbilling anomaly found for {vid} ({invoice_id or 'any'})")
        item = matches[0]
        clause_text = _extract_clause(msa_text, "Clause 4.1")
        subject = f"FORMAL BILLING DISPUTE - {item['invoice_id']} ({vid}) - Credit Memo Required"
        body = (
            f"To: {vendor['email']}\n"
            f"Subject: {subject}\n\n"
            f"Dear {vendor['vendor_name']} Billing Team,\n\n"
            f"During our procurement audit of {item['invoice_id']} ({item['source_files'][0]}), we identified "
            f"a unit-price overcharge on SKU {item['sku']}:\n"
            f"- Quantity Shipped: {item['quantity']} units\n"
            f"- Contracted Unit Rate: ${item['contracted_rate']:.2f}\n"
            f"- Billed Unit Rate: ${item['billed_rate']:.2f} (+{item['pct_over_contract']:.2f}%)\n"
            f"- Disputed Overcharge: ${item['overcharge_usd']:,.2f} USD\n\n"
            f"Contractual Basis ({msa_file}):\n"
            f"{clause_text}\n\n"
            f"Please issue a revised invoice or credit memo for ${item['overcharge_usd']:,.2f} within 5 business days.\n\n"
            f"Regards,\nAccounts Payable & Procurement Audit Team"
        )
        return {
            "vendor_id": vid,
            "recipient_email": str(vendor["email"]),
            "violation_type": "overbilling",
            "subject": subject,
            "disputed_usd": float(item["overcharge_usd"]),
            "body": body,
            "citations": item["source_files"],
        }

    if "iso" in vtype or "cert" in vtype or "expir" in vtype:
        matches = [x for x in audit["expired_certs"] if x["vendor_id"] == vid]
        if not matches:
            raise ValueError(f"No expired ISO certificate found for {vid}")
        item = matches[0]
        clause_text = _extract_clause(msa_text, "Clause 6.2")
        subject = f"COMPLIANCE HOLD NOTICE - Expired ISO-9001 ({item['cert_id']}) - {vid}"
        body = (
            f"To: {vendor['email']}\n"
            f"Subject: {subject}\n\n"
            f"Dear {vendor['vendor_name']} Compliance Team,\n\n"
            f"Your ISO-9001 certificate {item['cert_id']} ({item['source_files'][0]}) expired on {item['valid_until']}. "
            f"Affected invoices on hold: {', '.join(item['linked_invoices']) or 'None'}.\n"
            f"Automatic Penalty Deduction ({item['penalty_pct']}%): ${item['penalty_deduction_usd']:,.2f} USD.\n\n"
            f"Contractual Basis ({msa_file}):\n"
            f"{clause_text}\n\n"
            f"Submit a renewed ISO-9001 certificate within 5 business days to release payment holds.\n\n"
            f"Regards,\nProcurement Compliance Team"
        )
        return {
            "vendor_id": vid,
            "recipient_email": str(vendor["email"]),
            "violation_type": "expired_iso",
            "subject": subject,
            "disputed_usd": float(item["penalty_deduction_usd"]),
            "body": body,
            "citations": item["source_files"],
        }

    matches = [x for x in audit["qc_failures"] if x["vendor_id"] == vid]
    if not matches:
        raise ValueError(f"No quality failure found for {vid}")
    item = matches[0]
    clause_text = _extract_clause(msa_text, "Clause 6.2")
    subject = f"QUALITY BREACH & PENALTY NOTICE - {item['batch_id']} ({vid})"
    body = (
        f"To: {vendor['email']}\n"
        f"Subject: {subject}\n\n"
        f"Dear {vendor['vendor_name']} Quality Team,\n\n"
        f"Inspection report {item['source_files'][0]} recorded a {item['defect_rate_pct']:.2f}% defect rate "
        f"on SKU {item['sku']} (Batch {item['batch_id']}), exceeding the 5.0% contractual ceiling.\n"
        f"Applicable Penalty ({item['penalty_pct']}%): ${item['penalty_deduction_usd']:,.2f} USD across "
        f"{', '.join(item['linked_invoices']) or 'pending invoices'}.\n\n"
        f"Contractual Basis ({msa_file}):\n"
        f"{clause_text}\n\n"
        f"Please provide a Corrective Action Plan (CAPA) and credit adjustment within 5 business days.\n\n"
        f"Regards,\nQuality & Procurement Team"
    )
    return {
        "vendor_id": vid,
        "recipient_email": str(vendor["email"]),
        "violation_type": "quality_breach",
        "subject": subject,
        "disputed_usd": float(item["penalty_deduction_usd"]),
        "body": body,
        "citations": item["source_files"],
    }


def _safe_stem(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", Path(name).stem).strip("_")
    return cleaned or "audit_report"


def export_report_markdown(settings: Settings, title: str, body: str, filename: str) -> Path:
    settings.ensure_dirs()
    out = settings.exports_dir / f"{_safe_stem(filename)}.md"
    out.write_text(f"# {title}\n\n{body}\n", encoding="utf-8")
    return out


def export_report_pdf(settings: Settings, title: str, body: str, filename: str) -> Path:
    settings.ensure_dirs()
    out = settings.exports_dir / f"{_safe_stem(filename)}.pdf"
    lines = [line for line in body.splitlines() if line.strip()]
    write_simple_pdf(out, title, lines)
    return out
