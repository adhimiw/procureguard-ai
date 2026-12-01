from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from src.config import Settings
from src.data_factory import generate_dataset
from src.ingestion.entity_graph import SupplyChainGraph
from src.ingestion.parsers import load_corpus
from src.tools.audit_engine import run_discrepancy_audit
from src.visualize_graph import (
    build_3d_network_figure,
    build_obsidian_3d_graph_html,
    export_network_graph_html,
)


def _extract_payload(html: str) -> dict[str, Any]:
    match = re.search(r"const PAYLOAD = (\{.*?\});\s*\n", html, flags=re.DOTALL)
    assert match is not None, "Expected inline PAYLOAD JSON in generated HTML"
    parsed: dict[str, Any] = json.loads(match.group(1))
    return parsed


def _build_fixture_corpus_and_graph(
    tmp_path: Path,
) -> tuple[Settings, SupplyChainGraph, dict[str, Any]]:
    settings = Settings(
        project_root=tmp_path,
        data_dir=tmp_path / "data",
        exports_dir=tmp_path / "exports",
        vault_dir=tmp_path / "obsidian_vault",
    )
    generate_dataset(settings, seed=42, offline_only=True, reference_date=date(2026, 11, 30))
    corpus = load_corpus(settings)
    graph = SupplyChainGraph()
    graph.build_from_corpus(corpus)
    anomalies = run_discrepancy_audit(
        corpus,
        qc_threshold_pct=settings.qc_defect_threshold_pct,
        reference_date=date(2026, 11, 30),
    )
    return settings, graph, anomalies


def test_offline_obsidian_html_is_self_contained_without_cdn_urls(tmp_path: Path) -> None:
    _, graph, anomalies = _build_fixture_corpus_and_graph(tmp_path)
    html = build_obsidian_3d_graph_html(graph, anomalies=anomalies)

    assert "<!DOCTYPE html>" in html
    assert "ForceGraph3D" in html
    assert "#0b0f19" in html
    assert "enableNodeDrag(true)" in html
    assert "linkDirectionalParticles" in html
    assert 'id="pg-search-input"' in html
    assert 'id="pg-btn-labels"' in html
    assert 'id="pg-btn-physics"' in html
    assert 'id="pg-btn-reset"' in html
    assert 'id="pg-inspector"' in html

    # Zero external script or stylesheet CDN calls
    assert re.search(r"<script\b[^>]*\bsrc\s*=", html, flags=re.IGNORECASE) is None
    assert re.search(r"<link\b[^>]*\bhref\s*=\s*['\"]?https?://", html, flags=re.IGNORECASE) is None

    payload = _extract_payload(html)
    assert payload["stats"]["nodeCount"] == len(graph.graph.nodes)
    assert payload["stats"]["linkCount"] == len(graph.graph.edges)
    assert payload["stats"]["anomalyCount"] >= 1
    legend_kinds = [item["kind"] for item in payload["legend"]]
    assert legend_kinds == [
        "anomaly",
        "vendor",
        "sku",
        "invoice",
        "finished_good",
        "document",
    ]


def test_highlight_entity_and_anomaly_metadata(tmp_path: Path) -> None:
    _, graph, anomalies = _build_fixture_corpus_and_graph(tmp_path)
    html = build_obsidian_3d_graph_html(
        graph,
        anomalies=anomalies,
        highlight_entity="vnd-008",
        height_px=640,
    )
    payload = _extract_payload(html)
    assert payload["highlightEntity"] == "VND-008"
    assert payload["focusOnly"] is False
    assert payload["heightPx"] == 640

    nodes_by_id = {n["id"]: n for n in payload["nodes"]}
    assert "VND-008" in nodes_by_id
    vnd = nodes_by_id["VND-008"]
    assert vnd["isAnomaly"] is True
    assert vnd["kind"] == "anomaly"
    assert vnd["baseKind"] == "vendor"
    assert len(vnd["anomalies"]) >= 1
    assert all("summary" in a and "category" in a for a in vnd["anomalies"])


def test_focus_only_builds_two_hop_ego_subgraph() -> None:
    sg = SupplyChainGraph()
    sg.graph.add_node("VND-A", kind="vendor", name="Alpha Metals")
    sg.graph.add_node("SKU-1", kind="sku", material="Copper")
    sg.graph.add_node("FG-1", kind="finished_good", name="Motor Assembly")
    sg.graph.add_node("VND-B", kind="vendor", name="Beta Parts")
    sg.graph.add_node("DOC-FAR", kind="document", doc_type="msa")
    sg.graph.add_node("ISOLATED", kind="vendor", name="Unrelated Co")

    # Hop 1 from VND-A: SKU-1
    # Hop 2 from VND-A: FG-1
    # Hop 3 from VND-A: VND-B
    # Hop 4 from VND-A: DOC-FAR
    sg.graph.add_edge("VND-A", "SKU-1", relation="SUPPLIES")
    sg.graph.add_edge("SKU-1", "FG-1", relation="USED_IN")
    sg.graph.add_edge("VND-B", "FG-1", relation="SUPPLIES_FOR")
    sg.graph.add_edge("VND-B", "DOC-FAR", relation="HAS_MSA")

    html = build_obsidian_3d_graph_html(
        sg,
        highlight_entity="VND-A",
        focus_only=True,
        height_px=420,
    )
    payload = _extract_payload(html)
    assert payload["focusOnly"] is True
    assert payload["highlightEntity"] == "VND-A"
    assert payload["heightPx"] == 420

    node_ids = {n["id"] for n in payload["nodes"]}
    assert node_ids == {"VND-A", "SKU-1", "FG-1"}
    assert "VND-B" not in node_ids
    assert "DOC-FAR" not in node_ids
    assert "ISOLATED" not in node_ids


def test_focus_only_on_full_corpus_reduces_subgraph(tmp_path: Path) -> None:
    _, graph, anomalies = _build_fixture_corpus_and_graph(tmp_path)
    full_payload = _extract_payload(build_obsidian_3d_graph_html(graph, anomalies=anomalies))
    focused_payload = _extract_payload(
        build_obsidian_3d_graph_html(
            graph,
            anomalies=anomalies,
            highlight_entity="INV-2026-008",
            focus_only=True,
            height_px=440,
        )
    )
    assert focused_payload["focusOnly"] is True
    assert focused_payload["highlightEntity"] == "INV-2026-008"
    assert 0 < focused_payload["stats"]["nodeCount"] < full_payload["stats"]["nodeCount"]
    focused_ids = {n["id"] for n in focused_payload["nodes"]}
    assert "INV-2026-008" in focused_ids
    assert "VND-008" in focused_ids


def test_include_documents_false_and_empty_graph_safety(tmp_path: Path) -> None:
    _, graph, anomalies = _build_fixture_corpus_and_graph(tmp_path)
    no_doc_payload = _extract_payload(
        build_obsidian_3d_graph_html(graph, anomalies=anomalies, include_documents=False)
    )
    assert all(n["baseKind"] != "document" for n in no_doc_payload["nodes"])

    empty_graph = SupplyChainGraph()
    empty_html = build_obsidian_3d_graph_html(empty_graph)
    empty_payload = _extract_payload(empty_html)
    assert empty_payload["stats"]["nodeCount"] == 0
    assert empty_payload["stats"]["linkCount"] == 0


def test_export_network_graph_html_and_backward_compat_plotly(tmp_path: Path) -> None:
    settings, graph, anomalies = _build_fixture_corpus_and_graph(tmp_path)

    out_path = export_network_graph_html(
        settings,
        graph,
        anomalies=anomalies,
        highlight_entity="VND-008",
    )
    assert out_path.is_file()
    exported_html = out_path.read_text(encoding="utf-8")
    assert "ForceGraph3D" in exported_html
    assert "VND-008" in exported_html
    assert "INV-2026-008" in exported_html
    assert re.search(r"<script\b[^>]*\bsrc\s*=", exported_html, flags=re.IGNORECASE) is None
    exported_payload = _extract_payload(exported_html)
    assert exported_payload["highlightEntity"] == "VND-008"

    # Backward compatibility of legacy Plotly helper
    fig = build_3d_network_figure(graph, anomalies=anomalies, highlight_entity="VND-008")
    assert fig is not None
    assert len(fig.data) >= 2
