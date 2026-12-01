---
name: synthetic-data-designer
description: Design and run quality-gated local synthetic data pipelines combining NVIDIA NeMo Data Designer sampler+LLM patterns, FutureAGI taxonomy/grounding gates, AI-Dataset-Generator dedup/coverage checks, and Principle 0 truthfulness with Django ORM auto-sync. Use when generating synthetic procurement records, SFT/eval JSONL datasets, or adding LLM-text enrichment columns.
---

# Synthetic Data Designer (Local Ollama + Django Auto-Sync)

Synthesizes realistic, privacy-safe, contract-consistent procurement data and RAG evaluation sets locally without cloud APIs.

---

## Core 4-Stage Pipeline

```text
1. Sampler Columns (Deterministic) -> vendor_id, sku, qty, overbill flag, persona
2. LLM-Text Columns (Local Ollama) -> varied meeting memos / dispute contexts (optional)
3. Quality Gates (Drop Invalid)    -> math sanity + zero-PII regex + Jaccard dedup + coverage
4. Django Commit + Auto-Sync       -> SQLite + PDF/XLSX + ChromaDB + NetworkX + 1:1 Obsidian
```

---

## Mandatory Design Rules

1. **Samplers Steer Diversity, Not Bare Prompts**: Use `SamplerColumnConfig` (categorical weights, uniform ranges, weighted booleans) for IDs, quantities, and controlled anomaly rates instead of asking an LLM to invent numbers.
2. **LLM Only for Unstructured Text**: Call local Ollama (`qwen25-fast:latest` or `gemma4-fast:latest`) only for realistic memos, legal variations, or QA phrasing conditioned on sampled columns, with deterministic offline fallback.
3. **Hard Quality Gates Before DB Commit**:
   - **Math Expression Gate**: `qty > 0` and `abs(qty * billed_unit_price - total_amount_due) <= 0.05`.
   - **Zero-PII Gate**: Reject SSNs, card numbers, or unapproved personal identifiers.
   - **Jaccard Deduplication**: Drop near-duplicate QA/narrative items (`similarity >= 0.88`).
   - **Coverage Report**: Log counts per `vendor_id` and `overbilled` vs `clean` buckets before saving.
4. **Principle 0 — Radical Truthfulness**: Never inflate pass counts, hide dropped rows, or fake live LLM outputs when offline.
5. **Single-Transaction Django Commit**: Always commit batches inside `pause_auto_sync()` + `transaction.atomic()`, export SFT/eval JSONL (`exports/synthetic_eval_sft.jsonl`), and trigger one `sync_runtime_from_db()` pass.

---

## Verification

1. Run `preview_batch()` and inspect `QualityGateReport` (`passed_count`, `dropped_math`, `dropped_pii`, `dropped_dedup`).
2. Run `commit_batch_to_django()` and verify new rows appear in Django SQLite, NetworkX `resolve_entity()`, ChromaDB, and `obsidian_vault/entities/` + `documents/`.
3. Execute `.\.venv\Scripts\pytest.exe tests/test_synthetic_designer.py -v`.
