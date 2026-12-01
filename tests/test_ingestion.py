from __future__ import annotations

from datetime import date
from pathlib import Path

from src.config import Settings
from src.data_factory import generate_dataset
from src.ingestion.entity_graph import SupplyChainGraph
from src.ingestion.parsers import load_corpus
from src.visualize_graph import export_network_graph_html


def test_parsers_and_entity_graph_resolve_across_formats(tmp_path: Path) -> None:
    settings = Settings(
        project_root=tmp_path,
        data_dir=tmp_path / "data",
        exports_dir=tmp_path / "exports",
        vault_dir=tmp_path / "obsidian_vault",
    )
    generate_dataset(settings, seed=42, offline_only=True, reference_date=date(2026, 11, 30))
    corpus = load_corpus(settings)

    assert len(corpus.vendors_df) == 10
    assert len(corpus.materials_df) == 5
    assert len(corpus.bom_df) == 12
    assert len(corpus.invoices_df) == 25
    assert bool(corpus.invoices_df["math_valid"].all()) is True

    graph = SupplyChainGraph()
    graph.build_from_corpus(corpus)
    resolved = graph.resolve_entity("INV-2026-008")
    assert resolved["found"] is True
    assert "VND-008" in resolved["vendors"]
    assert "MSA_VND-008.docx" in resolved["documents"]
    assert "ISO9001_Cert_VND-008.pdf" in resolved["documents"]

    html_path = export_network_graph_html(settings, graph)
    assert html_path.is_file()
    html_text = html_path.read_text(encoding="utf-8")
    assert "VND-008" in html_text and "INV-2026-008" in html_text
