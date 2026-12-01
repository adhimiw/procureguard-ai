---
tags: [code, foundation, data]
module: src/data_factory.py
---
# data_factory

Deterministic 68-file synthetic supply-chain corpus generator + live commodity price hook (`yfinance` with offline baseline fallback).

## Generated Corpus (`data/supply_chain_dataset/`)
- `01_excel_sheets/`: `master_vendor_pricing.xlsx` (10 vendors), `raw_material_sku_index.xlsx` (5 SKUs), `inventory_and_bom_margins.xlsx` (12 finished goods, with `FG-101` & `FG-102` anchored to `VND-001` near 16% margin for shock tests).
- `02_word_msas/`: 10 Master Service Agreements (`Clause 4.1` rate caps, `Clause 6.2` ISO & 5% defect penalties).
- `03_word_meeting_minutes/`: 10 supplier notes (`VND-001` & `VND-006` contain 12% surcharge warnings).
- `04_pdf_invoices/`: 25 invoices (`INV-2026-003, 008, 014, 019, 024` planted with 12–24% overbilling).
- `05_pdf_compliance_certs/`: 10 ISO-9001 certs (`VND-003` & `VND-007` expired by 45 days).
- `06_pdf_quality_reports/`: 10 QC reports (`VND-004` & `VND-008` fail >5% defect threshold).
- `data/audit_ground_truth.json`: Exact ground-truth manifest for automated Recall/Precision verification.

## Connected Modules
- Depends on: [[config]]
- Consumed by: [[parsers]], [[watcher]], [[run_benchmark]]
- Back to [[Home]]
