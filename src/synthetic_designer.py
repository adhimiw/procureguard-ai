from __future__ import annotations

import json
import random
import re
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Literal

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_ollama import ChatOllama
from pydantic import BaseModel, Field

from src.data_factory import SUBDIRS, write_simple_pdf
from src.tools.registry import ProcureGuardRuntime

_PII_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    re.compile(r"\b(?:\d{4}[- ]?){3}\d{4}\b"),
)


class SamplerColumnConfig(BaseModel):
    name: str
    kind: Literal["category", "uniform", "weighted_bool"]
    values: list[str] = Field(default_factory=list)
    weights: list[float] = Field(default_factory=list)
    low: float = 0.0
    high: float = 1.0
    prob: float = 0.5


class DesignerRunConfig(BaseModel):
    num_invoices: int = Field(default=6, ge=1, le=100)
    overbill_rate: float = Field(default=0.30, ge=0.0, le=1.0)
    use_llm_text: bool = False
    model_name: str = "gemma4-fast:latest"
    seed: int = 101


class SyntheticInvoiceDraft(BaseModel):
    invoice_id: str
    vendor_id: str
    vendor_name: str
    sku: str
    material_name: str
    invoice_date: str
    quantity: int
    contracted_rate: float
    billed_unit_price: float
    total_amount_due: float
    is_overbilled: bool
    persona: str
    scenario_note: str
    qa_question: str
    qa_answer: str


class QualityGateReport(BaseModel):
    total_drafted: int
    passed_count: int
    dropped_math: int = 0
    dropped_pii: int = 0
    dropped_dedup: int = 0
    coverage_by_vendor: dict[str, int] = Field(default_factory=dict)
    coverage_by_anomaly_type: dict[str, int] = Field(default_factory=dict)


class DesignerBatchResult(BaseModel):
    config: DesignerRunConfig
    records: list[SyntheticInvoiceDraft]
    quality_report: QualityGateReport


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9_.-]+", text.lower()))


def _jaccard(a: str, b: str) -> float:
    sa, sb = _tokens(a), _tokens(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def _has_pii(text: str) -> bool:
    return any(pat.search(text) for pat in _PII_PATTERNS)


def _generate_llm_note(
    vendor_name: str,
    sku: str,
    persona: str,
    is_overbilled: bool,
    model_name: str,
    ollama_host: str,
) -> str:
    try:
        llm = ChatOllama(model=model_name, base_url=ollama_host, temperature=0.35)
        prompt = (
            f"Write one short 18-word procurement invoice memo from {vendor_name} for {sku} "
            f"(persona: {persona}, anomaly: {'expedited surcharge' if is_overbilled else 'standard delivery'}). "
            "No names, SSNs, or phone numbers."
        )
        res = llm.invoke(
            [
                SystemMessage(content="Output one concise business memo line only."),
                HumanMessage(content=prompt),
            ]
        )
        text = str(res.content).strip().replace("\n", " ")
        return text[:180] if text else "Standard commercial shipment processed under active MSA."
    except Exception:
        return (
            f"{persona} review: unapproved surcharge applied on {sku} shipment."
            if is_overbilled
            else f"{persona} review: standard shipment aligned with contracted rate for {sku}."
        )


def preview_batch(
    runtime: ProcureGuardRuntime,
    config: DesignerRunConfig,
    *,
    existing_invoice_count: int | None = None,
) -> DesignerBatchResult:
    rng = random.Random(config.seed)
    vendors = runtime.corpus.vendors_df.to_dict(orient="records")
    if not vendors:
        raise RuntimeError("No vendors available in corpus/Django DB to seed sampler columns.")

    persona_sampler = SamplerColumnConfig(
        name="persona",
        kind="category",
        values=["AP Auditor", "Procurement Manager", "Supply Chain Analyst"],
        weights=[0.4, 0.35, 0.25],
    )
    qty_sampler = SamplerColumnConfig(name="quantity", kind="uniform", low=200.0, high=1400.0)
    overbill_sampler = SamplerColumnConfig(
        name="is_overbilled", kind="weighted_bool", prob=config.overbill_rate
    )

    base_num = (
        existing_invoice_count
        if existing_invoice_count is not None
        else len(runtime.corpus.invoices_df)
    )
    existing_ids = set(runtime.corpus.invoices_df["invoice_id"].astype(str).tolist())

    raw_drafts: list[SyntheticInvoiceDraft] = []
    next_seq = base_num + 1
    for _ in range(config.num_invoices):
        while f"INV-2026-{next_seq:03d}" in existing_ids:
            next_seq += 1
        inv_id = f"INV-2026-{next_seq:03d}"
        existing_ids.add(inv_id)
        next_seq += 1

        vendor = rng.choice(vendors)
        persona = rng.choices(persona_sampler.values, weights=persona_sampler.weights, k=1)[0]
        qty = int(rng.uniform(qty_sampler.low, qty_sampler.high))
        is_over = rng.random() < overbill_sampler.prob
        contracted = float(vendor["contracted_rate"])
        billed = round(contracted * rng.uniform(1.08, 1.24), 2) if is_over else contracted
        total = round(qty * billed, 2)
        inv_date = (date.today() - timedelta(days=rng.randint(0, 14))).isoformat()

        if config.use_llm_text:
            note = _generate_llm_note(
                str(vendor["vendor_name"]),
                str(vendor["primary_sku"]),
                persona,
                is_over,
                config.model_name,
                runtime.settings.ollama_host,
            )
        else:
            note = (
                f"{persona}: spot surcharge applied on {vendor['primary_sku']} shipment {inv_id}."
                if is_over
                else f"{persona}: scheduled delivery of {vendor['primary_sku']} at contracted rate ({inv_id})."
            )

        overcharge = round((billed - contracted) * qty, 2)
        qa_q = f"Audit {inv_id} from {vendor['vendor_id']} for SKU {vendor['primary_sku']}: is it compliant with Clause 4.1?"
        qa_a = (
            f"Overbilled by ${overcharge:,.2f} USD (${billed:.2f} vs contracted ${contracted:.2f} across {qty} units)."
            if is_over
            else f"Compliant at contracted rate ${contracted:.2f} across {qty} units (${total:,.2f})."
        )

        raw_drafts.append(
            SyntheticInvoiceDraft(
                invoice_id=inv_id,
                vendor_id=str(vendor["vendor_id"]),
                vendor_name=str(vendor["vendor_name"]),
                sku=str(vendor["primary_sku"]),
                material_name=str(vendor["material_name"]),
                invoice_date=inv_date,
                quantity=qty,
                contracted_rate=contracted,
                billed_unit_price=billed,
                total_amount_due=total,
                is_overbilled=is_over,
                persona=persona,
                scenario_note=note,
                qa_question=qa_q,
                qa_answer=qa_a,
            )
        )

    kept, report = apply_quality_gates(raw_drafts)
    return DesignerBatchResult(config=config, records=kept, quality_report=report)


def apply_quality_gates(
    drafts: list[SyntheticInvoiceDraft],
    *,
    max_jaccard: float = 0.88,
) -> tuple[list[SyntheticInvoiceDraft], QualityGateReport]:
    kept: list[SyntheticInvoiceDraft] = []
    dropped_math = 0
    dropped_pii = 0
    dropped_dedup = 0

    for item in drafts:
        expected_total = round(item.quantity * item.billed_unit_price, 2)
        if item.quantity <= 0 or abs(expected_total - item.total_amount_due) > 0.05:
            dropped_math += 1
            continue
        if _has_pii(item.scenario_note) or _has_pii(item.qa_question):
            dropped_pii += 1
            continue
        if any(_jaccard(item.qa_question, prev.qa_question) >= max_jaccard for prev in kept):
            dropped_dedup += 1
            continue
        kept.append(item)

    vendor_cov = dict(sorted(Counter(r.vendor_id for r in kept).items()))
    anomaly_cov = {
        "overbilled": sum(1 for r in kept if r.is_overbilled),
        "clean": sum(1 for r in kept if not r.is_overbilled),
    }
    report = QualityGateReport(
        total_drafted=len(drafts),
        passed_count=len(kept),
        dropped_math=dropped_math,
        dropped_pii=dropped_pii,
        dropped_dedup=dropped_dedup,
        coverage_by_vendor=vendor_cov,
        coverage_by_anomaly_type=anomaly_cov,
    )
    return kept, report


def commit_batch_to_django(
    runtime: ProcureGuardRuntime,
    batch: DesignerBatchResult,
    *,
    export_jsonl_name: str = "synthetic_eval_sft.jsonl",
) -> dict[str, Any]:
    from django.db import transaction

    from backend.procurement.db_bridge import ensure_django_ready
    from backend.procurement.models import DocumentRecord, Invoice
    from backend.procurement.signals import pause_auto_sync, sync_runtime_from_db

    ensure_django_ready()
    inv_dir = runtime.settings.dataset_dir / SUBDIRS["invoices"]
    inv_dir.mkdir(parents=True, exist_ok=True)
    runtime.settings.exports_dir.mkdir(parents=True, exist_ok=True)

    inserted = 0
    with pause_auto_sync(), transaction.atomic():
        for rec in batch.records:
            filename = f"{rec.invoice_id}_{rec.vendor_id}.pdf"
            rel_path = f"{SUBDIRS['invoices']}/{filename}"
            pdf_path = inv_dir / filename
            lines = [
                f"Invoice ID: {rec.invoice_id}",
                f"Invoice Date: {rec.invoice_date}",
                f"Vendor: {rec.vendor_name} (Vendor ID: {rec.vendor_id})",
                f"SKU: {rec.sku} - {rec.material_name}",
                f"Quantity Shipped: {rec.quantity} units",
                f"Billed Unit Price: ${rec.billed_unit_price:.2f}",
                f"Total Amount Due: ${rec.total_amount_due:,.2f}",
                f"Shipment Note: {rec.scenario_note}",
            ]
            write_simple_pdf(pdf_path, f"COMMERCIAL SHIPPING INVOICE - {rec.invoice_id}", lines)

            Invoice.objects.update_or_create(
                invoice_id=rec.invoice_id,
                defaults={
                    "vendor_id": rec.vendor_id,
                    "sku_id": rec.sku,
                    "invoice_date": rec.invoice_date,
                    "quantity": rec.quantity,
                    "billed_unit_price": rec.billed_unit_price,
                    "total_amount_due": rec.total_amount_due,
                    "math_valid": True,
                    "source_file": filename,
                    "rel_path": rel_path,
                },
            )
            DocumentRecord.objects.update_or_create(
                rel_path=rel_path,
                defaults={
                    "source_file": filename,
                    "doc_type": "invoice",
                    "vendor_id": rec.vendor_id,
                    "sku_id": rec.sku,
                    "invoice_id": rec.invoice_id,
                    "content_text": "\n".join(lines),
                    "sha256": f"sdg_{rec.invoice_id}",
                },
            )
            inserted += 1

    jsonl_path: Path = runtime.settings.exports_dir / export_jsonl_name
    with jsonl_path.open("w", encoding="utf-8") as handle:
        for rec in batch.records:
            row = {
                "messages": [
                    {"role": "user", "content": rec.qa_question},
                    {"role": "assistant", "content": rec.qa_answer},
                ],
                "metadata": {
                    "invoice_id": rec.invoice_id,
                    "vendor_id": rec.vendor_id,
                    "sku": rec.sku,
                    "is_overbilled": rec.is_overbilled,
                    "persona": rec.persona,
                },
            }
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    audit = sync_runtime_from_db(f"Synthetic Data Designer batch (+{inserted} invoices)")
    return {
        "inserted_invoices": inserted,
        "jsonl_export": str(jsonl_path),
        "total_exposure_usd": audit["total_exposure_usd"] if audit else 0.0,
        "critical_anomaly_count": audit["critical_anomaly_count"] if audit else 0,
    }
