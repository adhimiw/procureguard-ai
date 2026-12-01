---
tags: [code, data, synthetic]
module: src/synthetic_designer.py
---
# synthetic_designer

NeMo Data Designer + FutureAGI + AI-Dataset-Generator inspired synthetic data engine with local Ollama enrichment and Django auto-sync.

## Pipeline
1. `SamplerColumnConfig` deterministically samples vendors, SKUs, quantities, personas, and anomaly ratios.
2. Optional local Ollama `LLMTextColumn` generates realistic shipment/dispute context.
3. `apply_quality_gates()` enforces invoice math sanity, zero-PII regex screening, Jaccard deduplication, and vendor/anomaly coverage reporting.
4. `commit_batch_to_django()` saves into Django ORM + `.pdf` files + `exports/synthetic_eval_sft.jsonl`, then triggers `sync_runtime_from_db()`.

## Connected Modules
- Depends on: [[data_factory]], [[registry]], [[db_bridge]], [[models]], [[signals]]
- Used by: [[app]]
- Back to [[Home]]
