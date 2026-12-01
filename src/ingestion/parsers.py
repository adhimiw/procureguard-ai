from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd
import pymupdf
from docx import Document

from src.config import Settings
from src.data_factory import SUBDIRS

VENDOR_RE = re.compile(r"\b(VND-\d{3})\b")
SKU_RE = re.compile(r"\b(RM-[A-Z0-9]+)\b")
INVOICE_RE = re.compile(r"\b(INV-\d{4}-\d{3,4})\b")
EMAIL_RE = re.compile(r"([\w.+-]+@[\w-]+\.[\w.-]+)")
DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")
QTY_RE = re.compile(r"Quantity Shipped:\s*([\d,]+)\s*units", re.I)
UNIT_PRICE_RE = re.compile(r"Billed Unit Price:\s*\$([\d,]+\.\d{2})", re.I)
TOTAL_DUE_RE = re.compile(r"Total Amount Due:\s*\$([\d,]+\.\d{2})", re.I)
DEFECT_RE = re.compile(r"Measured Defect Rate:\s*([\d.]+)%", re.I)
VERDICT_RE = re.compile(r"Inspection Verdict:\s*(.+)", re.I)
BATCH_RE = re.compile(r"Batch ID:\s*([A-Z0-9-]+)", re.I)
CERT_RE = re.compile(r"Certificate No:\s*([A-Z0-9-]+)", re.I)
VALID_UNTIL_RE = re.compile(r"Valid Until:\s*(\d{4}-\d{2}-\d{2})", re.I)


@dataclass
class ParsedDocument:
    source_file: str
    rel_path: str
    doc_type: str
    text: str
    vendor_id: str | None = None
    sku: str | None = None
    invoice_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class StructuredCorpus:
    vendors_df: pd.DataFrame
    materials_df: pd.DataFrame
    bom_df: pd.DataFrame
    invoices_df: pd.DataFrame
    certs_df: pd.DataFrame
    qc_df: pd.DataFrame
    documents: list[ParsedDocument]


def _first_match(pattern: re.Pattern[str], text: str) -> str | None:
    match = pattern.search(text)
    return match.group(1).strip() if match else None


def read_pdf_text(path: Path) -> str:
    with pymupdf.open(str(path)) as doc:  # type: ignore[no-untyped-call]
        return "\n".join(page.get_text("text") for page in doc).strip()


def read_docx_text(path: Path) -> str:
    doc = Document(str(path))
    return "\n".join(p.text.strip() for p in doc.paragraphs if p.text.strip())


def parse_invoice_pdf(
    path: Path, base_dir: Path | None = None
) -> tuple[ParsedDocument, dict[str, Any]]:
    text = read_pdf_text(path)
    vendor_id = _first_match(VENDOR_RE, text) or _first_match(VENDOR_RE, path.name)
    sku = _first_match(SKU_RE, text)
    invoice_id = _first_match(INVOICE_RE, text) or _first_match(INVOICE_RE, path.name)
    inv_date = _first_match(DATE_RE, text)
    qty_raw = _first_match(QTY_RE, text)
    price_raw = _first_match(UNIT_PRICE_RE, text)
    total_raw = _first_match(TOTAL_DUE_RE, text)

    qty = int(qty_raw.replace(",", "")) if qty_raw else 0
    billed_rate = float(price_raw.replace(",", "")) if price_raw else 0.0
    total_due = float(total_raw.replace(",", "")) if total_raw else 0.0
    expected_total = round(qty * billed_rate, 2)
    math_valid = abs(expected_total - total_due) <= 0.05

    rel = (
        path.relative_to(base_dir).as_posix()
        if base_dir and path.is_relative_to(base_dir)
        else path.name
    )
    record: dict[str, Any] = {
        "invoice_id": invoice_id or path.stem,
        "vendor_id": vendor_id or "",
        "sku": sku or "",
        "invoice_date": inv_date or "",
        "quantity": qty,
        "billed_unit_price": billed_rate,
        "total_amount_due": total_due,
        "math_valid": math_valid,
        "source_file": path.name,
        "rel_path": rel,
    }
    parsed = ParsedDocument(
        source_file=path.name,
        rel_path=rel,
        doc_type="invoice",
        text=text,
        vendor_id=vendor_id,
        sku=sku,
        invoice_id=invoice_id,
        metadata=record,
    )
    return parsed, record


def parse_cert_pdf(
    path: Path, base_dir: Path | None = None
) -> tuple[ParsedDocument, dict[str, Any]]:
    text = read_pdf_text(path)
    vendor_id = _first_match(VENDOR_RE, text) or _first_match(VENDOR_RE, path.name)
    sku = _first_match(SKU_RE, text)
    cert_id = _first_match(CERT_RE, text) or path.stem
    valid_until = _first_match(VALID_UNTIL_RE, text) or ""
    rel = (
        path.relative_to(base_dir).as_posix()
        if base_dir and path.is_relative_to(base_dir)
        else path.name
    )
    record: dict[str, Any] = {
        "cert_id": cert_id,
        "vendor_id": vendor_id or "",
        "sku": sku or "",
        "valid_until": valid_until,
        "source_file": path.name,
        "rel_path": rel,
    }
    parsed = ParsedDocument(
        source_file=path.name,
        rel_path=rel,
        doc_type="iso_cert",
        text=text,
        vendor_id=vendor_id,
        sku=sku,
        metadata=record,
    )
    return parsed, record


def parse_qc_pdf(path: Path, base_dir: Path | None = None) -> tuple[ParsedDocument, dict[str, Any]]:
    text = read_pdf_text(path)
    vendor_id = _first_match(VENDOR_RE, text) or _first_match(VENDOR_RE, path.name)
    sku = _first_match(SKU_RE, text)
    batch_id = _first_match(BATCH_RE, text) or path.stem
    defect_raw = _first_match(DEFECT_RE, text)
    defect_rate = float(defect_raw) if defect_raw else 0.0
    verdict = _first_match(VERDICT_RE, text) or ("FAIL" if defect_rate > 5.0 else "PASS")
    rel = (
        path.relative_to(base_dir).as_posix()
        if base_dir and path.is_relative_to(base_dir)
        else path.name
    )
    record: dict[str, Any] = {
        "batch_id": batch_id,
        "vendor_id": vendor_id or "",
        "sku": sku or "",
        "defect_rate_pct": defect_rate,
        "verdict": verdict,
        "source_file": path.name,
        "rel_path": rel,
    }
    parsed = ParsedDocument(
        source_file=path.name,
        rel_path=rel,
        doc_type="qc_report",
        text=text,
        vendor_id=vendor_id,
        sku=sku,
        metadata=record,
    )
    return parsed, record


def parse_word_doc(path: Path, doc_type: str, base_dir: Path | None = None) -> ParsedDocument:
    text = read_docx_text(path)
    vendor_id = _first_match(VENDOR_RE, text) or _first_match(VENDOR_RE, path.name)
    sku = _first_match(SKU_RE, text)
    email = _first_match(EMAIL_RE, text)
    rel = (
        path.relative_to(base_dir).as_posix()
        if base_dir and path.is_relative_to(base_dir)
        else path.name
    )
    meta: dict[str, Any] = {"source_file": path.name, "rel_path": rel}
    if email:
        meta["email"] = email
    return ParsedDocument(
        source_file=path.name,
        rel_path=rel,
        doc_type=doc_type,
        text=text,
        vendor_id=vendor_id,
        sku=sku,
        metadata=meta,
    )


def load_corpus(settings: Settings) -> StructuredCorpus:
    base = settings.dataset_dir
    excel_dir = base / SUBDIRS["excel"]
    vendors_df = pd.read_excel(excel_dir / "master_vendor_pricing.xlsx")
    materials_df = pd.read_excel(excel_dir / "raw_material_sku_index.xlsx")
    bom_df = pd.read_excel(excel_dir / "inventory_and_bom_margins.xlsx")

    documents: list[ParsedDocument] = []
    invoice_rows: list[dict[str, Any]] = []
    cert_rows: list[dict[str, Any]] = []
    qc_rows: list[dict[str, Any]] = []

    for path in sorted((base / SUBDIRS["msa"]).glob("*.docx")):
        documents.append(parse_word_doc(path, "msa", base))
    for path in sorted((base / SUBDIRS["minutes"]).glob("*.docx")):
        documents.append(parse_word_doc(path, "meeting_notes", base))
    for path in sorted((base / SUBDIRS["invoices"]).glob("*.pdf")):
        doc, row = parse_invoice_pdf(path, base)
        documents.append(doc)
        invoice_rows.append(row)
    for path in sorted(settings.incoming_dir.glob("*.pdf")):
        doc, row = parse_invoice_pdf(path, settings.data_dir)
        documents.append(doc)
        invoice_rows.append(row)
    for path in sorted((base / SUBDIRS["certs"]).glob("*.pdf")):
        doc, row = parse_cert_pdf(path, base)
        documents.append(doc)
        cert_rows.append(row)
    for path in sorted((base / SUBDIRS["qc"]).glob("*.pdf")):
        doc, row = parse_qc_pdf(path, base)
        documents.append(doc)
        qc_rows.append(row)

    return StructuredCorpus(
        vendors_df=vendors_df,
        materials_df=materials_df,
        bom_df=bom_df,
        invoices_df=pd.DataFrame(invoice_rows),
        certs_df=pd.DataFrame(cert_rows),
        qc_df=pd.DataFrame(qc_rows),
        documents=documents,
    )
