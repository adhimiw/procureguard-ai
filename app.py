from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from backend.procurement.db_bridge import (
    ensure_django_ready,
    import_corpus_to_db,
    load_corpus_from_db,
    save_anomalies_to_db,
)
from src.agent.graph import (
    AgentRunResult,
    ProcureGuardAgent,
    explain_graph_human,
    explain_margin_simulation,
)
from src.config import Settings
from src.data_factory import generate_dataset
from src.ingestion.entity_graph import SupplyChainGraph
from src.ingestion.parsers import load_corpus
from src.ingestion.vector_store import DocumentVectorStore
from src.synthetic_designer import DesignerRunConfig, commit_batch_to_django, preview_batch
from src.tools.audit_engine import run_discrepancy_audit
from src.tools.margin_simulator import (
    live_market_shock,
    simulate_margin_impact,
    sync_live_market_index,
)
from src.tools.notice_drafter import draft_vendor_notice, export_report_markdown, export_report_pdf
from src.tools.registry import ProcureGuardRuntime
from src.tools.sandbox import renew_vendor_iso_cert, update_vendor_contracted_rate
from src.tools.visualizer import build_plotly_chart_from_payload
from src.vault_sync import get_vault_history, sync_entities_to_vault
from src.visualize_graph import build_obsidian_3d_graph_html, export_network_graph_html
from src.watcher import simulate_incoming_invoice


@st.cache_resource
def get_runtime() -> ProcureGuardRuntime:
    settings = Settings()
    settings.ensure_dirs()
    ensure_django_ready()
    from backend.procurement.models import Vendor
    from backend.procurement.signals import register_live_runtime

    if Vendor.objects.count() == 0:
        if not settings.ground_truth_path.is_file():
            generate_dataset(settings, seed=42, offline_only=True)
        disk_corpus = load_corpus(settings)
        import_corpus_to_db(disk_corpus)

    corpus = load_corpus_from_db()
    graph = SupplyChainGraph()
    graph.build_from_corpus(corpus)
    vector_store = DocumentVectorStore(settings)
    vector_store.index_documents(corpus.documents, prune_stale=True)
    audit = run_discrepancy_audit(corpus, qc_threshold_pct=settings.qc_defect_threshold_pct)
    save_anomalies_to_db(audit)

    runtime = ProcureGuardRuntime(
        settings=settings,
        corpus=corpus,
        entity_graph=graph,
        vector_store=vector_store,
    )
    register_live_runtime(runtime)
    sync_entities_to_vault(
        settings,
        corpus,
        anomalies=audit,
        entity_graph=graph,
        reason="Initial Django DB startup sync",
    )
    return runtime


def _format_executive_markdown(audit: dict[str, object]) -> str:
    over = audit.get("overbilled_invoices", [])
    iso = audit.get("expired_certs", [])
    qc = audit.get("qc_failures", [])
    lines = [
        f"- **Audit Date:** {audit.get('audit_date')}",
        f"- **Total Financial Exposure:** ${float(str(audit.get('total_exposure_usd', 0))):,.2f} USD",
        f"- **Overbilled Invoices:** {len(over) if isinstance(over, list) else 0}",
        f"- **Expired ISO-9001 Vendors:** {len(iso) if isinstance(iso, list) else 0}",
        f"- **QC Defect Failures (>5%):** {len(qc) if isinstance(qc, list) else 0}",
        "",
        "## Overbilled Invoices",
    ]
    if isinstance(over, list):
        for item in over:
            lines.append(
                f"- `{item['invoice_id']}` ({item['vendor_id']}): billed `${item['billed_rate']:.2f}` "
                f"vs contracted `${item['contracted_rate']:.2f}` -> **${item['overcharge_usd']:,.2f}**"
            )
    return "\n".join(lines)


def _render_visualizations(
    visualizations: list[dict[str, Any]],
    runtime: ProcureGuardRuntime,
    *,
    key_prefix: str,
) -> None:
    audit_cache: dict[str, Any] | None = None
    for idx, viz in enumerate(visualizations):
        viz_type = str(viz.get("viz_type", "")).lower()
        if viz_type == "network_3d":
            if audit_cache is None:
                audit_cache = run_discrepancy_audit(runtime.corpus)
            html_3d = build_obsidian_3d_graph_html(
                runtime.entity_graph,
                anomalies=audit_cache,
                include_documents=bool(viz.get("include_documents", True)),
                highlight_entity=viz.get("target") or None,
                focus_only=bool(viz.get("focus_only", True)),
                height_px=480,
            )
            components.html(html_3d, height=500, scrolling=False)
        elif viz_type in {"bar", "line", "pie"}:
            fig = build_plotly_chart_from_payload(viz)
            st.plotly_chart(fig, use_container_width=True, key=f"{key_prefix}_plotly_{idx}")


def main() -> None:
    st.set_page_config(page_title="ProcureGuard AI", layout="wide")
    runtime = get_runtime()

    if "chat_history" not in st.session_state:
        st.session_state["chat_history"] = []
    if "live_alerts" not in st.session_state:
        st.session_state["live_alerts"] = []
    if "selected_model" not in st.session_state:
        st.session_state["selected_model"] = runtime.settings.default_chat_model
    if "graph_explanation" not in st.session_state:
        st.session_state["graph_explanation"] = ""
    if "sdg_preview" not in st.session_state:
        st.session_state["sdg_preview"] = None

    with st.sidebar:
        from backend.procurement.models import Invoice

        st.title("ProcureGuard AI")
        st.caption("Django ORM + Hybrid RAG + Obsidian Graph")
        model = st.selectbox(
            "Local Ollama Model",
            options=[runtime.settings.default_chat_model, runtime.settings.alt_chat_model],
            index=0,
        )
        st.session_state["selected_model"] = model

        st.metric("Django Invoices", Invoice.objects.count())
        st.metric("Indexed Docs", len(runtime.corpus.documents))
        st.metric("Vector Chunks", runtime.vector_store.count())
        st.metric("Graph Edges", len(runtime.entity_graph.edge_rows()))

        st.divider()
        if st.button("Sync & Version Obsidian Vault", use_container_width=True):
            audit_now = run_discrepancy_audit(runtime.corpus)
            count = sync_entities_to_vault(
                runtime.settings,
                runtime.corpus,
                anomalies=audit_now,
                entity_graph=runtime.entity_graph,
                reason="Manual sidebar sync",
            )
            st.success(f"Synced {count} notes + committed snapshot")
        history_rows = get_vault_history(runtime.settings, limit=5)
        if history_rows:
            with st.expander(f"Obsidian Vault History ({len(history_rows)})", expanded=False):
                for h in history_rows:
                    st.caption(f"`{h['commit']}` {h['date']} — {h['message']}")

    tab1, tab2, tab3, tab4, tab5 = st.tabs(
        [
            "1. Executive Audit Dashboard",
            "2. Agentic Copilot (Live Trace)",
            "3. What-If Simulator",
            "4. 3D Graph, Sandbox & Action Center",
            "5. Synthetic Data Studio & Django DB",
        ]
    )

    with tab1:
        st.header("Executive Risk Briefing")
        audit = run_discrepancy_audit(
            runtime.corpus,
            qc_threshold_pct=runtime.settings.qc_defect_threshold_pct,
        )
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Total Exposure (USD)", f"${audit['total_exposure_usd']:,.2f}")
        c2.metric("Overbilled Invoices", len(audit["overbilled_invoices"]))
        c3.metric("Expired ISO-9001 Certs", len(audit["expired_certs"]))
        c4.metric("QC Failures (>5%)", len(audit["qc_failures"]))

        st.subheader("Overbilled Invoices (Clause 4.1)")
        st.dataframe(
            pd.DataFrame(audit["overbilled_invoices"]), use_container_width=True, hide_index=True
        )

        col_a, col_b = st.columns(2)
        with col_a:
            st.subheader("Expired ISO-9001 Certs (Clause 6.2)")
            st.dataframe(
                pd.DataFrame(audit["expired_certs"]), use_container_width=True, hide_index=True
            )
        with col_b:
            st.subheader("QC Defect Breaches (>5.0%)")
            st.dataframe(
                pd.DataFrame(audit["qc_failures"]), use_container_width=True, hide_index=True
            )

        exp_col1, exp_col2 = st.columns(2)
        report_md = _format_executive_markdown(audit)
        if exp_col1.button("Export Executive Report (.md)", use_container_width=True):
            path = export_report_markdown(
                runtime.settings, "ProcureGuard Executive Audit", report_md, "executive_audit"
            )
            st.success(f"Saved `{path}`")
        if exp_col2.button("Export Executive Report (.pdf)", use_container_width=True):
            path = export_report_pdf(
                runtime.settings, "ProcureGuard Executive Audit", report_md, "executive_audit"
            )
            st.success(f"Saved `{path}`")

    with tab2:
        hdr_col, clear_col = st.columns([6, 1])
        hdr_col.header("Agentic Multi-Hop Copilot (Live LangGraph Streaming)")
        if clear_col.button("Clear Chat", use_container_width=True):
            st.session_state["chat_history"] = []
            st.rerun()

        for turn_idx, turn in enumerate(st.session_state["chat_history"]):
            with st.chat_message(turn["role"]):
                st.markdown(turn["content"])
                if turn["role"] == "assistant" and turn.get("visualizations"):
                    _render_visualizations(
                        turn["visualizations"],
                        runtime,
                        key_prefix=f"history_{turn_idx}",
                    )
                if turn.get("traces"):
                    with st.expander("Tool-Call Reasoning Trace", expanded=False):
                        st.json(turn["traces"])
                if turn.get("verification") is not None:
                    v = turn["verification"]
                    if v["passed"]:
                        st.caption(
                            f"Verification Gate: PASSED | Citations: {', '.join(v['cited_files']) or 'Tool-grounded'}"
                        )
                    else:
                        st.warning(
                            f"Verification Gate flagged: files={v['unverified_files']} amounts={v['unverified_amounts']}"
                        )

        prompt = st.chat_input(
            "Ask across Excel, Word MSAs, and PDFs (e.g., Audit INV-2026-008)..."
        )
        if prompt:
            prior_history = list(st.session_state["chat_history"])
            st.session_state["chat_history"].append({"role": "user", "content": prompt})
            with st.chat_message("user"):
                st.markdown(prompt)
            with st.chat_message("assistant"):
                final_res: AgentRunResult | None = None
                with st.status("Streaming live LangGraph tool calls...", expanded=True) as status:
                    agent = ProcureGuardAgent(
                        runtime, model_name=str(st.session_state["selected_model"])
                    )
                    for ev in agent.stream_run(prompt, chat_history=prior_history):
                        if ev["event"] == "tool_call":
                            st.write(
                                f"Step `{ev['elapsed_ms']} ms` — Calling **`{ev['tool']}`** with `{ev['args']}`"
                            )
                        elif ev["event"] == "tool_result":
                            st.caption(
                                f"Returned from `{ev['tool']}` ({ev['elapsed_ms']} ms): `{ev['output_preview'][:160]}`"
                            )
                        elif ev["event"] == "visualization":
                            payload = ev.get("payload", {})
                            st.caption(
                                f"Prepared inline visualization (`{payload.get('viz_type', 'chart')}`)"
                            )
                        elif ev["event"] == "final":
                            final_res = ev["result"]
                    if final_res is not None:
                        status.update(
                            label=f"Completed ({len(final_res.traces)} live tool call(s))",
                            state="complete",
                        )

                if final_res is not None:
                    st.markdown(final_res.answer)
                    if final_res.visualizations:
                        _render_visualizations(
                            final_res.visualizations,
                            runtime,
                            key_prefix=f"stream_{len(st.session_state['chat_history'])}",
                        )
                    ver_dict = {
                        "passed": final_res.verification.passed,
                        "cited_files": final_res.verification.cited_files,
                        "unverified_files": final_res.verification.unverified_files,
                        "unverified_amounts": final_res.verification.unverified_amounts,
                    }
                    st.session_state["chat_history"].append(
                        {
                            "role": "assistant",
                            "content": final_res.answer,
                            "visualizations": final_res.visualizations,
                            "traces": final_res.traces,
                            "verification": ver_dict,
                        }
                    )
                    st.rerun()

    with tab3:
        st.header("What-If Commodity & Margin Simulator")
        if st.button("Sync Live Market Index (yfinance)", type="secondary"):
            with st.spinner("Fetching ALI=F (Aluminum) and HG=F (Copper) futures..."):
                st.session_state["market_sync"] = sync_live_market_index(
                    runtime.settings, runtime.corpus, offline_only=False
                )
        market_sync = st.session_state.get("market_sync")
        if market_sync:
            st.info(f"Market sync mode: `{market_sync['mode']}`")
            st.dataframe(
                pd.DataFrame(market_sync["materials"]), use_container_width=True, hide_index=True
            )

        targets = sorted(
            runtime.corpus.vendors_df["vendor_id"].astype(str).tolist()
            + runtime.corpus.materials_df["sku"].astype(str).tolist()
        )
        s1, s2, s3 = st.columns(3)
        chosen_target = s1.selectbox(
            "Vendor or Raw Material SKU",
            options=targets,
            index=targets.index("VND-001") if "VND-001" in targets else 0,
        )
        market_move = (
            live_market_shock(runtime.corpus, chosen_target, market_sync) if market_sync else None
        )
        use_live = bool(market_move) and st.toggle(
            f"Use live market move as price shock: {market_move['sku']} "
            f"{market_move['pct_change']:+.2f}% (assumes full pass-through to contract rate)"
            if market_move
            else "",
            value=True,
        )
        pct_shock = s2.slider(
            "Price Shock (%)",
            min_value=-20.0,
            max_value=50.0,
            value=12.0,
            step=1.0,
            disabled=use_live,
        )
        if use_live and market_move:
            pct_shock = float(market_move["pct_change"])
            s2.caption(f"Using live shock `{pct_shock:+.2f}%`")
        floor_pct = s3.slider(
            "Target Margin Floor (%)", min_value=5.0, max_value=35.0, value=15.0, step=1.0
        )

        sim = simulate_margin_impact(runtime.corpus, chosen_target, pct_shock, floor_pct=floor_pct)
        m1, m2, m3 = st.columns(3)
        m1.metric("Affected SKUs", sim["total_products_analyzed"])
        m2.metric("Breaching Margin Floor", sim["breached_count"])
        m3.metric("Inventory Value at Risk", f"${sim['total_inventory_at_risk_usd']:,.2f}")

        if sim["meeting_note_warnings"]:
            for warn in sim["meeting_note_warnings"]:
                st.warning(f"Meeting Note Risk ({warn['source_file']}): {warn['excerpt']}")

        if st.button("Agentic Briefing (Ollama)", type="primary", use_container_width=True):
            model_used = str(st.session_state["selected_model"])
            with st.status(f"Ollama `{model_used}` reading simulation facts...", expanded=True) as brief_status:
                st.write(
                    f"Tool: **`simulate_margin_impact`** `{chosen_target}` `{pct_shock:+.0f}%` "
                    f"floor `{floor_pct:.0f}%` -> {sim['breached_count']} breach(es)"
                )
                text, report, source = explain_margin_simulation(
                    runtime, sim, model_name=model_used, market=market_move
                )
                st.write("Verification Gate: checking every $ figure against tool output")
                brief_status.update(label=f"Briefing ready ({source})", state="complete")
            st.session_state["margin_briefing"] = (text, report.passed, source)

        if st.session_state.get("margin_briefing"):
            text, passed, source = st.session_state["margin_briefing"]
            st.info(text)
            st.caption(
                f"Source: {'Ollama' if source == 'ollama' else 'Deterministic fallback'} | "
                f"Verification Gate: {'PASSED' if passed else 'FLAGGED'}"
            )

        prod_df = pd.DataFrame(sim["products"])
        if not prod_df.empty:
            chart_df = prod_df.set_index("product_id")[
                ["baseline_margin_pct", "post_shock_margin_pct"]
            ]
            st.bar_chart(chart_df)
            st.dataframe(prod_df, use_container_width=True, hide_index=True)

    with tab4:
        st.header("3D Knowledge Graph, Live Data Sandbox & Action Center")
        audit_for_graph = run_discrepancy_audit(runtime.corpus)

        g1, g2, g3 = st.columns([2, 1, 1])
        entity_pick = g1.text_input("Highlight / Resolve Entity ID", value="INV-2026-008")
        show_docs = g2.checkbox("Show Source Doc Nodes", value=False)
        if g3.button("Explain Graph Like a Human", type="primary", use_container_width=True):
            with st.spinner("Reading 3D graph & anomalies..."):
                st.session_state["graph_explanation"] = explain_graph_human(
                    runtime,
                    audit_for_graph,
                    model_name=str(st.session_state["selected_model"]),
                )

        if st.session_state["graph_explanation"]:
            st.info(st.session_state["graph_explanation"])

        obsidian_html = build_obsidian_3d_graph_html(
            runtime.entity_graph,
            anomalies=audit_for_graph,
            include_documents=show_docs,
            highlight_entity=entity_pick.strip() or None,
            height_px=680,
        )
        components.html(obsidian_html, height=700, scrolling=False)

        if st.button("Export Standalone 3D Graph (.html)"):
            out_html = export_network_graph_html(
                runtime.settings,
                runtime.entity_graph,
                anomalies=audit_for_graph,
                include_documents=True,
                highlight_entity=entity_pick.strip() or None,
            )
            st.success(f"Exported `{out_html}`")

        st.divider()
        st.subheader(
            "Live Data Manipulation Sandbox (Saves to Django DB -> Auto-Syncs Graph & Obsidian)"
        )
        sb1, sb2 = st.columns(2)
        with sb1:
            vendor_ids = sorted(runtime.corpus.vendors_df["vendor_id"].astype(str).tolist())
            edit_vid = st.selectbox(
                "Select Vendor to Edit Rate", options=vendor_ids, key="sb_rate_vid"
            )
            cur_rate = float(
                runtime.corpus.vendors_df.loc[
                    runtime.corpus.vendors_df["vendor_id"] == edit_vid, "contracted_rate"
                ].iloc[0]
            )
            new_rate = st.number_input(
                "New Contracted Rate ($)", min_value=0.10, value=cur_rate, step=0.25
            )
            if st.button("Apply Rate Change & Auto-Sync", use_container_width=True):
                res = update_vendor_contracted_rate(runtime, edit_vid, new_rate)
                st.success(
                    f"Updated {res['vendor_id']} -> `${res['new_rate']:.2f}` | New exposure: `${res['new_exposure_usd']:,.2f}`"
                )
                st.rerun()

        with sb2:
            exp_vendors = [str(x["vendor_id"]) for x in audit_for_graph["expired_certs"]]
            renew_options = exp_vendors or vendor_ids
            renew_vid = st.selectbox(
                "Renew Vendor ISO-9001 Cert", options=renew_options, key="sb_iso_vid"
            )
            if st.button("Renew ISO Cert (+365d) & Auto-Sync", use_container_width=True):
                res = renew_vendor_iso_cert(runtime, renew_vid)
                st.success(
                    f"Renewed {res['vendor_id']} until `{res['new_expiry']}` — red anomaly cleared!"
                )
                st.rerun()

        st.divider()
        f1, f2 = st.columns(2)
        with f1:
            st.subheader("Simulate Incoming Invoice (Watchdog Demo)")
            overbill_flag = st.checkbox("Inject 8-18% Overbilling Anomaly", value=True)
            if st.button("Simulate Incoming Invoice", type="primary", use_container_width=True):
                alert = simulate_incoming_invoice(runtime, overbill=overbill_flag)
                st.session_state["live_alerts"].insert(0, alert)
                st.rerun()

            for alert in st.session_state["live_alerts"][:5]:
                if alert["has_anomaly"]:
                    st.error(
                        f"ALERT `{alert['invoice_id']}` ({alert['vendor_id']}) indexed in {alert['ingest_seconds']}s"
                    )
                    if alert["draft_notice"]:
                        st.text_area(
                            f"Pre-Drafted Dispute ({alert['invoice_id']})",
                            value=alert["draft_notice"]["body"],
                            height=180,
                            key=f"alert_draft_{alert['invoice_id']}",
                        )
                else:
                    st.success(
                        f"CLEAN `{alert['invoice_id']}` ({alert['vendor_id']}) verified in {alert['ingest_seconds']}s"
                    )

        with f2:
            st.subheader("Draft Formal Vendor Notice")
            notice_options: list[tuple[str, str, str]] = []
            for item in audit_for_graph["overbilled_invoices"]:
                notice_options.append(
                    (
                        f"{item['invoice_id']} ({item['vendor_id']}) - Overbilling",
                        str(item["vendor_id"]),
                        f"overbilling|{item['invoice_id']}",
                    )
                )
            for item in audit_for_graph["expired_certs"]:
                notice_options.append(
                    (
                        f"{item['vendor_id']} - Expired ISO-9001",
                        str(item["vendor_id"]),
                        "expired_iso|",
                    )
                )
            for item in audit_for_graph["qc_failures"]:
                notice_options.append(
                    (f"{item['vendor_id']} - QC Failure", str(item["vendor_id"]), "quality_breach|")
                )

            if notice_options:
                labels = [x[0] for x in notice_options]
                pick_idx = st.selectbox(
                    "Select Detected Anomaly",
                    options=range(len(labels)),
                    format_func=lambda i: labels[i],
                )
                _, vid, spec = notice_options[pick_idx]
                vtype, inv_ref = spec.split("|", 1)
                draft = draft_vendor_notice(
                    runtime.corpus,
                    vid,
                    vtype,
                    invoice_id=inv_ref or None,
                    audit_result=audit_for_graph,
                )
                edited = st.text_area(
                    "Citation-Backed Notice Preview", value=draft["body"], height=260
                )
                b1, b2 = st.columns(2)
                if b1.button("Save Notice (.md)", use_container_width=True):
                    p = export_report_markdown(
                        runtime.settings, draft["subject"], edited, f"notice_{vid}_{vtype}"
                    )
                    st.success(f"Exported `{p}`")
                if b2.button("Save Notice (.pdf)", use_container_width=True):
                    p = export_report_pdf(
                        runtime.settings, draft["subject"], edited, f"notice_{vid}_{vtype}"
                    )
                    st.success(f"Exported `{p}`")

        st.json(runtime.entity_graph.resolve_entity(entity_pick))

    with tab5:
        st.header("Synthetic Data Studio & Django SQLite Database")
        st.caption(
            "NeMo Data Designer Samplers + Local Ollama LLM Text + Quality Gates -> Django Auto-Sync"
        )

        sd1, sd2, sd3, sd4 = st.columns(4)
        num_inv = sd1.slider("Synthetic Invoices", min_value=1, max_value=25, value=5)
        over_pct = sd2.slider(
            "Overbill Anomaly Rate (%)", min_value=0, max_value=100, value=40, step=10
        )
        use_llm = sd3.checkbox("Use Local Ollama LLM Text", value=False)
        seed_val = int(sd4.number_input("Seed", min_value=1, max_value=99999, value=101))

        if st.button("Preview & Run Quality Gates", use_container_width=True):
            cfg = DesignerRunConfig(
                num_invoices=num_inv,
                overbill_rate=over_pct / 100.0,
                use_llm_text=use_llm,
                model_name=str(st.session_state["selected_model"]),
                seed=seed_val,
            )
            st.session_state["sdg_preview"] = preview_batch(runtime, cfg)

        batch = st.session_state.get("sdg_preview")
        if batch is not None:
            rep = batch.quality_report
            q1, q2, q3, q4 = st.columns(4)
            q1.metric("Drafted", rep.total_drafted)
            q2.metric("Passed Gates", rep.passed_count)
            q3.metric(
                "Dropped (Math/PII/Dedup)", rep.dropped_math + rep.dropped_pii + rep.dropped_dedup
            )
            q4.metric("Overbilled in Batch", rep.coverage_by_anomaly_type.get("overbilled", 0))

            st.dataframe(
                pd.DataFrame([r.model_dump() for r in batch.records]),
                use_container_width=True,
                hide_index=True,
            )
            if st.button(
                "Commit Batch to Django DB (Auto-Sync RAG & 1:1 Obsidian)",
                type="primary",
                use_container_width=True,
            ):
                res = commit_batch_to_django(runtime, batch)
                st.session_state["sdg_preview"] = None
                st.success(
                    f"Committed {res['inserted_invoices']} invoices to Django SQLite, "
                    f"exported `{res['jsonl_export']}`, synced RAG + 1:1 Obsidian Vault! "
                    f"(Total exposure: `${res['total_exposure_usd']:,.2f}`)"
                )
                st.rerun()

        st.divider()
        st.subheader("Live Django ORM Inspector")
        st.caption(
            r"Run Django Admin anytime: `.\.venv\Scripts\python.exe manage.py runserver` -> `http://127.0.0.1:8000/admin`"
        )
        from backend.procurement.models import (
            AuditAnomaly,
            ComplianceCert,
            DocumentRecord,
            FinishedGood,
            Invoice,
            QCReport,
            RawMaterial,
            Vendor,
        )

        table_choice = st.selectbox(
            "Inspect Django Table",
            options=[
                "Vendor",
                "RawMaterial",
                "FinishedGood",
                "Invoice",
                "ComplianceCert",
                "QCReport",
                "AuditAnomaly",
                "DocumentRecord",
            ],
        )
        model_map = {
            "Vendor": Vendor,
            "RawMaterial": RawMaterial,
            "FinishedGood": FinishedGood,
            "Invoice": Invoice,
            "ComplianceCert": ComplianceCert,
            "QCReport": QCReport,
            "AuditAnomaly": AuditAnomaly,
            "DocumentRecord": DocumentRecord,
        }
        qs = list(model_map[table_choice].objects.values()[:50])
        st.dataframe(pd.DataFrame(qs), use_container_width=True, hide_index=True)


if __name__ == "__main__":
    main()
