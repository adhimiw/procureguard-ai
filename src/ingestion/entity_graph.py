from __future__ import annotations

from typing import Any

import networkx as nx

from src.ingestion.parsers import ParsedDocument, StructuredCorpus


class SupplyChainGraph:
    def __init__(self) -> None:
        self.graph: Any = nx.DiGraph()

    def build_from_corpus(self, corpus: StructuredCorpus) -> None:
        self.graph.clear()

        for row in corpus.vendors_df.to_dict(orient="records"):
            vid = str(row["vendor_id"])
            sku = str(row["primary_sku"])
            self.graph.add_node(
                vid, kind="vendor", name=str(row["vendor_name"]), email=str(row["email"])
            )
            self.graph.add_node(sku, kind="sku", material=str(row["material_name"]))
            self.graph.add_edge(vid, sku, relation="SUPPLIES")

        for row in corpus.bom_df.to_dict(orient="records"):
            fg = str(row["product_id"])
            vid = str(row["primary_vendor_id"])
            sku = str(row["raw_material_sku"])
            self.graph.add_node(fg, kind="finished_good", name=str(row["product_name"]))
            self.graph.add_edge(sku, fg, relation="USED_IN")
            self.graph.add_edge(vid, fg, relation="SUPPLIES_FOR")

        for doc in corpus.documents:
            self.register_document(doc)

    def register_document(self, doc: ParsedDocument) -> None:
        doc_node = doc.source_file
        self.graph.add_node(doc_node, kind="document", doc_type=doc.doc_type, rel_path=doc.rel_path)
        if doc.vendor_id:
            if doc.vendor_id not in self.graph:
                self.graph.add_node(doc.vendor_id, kind="vendor")
            self.graph.add_edge(doc.vendor_id, doc_node, relation=f"HAS_{doc.doc_type.upper()}")
        if doc.sku:
            if doc.sku not in self.graph:
                self.graph.add_node(doc.sku, kind="sku")
            self.graph.add_edge(doc_node, doc.sku, relation="REFERENCES_SKU")
        if doc.invoice_id:
            self.graph.add_node(doc.invoice_id, kind="invoice", source_file=doc.source_file)
            self.graph.add_edge(doc.invoice_id, doc_node, relation="DOCUMENTED_BY")
            if doc.vendor_id:
                self.graph.add_edge(doc.vendor_id, doc.invoice_id, relation="ISSUED")
            if doc.sku:
                self.graph.add_edge(doc.invoice_id, doc.sku, relation="BILLS_SKU")

    def resolve_entity(self, entity_id: str) -> dict[str, Any]:
        target = entity_id.strip()
        if target not in self.graph:
            return {
                "entity_id": target,
                "found": False,
                "vendors": [],
                "skus": [],
                "invoices": [],
                "finished_goods": [],
                "documents": [],
            }

        undirected = self.graph.to_undirected()
        neighbors = set(undirected.neighbors(target))
        expanded = set(neighbors)
        for node in list(neighbors):
            if self.graph.nodes[node].get("kind") in ("vendor", "sku"):
                expanded.update(undirected.neighbors(node))
        expanded.add(target)

        grouped: dict[str, list[str]] = {
            "vendors": [],
            "skus": [],
            "invoices": [],
            "finished_goods": [],
            "documents": [],
        }
        for node in sorted(expanded):
            kind = self.graph.nodes[node].get("kind")
            if kind == "vendor":
                grouped["vendors"].append(node)
            elif kind == "sku":
                grouped["skus"].append(node)
            elif kind == "invoice":
                grouped["invoices"].append(node)
            elif kind == "finished_good":
                grouped["finished_goods"].append(node)
            elif kind == "document":
                grouped["documents"].append(node)

        return {"entity_id": target, "found": True, **grouped}

    def edge_rows(self) -> list[dict[str, str]]:
        return [
            {
                "source": str(u),
                "source_kind": str(self.graph.nodes[u].get("kind", "")),
                "relation": str(data.get("relation", "")),
                "target": str(v),
                "target_kind": str(self.graph.nodes[v].get("kind", "")),
            }
            for u, v, data in self.graph.edges(data=True)
        ]
