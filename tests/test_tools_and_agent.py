from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import plotly.graph_objects as go
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from src.agent.graph import (
    MAX_HISTORY_MESSAGES,
    AgentRunResult,
    ProcureGuardAgent,
    build_chat_messages,
    explain_margin_simulation,
    verify_response_against_tools,
)
from src.config import Settings
from src.data_factory import generate_dataset
from src.ingestion.entity_graph import SupplyChainGraph
from src.ingestion.parsers import load_corpus
from src.ingestion.vector_store import DocumentVectorStore
from src.tools.notice_drafter import draft_vendor_notice, export_report_markdown, export_report_pdf
from src.tools.registry import ProcureGuardRuntime, build_langchain_tools
from src.tools.visualizer import build_plotly_chart_from_payload, build_visualization_payload
from tests.test_vector_and_vault import FakeEmbedder


def _make_runtime(tmp_path: Path) -> ProcureGuardRuntime:
    settings = Settings(
        project_root=tmp_path,
        data_dir=tmp_path / "data",
        exports_dir=tmp_path / "exports",
        vault_dir=tmp_path / "obsidian_vault",
    )
    ref_date = date(2026, 11, 30)
    generate_dataset(settings, seed=42, offline_only=True, reference_date=ref_date)
    corpus = load_corpus(settings)
    graph = SupplyChainGraph()
    graph.build_from_corpus(corpus)
    vstore = DocumentVectorStore(settings, embedder=FakeEmbedder())
    vstore.index_documents(corpus.documents)
    return ProcureGuardRuntime(
        settings=settings, corpus=corpus, entity_graph=graph, vector_store=vstore
    )


def test_notice_drafter_exports_and_7_tool_registry(tmp_path: Path) -> None:
    runtime = _make_runtime(tmp_path)

    notice = draft_vendor_notice(
        runtime.corpus, "VND-008", "overbilling", invoice_id="INV-2026-008"
    )
    assert "Clause 4.1" in notice["body"]
    assert "INV-2026-008" in notice["body"]
    assert notice["disputed_usd"] > 0

    md_path = export_report_markdown(
        runtime.settings, notice["subject"], notice["body"], "dispute_008"
    )
    pdf_path = export_report_pdf(runtime.settings, notice["subject"], notice["body"], "dispute_008")
    assert md_path.is_file() and md_path.stat().st_size > 50
    assert pdf_path.is_file() and pdf_path.stat().st_size > 200

    tools = build_langchain_tools(runtime)
    assert len(tools) == 7
    by_name = {t.name: t for t in tools}
    assert "visualize_data_tool" in by_name

    audit_out = json.loads(by_name["run_discrepancy_audit_tool"].invoke({"scope": "INV-2026-008"}))
    assert len(audit_out["overbilled_invoices"]) == 1

    ver = verify_response_against_tools(
        f"Invoice INV-2026-008_VND-008.pdf overcharged ${notice['disputed_usd']:,.2f} per MSA_VND-008.docx.",
        [json.dumps(audit_out)],
    )
    assert ver.passed is True
    assert "MSA_VND-008.docx" in ver.cited_files

    bad_ver = verify_response_against_tools(
        "Fake file fake_999.pdf claims $999,999.00 overcharge.",
        [json.dumps(audit_out)],
    )
    assert bad_ver.passed is False
    assert "fake_999.pdf" in bad_ver.unverified_files
    assert "$999,999.00" in bad_ver.unverified_amounts


def test_verify_response_handles_trailing_zero_float_and_prior_context() -> None:
    tool_json = json.dumps(
        {
            "table": "invoices",
            "rows": [
                {
                    "invoice_id": "INV-2026-008",
                    "vendor_id": "VND-008",
                    "total_amount_due": 4819.71,
                    "source_file": "INV-2026-008_VND-008.pdf",
                },
                {
                    "invoice_id": "INV-2026-018",
                    "vendor_id": "VND-008",
                    "total_amount_due": 1222.5,
                    "source_file": "INV-2026-018_VND-008.pdf",
                },
            ],
        }
    )
    assert "1222.5" in tool_json and "1222.50" not in tool_json

    ver = verify_response_against_tools(
        "VND-008 has INV-2026-008_VND-008.pdf ($4,819.71) and INV-2026-018_VND-008.pdf ($1,222.50).",
        [tool_json],
    )
    assert ver.passed is True
    assert ver.unverified_amounts == []
    assert ver.unverified_files == []

    # Follow-up turn referencing a file and dollar figure from prior_context without re-querying
    follow_up_ver = verify_response_against_tools(
        "Plotted INV-2026-018_VND-008.pdf showing $1,222.50 from the earlier turn.",
        [],
        prior_context=tool_json,
    )
    assert follow_up_ver.passed is True
    assert "INV-2026-018_VND-008.pdf" in follow_up_ver.cited_files

    # Still rejects fabricated figures even with prior_context
    hallucinated = verify_response_against_tools(
        "VND-008 billed $7,777.77 on INV-2026-018_VND-008.pdf.",
        [],
        prior_context=tool_json,
    )
    assert hallucinated.passed is False
    assert "$7,777.77" in hallucinated.unverified_amounts


def test_visualize_data_tool_bar_and_network_3d_and_plotly_figure(tmp_path: Path) -> None:
    runtime = _make_runtime(tmp_path)
    tools = build_langchain_tools(runtime)
    viz_tool = {t.name: t for t in tools}["visualize_data_tool"]

    # Bar chart for VND-008 invoices
    raw_bar = viz_tool.invoke({"viz_type": "auto", "target": "VND-008", "table_name": "invoices"})
    bar_payload = json.loads(raw_bar)
    assert bar_payload["__procureguard_viz__"] is True
    assert bar_payload["viz_type"] == "bar"
    assert "INV-2026-008" in bar_payload["categories"]
    assert "INV-2026-018" in bar_payload["categories"]
    assert len(bar_payload["series"]) >= 1
    assert len(bar_payload["series"][0]["values"]) == len(bar_payload["categories"])
    assert bar_payload["summary"]

    fig_bar = build_plotly_chart_from_payload(bar_payload)
    assert isinstance(fig_bar, go.Figure)
    assert len(fig_bar.data) == len(bar_payload["series"])
    assert fig_bar.layout.paper_bgcolor == "#0b0f19"
    assert fig_bar.layout.plot_bgcolor == "#0b0f19"

    # Line and Pie variants build valid Plotly figures
    line_payload = build_visualization_payload(
        runtime, viz_type="line", target="VND-008", table_name="invoices"
    )
    assert line_payload["viz_type"] == "line"
    fig_line = build_plotly_chart_from_payload(line_payload)
    assert isinstance(fig_line, go.Figure)
    assert fig_line.layout.paper_bgcolor == "#0b0f19"

    pie_payload = build_visualization_payload(
        runtime, viz_type="pie", target="VND-008", table_name="invoices"
    )
    assert pie_payload["viz_type"] == "pie"
    fig_pie = build_plotly_chart_from_payload(pie_payload)
    assert isinstance(fig_pie, go.Figure)
    assert len(fig_pie.data) == 1

    # Alias normalization: "chart" -> "bar", "graph" -> "network_3d"
    alias_bar = build_visualization_payload(runtime, viz_type="chart", target="VND-008")
    assert alias_bar["viz_type"] == "bar"

    raw_net = viz_tool.invoke({"viz_type": "network_3d", "target": "VND-008"})
    net_payload = json.loads(raw_net)
    assert net_payload["__procureguard_viz__"] is True
    assert net_payload["viz_type"] == "network_3d"
    assert net_payload["target"] == "VND-008"
    assert net_payload["include_documents"] is True
    assert net_payload["focus_only"] is True
    assert "VND-008" in net_payload["summary"]

    alias_net = build_visualization_payload(runtime, viz_type="graph", target="Vendor VND-008")
    assert alias_net["viz_type"] == "network_3d"
    assert alias_net["target"] == "VND-008"


def test_chat_history_sliding_window_and_visualization_stream_event(tmp_path: Path) -> None:
    # Build 12 prior messages (6 turns) and verify only the last 8 are preserved
    history: list[dict[str, Any]] = []
    for idx in range(1, 7):
        history.append({"role": "user", "content": f"Turn {idx} question about VND-{idx:03d}"})
        history.append(
            {
                "role": "assistant",
                "content": f"Turn {idx} answer for VND-{idx:03d}.",
                "traces": [
                    {
                        "tool": "query_excel_data",
                        "args": {"table_name": "invoices", "filter_value": f"VND-{idx:03d}"},
                        "output_preview": json.dumps(
                            {"invoice_id": f"INV-2026-00{idx}", "total_amount_due": 1222.5}
                        ),
                    }
                ],
            }
        )

    messages, prior_context = build_chat_messages("now make a graph or visualize it", history)
    assert isinstance(messages[0], SystemMessage)
    assert isinstance(messages[-1], HumanMessage)
    assert messages[-1].content == "now make a graph or visualize it"
    # 1 SystemMessage + 8 sliding-window messages + 1 new HumanMessage = 10
    assert len(messages) == MAX_HISTORY_MESSAGES + 2
    history_slice = messages[1:-1]
    assert len(history_slice) == 8
    # Turns 1 and 2 dropped; Turn 3..6 kept
    assert all("Turn 1 " not in str(m.content) for m in history_slice)
    assert all("Turn 2 " not in str(m.content) for m in history_slice)
    assert any("Turn 3 question" in str(m.content) for m in history_slice)
    assert any("VND-006" in str(m.content) for m in history_slice)
    assert "1222.5" in prior_context

    # Duplicate trailing user message in chat_history is not duplicated
    history_with_current = [
        *history,
        {"role": "user", "content": "now make a graph or visualize it"},
    ]
    dedup_messages, _ = build_chat_messages(
        "now make a graph or visualize it", history_with_current
    )
    assert len(dedup_messages) == MAX_HISTORY_MESSAGES + 2
    assert isinstance(dedup_messages[-2], AIMessage)

    # Verify ProcureGuardAgent.stream_run emits visualization event & populates AgentRunResult
    runtime = _make_runtime(tmp_path)
    viz_payload = build_visualization_payload(
        runtime, viz_type="bar", target="VND-008", table_name="invoices"
    )

    class _FakeGraphApp:
        def __init__(self, payload: dict[str, Any]) -> None:
            self._payload = payload
            self.seen_messages: list[Any] = []

        def stream(self, initial: dict[str, Any], **_kwargs: Any) -> Any:
            self.seen_messages = list(initial["messages"])
            yield {
                "agent": {
                    "messages": [
                        AIMessage(
                            content="",
                            tool_calls=[
                                {
                                    "name": "visualize_data_tool",
                                    "args": {
                                        "viz_type": "bar",
                                        "target": "VND-008",
                                        "table_name": "invoices",
                                    },
                                    "id": "call_1",
                                }
                            ],
                        )
                    ]
                }
            }
            yield {
                "tools": {
                    "messages": [
                        ToolMessage(
                            content=json.dumps(self._payload),
                            name="visualize_data_tool",
                            tool_call_id="call_1",
                        )
                    ]
                }
            }
            yield {
                "agent": {
                    "messages": [AIMessage(content=f"Chart generated: {self._payload['summary']}")]
                }
            }

    agent = ProcureGuardAgent.__new__(ProcureGuardAgent)
    agent._runtime = runtime
    fake_app = _FakeGraphApp(viz_payload)
    agent._app = fake_app

    events = list(
        agent.stream_run(
            "now visualize it",
            chat_history=[
                {"role": "user", "content": "Show me all invoices from Vendor VND-008"},
                {
                    "role": "assistant",
                    "content": "Found VND-008 invoices INV-2026-008 and INV-2026-018.",
                },
            ],
        )
    )
    assert len(fake_app.seen_messages) == 4  # system + 2 prior + 1 new
    viz_events = [e for e in events if e["event"] == "visualization"]
    assert len(viz_events) == 1
    assert viz_events[0]["payload"]["__procureguard_viz__"] is True

    final_ev = [e for e in events if e["event"] == "final"][-1]
    res: AgentRunResult = final_ev["result"]
    assert len(res.visualizations) == 1
    assert res.visualizations[0]["viz_type"] == "bar"
    assert res.verification.passed is True


def test_margin_briefing_falls_back_to_grounded_facts_when_ollama_down(tmp_path: Path) -> None:
    from src.tools.margin_simulator import live_market_shock, simulate_margin_impact

    runtime = _make_runtime(tmp_path)
    runtime.settings.ollama_host = "http://127.0.0.1:9"
    fake_sync = {
        "mode": "live_yfinance",
        "materials": [
            {
                "sku": "RM-CU110",
                "material_name": "Copper Wire C110 (kg)",
                "previous_rate": 12.25,
                "live_rate": 12.25,
            },
        ],
    }
    move = live_market_shock(runtime.corpus, "VND-002", fake_sync)
    assert move is not None and move["sku"] == "RM-CU110"
    assert (
        move["pct_change"] == 27.6
    )  # vs fixed 9.60 baseline, not the already-synced previous_rate
    assert live_market_shock(runtime.corpus, "VND-001", fake_sync) is None

    sim = simulate_margin_impact(runtime.corpus, "VND-002", move["pct_change"], floor_pct=15.0)
    text, report, source = explain_margin_simulation(runtime, sim, market=move)
    assert source == "fallback"
    assert report.passed
    assert "VND-002" in text and "+27.60%" in text
    assert f"${sim['total_inventory_at_risk_usd']:,.2f}" in text
    for pid in sim["breached_product_ids"]:
        assert pid in text
