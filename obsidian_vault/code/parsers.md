---
tags: [code, ingestion]
module: src/ingestion/parsers.py
---
# parsers

Multi-format document loaders for `.xlsx` (`pandas`/`openpyxl`), `.docx` (`python-docx`), and `.pdf` (`PyMuPDF`/`fitz`).

## Key Responsibilities
- Extracts canonical IDs (`VND-xxx`, `RM-xxxx`, `INV-YYYY-xxx`) and structured fields from PDF invoices, ISO-9001 certificates, and Quality Inspection Reports.
- Runs an arithmetic sanity check on every invoice (`abs(qty * billed_unit_price - total_amount_due) <= 0.05`) to catch PDF extraction drift.
- Exposes `parse_invoice_pdf()` for incremental <3s ingestion of incoming PDFs alongside full `load_corpus()`.

## Connected Modules
- Depends on: [[config]], [[data_factory]]
- Feeds into: [[entity_graph]], [[vector_store]], [[vault_sync]], [[audit_engine]], [[watcher]]
- Back to [[Home]]
