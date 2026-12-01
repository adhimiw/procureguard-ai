from __future__ import annotations

from datetime import date
from pathlib import Path

from src.config import Settings
from src.data_factory import generate_dataset
from src.ingestion.parsers import load_corpus
from src.tools.audit_engine import run_discrepancy_audit
from src.tools.margin_simulator import simulate_margin_impact, sync_live_market_index


def test_audit_achieves_100_percent_recall_and_precision_against_ground_truth(
    tmp_path: Path,
) -> None:
    settings = Settings(
        project_root=tmp_path,
        data_dir=tmp_path / "data",
        exports_dir=tmp_path / "exports",
        vault_dir=tmp_path / "obsidian_vault",
    )
    ref_date = date(2026, 11, 30)
    gt = generate_dataset(settings, seed=42, offline_only=True, reference_date=ref_date)
    corpus = load_corpus(settings)
    audit = run_discrepancy_audit(corpus, reference_date=ref_date)

    expected_over = {x["invoice_id"]: x["overcharge_usd"] for x in gt["overbilled_invoices"]}
    found_over = {x["invoice_id"]: x["overcharge_usd"] for x in audit["overbilled_invoices"]}
    assert found_over == expected_over

    expected_iso = set(gt["expired_compliance_vendors"])
    found_iso = {x["vendor_id"] for x in audit["expired_certs"]}
    assert found_iso == expected_iso

    expected_qc = {x["vendor_id"] for x in gt["quality_failures"]}
    found_qc = {x["vendor_id"] for x in audit["qc_failures"]}
    assert found_qc == expected_qc


def test_margin_simulator_and_offline_market_sync(tmp_path: Path) -> None:
    settings = Settings(
        project_root=tmp_path,
        data_dir=tmp_path / "data",
        exports_dir=tmp_path / "exports",
        vault_dir=tmp_path / "obsidian_vault",
    )
    generate_dataset(settings, seed=42, offline_only=True, reference_date=date(2026, 11, 30))
    corpus = load_corpus(settings)

    sync = sync_live_market_index(settings, corpus, offline_only=True)
    assert sync["mode"] == "offline_baseline_fallback"
    assert len(sync["materials"]) == 5

    sim = simulate_margin_impact(corpus, "VND-001", pct_change=12.0, floor_pct=15.0)
    assert sim["total_products_analyzed"] >= 2
    assert sim["breached_count"] >= 1
    assert any(w["vendor_id"] == "VND-001" for w in sim["meeting_note_warnings"])
