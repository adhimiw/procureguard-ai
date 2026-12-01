---
tags: [code, tools, audit]
module: src/tools/audit_engine.py
---
# audit_engine

Deterministic Python/Pandas audit engine executing all 3 procurement discrepancy checks with zero LLM arithmetic.

## Formulas
- `Invoice Overcharge (USD) = (Billed Unit Price - Contracted Unit Price) * Shipped Quantity`
- `Contract Penalty Deduction (USD) = Total Invoice Amount * (MSA Clause 6.2 Penalty % / 100)`
- Flags expired `ISO9001_Cert_*.pdf` (`valid_until < audit_date`) and `QIR_*.pdf` batches exceeding `5.0%` defect rate.

## Connected Modules
- Depends on: [[parsers]]
- Used by: [[notice_drafter]], [[registry]], [[watcher]], [[app]], [[run_benchmark]]
- Back to [[Home]]
