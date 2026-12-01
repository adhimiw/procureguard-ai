from __future__ import annotations

from typing import Any

from src.config import Settings
from src.data_factory import BASELINE_METAL_PRICES, SUBDIRS, get_live_metal_prices
from src.ingestion.parsers import StructuredCorpus


def sync_live_market_index(
    settings: Settings,
    corpus: StructuredCorpus,
    *,
    offline_only: bool = False,
) -> dict[str, Any]:
    prices, synced = get_live_metal_prices(offline_only=offline_only)
    updated_rows: list[dict[str, Any]] = []
    for row in corpus.materials_df.to_dict(orient="records"):
        mat_name = str(row["material_name"])
        old_rate = float(row["market_rate"])
        new_rate = float(prices.get(mat_name, old_rate))
        row["market_rate"] = new_rate
        updated_rows.append(
            {
                "sku": str(row["sku"]),
                "material_name": mat_name,
                "previous_rate": old_rate,
                "live_rate": new_rate,
                "delta_pct": round(((new_rate - old_rate) / old_rate) * 100.0, 2)
                if old_rate
                else 0.0,
            }
        )
    for idx, item in enumerate(updated_rows):
        corpus.materials_df.at[idx, "market_rate"] = item["live_rate"]

    excel_path = settings.dataset_dir / SUBDIRS["excel"] / "raw_material_sku_index.xlsx"
    corpus.materials_df.to_excel(excel_path, index=False)

    return {
        "live_synced": synced,
        "mode": "live_yfinance" if synced else "offline_baseline_fallback",
        "materials": updated_rows,
        "source_file": "raw_material_sku_index.xlsx",
    }


def simulate_margin_impact(
    corpus: StructuredCorpus,
    vendor_or_sku: str,
    pct_change: float,
    *,
    floor_pct: float = 15.0,
) -> dict[str, Any]:
    target = vendor_or_sku.strip().upper()
    vendor_rates: dict[str, float] = {
        str(r["vendor_id"]): float(r["contracted_rate"])
        for r in corpus.vendors_df.to_dict(orient="records")
    }

    bom = corpus.bom_df
    if target.startswith("VND-"):
        subset = bom[bom["primary_vendor_id"] == target]
    elif target.startswith("RM-"):
        subset = bom[bom["raw_material_sku"] == target]
    else:
        subset = bom[(bom["primary_vendor_id"] == target) | (bom["raw_material_sku"] == target)]

    rows: list[dict[str, Any]] = []
    matched_vendors: set[str] = set()
    for row in subset.to_dict(orient="records"):
        vid = str(row["primary_vendor_id"])
        matched_vendors.add(vid)
        base_rate = vendor_rates.get(vid, 0.0)
        new_rate = round(base_rate * (1.0 + pct_change / 100.0), 4)
        qty = float(row["material_qty_per_unit"])
        other_cost = float(row["other_mfg_cost_usd"])
        selling = float(row["unit_selling_price_usd"])
        stock = int(row["current_stock_units"])

        base_unit_cost = round(qty * base_rate + other_cost, 2)
        new_unit_cost = round(qty * new_rate + other_cost, 2)
        base_margin = round(((selling - base_unit_cost) / selling) * 100.0, 2) if selling else 0.0
        post_margin = round(((selling - new_unit_cost) / selling) * 100.0, 2) if selling else 0.0
        erosion_pp = round(base_margin - post_margin, 2)
        breached = post_margin < floor_pct

        rows.append(
            {
                "product_id": str(row["product_id"]),
                "product_name": str(row["product_name"]),
                "vendor_id": vid,
                "raw_material_sku": str(row["raw_material_sku"]),
                "baseline_rate": base_rate,
                "post_shock_rate": round(new_rate, 2),
                "baseline_unit_cost": base_unit_cost,
                "post_shock_unit_cost": new_unit_cost,
                "selling_price_usd": selling,
                "baseline_margin_pct": base_margin,
                "post_shock_margin_pct": post_margin,
                "margin_erosion_pp": erosion_pp,
                "breached_floor": breached,
                "inventory_value_at_risk_usd": round(stock * selling, 2) if breached else 0.0,
            }
        )

    rows.sort(key=lambda r: float(r["margin_erosion_pp"]), reverse=True)
    breached_rows = [r for r in rows if bool(r["breached_floor"])]

    meeting_warnings: list[dict[str, str]] = []
    for doc in corpus.documents:
        if (
            doc.doc_type == "meeting_notes"
            and doc.vendor_id in matched_vendors
            and ("surcharge" in doc.text.lower() or "bottleneck" in doc.text.lower())
        ):
            meeting_warnings.append(
                {"vendor_id": doc.vendor_id, "source_file": doc.source_file, "excerpt": doc.text}
            )

    return {
        "target": target,
        "pct_change": pct_change,
        "margin_floor_pct": floor_pct,
        "total_products_analyzed": len(rows),
        "breached_count": len(breached_rows),
        "breached_product_ids": [str(r["product_id"]) for r in breached_rows],
        "total_inventory_at_risk_usd": round(
            sum(float(r["inventory_value_at_risk_usd"]) for r in breached_rows), 2
        ),
        "products": rows,
        "meeting_note_warnings": meeting_warnings,
        "source_files": ["inventory_and_bom_margins.xlsx", "master_vendor_pricing.xlsx"]
        + [w["source_file"] for w in meeting_warnings],
    }


def live_market_shock(
    corpus: StructuredCorpus,
    vendor_or_sku: str,
    sync_result: dict[str, Any],
) -> dict[str, Any] | None:
    target = vendor_or_sku.strip().upper()
    sku = target
    if target.startswith("VND-"):
        match = corpus.vendors_df[corpus.vendors_df["vendor_id"] == target]
        if match.empty:
            return None
        sku = str(match["primary_sku"].iloc[0])
    for m in sync_result.get("materials", []):
        if m["sku"] != sku:
            continue
        # Measure against the fixed dataset baseline so repeated syncs don't shrink the move to 0%.
        base = float(BASELINE_METAL_PRICES.get(m["material_name"], m["previous_rate"]))
        live = float(m["live_rate"])
        return {
            "sku": sku,
            "material_name": m["material_name"],
            "baseline_rate": base,
            "live_rate": live,
            "pct_change": round((live - base) / base * 100.0, 2) if base else 0.0,
            "mode": sync_result.get("mode", ""),
        }
    return None
