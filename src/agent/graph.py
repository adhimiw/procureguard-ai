from __future__ import annotations

import json
import re
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Annotated, Any, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_ollama import ChatOllama
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode

from src.tools.registry import ProcureGuardRuntime, build_langchain_tools
from src.tools.visualizer import build_visualization_payload

MAX_HISTORY_MESSAGES = 8
_MAX_ASSISTANT_CONTENT_CHARS = 1000
_MAX_TRACE_PREVIEW_CHARS = 300

SYSTEM_PROMPT = (
    "You are ProcureGuard AI, a local-first supply chain and procurement audit agent. "
    "NEVER guess financial math, dates, or legal clauses. Always call the deterministic tools first: "
    "resolve_vendor_graph, query_excel_data, search_documents, run_discrepancy_audit_tool, "
    "simulate_margin_impact_tool, draft_vendor_notice_tool, visualize_data_tool. "
    "Use the conversation history to resolve follow-up references like 'it', 'them', 'that vendor', "
    "or 'those invoices' without asking the user to repeat previously retrieved data. "
    "On EVERY turn where the user asks to graph, plot, chart, visualize, or show a 3D network graph, "
    "you MUST call visualize_data_tool (never output fake markdown image links like ![...](...); "
    "the UI only renders charts returned by visualize_data_tool). "
    "Pass the entity ID (e.g., target='VND-008') in target and the dataset (e.g., table_name='invoices') "
    "in table_name; use viz_type='bar' (or 'line'/'pie') for numeric charts and viz_type='network_3d' "
    "for 3D network/entity relationship graphs. "
    "Cite exact filenames (e.g., INV-2026-008_VND-008.pdf, MSA_VND-008.docx, inventory_and_bom_margins.xlsx) "
    "and exact USD/percentage figures returned by the tools."
)

_FILENAME_RE = re.compile(r"\b[\w-]+\.(?:pdf|docx|xlsx)\b", re.I)
_DOLLAR_RE = re.compile(r"\$([\d,]+(?:\.\d{1,2})?)")
_GROUNDED_NUMBER_RE = re.compile(r"\b\d{1,3}(?:,\d{3})+(?:\.\d+)?\b|\b\d+(?:\.\d+)?\b")
_FAKE_MD_IMG_RE = re.compile(r"!\[[^\]]*\]\([^)]+\)\s*")
_VIZ_3D_INTENT_RE = re.compile(
    r"\b(?:3d|network\s*graph|entity\s*graph|knowledge\s*graph|relationship\s*graph)\b", re.I
)
_VIZ_CHART_INTENT_RE = re.compile(
    r"\b(?:visuali[sz]e|visualzie|chart|plot|graph|bar\s*chart|line\s*chart|pie\s*chart)\b", re.I
)
_ENTITY_HINT_RE = re.compile(r"\b(VND-\d{3}|RM-[A-Z0-9]+|INV-\d{4}-\d{3,4}|FG-\d+)\b", re.I)
_TABLE_HINT_RE = re.compile(r"\b(invoices|vendors|materials|bom|margins|qc|audit)\b", re.I)


class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]


@dataclass
class VerificationReport:
    passed: bool
    cited_files: list[str] = field(default_factory=list)
    unverified_files: list[str] = field(default_factory=list)
    unverified_amounts: list[str] = field(default_factory=list)


@dataclass
class AgentRunResult:
    answer: str
    traces: list[dict[str, Any]]
    verification: VerificationReport
    visualizations: list[dict[str, Any]] = field(default_factory=list)


def _extract_numeric_values(text: str) -> list[float]:
    values: list[float] = []
    for match in _GROUNDED_NUMBER_RE.findall(text):
        try:
            values.append(float(match.replace(",", "")))
        except ValueError:
            continue
    return values


def verify_response_against_tools(
    answer: str,
    tool_outputs: list[str],
    prior_context: str = "",
) -> VerificationReport:
    grounding_parts = list(tool_outputs)
    if prior_context:
        grounding_parts.append(prior_context)
    joined = "\n".join(grounding_parts)

    cited = sorted(set(_FILENAME_RE.findall(answer)))
    joined_lower = joined.lower()
    unverified_files = [f for f in cited if f.lower() not in joined_lower]

    grounded_numbers = _extract_numeric_values(joined)
    unverified_amounts: list[str] = []
    for raw_amt in set(_DOLLAR_RE.findall(answer)):
        try:
            target_val = float(raw_amt.replace(",", ""))
        except ValueError:
            unverified_amounts.append(f"${raw_amt}")
            continue
        if not any(abs(target_val - g) <= 0.01 for g in grounded_numbers):
            unverified_amounts.append(f"${raw_amt}")

    passed = not unverified_files and not unverified_amounts
    return VerificationReport(
        passed=passed,
        cited_files=cited,
        unverified_files=sorted(unverified_files),
        unverified_amounts=sorted(unverified_amounts),
    )


def _summarize_traces_for_memory(traces: list[dict[str, Any]]) -> str:
    snippets: list[str] = []
    for trace in traces[:3]:
        tool_name = str(trace.get("tool", "")).strip()
        args = trace.get("args")
        preview = str(trace.get("output_preview", "")).strip()
        parts: list[str] = []
        if tool_name:
            parts.append(tool_name)
        if isinstance(args, dict) and args:
            arg_str = ", ".join(f"{k}={v}" for k, v in args.items() if v not in ("", None))
            if arg_str:
                parts.append(f"({arg_str})")
        if preview:
            compact_preview = " ".join(preview.split())[:_MAX_TRACE_PREVIEW_CHARS]
            parts.append(f"-> {compact_preview}")
        if parts:
            snippets.append(" ".join(parts))
    return " | ".join(snippets)


def build_chat_messages(
    user_query: str,
    chat_history: list[dict[str, Any]] | None = None,
    *,
    max_messages: int = MAX_HISTORY_MESSAGES,
) -> tuple[list[BaseMessage], str]:
    """Build bounded LangGraph message list and prior-turn grounding text from chat_history."""
    history = list(chat_history or [])
    if (
        history
        and str(history[-1].get("role", "")).strip().lower() == "user"
        and str(history[-1].get("content", "")).strip() == user_query.strip()
    ):
        history = history[:-1]

    window = history[-max_messages:] if max_messages > 0 else []
    messages: list[BaseMessage] = [SystemMessage(content=SYSTEM_PROMPT)]
    prior_context_parts: list[str] = []

    for item in window:
        role = str(item.get("role", "")).strip().lower()
        content = str(item.get("content", "")).strip()
        traces_raw = item.get("traces")
        traces: list[dict[str, Any]] = traces_raw if isinstance(traces_raw, list) else []

        if role == "user":
            if content:
                messages.append(HumanMessage(content=content))
                prior_context_parts.append(content)
        elif role == "assistant":
            if not content and not traces:
                continue
            if content:
                prior_context_parts.append(content)
            for tr in traces:
                if isinstance(tr, dict):
                    preview = str(tr.get("output_preview", "")).strip()
                    if preview:
                        prior_context_parts.append(preview)
                    args = tr.get("args")
                    if isinstance(args, dict) and args:
                        prior_context_parts.append(json.dumps(args))

            concise = _FAKE_MD_IMG_RE.sub("", content).strip()
            if len(concise) > _MAX_ASSISTANT_CONTENT_CHARS:
                concise = concise[:_MAX_ASSISTANT_CONTENT_CHARS].rstrip() + "..."
            trace_summary = _summarize_traces_for_memory(
                [tr for tr in traces if isinstance(tr, dict)]
            )
            if trace_summary:
                ai_text = (
                    f"{concise}\n(Tool memory: {trace_summary})"
                    if concise
                    else f"(Tool memory: {trace_summary})"
                )
            else:
                ai_text = concise
            messages.append(AIMessage(content=ai_text))

    messages.append(HumanMessage(content=user_query))
    return messages, "\n".join(prior_context_parts)


def _infer_fallback_visualization_args(
    user_query: str,
    chat_history: list[dict[str, Any]] | None,
) -> tuple[str, str, str] | None:
    """Infer (viz_type, target, table_name) when user explicitly requested a visual but LLM skipped the tool."""
    if _VIZ_3D_INTENT_RE.search(user_query):
        viz_type = "network_3d"
    elif _VIZ_CHART_INTENT_RE.search(user_query):
        lower_q = user_query.lower()
        if "pie" in lower_q or "donut" in lower_q:
            viz_type = "pie"
        elif "line" in lower_q or "trend" in lower_q:
            viz_type = "line"
        else:
            viz_type = "bar"
    else:
        return None

    search_texts: list[str] = [user_query]
    for item in reversed(list(chat_history or [])[-MAX_HISTORY_MESSAGES:]):
        search_texts.append(str(item.get("content", "")))
        traces = item.get("traces")
        if isinstance(traces, list):
            for tr in reversed(traces):
                if isinstance(tr, dict):
                    search_texts.append(json.dumps(tr.get("args", {})))
                    search_texts.append(str(tr.get("output_preview", "")))

    target = ""
    for text in search_texts:
        vnd_match = re.search(r"\b(VND-\d{3})\b", text, re.I)
        if vnd_match:
            target = vnd_match.group(1).upper()
            break
        ent_match = _ENTITY_HINT_RE.search(text)
        if ent_match:
            target = ent_match.group(1).upper()
            break

    table_name = ""
    if viz_type != "network_3d":
        for text in search_texts:
            tbl_match = _TABLE_HINT_RE.search(text)
            if tbl_match:
                table_name = tbl_match.group(1).lower()
                break

    return viz_type, target, table_name


def explain_graph_human(
    runtime: ProcureGuardRuntime,
    audit: dict[str, Any],
    *,
    model_name: str | None = None,
) -> str:
    edges_count = len(runtime.entity_graph.edge_rows())
    nodes_count = len(runtime.entity_graph.graph.nodes)
    over_ids = [
        f"{x['invoice_id']} (${x['overcharge_usd']:,.2f})" for x in audit["overbilled_invoices"]
    ]
    exp_ids = [str(x["vendor_id"]) for x in audit["expired_certs"]]
    qc_ids = [f"{x['vendor_id']} ({x['defect_rate_pct']}%)" for x in audit["qc_failures"]]

    facts = (
        f"Graph size: {nodes_count} nodes, {edges_count} links.\n"
        f"Total financial exposure: ${audit['total_exposure_usd']:,.2f} USD.\n"
        f"Overbilled invoices ({len(over_ids)}): {', '.join(over_ids) or 'None'}.\n"
        f"Expired ISO-9001 vendors ({len(exp_ids)}): {', '.join(exp_ids) or 'None'}.\n"
        f"Quality failures >5% ({len(qc_ids)}): {', '.join(qc_ids) or 'None'}."
    )
    try:
        llm = ChatOllama(
            model=model_name or runtime.settings.default_chat_model,
            base_url=runtime.settings.ollama_host,
            temperature=0.2,
        )
        msg = llm.invoke(
            [
                SystemMessage(
                    content=(
                        "Explain this supply-chain knowledge graph to a busy procurement manager in plain, "
                        "friendly human English (5 short bullet points max). Stick strictly to the numbers given."
                    )
                ),
                HumanMessage(content=facts),
            ]
        )
        return str(msg.content).strip()
    except Exception:
        return (
            f"Your 3D graph links **{nodes_count} items** across **{edges_count} connections**.\n\n"
            f"- **Total money at risk:** `${audit['total_exposure_usd']:,.2f}`\n"
            f"- **Red overbilled invoices:** {', '.join(over_ids) or 'None'}\n"
            f"- **Red expired ISO vendors:** {', '.join(exp_ids) or 'None'}\n"
            f"- **Red quality failures (>5%):** {', '.join(qc_ids) or 'None'}\n"
            "- **What to do first:** Open Tab 4 to draft dispute emails for the red nodes or renew expired certs in the Sandbox."
        )


def _margin_facts(
    sim: dict[str, Any], market: dict[str, Any] | None = None
) -> tuple[str, str]:
    breached = [p for p in sim["products"] if p["breached_floor"]]
    worst = sim["products"][0] if sim["products"] else None
    lines = [
        f"Target: {sim['target']} | Price shock: {sim['pct_change']:+.1f}% | Margin floor: {sim['margin_floor_pct']:.1f}%",
        f"Products analyzed: {sim['total_products_analyzed']} | Breaching floor: {sim['breached_count']}",
        f"Inventory value at risk: ${sim['total_inventory_at_risk_usd']:,.2f}",
    ]
    if market:
        lines.insert(
            0,
            f"Live market data ({market['mode']}): {market['sku']} {market['material_name']} "
            f"${market['baseline_rate']:,.2f} -> ${market['live_rate']:,.2f} ({market['pct_change']:+.2f}%)",
        )
    for p in breached:
        lines.append(
            f"BREACH {p['product_id']} ({p['product_name']}): margin {p['baseline_margin_pct']:.2f}% -> "
            f"{p['post_shock_margin_pct']:.2f}%, unit cost ${p['baseline_unit_cost']:,.2f} -> "
            f"${p['post_shock_unit_cost']:,.2f}, at risk ${p['inventory_value_at_risk_usd']:,.2f}"
        )
    if worst:
        lines.append(
            f"Largest erosion: {worst['product_id']} (-{worst['margin_erosion_pp']:.2f} pp)"
        )
    for w in sim["meeting_note_warnings"]:
        lines.append(f"Meeting note warning ({w['source_file']}): {' '.join(w['excerpt'].split())[:300]}")
    facts = "\n".join(lines)

    fallback = [
        f"- **Scenario:** `{sim['target']}` at `{sim['pct_change']:+.1f}%` vs `{sim['margin_floor_pct']:.1f}%` floor.",
        f"- **Breaches:** {sim['breached_count']} of {sim['total_products_analyzed']} products "
        f"({', '.join(p['product_id'] for p in breached) or 'none'}).",
        f"- **Inventory at risk:** `${sim['total_inventory_at_risk_usd']:,.2f}`.",
    ]
    if market:
        fallback.insert(
            0,
            f"- **Live market:** `{market['sku']}` ${market['baseline_rate']:,.2f} -> "
            f"${market['live_rate']:,.2f} ({market['pct_change']:+.2f}%, {market['mode']}).",
        )
    if worst:
        fallback.append(
            f"- **Worst hit:** `{worst['product_id']}` drops {worst['baseline_margin_pct']:.2f}% -> "
            f"{worst['post_shock_margin_pct']:.2f}%."
        )
    if sim["meeting_note_warnings"]:
        fallback.append(
            f"- **Supplier signal:** warning in `{sim['meeting_note_warnings'][0]['source_file']}`."
        )
    fallback.append(
        "- **Action:** Push back citing the MSA escalation cap (Tab 4) or reprice breached products."
        if breached
        else "- **Action:** No margin breach; monitor the supplier."
    )
    return facts, "\n".join(fallback)


def explain_margin_simulation(
    runtime: ProcureGuardRuntime,
    sim: dict[str, Any],
    *,
    model_name: str | None = None,
    market: dict[str, Any] | None = None,
) -> tuple[str, VerificationReport, str]:
    facts, fallback = _margin_facts(sim, market)
    try:
        llm = ChatOllama(
            model=model_name or runtime.settings.default_chat_model,
            base_url=runtime.settings.ollama_host,
            temperature=0.1,
        )
        msg = llm.invoke(
            [
                SystemMessage(
                    content=(
                        "You are a procurement risk analyst. Using ONLY the facts given, answer directly in "
                        "max 5 short bullet points: verdict first, then the live market move if given, "
                        "breached products with exact numbers, "
                        "money at risk, supplier warning if any, and one recommended action. "
                        "Never invent or recompute numbers; copy them exactly as written."
                    )
                ),
                HumanMessage(content=facts),
            ]
        )
        answer = str(msg.content).strip()
        report = verify_response_against_tools(answer, [facts])
        if answer and report.passed:
            return answer, report, "ollama"
    except Exception:
        pass
    # Stage safety: if Ollama is down or cites an ungrounded number, show the deterministic facts.
    return fallback, verify_response_against_tools(fallback, [facts]), "fallback"


class ProcureGuardAgent:
    def __init__(self, runtime: ProcureGuardRuntime, *, model_name: str | None = None) -> None:
        self._runtime = runtime
        self._model_name = model_name or runtime.settings.default_chat_model
        self._tools = build_langchain_tools(runtime)
        self._llm = ChatOllama(
            model=self._model_name,
            base_url=runtime.settings.ollama_host,
            temperature=runtime.settings.temperature,
        ).bind_tools(self._tools)
        self._app = self._build_graph()

    def _build_graph(self) -> Any:
        tool_node = ToolNode(self._tools, handle_tool_errors=True)

        def call_model(state: AgentState) -> dict[str, list[BaseMessage]]:
            messages = state["messages"]
            last_err: Exception | None = None
            for _ in range(2):
                try:
                    response = self._llm.invoke(messages)
                    return {"messages": [response]}
                except Exception as exc:
                    last_err = exc
            return {
                "messages": [
                    AIMessage(
                        content=f"Local model tool-call error after retry: {last_err}. Check Ollama status."
                    )
                ]
            }

        def should_continue(state: AgentState) -> str:
            last = state["messages"][-1]
            if isinstance(last, AIMessage) and getattr(last, "tool_calls", None):
                return "tools"
            return END

        builder: Any = StateGraph(AgentState)
        builder.add_node("agent", call_model)
        builder.add_node("tools", tool_node)
        builder.add_edge(START, "agent")
        builder.add_conditional_edges("agent", should_continue, {"tools": "tools", END: END})
        builder.add_edge("tools", "agent")
        return builder.compile()

    def stream_run(
        self,
        user_query: str,
        chat_history: list[dict[str, Any]] | None = None,
    ) -> Iterator[dict[str, Any]]:
        messages, prior_context = build_chat_messages(user_query, chat_history)
        initial: AgentState = {"messages": messages}
        traces: list[dict[str, Any]] = []
        tool_outputs: list[str] = []
        visualizations: list[dict[str, Any]] = []
        final_answer = ""
        start = time.perf_counter()

        for update in self._app.stream(
            initial,
            stream_mode="updates",
            config={"recursion_limit": self._runtime.settings.recursion_limit * 2},
        ):
            elapsed_ms = round((time.perf_counter() - start) * 1000.0, 1)
            for node_name, payload in update.items():
                msgs = payload.get("messages", [])
                for msg in msgs:
                    if isinstance(msg, AIMessage) and getattr(msg, "tool_calls", None):
                        for call in msg.tool_calls:
                            entry = {
                                "tool": call["name"],
                                "args": call.get("args", {}),
                                "elapsed_ms": elapsed_ms,
                            }
                            traces.append(entry)
                            yield {"event": "tool_call", "node": node_name, **entry}
                    elif isinstance(msg, ToolMessage):
                        content = str(msg.content)
                        tool_outputs.append(content)
                        if traces:
                            traces[-1]["output_preview"] = content[:350]
                        yield {
                            "event": "tool_result",
                            "node": node_name,
                            "tool": getattr(msg, "name", "tool"),
                            "output_preview": content[:350],
                            "elapsed_ms": elapsed_ms,
                        }
                        try:
                            parsed = json.loads(content)
                        except (ValueError, TypeError):
                            parsed = None
                        if isinstance(parsed, dict) and parsed.get("__procureguard_viz__") is True:
                            visualizations.append(parsed)
                            yield {"event": "visualization", "payload": parsed}
                    elif isinstance(msg, AIMessage):
                        final_answer = str(msg.content)

        if not visualizations:
            fallback_args = _infer_fallback_visualization_args(user_query, chat_history)
            if fallback_args is not None:
                fb_viz_type, fb_target, fb_table = fallback_args
                elapsed_ms = round((time.perf_counter() - start) * 1000.0, 1)
                fb_args_dict = {
                    "viz_type": fb_viz_type,
                    "target": fb_target,
                    "table_name": fb_table,
                }
                entry = {
                    "tool": "visualize_data_tool",
                    "args": fb_args_dict,
                    "elapsed_ms": elapsed_ms,
                }
                traces.append(entry)
                yield {"event": "tool_call", "node": "auto_viz", **entry}

                fb_payload = build_visualization_payload(
                    self._runtime,
                    viz_type=fb_viz_type,
                    target=fb_target,
                    table_name=fb_table,
                )
                fb_json = json.dumps(fb_payload)
                tool_outputs.append(fb_json)
                traces[-1]["output_preview"] = fb_json[:350]
                yield {
                    "event": "tool_result",
                    "node": "auto_viz",
                    "tool": "visualize_data_tool",
                    "output_preview": fb_json[:350],
                    "elapsed_ms": elapsed_ms,
                }
                visualizations.append(fb_payload)
                yield {"event": "visualization", "payload": fb_payload}
                if not final_answer.strip() or _FAKE_MD_IMG_RE.search(final_answer):
                    final_answer = str(fb_payload.get("summary") or final_answer)

        final_answer = _FAKE_MD_IMG_RE.sub("", final_answer).strip()

        verification = verify_response_against_tools(
            final_answer,
            tool_outputs,
            prior_context=prior_context,
        )
        yield {
            "event": "final",
            "result": AgentRunResult(
                answer=final_answer,
                traces=traces,
                verification=verification,
                visualizations=visualizations,
            ),
        }

    def run(
        self,
        user_query: str,
        chat_history: list[dict[str, Any]] | None = None,
    ) -> AgentRunResult:
        last_result: AgentRunResult | None = None
        for ev in self.stream_run(user_query, chat_history=chat_history):
            if ev.get("event") == "final":
                last_result = ev["result"]
        if last_result is None:
            return AgentRunResult(
                answer="",
                traces=[],
                verification=VerificationReport(passed=True),
                visualizations=[],
            )
        return last_result
