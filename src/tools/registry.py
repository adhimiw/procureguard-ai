from __future__ import annotations

import json
from dataclasses import dataclass

from langchain_core.tools import BaseTool, tool

from src.config import Settings
from src.ingestion.entity_graph import SupplyChainGraph
from src.ingestion.parsers import StructuredCorpus
from src.ingestion.vector_store import DocumentVectorStore
from src.tools.audit_engine import run_discrepancy_audit
from src.tools.margin_simulator import simulate_margin_impact
from src.tools.notice_drafter import draft_vendor_notice
from src.tools.visualizer import build_visualization_payload


@dataclass
class ProcureGuardRuntime:
    settings: Settings
    corpus: StructuredCorpus
    entity_graph: SupplyChainGraph
    vector_store: DocumentVectorStore


def build_langchain_tools(runtime: ProcureGuardRuntime) -> list[BaseTool]:
    @tool
    def resolve_vendor_graph(entity_id: str) -> str:
        """Resolve all linked vendors, SKUs, invoices, finished goods, and files for any VND-xxx, RM-xxxx, INV-xxxx, or FG-xxx ID."""
        return json.dumps(runtime.entity_graph.resolve_entity(entity_id))

    @tool
    def query_excel_data(table_name: str, filter_key: str = "", filter_value: str = "") -> str:
        """Query 'vendors', 'materials', 'bom', 'invoices', 'certs', or 'qc' DataFrames with optional exact column filter."""
        tables = {
            "vendors": runtime.corpus.vendors_df,
            "materials": runtime.corpus.materials_df,
            "bom": runtime.corpus.bom_df,
            "invoices": runtime.corpus.invoices_df,
            "certs": runtime.corpus.certs_df,
            "qc": runtime.corpus.qc_df,
        }
        df = tables.get(table_name.strip().lower())
        if df is None:
            return json.dumps(
                {"error": f"Unknown table '{table_name}'. Choose from {sorted(tables)}"}
            )
        if filter_key and filter_key in df.columns and filter_value:
            df = df[df[filter_key].astype(str).str.upper() == filter_value.strip().upper()]
        return json.dumps(
            {
                "table": table_name,
                "row_count": len(df),
                "rows": df.head(25).to_dict(orient="records"),
            }
        )

    @tool
    def search_documents(query: str, vendor_id: str = "", doc_type: str = "") -> str:
        """Search Word MSAs, meeting notes, and PDF docs in ChromaDB with optional vendor_id and doc_type filters."""
        hits = runtime.vector_store.search(
            query,
            vendor_id=vendor_id.strip().upper() or None,
            doc_type=doc_type.strip().lower() or None,
            top_k=5,
        )
        return json.dumps({"query": query, "hits": hits})

    @tool
    def run_discrepancy_audit_tool(scope: str = "all") -> str:
        """Run deterministic overbilling, expired ISO-9001, and >5% QC defect checks across 'all' or a single invoice_id."""
        result = run_discrepancy_audit(
            runtime.corpus,
            scope=scope.strip() or "all",
            qc_threshold_pct=runtime.settings.qc_defect_threshold_pct,
        )
        return json.dumps(result)

    @tool
    def simulate_margin_impact_tool(
        vendor_or_sku: str,
        pct_change: float,
        floor_pct: float = 15.0,
    ) -> str:
        """Simulate a raw material price shock (%) for a VND-xxx or RM-xxxx and list finished goods dropping below floor_pct."""
        result = simulate_margin_impact(
            runtime.corpus,
            vendor_or_sku=vendor_or_sku,
            pct_change=float(pct_change),
            floor_pct=float(floor_pct),
        )
        return json.dumps(result)

    @tool
    def draft_vendor_notice_tool(
        vendor_id: str,
        violation_type: str,
        invoice_id: str = "",
    ) -> str:
        """Draft a citation-backed vendor dispute email or compliance hold notice ('overbilling', 'expired_iso', or 'quality_breach')."""
        result = draft_vendor_notice(
            runtime.corpus,
            vendor_id=vendor_id,
            violation_type=violation_type,
            invoice_id=invoice_id.strip() or None,
        )
        return json.dumps(result)

    @tool
    def visualize_data_tool(
        viz_type: str = "auto",
        target: str = "",
        table_name: str = "",
        title: str = "",
    ) -> str:
        """Render an inline Plotly chart ('bar', 'line', 'pie', 'auto') or 3D entity graph ('network_3d'). Pass entity ID in target (e.g. 'VND-008', 'INV-2026-008', 'RM-AL6061', 'FG-101') and table in table_name ('invoices', 'vendors', 'materials', 'bom', 'qc', 'audit')."""
        payload = build_visualization_payload(
            runtime,
            viz_type=viz_type,
            target=target,
            table_name=table_name,
            title=title,
        )
        return json.dumps(payload)

    return [
        resolve_vendor_graph,
        query_excel_data,
        search_documents,
        run_discrepancy_audit_tool,
        simulate_margin_impact_tool,
        draft_vendor_notice_tool,
        visualize_data_tool,
    ]
