from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from src.config import Settings
from src.data_factory import generate_dataset


def test_generate_dataset_creates_68_files_and_ground_truth(tmp_path: Path) -> None:
    settings = Settings(
        project_root=tmp_path,
        data_dir=tmp_path / "data",
        exports_dir=tmp_path / "exports",
        vault_dir=tmp_path / "obsidian_vault",
    )
    gt = generate_dataset(settings, seed=42, offline_only=True, reference_date=date(2026, 11, 30))

    all_files = [p for p in settings.dataset_dir.rglob("*") if p.is_file()]
    assert len(all_files) == 68
    assert len(gt["overbilled_invoices"]) == 5
    assert gt["expired_compliance_vendors"] == ["VND-003", "VND-007"]
    assert {q["vendor_id"] for q in gt["quality_failures"]} == {"VND-004", "VND-008"}

    saved = json.loads(settings.ground_truth_path.read_text(encoding="utf-8"))
    assert saved["overbilled_invoices"] == gt["overbilled_invoices"]
