---
tags: [code, graph, ui]
module: src/visualize_graph.py
---
# visualize_graph

Standalone interactive NetworkX entity-graph visualizer (`nx.spring_layout` -> self-contained SVG/HTML) with zero extra dependencies.

## Key Responsibilities
- Renders Vendors, SKUs, Invoices, Finished Goods, and Documents with red highlighting on flagged anomalies from [[audit_engine]].
- Supports live node search/filter, hover link counts, and click-to-isolate 1-hop neighborhood.
- Runs standalone (`python -m src.visualize_graph` -> `exports/network_graph.html`) and embeds inside [[app]] Tab 4.

## Connected Modules
- Depends on: [[config]], [[entity_graph]], [[parsers]], [[audit_engine]]
- Used by: [[app]]
- Back to [[Home]]
