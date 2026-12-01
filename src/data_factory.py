from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
from docx import Document
from faker import Faker
from fpdf import FPDF

from src.config import Settings

BASELINE_METAL_PRICES: dict[str, float] = {
    "Aluminum 6061 (kg)": 2.85,
    "Copper Wire C110 (kg)": 9.60,
    "Stainless Steel 304 (kg)": 3.40,
    "ABS Polymer Resin (kg)": 1.95,
    "Lithium Cell Grade-A (unit)": 4.20,
}

SUBDIRS: dict[str, str] = {
    "excel": "01_excel_sheets",
    "msa": "02_word_msas",
    "minutes": "03_word_meeting_minutes",
    "invoices": "04_pdf_invoices",
    "certs": "05_pdf_compliance_certs",
    "qc": "06_pdf_quality_reports",
}


def get_live_metal_prices(*, offline_only: bool = False) -> tuple[dict[str, float], bool]:
    prices = dict(BASELINE_METAL_PRICES)
    if offline_only:
        return prices, False
    try:
        import yfinance as yf

        al = yf.Ticker("ALI=F").fast_info.get("lastPrice")
        cu = yf.Ticker("HG=F").fast_info.get("lastPrice")
        synced = False
        if al and float(al) > 0:
            prices["Aluminum 6061 (kg)"] = round(float(al) / 1000.0, 2)
            synced = True
        if cu and float(cu) > 0:
            prices["Copper Wire C110 (kg)"] = round(float(cu) * 2.20462, 2)
            synced = True
        return prices, synced
    except Exception:
        return prices, False


def write_simple_pdf(filepath: Path, title: str, lines: list[str]) -> None:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(
        0, 10, title.encode("latin-1", "replace").decode("latin-1"), new_x="LMARGIN", new_y="NEXT"
    )
    pdf.ln(3)
    pdf.set_font("Helvetica", "", 11)
    for line in lines:
        safe = line.encode("latin-1", "replace").decode("latin-1")
        pdf.multi_cell(0, 7, safe, new_x="LMARGIN", new_y="NEXT")
    pdf.output(str(filepath))


def generate_dataset(
    settings: Settings,
    *,
    seed: int = 42,
    offline_only: bool = True,
    reference_date: date | None = None,
) -> dict[str, Any]:
    settings.ensure_dirs()
    rng = random.Random(seed)
    fake = Faker()
    fake.seed_instance(seed)
    today = reference_date or date.today()

    dirs = {key: settings.dataset_dir / rel for key, rel in SUBDIRS.items()}
    for folder in dirs.values():
        folder.mkdir(parents=True, exist_ok=True)
        for existing in folder.glob("*"):
            if existing.is_file():
                existing.unlink()

    market_prices, live_synced = get_live_metal_prices(offline_only=offline_only)
    materials: list[dict[str, Any]] = [
        {
            "sku": "RM-AL6061",
            "material_name": "Aluminum 6061 (kg)",
            "market_rate": market_prices["Aluminum 6061 (kg)"],
        },
        {
            "sku": "RM-CU110",
            "material_name": "Copper Wire C110 (kg)",
            "market_rate": market_prices["Copper Wire C110 (kg)"],
        },
        {
            "sku": "RM-SS304",
            "material_name": "Stainless Steel 304 (kg)",
            "market_rate": market_prices["Stainless Steel 304 (kg)"],
        },
        {
            "sku": "RM-ABS01",
            "material_name": "ABS Polymer Resin (kg)",
            "market_rate": market_prices["ABS Polymer Resin (kg)"],
        },
        {
            "sku": "RM-LI099",
            "material_name": "Lithium Cell Grade-A (unit)",
            "market_rate": market_prices["Lithium Cell Grade-A (unit)"],
        },
    ]

    vendors: list[dict[str, Any]] = []
    for idx in range(1, 11):
        mat = materials[(idx - 1) % len(materials)]
        contracted_rate = round(float(mat["market_rate"]) * rng.uniform(0.95, 1.05), 2)
        expiry = (
            today - timedelta(days=45)
            if idx in (3, 7)
            else today + timedelta(days=rng.randint(120, 400))
        )
        vendors.append(
            {
                "vendor_id": f"VND-{idx:03d}",
                "vendor_name": f"{fake.company()} Metals & Supply",
                "email": f"billing@{fake.domain_name()}",
                "primary_sku": mat["sku"],
                "material_name": mat["material_name"],
                "contracted_rate": contracted_rate,
                "max_escalation_pct": rng.choice([3.0, 5.0, 7.5]),
                "late_penalty_pct": rng.choice([1.5, 2.0, 3.0]),
                "payment_terms": rng.choice(["Net 30", "Net 45"]),
                "iso_expiry": expiry.isoformat(),
            }
        )

    pd.DataFrame(vendors).to_excel(dirs["excel"] / "master_vendor_pricing.xlsx", index=False)
    pd.DataFrame(materials).to_excel(dirs["excel"] / "raw_material_sku_index.xlsx", index=False)

    products: list[dict[str, Any]] = []
    for p_idx in range(1, 13):
        v = vendors[0] if p_idx <= 2 else rng.choice(vendors)
        qty_per_unit = round(rng.uniform(8.0, 18.0), 1)
        other_mfg_cost = round(rng.uniform(25.0, 90.0), 2)
        total_cost = round(qty_per_unit * float(v["contracted_rate"]) + other_mfg_cost, 2)
        margin_target = 0.16 if p_idx <= 2 else rng.choice([0.16, 0.17, 0.22, 0.28])
        selling_price = round(total_cost / (1.0 - margin_target), 2)
        products.append(
            {
                "product_id": f"FG-{100 + p_idx}",
                "product_name": f"Industrial Unit Model-{100 + p_idx}",
                "primary_vendor_id": v["vendor_id"],
                "raw_material_sku": v["primary_sku"],
                "material_qty_per_unit": qty_per_unit,
                "other_mfg_cost_usd": other_mfg_cost,
                "unit_selling_price_usd": selling_price,
                "current_stock_units": rng.randint(50, 600),
            }
        )
    pd.DataFrame(products).to_excel(dirs["excel"] / "inventory_and_bom_margins.xlsx", index=False)

    ground_truth: dict[str, Any] = {
        "generated_date": today.isoformat(),
        "live_market_synced": live_synced,
        "overbilled_invoices": [],
        "expired_compliance_vendors": [],
        "quality_failures": [],
    }

    for v in vendors:
        doc = Document()
        doc.add_heading(f"MASTER SERVICE AGREEMENT - {v['vendor_id']}", level=1)
        doc.add_paragraph(f"Supplier: {v['vendor_name']} ({v['vendor_id']})")
        doc.add_paragraph(f"Billing Contact: {v['email']} | Payment Terms: {v['payment_terms']}")
        doc.add_heading("Clause 4.1 - Contracted Unit Pricing", level=2)
        doc.add_paragraph(
            f"The Supplier agrees to supply {v['material_name']} (SKU: {v['primary_sku']}) at a fixed "
            f"contracted rate of ${v['contracted_rate']:.2f} per unit. Any price adjustment exceeding "
            f"{v['max_escalation_pct']}% without written addendum constitutes a breach of contract."
        )
        doc.add_heading("Clause 6.2 - Compliance & Penalty Clauses", level=2)
        doc.add_paragraph(
            f"Supplier must maintain active ISO-9001 certification at all times. Shipments delivered under "
            f"an expired certificate or exceeding 5.0% defect rate incur an automatic {v['late_penalty_pct']}% "
            f"invoice deduction and formal compliance hold."
        )
        doc.save(str(dirs["msa"] / f"MSA_{v['vendor_id']}.docx"))

        mdoc = Document()
        mdoc.add_heading(
            f"Quarterly Supplier Sync - {v['vendor_name']} ({v['vendor_id']})", level=1
        )
        note_date = today - timedelta(days=rng.randint(5, 55))
        mdoc.add_paragraph(f"Date: {note_date.isoformat()}")
        note = (
            f"Vendor warned about potential 12% surcharge next quarter on {v['primary_sku']} due to freight bottlenecks."
            if v["vendor_id"] in ("VND-001", "VND-006")
            else f"Routine review completed. Confirmed {v['payment_terms']} terms remain active for SKU {v['primary_sku']}."
        )
        mdoc.add_paragraph(note)
        mdoc.save(str(dirs["minutes"] / f"Meeting_Notes_{v['vendor_id']}.docx"))

    for v in vendors:
        if str(v["iso_expiry"]) < today.isoformat():
            ground_truth["expired_compliance_vendors"].append(v["vendor_id"])
        write_simple_pdf(
            dirs["certs"] / f"ISO9001_Cert_{v['vendor_id']}.pdf",
            "ISO 9001:2015 COMPLIANCE CERTIFICATE",
            [
                f"Certificate No: CERT-{v['vendor_id']}-2026",
                f"Certified Entity: {v['vendor_name']} ({v['vendor_id']})",
                f"Scope: Supply & Processing of {v['material_name']} ({v['primary_sku']})",
                f"Valid Until: {v['iso_expiry']}",
                "Issuing Registrar: Global Industrial Assurance Board",
            ],
        )

    for idx, v in enumerate(vendors, start=1):
        defect_rate = (
            round(rng.uniform(6.2, 9.5), 2)
            if v["vendor_id"] in ("VND-004", "VND-008")
            else round(rng.uniform(0.2, 2.5), 2)
        )
        verdict = "FAIL - EXCEEDS 5% THRESHOLD" if defect_rate > 5.0 else "PASS"
        if defect_rate > 5.0:
            ground_truth["quality_failures"].append(
                {
                    "vendor_id": v["vendor_id"],
                    "batch_id": f"BATCH-{idx:02d}",
                    "defect_rate_pct": defect_rate,
                }
            )
        write_simple_pdf(
            dirs["qc"] / f"QIR_{v['vendor_id']}_Batch{idx:02d}.pdf",
            f"QUALITY INSPECTION REPORT - BATCH {idx:02d}",
            [
                f"Batch ID: BATCH-{idx:02d}",
                f"Vendor: {v['vendor_name']} ({v['vendor_id']})",
                f"SKU Inspected: {v['primary_sku']} ({v['material_name']})",
                f"Measured Defect Rate: {defect_rate:.2f}%",
                f"Inspection Verdict: {verdict}",
            ],
        )

    overbill_indices = {3, 8, 14, 19, 24}
    for inv_num in range(1, 26):
        v = vendors[(inv_num - 1) % len(vendors)]
        qty = rng.randint(200, 1500)
        is_overbilled = inv_num in overbill_indices
        contracted = float(v["contracted_rate"])
        billed_rate = (
            round(contracted * rng.uniform(1.12, 1.24), 2) if is_overbilled else contracted
        )
        total = round(qty * billed_rate, 2)
        inv_id = f"INV-2026-{inv_num:03d}"
        inv_date = today - timedelta(days=rng.randint(1, 28))

        if is_overbilled:
            ground_truth["overbilled_invoices"].append(
                {
                    "invoice_id": inv_id,
                    "vendor_id": v["vendor_id"],
                    "sku": v["primary_sku"],
                    "quantity": qty,
                    "contracted_rate": contracted,
                    "billed_rate": billed_rate,
                    "overcharge_usd": round((billed_rate - contracted) * qty, 2),
                }
            )

        write_simple_pdf(
            dirs["invoices"] / f"{inv_id}_{v['vendor_id']}.pdf",
            f"COMMERCIAL SHIPPING INVOICE - {inv_id}",
            [
                f"Invoice ID: {inv_id}",
                f"Invoice Date: {inv_date.isoformat()}",
                f"Vendor: {v['vendor_name']} (Vendor ID: {v['vendor_id']})",
                f"SKU: {v['primary_sku']} - {v['material_name']}",
                f"Quantity Shipped: {qty} units",
                f"Billed Unit Price: ${billed_rate:.2f}",
                f"Total Amount Due: ${total:,.2f}",
                f"Payment Terms: {v['payment_terms']}",
            ],
        )

    settings.ground_truth_path.write_text(json.dumps(ground_truth, indent=2), encoding="utf-8")
    return ground_truth


if __name__ == "__main__":
    cfg = Settings()
    summary = generate_dataset(cfg, offline_only=False)
    print(
        f"Generated 68 files in {cfg.dataset_dir} | "
        f"overbills={len(summary['overbilled_invoices'])} "
        f"expired_iso={len(summary['expired_compliance_vendors'])} "
        f"qc_fails={len(summary['quality_failures'])}"
    )
