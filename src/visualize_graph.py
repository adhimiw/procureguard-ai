from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import networkx as nx
import plotly.graph_objects as go

from src.config import Settings
from src.ingestion.entity_graph import SupplyChainGraph
from src.ingestion.parsers import load_corpus
from src.tools.audit_engine import run_discrepancy_audit

KIND_STYLE: dict[str, tuple[str, int, str]] = {
    "anomaly": ("#ef4444", 15, "Anomaly (Flagged)"),
    "vendor": ("#f59e0b", 12, "Vendor"),
    "sku": ("#10b981", 11, "Raw Material SKU"),
    "invoice": ("#6366f1", 8, "Invoice"),
    "finished_good": ("#06b6d4", 9, "Finished Good"),
    "document": ("#64748b", 5, "Source Document"),
}

_LEGEND_SPEC: tuple[tuple[str, str, str], ...] = (
    ("anomaly", "#ef4444", "Anomaly"),
    ("vendor", "#f59e0b", "Vendor"),
    ("sku", "#10b981", "Raw Material SKU"),
    ("invoice", "#6366f1", "Invoice"),
    ("finished_good", "#06b6d4", "Finished Good"),
    ("document", "#64748b", "Source Document"),
)

_NODE_SIZE_BY_KIND: dict[str, float] = {
    "anomaly": 13.5,
    "vendor": 9.5,
    "sku": 8.5,
    "finished_good": 7.5,
    "invoice": 5.8,
    "document": 3.0,
}

_VENDOR_FORCE_GRAPH_JS_PATH: Path = (
    Path(__file__).resolve().parent.parent / "assets" / "vendor" / "3d-force-graph.min.js"
)


@lru_cache(maxsize=1)
def _load_vendored_force_graph_js() -> str:
    if not _VENDOR_FORCE_GRAPH_JS_PATH.is_file():
        raise FileNotFoundError(
            f"Vendored offline 3d-force-graph bundle missing at {_VENDOR_FORCE_GRAPH_JS_PATH}"
        )
    return _VENDOR_FORCE_GRAPH_JS_PATH.read_text(encoding="utf-8")


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _extract_anomaly_index(
    anomalies: dict[str, Any] | None,
) -> dict[str, list[dict[str, Any]]]:
    index: dict[str, list[dict[str, Any]]] = {}
    if not anomalies:
        return index

    def _add(entity_id: str, detail: dict[str, Any]) -> None:
        if not entity_id:
            return
        index.setdefault(entity_id, []).append(detail)

    for item in anomalies.get("overbilled_invoices", []):
        inv_id = str(item.get("invoice_id", "")).strip()
        vid = str(item.get("vendor_id", "")).strip()
        billed = _safe_float(item.get("billed_rate"))
        contracted = _safe_float(item.get("contracted_rate"))
        pct = _safe_float(item.get("pct_over_contract"))
        overcharge = _safe_float(item.get("overcharge_usd"))
        clause = str(item.get("clause", "Clause 4.1"))
        if billed > 0.0 and contracted > 0.0:
            summary = (
                f"{inv_id} billed ${billed:,.2f} vs ${contracted:,.2f} contracted "
                f"(+{pct:.1f}%, ${overcharge:,.2f} overcharge)"
            )
        else:
            summary = f"Invoice {inv_id or 'flagged'} exceeds contracted pricing"
        detail: dict[str, Any] = {
            "category": "Overbilled Invoice",
            "severity": "critical",
            "clause": clause,
            "amountUsd": round(overcharge, 2),
            "summary": summary,
        }
        _add(inv_id, detail)
        _add(vid, detail)

    for item in anomalies.get("expired_certs", []):
        vid = str(item.get("vendor_id", "")).strip()
        cert_id = str(item.get("cert_id", "ISO Cert")).strip()
        valid_until = str(item.get("valid_until", "")).strip()
        penalty = _safe_float(item.get("penalty_deduction_usd"))
        clause = str(item.get("clause", "Clause 6.2"))
        when_part = f" on {valid_until}" if valid_until else ""
        penalty_part = f" (${penalty:,.2f} penalty)" if penalty > 0.0 else ""
        detail = {
            "category": "Expired Certification",
            "severity": "critical",
            "clause": clause,
            "amountUsd": round(penalty, 2),
            "summary": f"{cert_id} expired{when_part}{penalty_part}",
        }
        _add(vid, detail)

    for item in anomalies.get("qc_failures", []):
        vid = str(item.get("vendor_id", "")).strip()
        batch_id = str(item.get("batch_id", "Batch")).strip()
        defect_rate = _safe_float(item.get("defect_rate_pct"))
        penalty = _safe_float(item.get("penalty_deduction_usd"))
        clause = str(item.get("clause", "Clause 6.2"))
        rate_part = f" defect rate {defect_rate:.1f}%" if defect_rate > 0.0 else " failed QC"
        penalty_part = f" (${penalty:,.2f} penalty)" if penalty > 0.0 else ""
        detail = {
            "category": "QC Defect Failure",
            "severity": "critical",
            "clause": clause,
            "amountUsd": round(penalty, 2),
            "summary": f"{batch_id}{rate_part}{penalty_part}",
        }
        _add(vid, detail)

    return index


def _resolve_node_id(graph: Any, entity_id: str | None) -> str | None:
    if not entity_id:
        return None
    target = entity_id.strip()
    if not target:
        return None
    if target in graph:
        return target
    target_lower = target.lower()
    for node in graph.nodes():
        nid = str(node)
        if nid.lower() == target_lower:
            return nid
    return None


def _build_obsidian_graph_payload(
    entity_graph: SupplyChainGraph,
    anomalies: dict[str, Any] | None = None,
    *,
    include_documents: bool = True,
    highlight_entity: str | None = None,
    focus_only: bool = False,
    height_px: int = 680,
) -> dict[str, Any]:
    anomaly_index = _extract_anomaly_index(anomalies)
    base_graph = entity_graph.graph
    resolved_highlight = _resolve_node_id(base_graph, highlight_entity)

    g = base_graph
    if not include_documents:
        keep = [
            n
            for n, d in g.nodes(data=True)
            if d.get("kind") != "document" or str(n) == resolved_highlight
        ]
        g = g.subgraph(keep).copy()

    applied_focus_only = False
    if focus_only and resolved_highlight is not None and resolved_highlight in g:
        undirected = g.to_undirected()
        ego_nodes = list(nx.ego_graph(undirected, resolved_highlight, radius=2).nodes())
        g = g.subgraph(ego_nodes).copy()
        applied_focus_only = True

    kind_counts: dict[str, int] = {k: 0 for k, _, _ in _LEGEND_SPEC}
    nodes: list[dict[str, Any]] = []
    for raw_node, data in sorted(g.nodes(data=True), key=lambda pair: str(pair[0])):
        nid = str(raw_node)
        base_kind = str(data.get("kind", "document"))
        is_anomaly = nid in anomaly_index
        display_kind = "anomaly" if is_anomaly else base_kind
        color, _, label = KIND_STYLE.get(display_kind, ("#64748b", 6, display_kind.title()))
        base_label = KIND_STYLE.get(base_kind, ("#64748b", 6, base_kind.title()))[2]
        kind_counts[display_kind] = kind_counts.get(display_kind, 0) + 1

        metadata: dict[str, str] = {
            str(k): str(v)
            for k, v in data.items()
            if k != "kind" and v is not None and str(v).strip() != ""
        }
        nodes.append(
            {
                "id": nid,
                "kind": display_kind,
                "baseKind": base_kind,
                "baseKindLabel": base_label,
                "label": label,
                "color": color,
                "val": _NODE_SIZE_BY_KIND.get(display_kind, 5.0),
                "degree": int(g.degree(raw_node)),
                "isAnomaly": is_anomaly,
                "anomalies": anomaly_index.get(nid, []),
                "metadata": metadata,
            }
        )

    links: list[dict[str, str]] = [
        {
            "source": str(u),
            "target": str(v),
            "relation": str(data.get("relation", "LINKED_TO")),
        }
        for u, v, data in g.edges(data=True)
    ]

    legend: list[dict[str, Any]] = [
        {
            "kind": kind_key,
            "color": color,
            "label": label,
            "count": kind_counts.get(kind_key, 0),
        }
        for kind_key, color, label in _LEGEND_SPEC
    ]

    return {
        "nodes": nodes,
        "links": links,
        "legend": legend,
        "highlightEntity": resolved_highlight if resolved_highlight in g else None,
        "focusOnly": applied_focus_only,
        "heightPx": max(280, int(height_px)),
        "stats": {
            "nodeCount": len(nodes),
            "linkCount": len(links),
            "anomalyCount": kind_counts.get("anomaly", 0),
        },
    }


def _json_for_inline_script(data: dict[str, Any]) -> str:
    return (
        json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        .replace("<", "\\u003c")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def build_obsidian_3d_graph_html(
    entity_graph: SupplyChainGraph,
    anomalies: dict[str, Any] | None = None,
    *,
    include_documents: bool = True,
    highlight_entity: str | None = None,
    focus_only: bool = False,
    height_px: int = 680,
) -> str:
    """Build a 100% offline, self-contained Obsidian-style interactive 3D Force Graph HTML page."""
    payload = _build_obsidian_graph_payload(
        entity_graph,
        anomalies=anomalies,
        include_documents=include_documents,
        highlight_entity=highlight_entity,
        focus_only=focus_only,
        height_px=height_px,
    )
    payload_json = _json_for_inline_script(payload)
    vendor_js = _load_vendored_force_graph_js()
    safe_height = payload["heightPx"]
    is_compact = safe_height < 520 or payload["focusOnly"]
    compact_class = " pg-compact" if is_compact else ""

    return _OBSIDIAN_HTML_TEMPLATE.format(
        height_px=safe_height,
        compact_class=compact_class,
        vendor_js=vendor_js,
        payload_json=payload_json,
    )


def build_3d_network_figure(
    entity_graph: SupplyChainGraph,
    anomalies: dict[str, Any] | None = None,
    *,
    include_documents: bool = True,
    highlight_entity: str | None = None,
) -> Any:
    flagged: set[str] = set()
    if anomalies:
        for x in anomalies.get("overbilled_invoices", []):
            flagged.add(str(x["invoice_id"]))
            flagged.add(str(x["vendor_id"]))
        for x in anomalies.get("expired_certs", []):
            flagged.add(str(x["vendor_id"]))
        for x in anomalies.get("qc_failures", []):
            flagged.add(str(x["vendor_id"]))

    g = entity_graph.graph
    if not include_documents:
        keep = [n for n, d in g.nodes(data=True) if d.get("kind") != "document"]
        g = g.subgraph(keep).copy()

    pos = nx.spring_layout(g, dim=3, seed=42, k=1.2 / max(1.0, len(g) ** 0.35))

    focus_neighbors: set[str] = set()
    if highlight_entity and highlight_entity in g:
        undirected = g.to_undirected()
        focus_neighbors = {
            highlight_entity,
            *{str(n) for n in undirected.neighbors(highlight_entity)},
        }

    edge_x: list[float | None] = []
    edge_y: list[float | None] = []
    edge_z: list[float | None] = []
    hi_x: list[float | None] = []
    hi_y: list[float | None] = []
    hi_z: list[float | None] = []

    for u, v in g.edges():
        x0, y0, z0 = pos[u]
        x1, y1, z1 = pos[v]
        is_hi = bool(focus_neighbors and str(u) in focus_neighbors and str(v) in focus_neighbors)
        target_x, target_y, target_z = (hi_x, hi_y, hi_z) if is_hi else (edge_x, edge_y, edge_z)
        target_x.extend([float(x0), float(x1), None])
        target_y.extend([float(y0), float(y1), None])
        target_z.extend([float(z0), float(z1), None])

    traces: list[Any] = [
        go.Scatter3d(
            x=edge_x,
            y=edge_y,
            z=edge_z,
            mode="lines",
            line={"color": "rgba(148, 163, 184, 0.28)", "width": 1.5},
            hoverinfo="none",
            name="Links",
            showlegend=False,
        )
    ]

    if hi_x:
        traces.append(
            go.Scatter3d(
                x=hi_x,
                y=hi_y,
                z=hi_z,
                mode="lines",
                line={"color": "#fde047", "width": 4.0},
                hoverinfo="none",
                name=f"Focus ({highlight_entity})",
            )
        )

    buckets: dict[str, list[tuple[str, dict[str, Any]]]] = {k: [] for k in KIND_STYLE}
    for node, data in g.nodes(data=True):
        nid = str(node)
        kind = "anomaly" if nid in flagged else str(data.get("kind", "document"))
        buckets.setdefault(kind, []).append((nid, data))

    for kind, items in buckets.items():
        if not items:
            continue
        color, size, label = KIND_STYLE.get(kind, ("#64748b", 6, kind))
        xs, ys, zs, texts, hovers = [], [], [], [], []
        for nid, data in items:
            x, y, z = pos[nid]
            xs.append(float(x))
            ys.append(float(y))
            zs.append(float(z))
            show_label = kind != "document" or nid in focus_neighbors
            texts.append(nid if show_label else "")
            degree = g.degree(nid)
            extra = " | ".join(f"{k}={v}" for k, v in data.items() if k != "kind")
            hovers.append(
                f"<b>{nid}</b> ({label})<br>Links: {degree}" + (f"<br>{extra}" if extra else "")
            )

        traces.append(
            go.Scatter3d(
                x=xs,
                y=ys,
                z=zs,
                mode="markers+text" if kind != "document" else "markers",
                text=texts,
                textposition="top center",
                textfont={"size": 10, "color": "#e2e8f0"},
                hovertext=hovers,
                hoverinfo="text",
                name=f"{label} ({len(items)})",
                marker={
                    "size": size,
                    "color": color,
                    "opacity": 0.95 if not focus_neighbors else 0.9,
                    "line": {
                        "color": "#fef08a" if kind == "anomaly" else "#0f172a",
                        "width": 2.5 if kind == "anomaly" else 1.0,
                    },
                },
            )
        )

    fig = go.Figure(data=traces)
    fig.update_layout(
        title={
            "text": "ProcureGuard AI — 3D NetworkX Knowledge Graph",
            "font": {"color": "#f8fafc", "size": 16},
        },
        paper_bgcolor="#0b0f19",
        plot_bgcolor="#0b0f19",
        margin={"l": 0, "r": 0, "t": 40, "b": 0},
        height=660,
        legend={"font": {"color": "#e2e8f0"}, "bgcolor": "rgba(15,23,42,0.75)"},
        scene={
            "bgcolor": "#0b0f19",
            "xaxis": {"visible": False},
            "yaxis": {"visible": False},
            "zaxis": {"visible": False},
            "camera": {"eye": {"x": 1.45, "y": 1.45, "z": 1.15}},
        },
    )
    return fig


def export_network_graph_html(
    settings: Settings,
    entity_graph: SupplyChainGraph,
    anomalies: dict[str, Any] | None = None,
    *,
    filename: str = "network_graph_3d.html",
    include_documents: bool = True,
    highlight_entity: str | None = None,
    focus_only: bool = False,
    height_px: int = 760,
) -> Path:
    settings.ensure_dirs()
    out = settings.exports_dir / filename
    html = build_obsidian_3d_graph_html(
        entity_graph,
        anomalies=anomalies,
        include_documents=include_documents,
        highlight_entity=highlight_entity,
        focus_only=focus_only,
        height_px=height_px,
    )
    out.write_text(html, encoding="utf-8")
    return out


_OBSIDIAN_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>ProcureGuard AI — Obsidian 3D Knowledge Graph</title>
<style>
  :root {{
    --bg-deep: #0b0f19;
    --bg-panel: rgba(15, 23, 42, 0.84);
    --bg-panel-solid: #0f172a;
    --bg-chip: rgba(30, 41, 59, 0.86);
    --border-subtle: rgba(148, 163, 184, 0.2);
    --border-bright: rgba(167, 139, 250, 0.55);
    --text-primary: #f8fafc;
    --text-secondary: #cbd5e1;
    --text-muted: #94a3b8;
    --accent-obsidian: #a78bfa;
    --accent-cyan: #38bdf8;
    --accent-amber: #fbbf24;
    --accent-danger: #ef4444;
    --font-sans: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    --font-mono: "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  }}

  * {{
    box-sizing: border-box;
  }}

  html, body {{
    margin: 0;
    padding: 0;
    width: 100%;
    height: 100%;
    min-height: {height_px}px;
    background: var(--bg-deep);
    color: var(--text-primary);
    font-family: var(--font-sans);
    overflow: hidden;
    -webkit-font-smoothing: antialiased;
  }}

  #pg-stage {{
    position: relative;
    width: 100%;
    height: 100vh;
    min-height: {height_px}px;
    background:
      radial-gradient(circle at 50% 42%, rgba(30, 41, 59, 0.52) 0%, rgba(11, 15, 25, 0.96) 62%, #070a12 100%);
    overflow: hidden;
    user-select: none;
  }}

  #pg-graph-container {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
  }}

  #pg-label-canvas {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    pointer-events: none;
    z-index: 4;
  }}

  /* Top-left Obsidian HUD */
  .pg-hud {{
    position: absolute;
    top: 14px;
    left: 14px;
    z-index: 20;
    width: 312px;
    max-width: calc(100% - 28px);
    background: var(--bg-panel);
    backdrop-filter: blur(14px);
    -webkit-backdrop-filter: blur(14px);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    box-shadow: 0 12px 32px rgba(2, 6, 23, 0.65);
    padding: 11px 12px;
    display: flex;
    flex-direction: column;
    gap: 9px;
  }}

  .pg-compact .pg-hud {{
    top: 10px;
    left: 10px;
    width: 274px;
    padding: 8px 10px;
    gap: 7px;
  }}

  .pg-hud-header {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }}

  .pg-brand {{
    display: flex;
    align-items: center;
    gap: 8px;
    min-width: 0;
  }}

  .pg-brand-dot {{
    width: 9px;
    height: 9px;
    border-radius: 50%;
    background: radial-gradient(circle, #c4b5fd 0%, #8b5cf6 70%);
    box-shadow: 0 0 10px rgba(167, 139, 250, 0.85);
    flex-shrink: 0;
  }}

  .pg-brand-title {{
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.03em;
    color: var(--text-primary);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }}

  .pg-brand-stats {{
    font-size: 10.5px;
    font-family: var(--font-mono);
    color: var(--text-muted);
    white-space: nowrap;
  }}

  .pg-collapse-btn {{
    background: transparent;
    border: 1px solid var(--border-subtle);
    color: var(--text-muted);
    border-radius: 6px;
    width: 22px;
    height: 22px;
    line-height: 18px;
    text-align: center;
    cursor: pointer;
    font-size: 13px;
    padding: 0;
    flex-shrink: 0;
  }}

  .pg-collapse-btn:hover {{
    color: var(--text-primary);
    border-color: var(--border-bright);
  }}

  .pg-hud.is-collapsed .pg-hud-body {{
    display: none;
  }}

  .pg-hud-body {{
    display: flex;
    flex-direction: column;
    gap: 9px;
  }}

  .pg-search-wrap {{
    position: relative;
    display: flex;
    align-items: center;
  }}

  .pg-search-input {{
    width: 100%;
    background: rgba(2, 6, 23, 0.65);
    border: 1px solid var(--border-subtle);
    border-radius: 8px;
    color: var(--text-primary);
    font-family: var(--font-mono);
    font-size: 11.5px;
    padding: 7px 10px;
    outline: none;
    transition: border-color 0.15s ease, box-shadow 0.15s ease;
  }}

  .pg-search-input::placeholder {{
    color: var(--text-muted);
    font-family: var(--font-sans);
  }}

  .pg-search-input:focus {{
    border-color: var(--accent-obsidian);
    box-shadow: 0 0 0 2px rgba(167, 139, 250, 0.2);
  }}

  .pg-search-status {{
    font-size: 10.5px;
    color: #fca5a5;
    min-height: 0;
    display: none;
  }}

  .pg-search-status.visible {{
    display: block;
  }}

  .pg-controls {{
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 6px;
  }}

  .pg-btn {{
    background: var(--bg-chip);
    border: 1px solid var(--border-subtle);
    color: var(--text-secondary);
    font-family: var(--font-sans);
    font-size: 11px;
    font-weight: 600;
    border-radius: 7px;
    padding: 6px 6px;
    cursor: pointer;
    transition: all 0.14s ease;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }}

  .pg-btn:hover {{
    color: var(--text-primary);
    border-color: var(--border-bright);
    background: rgba(51, 65, 85, 0.82);
  }}

  .pg-btn.is-active {{
    color: #f5f3ff;
    background: rgba(124, 58, 237, 0.35);
    border-color: rgba(167, 139, 250, 0.72);
    box-shadow: 0 0 12px rgba(139, 92, 246, 0.25);
  }}

  .pg-legend {{
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
  }}

  .pg-pill {{
    display: inline-flex;
    align-items: center;
    gap: 5px;
    background: rgba(15, 23, 42, 0.72);
    border: 1px solid rgba(148, 163, 184, 0.22);
    border-radius: 999px;
    padding: 3.5px 8px;
    font-size: 10.5px;
    font-weight: 500;
    color: var(--text-secondary);
    cursor: pointer;
    transition: all 0.15s ease;
  }}

  .pg-pill:hover {{
    border-color: rgba(203, 213, 225, 0.45);
    color: var(--text-primary);
  }}

  .pg-pill.is-muted {{
    opacity: 0.38;
    text-decoration: line-through;
  }}

  .pg-pill-dot {{
    width: 7px;
    height: 7px;
    border-radius: 50%;
    flex-shrink: 0;
  }}

  .pg-pill-count {{
    font-family: var(--font-mono);
    font-size: 10px;
    color: var(--text-muted);
  }}

  /* Right-side Obsidian Inspector Card */
  .pg-inspector {{
    position: absolute;
    top: 14px;
    right: 14px;
    z-index: 20;
    width: 320px;
    max-width: calc(100% - 28px);
    max-height: calc(100% - 28px);
    background: rgba(15, 23, 42, 0.9);
    backdrop-filter: blur(16px);
    -webkit-backdrop-filter: blur(16px);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    box-shadow: 0 16px 40px rgba(2, 6, 23, 0.72);
    display: flex;
    flex-direction: column;
    overflow: hidden;
    transform: translateX(0);
    opacity: 1;
    transition: opacity 0.18s ease, transform 0.18s ease;
  }}

  .pg-compact .pg-inspector {{
    top: 10px;
    right: 10px;
    width: 268px;
    max-height: calc(100% - 20px);
  }}

  .pg-inspector.is-hidden {{
    opacity: 0;
    pointer-events: none;
    transform: translateX(14px);
  }}

  .pg-inspector-head {{
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 10px;
    padding: 12px 13px 10px;
    border-bottom: 1px solid rgba(148, 163, 184, 0.14);
    background: rgba(30, 41, 59, 0.38);
  }}

  .pg-inspector-id {{
    font-family: var(--font-mono);
    font-size: 13.5px;
    font-weight: 700;
    color: var(--text-primary);
    word-break: break-word;
    line-height: 1.3;
  }}

  .pg-inspector-badges {{
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
    margin-top: 6px;
  }}

  .pg-badge {{
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    padding: 2.5px 7px;
    border-radius: 999px;
    border: 1px solid transparent;
  }}

  .pg-badge-kind {{
    background: rgba(30, 41, 59, 0.9);
    border-color: rgba(148, 163, 184, 0.28);
    color: var(--text-secondary);
  }}

  .pg-badge-anomaly {{
    background: rgba(239, 68, 68, 0.2);
    border-color: rgba(239, 68, 68, 0.65);
    color: #fecaca;
  }}

  .pg-close-btn {{
    background: rgba(30, 41, 59, 0.7);
    border: 1px solid var(--border-subtle);
    color: var(--text-muted);
    border-radius: 7px;
    width: 24px;
    height: 24px;
    cursor: pointer;
    font-size: 15px;
    line-height: 20px;
    text-align: center;
    padding: 0;
    flex-shrink: 0;
  }}

  .pg-close-btn:hover {{
    color: var(--text-primary);
    border-color: var(--border-bright);
  }}

  .pg-inspector-body {{
    padding: 11px 13px 13px;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 12px;
    user-select: text;
  }}

  .pg-inspector-body::-webkit-scrollbar {{
    width: 5px;
  }}

  .pg-inspector-body::-webkit-scrollbar-thumb {{
    background: rgba(148, 163, 184, 0.25);
    border-radius: 999px;
  }}

  .pg-section-title {{
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--text-muted);
    margin-bottom: 6px;
  }}

  .pg-anomaly-card {{
    background: rgba(127, 29, 29, 0.28);
    border: 1px solid rgba(239, 68, 68, 0.45);
    border-left: 3px solid #ef4444;
    border-radius: 8px;
    padding: 8px 9px;
    margin-bottom: 6px;
  }}

  .pg-anomaly-card:last-child {{
    margin-bottom: 0;
  }}

  .pg-anomaly-head {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
    font-size: 11px;
    font-weight: 700;
    color: #fca5a5;
    margin-bottom: 3px;
  }}

  .pg-anomaly-clause {{
    font-family: var(--font-mono);
    font-size: 10px;
    color: #fde68a;
  }}

  .pg-anomaly-text {{
    font-size: 11.5px;
    color: #fee2e2;
    line-height: 1.4;
  }}

  .pg-meta-grid {{
    display: grid;
    grid-template-columns: auto 1fr;
    gap: 5px 10px;
    font-size: 11.5px;
  }}

  .pg-meta-key {{
    color: var(--text-muted);
    font-family: var(--font-mono);
    font-size: 10.5px;
  }}

  .pg-meta-val {{
    color: var(--text-primary);
    word-break: break-word;
    text-align: right;
  }}

  .pg-neighbor-list {{
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
  }}

  .pg-neighbor-chip {{
    display: inline-flex;
    align-items: center;
    gap: 5px;
    background: rgba(30, 41, 59, 0.85);
    border: 1px solid rgba(148, 163, 184, 0.24);
    border-radius: 8px;
    padding: 4px 8px;
    font-family: var(--font-mono);
    font-size: 10.5px;
    color: var(--text-primary);
    cursor: pointer;
    transition: all 0.14s ease;
    max-width: 100%;
  }}

  .pg-neighbor-chip:hover {{
    border-color: var(--accent-obsidian);
    background: rgba(76, 29, 149, 0.35);
    transform: translateY(-1px);
  }}

  .pg-neighbor-rel {{
    font-family: var(--font-sans);
    font-size: 9.5px;
    color: var(--text-muted);
  }}

  .pg-hint-bar {{
    position: absolute;
    bottom: 10px;
    left: 14px;
    z-index: 12;
    font-size: 10.5px;
    color: rgba(148, 163, 184, 0.72);
    background: rgba(11, 15, 25, 0.62);
    border: 1px solid rgba(148, 163, 184, 0.14);
    border-radius: 999px;
    padding: 4px 10px;
    pointer-events: none;
  }}

  .pg-compact .pg-hint-bar {{
    display: none;
  }}

  /* Override default 3d-force-graph tooltip to Obsidian glass */
  .scene-tooltip {{
    background: rgba(15, 23, 42, 0.94) !important;
    border: 1px solid rgba(167, 139, 250, 0.45) !important;
    border-radius: 9px !important;
    padding: 7px 10px !important;
    color: #f8fafc !important;
    font-family: var(--font-sans) !important;
    font-size: 11.5px !important;
    box-shadow: 0 10px 28px rgba(2, 6, 23, 0.78) !important;
    max-width: 280px !important;
    pointer-events: none !important;
  }}

  .pg-fallback {{
    position: absolute;
    inset: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    color: var(--text-secondary);
    font-size: 13px;
    padding: 24px;
    text-align: center;
  }}
</style>
</head>
<body>
<div id="pg-stage" class="{compact_class}">
  <div id="pg-graph-container"></div>
  <canvas id="pg-label-canvas"></canvas>

  <aside id="pg-hud" class="pg-hud" aria-label="Graph Controls">
    <div class="pg-hud-header">
      <div class="pg-brand">
        <span class="pg-brand-dot"></span>
        <span class="pg-brand-title">Obsidian 3D Graph</span>
        <span id="pg-stats" class="pg-brand-stats"></span>
      </div>
      <button id="pg-collapse-btn" class="pg-collapse-btn" type="button" title="Toggle HUD">&minus;</button>
    </div>

    <div class="pg-hud-body">
      <div class="pg-search-wrap">
        <input
          id="pg-search-input"
          class="pg-search-input"
          type="text"
          list="pg-node-datalist"
          placeholder="Search VND-008, INV-2026-008 + Enter"
          autocomplete="off"
        />
        <datalist id="pg-node-datalist"></datalist>
      </div>
      <div id="pg-search-status" class="pg-search-status"></div>

      <div class="pg-controls">
        <button id="pg-btn-labels" class="pg-btn" type="button" title="Toggle node labels">Labels</button>
        <button id="pg-btn-physics" class="pg-btn" type="button" title="Pause or resume force simulation">Pause Physics</button>
        <button id="pg-btn-reset" class="pg-btn" type="button" title="Reset camera and selection">Reset Camera</button>
      </div>

      <div id="pg-legend" class="pg-legend" role="group" aria-label="Filter by entity type"></div>
    </div>
  </aside>

  <aside id="pg-inspector" class="pg-inspector is-hidden" aria-label="Node Inspector">
    <div class="pg-inspector-head">
      <div style="min-width: 0;">
        <div id="pg-insp-id" class="pg-inspector-id"></div>
        <div id="pg-insp-badges" class="pg-inspector-badges"></div>
      </div>
      <button id="pg-insp-close" class="pg-close-btn" type="button" title="Close inspector">&times;</button>
    </div>
    <div id="pg-insp-body" class="pg-inspector-body"></div>
  </aside>

  <div class="pg-hint-bar">Drag nodes in 3D &middot; Click to focus &amp; inspect &middot; Scroll to zoom &middot; Right-drag to pan</div>
</div>

<script>
{vendor_js}
</script>
<script>
(function () {{
  "use strict";

  const PAYLOAD = {payload_json};
  const stageEl = document.getElementById("pg-stage");
  const graphEl = document.getElementById("pg-graph-container");
  const labelCanvas = document.getElementById("pg-label-canvas");
  const labelCtx = labelCanvas.getContext("2d");

  const statsEl = document.getElementById("pg-stats");
  const hudEl = document.getElementById("pg-hud");
  const collapseBtn = document.getElementById("pg-collapse-btn");
  const searchInput = document.getElementById("pg-search-input");
  const searchStatus = document.getElementById("pg-search-status");
  const datalistEl = document.getElementById("pg-node-datalist");
  const btnLabels = document.getElementById("pg-btn-labels");
  const btnPhysics = document.getElementById("pg-btn-physics");
  const btnReset = document.getElementById("pg-btn-reset");
  const legendEl = document.getElementById("pg-legend");

  const inspectorEl = document.getElementById("pg-inspector");
  const inspIdEl = document.getElementById("pg-insp-id");
  const inspBadgesEl = document.getElementById("pg-insp-badges");
  const inspBodyEl = document.getElementById("pg-insp-body");
  const inspCloseBtn = document.getElementById("pg-insp-close");

  function escHtml(str) {{
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }}

  if (typeof window.ForceGraph3D !== "function") {{
    graphEl.innerHTML = '<div class="pg-fallback">ForceGraph3D offline bundle failed to initialize.</div>';
    return;
  }}

  // Build lookup structures
  const nodesById = new Map();
  const adjacency = new Map(); // id -> Array<{{ neighborId, relation, direction }}>
  const linkNeighborSet = new Map(); // id -> Set<string>

  const nodes = PAYLOAD.nodes.map(function (n) {{
    const copy = Object.assign({{}}, n);
    nodesById.set(copy.id, copy);
    adjacency.set(copy.id, []);
    linkNeighborSet.set(copy.id, new Set([copy.id]));
    return copy;
  }});

  const links = PAYLOAD.links.map(function (l) {{
    const srcId = typeof l.source === "object" ? l.source.id : l.source;
    const tgtId = typeof l.target === "object" ? l.target.id : l.target;
    if (adjacency.has(srcId)) {{
      adjacency.get(srcId).push({{ neighborId: tgtId, relation: l.relation, direction: "out" }});
      linkNeighborSet.get(srcId).add(tgtId);
    }}
    if (adjacency.has(tgtId)) {{
      adjacency.get(tgtId).push({{ neighborId: srcId, relation: l.relation, direction: "in" }});
      linkNeighborSet.get(tgtId).add(srcId);
    }}
    return {{
      source: srcId,
      target: tgtId,
      relation: l.relation,
      sourceId: srcId,
      targetId: tgtId,
    }};
  }});

  statsEl.textContent = PAYLOAD.stats.nodeCount + "n · " + PAYLOAD.stats.linkCount + "e";

  // Populate search autocomplete
  nodes.forEach(function (n) {{
    const opt = document.createElement("option");
    opt.value = n.id;
    datalistEl.appendChild(opt);
  }});

  // Interactive state
  const hiddenKinds = new Set();
  let selectedNode = null;
  let hoveredNode = null;
  let showLabels = false;
  let physicsPaused = false;
  let initialFocusApplied = false;

  function activeFocusNode() {{
    return hoveredNode || selectedNode;
  }}

  function isNodeVisible(node) {{
    return !hiddenKinds.has(node.kind);
  }}

  function endpointId(ep) {{
    return typeof ep === "object" && ep !== null ? ep.id : ep;
  }}

  function isLinkVisible(link) {{
    const s = nodesById.get(endpointId(link.source));
    const t = nodesById.get(endpointId(link.target));
    return Boolean(s && t && isNodeVisible(s) && isNodeVisible(t));
  }}

  function isNodeHighlighted(node) {{
    const focus = activeFocusNode();
    if (!focus) return false;
    const neighbors = linkNeighborSet.get(focus.id);
    return Boolean(neighbors && neighbors.has(node.id));
  }}

  function isLinkHighlighted(link) {{
    const focus = activeFocusNode();
    if (!focus) return false;
    const sid = endpointId(link.source);
    const tid = endpointId(link.target);
    return sid === focus.id || tid === focus.id;
  }}

  function isAnomalyLink(link) {{
    const s = nodesById.get(endpointId(link.source));
    const t = nodesById.get(endpointId(link.target));
    return Boolean((s && s.isAnomaly) || (t && t.isAnomaly));
  }}

  // Build clickable Legend Filter pills
  PAYLOAD.legend.forEach(function (item) {{
    const pill = document.createElement("button");
    pill.type = "button";
    pill.className = "pg-pill";
    pill.dataset.kind = item.kind;
    pill.innerHTML =
      '<span class="pg-pill-dot" style="background:' +
      escHtml(item.color) +
      ';box-shadow:0 0 6px ' +
      escHtml(item.color) +
      ';"></span>' +
      "<span>" +
      escHtml(item.label) +
      "</span>" +
      '<span class="pg-pill-count">' +
      escHtml(item.count) +
      "</span>";
    pill.addEventListener("click", function () {{
      if (hiddenKinds.has(item.kind)) {{
        hiddenKinds.delete(item.kind);
        pill.classList.remove("is-muted");
      }} else {{
        hiddenKinds.add(item.kind);
        pill.classList.add("is-muted");
      }}
      if (selectedNode && hiddenKinds.has(selectedNode.kind)) {{
        clearSelection();
      }} else {{
        refreshVisuals();
      }}
    }});
    legendEl.appendChild(pill);
  }});

  // Instantiate ForceGraph3D
  const initWidth = Math.max(240, stageEl.clientWidth || window.innerWidth || 800);
  const initHeight = Math.max(260, stageEl.clientHeight || PAYLOAD.heightPx || 680);

  const Graph = window.ForceGraph3D({{ antialias: true, alpha: true }})(graphEl)
    .width(initWidth)
    .height(initHeight)
    .backgroundColor("#0b0f19")
    .showNavInfo(false)
    .enableNodeDrag(true)
    .nodeResolution(20)
    .nodeRelSize(3.6)
    .nodeOpacity(0.95)
    .nodeVisibility(function (node) {{
      return isNodeVisible(node);
    }})
    .nodeVal(function (node) {{
      const focus = activeFocusNode();
      if (focus && node.id === focus.id) return node.val * 1.48;
      if (focus && isNodeHighlighted(node)) return node.val * 1.18;
      if (focus) return Math.max(2.0, node.val * 0.72);
      return node.val;
    }})
    .nodeColor(function (node) {{
      const focus = activeFocusNode();
      if (!focus) return node.color;
      if (node.id === focus.id) return node.isAnomaly ? "#ff5c5c" : "#f8fafc";
      if (isNodeHighlighted(node)) return node.color;
      return "rgba(51, 65, 85, 0.24)";
    }})
    .nodeLabel(function (node) {{
      const anomalyLine = node.isAnomaly
        ? '<div style="margin-top:4px;color:#fca5a5;font-weight:600;">&#9888; ' +
          escHtml(node.anomalies.length) +
          " flagged issue" +
          (node.anomalies.length === 1 ? "" : "s") +
          "</div>"
        : "";
      const metaPreview =
        node.metadata.name || node.metadata.material || node.metadata.doc_type || "";
      const subLine = metaPreview
        ? '<div style="color:#cbd5e1;margin-top:2px;">' + escHtml(metaPreview) + "</div>"
        : "";
      return (
        '<div style="font-family:var(--font-mono);font-weight:700;color:#f8fafc;">' +
        escHtml(node.id) +
        "</div>" +
        '<div style="color:#94a3b8;font-size:10.5px;margin-top:1px;">' +
        escHtml(node.label) +
        " &middot; " +
        escHtml(node.degree) +
        " links</div>" +
        subLine +
        anomalyLine
      );
    }})
    .linkVisibility(function (link) {{
      return isLinkVisible(link);
    }})
    .linkOpacity(0.72)
    .linkWidth(function (link) {{
      if (isLinkHighlighted(link)) return 2.4;
      const focus = activeFocusNode();
      if (focus) return 0.45;
      return isAnomalyLink(link) ? 1.35 : 0.85;
    }})
    .linkColor(function (link) {{
      if (isLinkHighlighted(link)) {{
        return isAnomalyLink(link) ? "#fde047" : "#a78bfa";
      }}
      const focus = activeFocusNode();
      if (focus) return "rgba(71, 85, 105, 0.08)";
      return isAnomalyLink(link) ? "rgba(248, 113, 113, 0.48)" : "rgba(148, 163, 184, 0.28)";
    }})
    .linkDirectionalArrowLength(function (link) {{
      return isLinkHighlighted(link) ? 4.2 : 0;
    }})
    .linkDirectionalArrowRelPos(0.92)
    .linkDirectionalParticles(function (link) {{
      if (isLinkHighlighted(link)) return 4;
      if (!activeFocusNode() && isAnomalyLink(link)) return 1;
      return 0;
    }})
    .linkDirectionalParticleWidth(function (link) {{
      return isLinkHighlighted(link) ? 2.6 : 1.5;
    }})
    .linkDirectionalParticleSpeed(function (link) {{
      return isLinkHighlighted(link) ? 0.007 : 0.0035;
    }})
    .linkDirectionalParticleColor(function (link) {{
      return isAnomalyLink(link) ? "#fde047" : "#c4b5fd";
    }})
    .d3VelocityDecay(0.32)
    .d3AlphaDecay(0.026)
    .warmupTicks(45)
    .cooldownTicks(220)
    .graphData({{ nodes: nodes, links: links }});

  // Tune force layout spacing for crisp non-overlapping constellation
  const chargeForce = Graph.d3Force("charge");
  if (chargeForce && typeof chargeForce.strength === "function") {{
    chargeForce.strength(PAYLOAD.focusOnly ? -165 : -130);
  }}
  const linkForce = Graph.d3Force("link");
  if (linkForce && typeof linkForce.distance === "function") {{
    linkForce.distance(function (link) {{
      const s = nodesById.get(endpointId(link.source));
      const t = nodesById.get(endpointId(link.target));
      if ((s && s.kind === "document") || (t && t.kind === "document")) {{
        return 54;
      }}
      return 38;
    }});
  }}

  function refreshVisuals() {{
    Graph.nodeVisibility(Graph.nodeVisibility())
      .nodeColor(Graph.nodeColor())
      .nodeVal(Graph.nodeVal())
      .linkVisibility(Graph.linkVisibility())
      .linkColor(Graph.linkColor())
      .linkWidth(Graph.linkWidth())
      .linkDirectionalArrowLength(Graph.linkDirectionalArrowLength())
      .linkDirectionalParticles(Graph.linkDirectionalParticles())
      .linkDirectionalParticleWidth(Graph.linkDirectionalParticleWidth());
  }}

  function flyToNode(node, durationMs) {{
    if (!node) return;
    const nx = Number.isFinite(node.x) ? node.x : 0;
    const ny = Number.isFinite(node.y) ? node.y : 0;
    const nz = Number.isFinite(node.z) ? node.z : 0;
    const distance = PAYLOAD.focusOnly ? 105 : 132;
    const distFromOrigin = Math.hypot(nx, ny, nz);
    let camPos;
    if (distFromOrigin < 1e-3) {{
      camPos = {{ x: nx + distance * 0.45, y: ny + distance * 0.35, z: nz + distance }};
    }} else {{
      const ratio = 1 + distance / distFromOrigin;
      camPos = {{ x: nx * ratio, y: ny * ratio, z: nz * ratio }};
    }}
    Graph.cameraPosition(camPos, {{ x: nx, y: ny, z: nz }}, durationMs || 850);
  }}

  function renderInspector(node) {{
    if (!node) {{
      inspectorEl.classList.add("is-hidden");
      return;
    }}
    inspIdEl.textContent = node.id;

    let badgesHtml =
      '<span class="pg-badge pg-badge-kind"><span class="pg-pill-dot" style="background:' +
      escHtml(node.color) +
      ';"></span>' +
      escHtml(node.baseKindLabel || node.label) +
      "</span>";
    if (node.isAnomaly) {{
      badgesHtml +=
        '<span class="pg-badge pg-badge-anomaly">&#9888; Anomaly (' +
        escHtml(node.anomalies.length) +
        ")</span>";
    }}
    inspBadgesEl.innerHTML = badgesHtml;

    const sections = [];

    if (node.isAnomaly && node.anomalies.length > 0) {{
      const cards = node.anomalies
        .map(function (a) {{
          return (
            '<div class="pg-anomaly-card">' +
            '<div class="pg-anomaly-head"><span>' +
            escHtml(a.category) +
            '</span><span class="pg-anomaly-clause">' +
            escHtml(a.clause || "") +
            "</span></div>" +
            '<div class="pg-anomaly-text">' +
            escHtml(a.summary) +
            "</div>" +
            "</div>"
          );
        }})
        .join("");
      sections.push('<div><div class="pg-section-title">Audit Findings</div>' + cards + "</div>");
    }}

    const metaEntries = Object.entries(node.metadata || {{}});
    metaEntries.unshift(["connections", String(node.degree)]);
    const metaRows = metaEntries
      .map(function (entry) {{
        return (
          '<div class="pg-meta-key">' +
          escHtml(entry[0]) +
          '</div><div class="pg-meta-val">' +
          escHtml(entry[1]) +
          "</div>"
        );
      }})
      .join("");
    sections.push(
      '<div><div class="pg-section-title">Metadata</div><div class="pg-meta-grid">' +
        metaRows +
        "</div></div>"
    );

    const neighbors = (adjacency.get(node.id) || []).slice().sort(function (a, b) {{
      return a.neighborId.localeCompare(b.neighborId);
    }});
    if (neighbors.length > 0) {{
      const chipsHtml = neighbors
        .map(function (nb) {{
          const targetNode = nodesById.get(nb.neighborId);
          const dotColor = targetNode ? targetNode.color : "#94a3b8";
          const arrow = nb.direction === "out" ? "&rarr;" : "&larr;";
          return (
            '<button type="button" class="pg-neighbor-chip" data-jump-id="' +
            escHtml(nb.neighborId) +
            '">' +
            '<span class="pg-pill-dot" style="background:' +
            escHtml(dotColor) +
            ';"></span>' +
            "<span>" +
            escHtml(nb.neighborId) +
            "</span>" +
            '<span class="pg-neighbor-rel">' +
            arrow +
            " " +
            escHtml(nb.relation) +
            "</span></button>"
          );
        }})
        .join("");
      sections.push(
        '<div><div class="pg-section-title">Linked Neighbors (' +
          neighbors.length +
          ')</div><div class="pg-neighbor-list">' +
          chipsHtml +
          "</div></div>"
      );
    }}

    inspBodyEl.innerHTML = sections.join("");
    inspBodyEl.querySelectorAll("[data-jump-id]").forEach(function (btn) {{
      btn.addEventListener("click", function () {{
        const targetId = btn.getAttribute("data-jump-id");
        const nextNode = nodesById.get(targetId);
        if (nextNode) {{
          if (hiddenKinds.has(nextNode.kind)) {{
            hiddenKinds.delete(nextNode.kind);
            const pill = legendEl.querySelector('[data-kind="' + nextNode.kind + '"]');
            if (pill) pill.classList.remove("is-muted");
          }}
          selectNode(nextNode, true);
        }}
      }});
    }});

    inspectorEl.classList.remove("is-hidden");
  }}

  function selectNode(node, shouldFly) {{
    selectedNode = node || null;
    refreshVisuals();
    renderInspector(selectedNode);
    if (selectedNode && shouldFly !== false) {{
      flyToNode(selectedNode, 850);
    }}
  }}

  function clearSelection() {{
    selectedNode = null;
    hoveredNode = null;
    renderInspector(null);
    refreshVisuals();
  }}

  Graph.onNodeClick(function (node) {{
    if (!node) return;
    selectNode(node, true);
  }});

  Graph.onBackgroundClick(function () {{
    if (selectedNode) {{
      clearSelection();
    }}
  }});

  Graph.onNodeHover(function (node) {{
    graphEl.style.cursor = node ? "pointer" : "grab";
    if (hoveredNode === node) return;
    hoveredNode = node || null;
    refreshVisuals();
  }});

  Graph.onNodeDragEnd(function (node) {{
    if (!node) return;
    if (physicsPaused) {{
      node.fx = node.x;
      node.fy = node.y;
      node.fz = node.z;
    }} else {{
      node.fx = undefined;
      node.fy = undefined;
      node.fz = undefined;
    }}
  }});

  // HUD Actions
  collapseBtn.addEventListener("click", function () {{
    const collapsed = hudEl.classList.toggle("is-collapsed");
    collapseBtn.innerHTML = collapsed ? "+" : "&minus;";
  }});

  inspCloseBtn.addEventListener("click", function () {{
    clearSelection();
  }});

  btnLabels.addEventListener("click", function () {{
    showLabels = !showLabels;
    btnLabels.classList.toggle("is-active", showLabels);
  }});

  btnPhysics.addEventListener("click", function () {{
    physicsPaused = !physicsPaused;
    btnPhysics.classList.toggle("is-active", physicsPaused);
    btnPhysics.textContent = physicsPaused ? "Resume Physics" : "Pause Physics";
    if (physicsPaused) {{
      nodes.forEach(function (n) {{
        n.fx = n.x;
        n.fy = n.y;
        n.fz = n.z;
      }});
    }} else {{
      nodes.forEach(function (n) {{
        n.fx = undefined;
        n.fy = undefined;
        n.fz = undefined;
      }});
      Graph.d3ReheatSimulation();
    }}
  }});

  btnReset.addEventListener("click", function () {{
    searchInput.value = "";
    searchStatus.classList.remove("visible");
    clearSelection();
    Graph.zoomToFit(650, 65);
  }});

  function findNodeByQuery(raw) {{
    const q = String(raw || "").trim().toLowerCase();
    if (!q) return null;
    // Exact ID match first
    for (let i = 0; i < nodes.length; i += 1) {{
      if (nodes[i].id.toLowerCase() === q) return nodes[i];
    }}
    // Prefix or substring match on ID or metadata name
    for (let i = 0; i < nodes.length; i += 1) {{
      const n = nodes[i];
      if (n.id.toLowerCase().indexOf(q) !== -1) return n;
      const metaName = (n.metadata && (n.metadata.name || n.metadata.material)) || "";
      if (metaName.toLowerCase().indexOf(q) !== -1) return n;
    }}
    return null;
  }}

  searchInput.addEventListener("keydown", function (ev) {{
    if (ev.key !== "Enter") return;
    ev.preventDefault();
    const match = findNodeByQuery(searchInput.value);
    if (!match) {{
      searchStatus.textContent = 'No node matching "' + searchInput.value.trim() + '"';
      searchStatus.classList.add("visible");
      return;
    }}
    searchStatus.classList.remove("visible");
    if (hiddenKinds.has(match.kind)) {{
      hiddenKinds.delete(match.kind);
      const pill = legendEl.querySelector('[data-kind="' + match.kind + '"]');
      if (pill) pill.classList.remove("is-muted");
    }}
    selectNode(match, true);
  }});

  searchInput.addEventListener("input", function () {{
    searchStatus.classList.remove("visible");
  }});

  // Crisp Retina 2D Overlay for Obsidian Glow Halos & Collision-Aware Labels
  let overlayW = initWidth;
  let overlayH = initHeight;

  function resizeAll() {{
    const w = Math.max(240, stageEl.clientWidth || window.innerWidth || 800);
    const h = Math.max(260, stageEl.clientHeight || PAYLOAD.heightPx || 680);
    overlayW = w;
    overlayH = h;
    Graph.width(w).height(h);
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    labelCanvas.width = Math.floor(w * dpr);
    labelCanvas.height = Math.floor(h * dpr);
    labelCanvas.style.width = w + "px";
    labelCanvas.style.height = h + "px";
    if (labelCtx) {{
      labelCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }}
  }}

  resizeAll();
  window.addEventListener("resize", resizeAll);
  if (typeof ResizeObserver === "function") {{
    new ResizeObserver(resizeAll).observe(stageEl);
  }}

  function isInFrontOfCamera(cam, nx, ny, nz) {{
    if (!cam || !cam.position || !cam.matrixWorld || !cam.matrixWorld.elements) return true;
    const e = cam.matrixWorld.elements;
    // Local -Z axis in world space is camera forward direction
    const fx = -e[8];
    const fy = -e[9];
    const fz = -e[10];
    const dx = nx - cam.position.x;
    const dy = ny - cam.position.y;
    const dz = nz - cam.position.z;
    const dot = dx * fx + dy * fy + dz * fz;
    return dot > 1.0 ? dot : 0;
  }}

  function drawOverlay(nowMs) {{
    if (labelCtx && nodes.length > 0) {{
      labelCtx.clearRect(0, 0, overlayW, overlayH);
      const cam = Graph.camera();
      const focus = activeFocusNode();
      const pulse = 0.5 + 0.5 * Math.sin(nowMs * 0.0042);

      // Collect projected visible candidates
      const labelCandidates = [];

      for (let i = 0; i < nodes.length; i += 1) {{
        const n = nodes[i];
        if (!isNodeVisible(n)) continue;
        if (!Number.isFinite(n.x) || !Number.isFinite(n.y) || !Number.isFinite(n.z)) continue;

        const depth = isInFrontOfCamera(cam, n.x, n.y, n.z);
        if (!depth) continue;

        const sc = Graph.graph2ScreenCoords(n.x, n.y, n.z);
        if (sc.x < -60 || sc.x > overlayW + 60 || sc.y < -40 || sc.y > overlayH + 40) continue;

        const isPrimary = Boolean(focus && n.id === focus.id);
        const isNeighbor = Boolean(focus && isNodeHighlighted(n));

        // Draw subtle radial glow halo for focus, neighbors, or anomalies
        if (isPrimary || (n.isAnomaly && (!focus || isNeighbor))) {{
          const radius = isPrimary ? 24 + pulse * 5 : 15 + pulse * 4;
          const grad = labelCtx.createRadialGradient(sc.x, sc.y, 2, sc.x, sc.y, radius);
          const glowColor = n.isAnomaly
            ? "rgba(239, 68, 68, "
            : isPrimary
            ? "rgba(167, 139, 250, "
            : "rgba(56, 189, 248, ";
          grad.addColorStop(0, glowColor + (isPrimary ? "0.42)" : "0.28)"));
          grad.addColorStop(1, glowColor + "0)");
          labelCtx.fillStyle = grad;
          labelCtx.beginPath();
          labelCtx.arc(sc.x, sc.y, radius, 0, Math.PI * 2);
          labelCtx.fill();
        }}

        // Decide whether this node earns a crisp label
        const shouldShow =
          isPrimary ||
          isNeighbor ||
          (showLabels && (n.kind !== "document" || depth < 260));

        if (shouldShow) {{
          const priority = isPrimary ? 0 : isNeighbor ? 1 : n.isAnomaly ? 2 : 3;
          labelCandidates.push({{
            node: n,
            x: sc.x,
            y: sc.y,
            depth: depth,
            priority: priority,
            isPrimary: isPrimary,
            isNeighbor: isNeighbor,
          }});
        }}
      }}

      // Sort by priority then nearest to camera so important labels win collision tests
      labelCandidates.sort(function (a, b) {{
        if (a.priority !== b.priority) return a.priority - b.priority;
        return a.depth - b.depth;
      }});

      const placedBoxes = [];
      labelCtx.textBaseline = "middle";
      labelCtx.textAlign = "center";

      for (let i = 0; i < labelCandidates.length; i += 1) {{
        const c = labelCandidates[i];
        const fontSize = c.isPrimary ? 11.5 : 10.5;
        labelCtx.font =
          (c.isPrimary ? "700 " : "600 ") +
          fontSize +
          'px "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace';
        const text = c.node.id;
        const textW = labelCtx.measureText(text).width;
        const padX = 6;
        const boxW = textW + padX * 2;
        const boxH = fontSize + 7;
        const bx = c.x - boxW / 2;
        const by = c.y - (c.isPrimary ? 24 : 18) - boxH / 2;

        // Collision avoidance unless primary focused node
        if (!c.isPrimary) {{
          let overlaps = false;
          for (let j = 0; j < placedBoxes.length; j += 1) {{
            const b = placedBoxes[j];
            if (bx < b.x + b.w + 4 && bx + boxW + 4 > b.x && by < b.y + b.h + 3 && by + boxH + 3 > b.y) {{
              overlaps = true;
              break;
            }}
          }}
          if (overlaps) continue;
        }}

        placedBoxes.push({{ x: bx, y: by, w: boxW, h: boxH }});

        // Draw crisp Obsidian label pill
        labelCtx.fillStyle = c.isPrimary
          ? "rgba(15, 23, 42, 0.94)"
          : "rgba(11, 15, 25, 0.82)";
        labelCtx.strokeStyle = c.node.isAnomaly
          ? "rgba(239, 68, 68, 0.78)"
          : c.isPrimary
          ? "rgba(167, 139, 250, 0.85)"
          : "rgba(148, 163, 184, 0.34)";
        labelCtx.lineWidth = c.isPrimary ? 1.25 : 1;

        const r = 5;
        labelCtx.beginPath();
        labelCtx.moveTo(bx + r, by);
        labelCtx.lineTo(bx + boxW - r, by);
        labelCtx.quadraticCurveTo(bx + boxW, by, bx + boxW, by + r);
        labelCtx.lineTo(bx + boxW, by + boxH - r);
        labelCtx.quadraticCurveTo(bx + boxW, by + boxH, bx + boxW - r, by + boxH);
        labelCtx.lineTo(bx + r, by + boxH);
        labelCtx.quadraticCurveTo(bx, by + boxH, bx, by + boxH - r);
        labelCtx.lineTo(bx, by + r);
        labelCtx.quadraticCurveTo(bx, by, bx + r, by);
        labelCtx.closePath();
        labelCtx.fill();
        labelCtx.stroke();

        labelCtx.fillStyle = c.node.isAnomaly
          ? "#fecaca"
          : c.isPrimary
          ? "#f8fafc"
          : "#e2e8f0";
        labelCtx.fillText(text, c.x, by + boxH / 2 + 0.5);
      }}
    }}

    window.requestAnimationFrame(drawOverlay);
  }}
  window.requestAnimationFrame(drawOverlay);

  // Initial auto-focus on highlightEntity or clean zoom-to-fit
  function applyInitialCamera() {{
    if (initialFocusApplied) return;
    initialFocusApplied = true;
    if (PAYLOAD.highlightEntity && nodesById.has(PAYLOAD.highlightEntity)) {{
      selectNode(nodesById.get(PAYLOAD.highlightEntity), true);
    }} else if (nodes.length > 0) {{
      Graph.zoomToFit(600, 60);
    }}
  }}

  Graph.onEngineStop(function () {{
    applyInitialCamera();
  }});
  window.setTimeout(applyInitialCamera, 650);
}})();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    cfg = Settings()
    corpus = load_corpus(cfg)
    eg = SupplyChainGraph()
    eg.build_from_corpus(corpus)
    audit = run_discrepancy_audit(corpus, qc_threshold_pct=cfg.qc_defect_threshold_pct)
    out_path = export_network_graph_html(cfg, eg, anomalies=audit)
    print(f"Exported Obsidian 3D Force Graph to {out_path}")
