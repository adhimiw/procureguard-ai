from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

import plotly.graph_objects as go

from src.tools.audit_engine import run_discrepancy_audit

if TYPE_CHECKING:
    from src.tools.registry import ProcureGuardRuntime

_ENTITY_ID_RE = re.compile(r"\b(VND-\d{3}|RM-[A-Z0-9]+|INV-\d{4}-\d{3,4}|FG-\d+)\b", re.I)

_VIZ_ALIASES: dict[str, str] = {
    "auto": "auto",
    "bar": "bar",
    "bars": "bar",
    "bar_chart": "bar",
    "barchart": "bar",
    "chart": "bar",
    "column": "bar",
    "columns": "bar",
    "histogram": "bar",
    "line": "line",
    "line_chart": "line",
    "linechart": "line",
    "trend": "line",
    "timeseries": "line",
    "time_series": "line",
    "pie": "pie",
    "pie_chart": "pie",
    "piechart": "pie",
    "donut": "pie",
    "share": "pie",
    "breakdown": "pie",
    "network_3d": "network_3d",
    "network3d": "network_3d",
    "network": "network_3d",
    "graph": "network_3d",
    "3d": "network_3d",
    "3d_graph": "network_3d",
    "knowledge_graph": "network_3d",
    "entity_graph": "network_3d",
}

_TABLE_ALIASES: dict[str, str] = {
    "invoices": "invoices",
    "invoice": "invoices",
    "billing": "invoices",
    "vendors": "vendors",
    "vendor": "vendors",
    "pricing": "vendors",
    "rates": "vendors",
    "materials": "materials",
    "material": "materials",
    "skus": "materials",
    "sku": "materials",
    "bom": "bom",
    "margins": "bom",
    "margin": "bom",
    "products": "bom",
    "inventory": "bom",
    "finished_goods": "bom",
    "qc": "qc",
    "quality": "qc",
    "defects": "qc",
    "audit": "audit",
    "anomalies": "audit",
    "discrepancy": "audit",
    "overbilling": "audit",
    "exposure": "audit",
}

_PIE_PALETTE: list[str] = [
    "#6366f1",
    "#10b981",
    "#f59e0b",
    "#06b6d4",
    "#ef4444",
    "#a855f7",
    "#ec4899",
    "#38bdf8",
]


def _normalize_viz_type(viz_type: str) -> str:
    key = viz_type.strip().lower().replace("-", "_").replace(" ", "_")
    return _VIZ_ALIASES.get(key, "auto")


def _resolve_target_entity(
    runtime: ProcureGuardRuntime,
    target: str,
    title: str = "",
) -> str:
    raw = target.strip()
    title_str = title.strip()
    if raw:
        match = _ENTITY_ID_RE.search(raw)
        if match:
            candidate = match.group(1).upper()
            # If the LLM passed a single INV- ID while titling a multi-invoice vendor chart, broaden to VND-
            if candidate.startswith("INV-") and title_str and "invoices" in title_str.lower():
                vnd_match = re.search(r"\b(VND-\d{3})\b", title_str, re.I)
                if vnd_match:
                    return vnd_match.group(1).upper()
            return candidate
        for node in runtime.entity_graph.graph.nodes:
            if str(node).lower() == raw.lower():
                return str(node)
    if title_str:
        title_match = _ENTITY_ID_RE.search(title_str)
        if title_match:
            return title_match.group(1).upper()
    if raw and raw.lower().replace("-", "_").replace(" ", "_") not in _TABLE_ALIASES:
        return raw.upper()
    return ""


def _infer_table_name(
    runtime: ProcureGuardRuntime,
    table_name: str,
    resolved_target: str,
) -> str:
    key = table_name.strip().lower().replace("-", "_").replace(" ", "_")
    if key in _TABLE_ALIASES:
        return _TABLE_ALIASES[key]

    if resolved_target.startswith(("INV-", "VND-")):
        inv_df = runtime.corpus.invoices_df
        if not inv_df.empty:
            col = "invoice_id" if resolved_target.startswith("INV-") else "vendor_id"
            if col in inv_df.columns and (
                inv_df[col].astype(str).str.upper() == resolved_target
            ).any():
                return "invoices"
        return "vendors"
    if resolved_target.startswith("RM-"):
        inv_df = runtime.corpus.invoices_df
        if (
            not inv_df.empty
            and "sku" in inv_df.columns
            and (inv_df["sku"].astype(str).str.upper() == resolved_target).any()
        ):
            return "invoices"
        return "materials"
    if resolved_target.startswith("FG-"):
        return "bom"
    return "audit"


def _build_network_payload(
    runtime: ProcureGuardRuntime,
    resolved_target: str,
    title: str,
) -> dict[str, Any]:
    if resolved_target:
        resolved = runtime.entity_graph.resolve_entity(resolved_target)
        if resolved.get("found"):
            summary = (
                f"3D graph focused on {resolved_target}: "
                f"{len(resolved['vendors'])} vendor(s), {len(resolved['skus'])} SKU(s), "
                f"{len(resolved['invoices'])} invoice(s), {len(resolved['finished_goods'])} finished good(s), "
                f"{len(resolved['documents'])} document(s)."
            )
        else:
            summary = f"3D knowledge graph requested for '{resolved_target}' (showing full graph context)."
    else:
        nodes_count = len(runtime.entity_graph.graph.nodes)
        edges_count = len(runtime.entity_graph.edge_rows())
        summary = f"3D supply-chain knowledge graph with {nodes_count} nodes and {edges_count} links."

    return {
        "__procureguard_viz__": True,
        "viz_type": "network_3d",
        "target": resolved_target,
        "title": title
        or (
            f"3D Supply Chain Graph — {resolved_target}"
            if resolved_target
            else "3D Supply Chain Knowledge Graph"
        ),
        "include_documents": True,
        "focus_only": bool(resolved_target),
        "summary": summary,
    }


def _empty_chart_payload(
    chart_type: str,
    title: str,
    x_label: str,
    y_label: str,
    summary: str,
) -> dict[str, Any]:
    return {
        "__procureguard_viz__": True,
        "viz_type": chart_type,
        "title": title,
        "x_label": x_label,
        "y_label": y_label,
        "categories": [],
        "series": [],
        "summary": summary,
    }


def build_visualization_payload(
    runtime: ProcureGuardRuntime,
    viz_type: str = "auto",
    target: str = "",
    table_name: str = "",
    title: str = "",
) -> dict[str, Any]:
    """Build a JSON-serializable visualization payload for inline Plotly or 3D network rendering."""
    normalized_viz = _normalize_viz_type(viz_type)
    resolved_target = _resolve_target_entity(runtime, target, title=title)

    if normalized_viz == "network_3d":
        return _build_network_payload(runtime, resolved_target, title.strip())

    resolved_table = _infer_table_name(runtime, table_name, resolved_target)
    chart_type = "bar" if normalized_viz == "auto" else normalized_viz
    custom_title = title.strip()

    vendor_rate_map: dict[str, float] = {}
    if not runtime.corpus.vendors_df.empty:
        for row in runtime.corpus.vendors_df.to_dict(orient="records"):
            vendor_rate_map[str(row["vendor_id"]).upper()] = float(row["contracted_rate"])

    if resolved_table == "invoices":
        df = runtime.corpus.invoices_df.copy()
        if not df.empty and resolved_target:
            if resolved_target.startswith("VND-"):
                df = df[df["vendor_id"].astype(str).str.upper() == resolved_target]
            elif resolved_target.startswith("INV-"):
                df = df[df["invoice_id"].astype(str).str.upper() == resolved_target]
            elif resolved_target.startswith("RM-"):
                df = df[df["sku"].astype(str).str.upper() == resolved_target]

        chart_title = custom_title or (
            f"Invoices for {resolved_target} — Billed vs Contracted (USD)"
            if resolved_target
            else "All Invoices — Billed vs Contracted (USD)"
        )
        if df.empty:
            return _empty_chart_payload(
                chart_type,
                chart_title,
                "Invoice ID",
                "Amount (USD)",
                f"No invoice records found for target '{resolved_target or 'all'}'.",
            )

        sort_cols = [c for c in ("invoice_date", "invoice_id") if c in df.columns]
        if sort_cols:
            df = df.sort_values(sort_cols)
        rows = df.head(25).to_dict(orient="records")
        categories = [str(r["invoice_id"]) for r in rows]
        billed_vals = [round(float(r["total_amount_due"]), 2) for r in rows]
        contracted_vals: list[float] = []
        has_contracted = False
        for r in rows:
            vid = str(r.get("vendor_id", "")).upper()
            rate = vendor_rate_map.get(vid)
            if rate is not None:
                has_contracted = True
                contracted_vals.append(round(float(r.get("quantity", 0)) * rate, 2))
            else:
                contracted_vals.append(round(float(r["total_amount_due"]), 2))

        series: list[dict[str, Any]] = [
            {"name": "Billed Total (USD)", "values": billed_vals, "color": "#6366f1"}
        ]
        if chart_type != "pie" and has_contracted:
            series.append(
                {
                    "name": "Contracted Expected (USD)",
                    "values": contracted_vals,
                    "color": "#10b981",
                }
            )

        total_billed = round(sum(billed_vals), 2)
        total_contracted = round(sum(contracted_vals), 2)
        total_variance = round(total_billed - total_contracted, 2)
        overcharges = [
            f"{cat}: +${round(b - c, 2):,.2f}"
            for cat, b, c in zip(categories, billed_vals, contracted_vals, strict=True)
            if round(b - c, 2) > 0.01
        ]
        breakdown = ", ".join(f"{cat}: ${val:,.2f}" for cat, val in zip(categories, billed_vals, strict=True))
        over_text = f" Overcharges: {', '.join(overcharges)}." if overcharges else ""
        summary = (
            f"{len(categories)} invoice(s) totaling ${total_billed:,.2f} "
            f"(contracted expected ${total_contracted:,.2f}, net variance ${total_variance:,.2f}; "
            f"{breakdown}).{over_text}"
        )
        return {
            "__procureguard_viz__": True,
            "viz_type": chart_type,
            "title": chart_title,
            "x_label": "Invoice ID",
            "y_label": "Amount (USD)",
            "categories": categories,
            "series": series,
            "summary": summary,
        }

    if resolved_table == "vendors":
        df = runtime.corpus.vendors_df.copy()
        if not df.empty and resolved_target:
            if resolved_target.startswith("VND-"):
                df = df[df["vendor_id"].astype(str).str.upper() == resolved_target]
            elif resolved_target.startswith("RM-"):
                df = df[df["primary_sku"].astype(str).str.upper() == resolved_target]

        chart_title = custom_title or (
            f"Vendor Contracted Rates — {resolved_target}"
            if resolved_target
            else "Vendor Contracted Rates vs Market Rates (USD)"
        )
        if df.empty:
            return _empty_chart_payload(
                chart_type,
                chart_title,
                "Vendor ID",
                "Unit Rate (USD)",
                f"No vendor records found for target '{resolved_target or 'all'}'.",
            )

        market_map: dict[str, float] = {}
        if not runtime.corpus.materials_df.empty:
            for mrow in runtime.corpus.materials_df.to_dict(orient="records"):
                market_map[str(mrow["sku"]).upper()] = float(mrow["market_rate"])

        rows = df.head(25).to_dict(orient="records")
        categories = [str(r["vendor_id"]) for r in rows]
        contracted = [round(float(r["contracted_rate"]), 2) for r in rows]
        series = [{"name": "Contracted Rate (USD)", "values": contracted, "color": "#10b981"}]
        if chart_type != "pie" and market_map:
            market_vals = [
                round(market_map.get(str(r["primary_sku"]).upper(), float(r["contracted_rate"])), 2)
                for r in rows
            ]
            series.append({"name": "Market Rate (USD)", "values": market_vals, "color": "#38bdf8"})

        summary = f"Showing contracted unit rates for {len(categories)} vendor(s)."
        return {
            "__procureguard_viz__": True,
            "viz_type": chart_type,
            "title": chart_title,
            "x_label": "Vendor ID",
            "y_label": "Unit Rate (USD)",
            "categories": categories,
            "series": series,
            "summary": summary,
        }

    if resolved_table == "materials":
        df = runtime.corpus.materials_df.copy()
        if not df.empty and resolved_target.startswith("RM-"):
            df = df[df["sku"].astype(str).str.upper() == resolved_target]
        chart_title = custom_title or (
            f"Raw Material Market Rate — {resolved_target}"
            if resolved_target
            else "Raw Material SKU Market Rates (USD)"
        )
        if df.empty:
            return _empty_chart_payload(
                chart_type,
                chart_title,
                "Material SKU",
                "Market Rate (USD)",
                f"No material records found for target '{resolved_target or 'all'}'.",
            )

        rows = df.head(25).to_dict(orient="records")
        categories = [str(r["sku"]) for r in rows]
        rates = [round(float(r["market_rate"]), 2) for r in rows]
        return {
            "__procureguard_viz__": True,
            "viz_type": chart_type,
            "title": chart_title,
            "x_label": "Material SKU",
            "y_label": "Market Rate (USD)",
            "categories": categories,
            "series": [{"name": "Market Rate (USD)", "values": rates, "color": "#10b981"}],
            "summary": f"Market rates for {len(categories)} raw material SKU(s).",
        }

    if resolved_table == "bom":
        df = runtime.corpus.bom_df.copy()
        if not df.empty and resolved_target:
            if resolved_target.startswith("FG-"):
                df = df[df["product_id"].astype(str).str.upper() == resolved_target]
            elif resolved_target.startswith("VND-"):
                df = df[df["primary_vendor_id"].astype(str).str.upper() == resolved_target]
            elif resolved_target.startswith("RM-"):
                df = df[df["raw_material_sku"].astype(str).str.upper() == resolved_target]

        chart_title = custom_title or (
            f"BOM Price vs Unit Cost — {resolved_target}"
            if resolved_target
            else "Finished Goods — Selling Price vs Unit Cost (USD)"
        )
        if df.empty:
            return _empty_chart_payload(
                chart_type,
                chart_title,
                "Product ID",
                "USD per Unit",
                f"No BOM records found for target '{resolved_target or 'all'}'.",
            )

        rows = df.head(25).to_dict(orient="records")
        categories = [str(r["product_id"]) for r in rows]
        selling = [round(float(r["unit_selling_price_usd"]), 2) for r in rows]
        costs: list[float] = []
        for r in rows:
            rate = vendor_rate_map.get(str(r["primary_vendor_id"]).upper(), 0.0)
            unit_cost = float(r["material_qty_per_unit"]) * rate + float(r["other_mfg_cost_usd"])
            costs.append(round(unit_cost, 2))

        series = [{"name": "Unit Selling Price (USD)", "values": selling, "color": "#06b6d4"}]
        if chart_type != "pie":
            series.append({"name": "Unit Mfg Cost (USD)", "values": costs, "color": "#f59e0b"})

        return {
            "__procureguard_viz__": True,
            "viz_type": chart_type,
            "title": chart_title,
            "x_label": "Product ID",
            "y_label": "USD per Unit",
            "categories": categories,
            "series": series,
            "summary": f"BOM pricing and unit cost for {len(categories)} finished good(s).",
        }

    if resolved_table == "qc":
        df = runtime.corpus.qc_df.copy()
        if not df.empty and resolved_target:
            if resolved_target.startswith("VND-"):
                df = df[df["vendor_id"].astype(str).str.upper() == resolved_target]
            elif resolved_target.startswith("RM-"):
                df = df[df["sku"].astype(str).str.upper() == resolved_target]

        chart_title = custom_title or (
            f"QC Defect Rates — {resolved_target}"
            if resolved_target
            else "Quality Control Defect Rates by Batch (%)"
        )
        if df.empty:
            return _empty_chart_payload(
                chart_type,
                chart_title,
                "QC Batch",
                "Defect Rate (%)",
                f"No QC inspection records found for target '{resolved_target or 'all'}'.",
            )

        rows = df.head(25).to_dict(orient="records")
        categories = [f"{r['vendor_id']} ({r['batch_id']})" for r in rows]
        defects = [round(float(r["defect_rate_pct"]), 2) for r in rows]
        return {
            "__procureguard_viz__": True,
            "viz_type": chart_type,
            "title": chart_title,
            "x_label": "Vendor / Batch",
            "y_label": "Defect Rate (%)",
            "categories": categories,
            "series": [{"name": "Defect Rate (%)", "values": defects, "color": "#ef4444"}],
            "summary": f"QC defect rates across {len(categories)} batch(es).",
        }

    # Default / "audit": discrepancy exposure breakdown
    scope = resolved_target if resolved_target.startswith("INV-") else "all"
    audit = run_discrepancy_audit(
        runtime.corpus,
        scope=scope,
        qc_threshold_pct=runtime.settings.qc_defect_threshold_pct,
    )
    overbilled: list[dict[str, Any]] = list(audit.get("overbilled_invoices", []))
    if resolved_target.startswith("VND-"):
        overbilled = [
            x for x in overbilled if str(x.get("vendor_id", "")).upper() == resolved_target
        ]

    if overbilled:
        categories = [f"{x['invoice_id']} ({x['vendor_id']})" for x in overbilled]
        values = [round(float(x["overcharge_usd"]), 2) for x in overbilled]
        total_over = round(sum(values), 2)
        return {
            "__procureguard_viz__": True,
            "viz_type": chart_type,
            "title": custom_title or "Overbilled Invoice Discrepancies (USD)",
            "x_label": "Invoice (Vendor)",
            "y_label": "Overcharge (USD)",
            "categories": categories,
            "series": [{"name": "Overcharge (USD)", "values": values, "color": "#ef4444"}],
            "summary": f"{len(overbilled)} overbilled invoice(s) totaling ${total_over:,.2f} in overcharges.",
        }

    over_usd = round(float(audit.get("total_overcharge_usd", 0.0)), 2)
    pen_usd = round(float(audit.get("total_penalty_deduction_usd", 0.0)), 2)
    total_exp = round(float(audit.get("total_exposure_usd", 0.0)), 2)
    return {
        "__procureguard_viz__": True,
        "viz_type": chart_type,
        "title": custom_title or "Procurement Audit Exposure Breakdown (USD)",
        "x_label": "Category",
        "y_label": "Exposure (USD)",
        "categories": ["Overbilling Overcharges", "Compliance & QC Penalties"],
        "series": [{"name": "Exposure (USD)", "values": [over_usd, pen_usd], "color": "#f59e0b"}],
        "summary": f"Total audit financial exposure is ${total_exp:,.2f} USD.",
    }


def build_plotly_chart_from_payload(payload: dict[str, Any]) -> Any:
    """Build a dark-themed Plotly Figure (#0b0f19 background) from a bar, line, or pie payload."""
    viz_type = str(payload.get("viz_type", "bar")).lower()
    title = str(payload.get("title", "ProcureGuard Visualization"))
    x_label = str(payload.get("x_label", ""))
    y_label = str(payload.get("y_label", ""))
    categories: list[str] = [str(c) for c in payload.get("categories", [])]
    series_list: list[dict[str, Any]] = list(payload.get("series", []))

    fig = go.Figure()

    if not categories or not series_list:
        fig.add_annotation(
            text=str(payload.get("summary") or "No matching records to display."),
            xref="paper",
            yref="paper",
            x=0.5,
            y=0.5,
            showarrow=False,
            font={"color": "#94a3b8", "size": 14},
        )
    elif viz_type == "pie":
        first = series_list[0]
        values = [float(v) for v in first.get("values", [])]
        fig.add_trace(
            go.Pie(
                labels=categories,
                values=values,
                name=str(first.get("name", "")),
                hole=0.35,
                textinfo="label+percent+value",
                textfont={"color": "#f8fafc"},
                marker={"colors": _PIE_PALETTE[: max(1, len(categories))]},
            )
        )
    elif viz_type == "line":
        for idx, s in enumerate(series_list):
            vals = [float(v) for v in s.get("values", [])]
            color = str(s.get("color") or _PIE_PALETTE[idx % len(_PIE_PALETTE)])
            fig.add_trace(
                go.Scatter(
                    x=categories,
                    y=vals,
                    mode="lines+markers+text",
                    name=str(s.get("name", f"Series {idx + 1}")),
                    line={"color": color, "width": 3},
                    marker={"size": 8, "color": color},
                    text=[f"{v:,.2f}" for v in vals],
                    textposition="top center",
                    textfont={"color": "#e2e8f0", "size": 11},
                )
            )
    else:
        for idx, s in enumerate(series_list):
            vals = [float(v) for v in s.get("values", [])]
            color = str(s.get("color") or _PIE_PALETTE[idx % len(_PIE_PALETTE)])
            fig.add_trace(
                go.Bar(
                    x=categories,
                    y=vals,
                    name=str(s.get("name", f"Series {idx + 1}")),
                    marker_color=color,
                    text=[f"{v:,.2f}" for v in vals],
                    textposition="auto",
                    textfont={"color": "#f8fafc", "size": 11},
                )
            )

    layout_kwargs: dict[str, Any] = {
        "title": {"text": title, "font": {"color": "#f8fafc", "size": 16}},
        "paper_bgcolor": "#0b0f19",
        "plot_bgcolor": "#0b0f19",
        "font": {"color": "#e2e8f0"},
        "height": 420,
        "margin": {"l": 55, "r": 25, "t": 55, "b": 55},
        "legend": {
            "font": {"color": "#e2e8f0"},
            "bgcolor": "rgba(15,23,42,0.75)",
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "right",
            "x": 1.0,
        },
    }
    if viz_type != "pie":
        layout_kwargs["barmode"] = "group"
        layout_kwargs["xaxis"] = {
            "title": x_label,
            "color": "#cbd5e1",
            "gridcolor": "rgba(148, 163, 184, 0.14)",
            "zerolinecolor": "rgba(148, 163, 184, 0.25)",
        }
        layout_kwargs["yaxis"] = {
            "title": y_label,
            "color": "#cbd5e1",
            "gridcolor": "rgba(148, 163, 184, 0.14)",
            "zerolinecolor": "rgba(148, 163, 184, 0.25)",
        }

    fig.update_layout(**layout_kwargs)
    return fig
