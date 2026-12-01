from __future__ import annotations

import shutil
import subprocess
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from src.config import Settings
from src.ingestion.entity_graph import SupplyChainGraph
from src.ingestion.parsers import StructuredCorpus

if TYPE_CHECKING:
    pass


def _find_git() -> str | None:
    found = shutil.which("git")
    if found:
        return found
    win_git = Path(r"C:\Program Files\Git\cmd\git.exe")
    return str(win_git) if win_git.is_file() else None


def _run_git(vault_dir: Path, args: list[str]) -> subprocess.CompletedProcess[str] | None:
    git_bin = _find_git()
    if not git_bin:
        return None
    return subprocess.run(
        [git_bin, *args],
        cwd=str(vault_dir),
        capture_output=True,
        text=True,
        check=False,
    )


def ensure_vault_git(vault_dir: Path) -> bool:
    if not (vault_dir / ".git").is_dir():
        init = _run_git(vault_dir, ["init", "-b", "main"])
        if not init or init.returncode != 0:
            return False
        _run_git(vault_dir, ["config", "user.name", "ProcureGuard Bot"])
        _run_git(vault_dir, ["config", "user.email", "procureguard@local"])
    return True


def commit_vault_snapshot(vault_dir: Path, message: str) -> str | None:
    if not ensure_vault_git(vault_dir):
        return None
    _run_git(vault_dir, ["add", "-A"])
    status = _run_git(vault_dir, ["status", "--porcelain"])
    if not status or not status.stdout.strip():
        head = _run_git(vault_dir, ["rev-parse", "--short", "HEAD"])
        return head.stdout.strip() if head and head.returncode == 0 else None
    committed = _run_git(vault_dir, ["commit", "-m", message])
    if not committed or committed.returncode != 0:
        return None
    head = _run_git(vault_dir, ["rev-parse", "--short", "HEAD"])
    return head.stdout.strip() if head and head.returncode == 0 else None


def get_vault_history(settings: Settings, limit: int = 10) -> list[dict[str, str]]:
    res = _run_git(
        settings.vault_dir,
        ["log", f"-n{limit}", "--pretty=format:%h|%cs|%s"],
    )
    if not res or res.returncode != 0 or not res.stdout.strip():
        return []
    rows: list[dict[str, str]] = []
    for line in res.stdout.strip().splitlines():
        parts = line.split("|", 2)
        if len(parts) == 3:
            rows.append({"commit": parts[0], "date": parts[1], "message": parts[2]})
    return rows


def sync_entities_to_vault(
    settings: Settings,
    corpus: StructuredCorpus,
    anomalies: dict[str, Any] | None = None,
    *,
    entity_graph: SupplyChainGraph | None = None,
    reason: str = "Sync procurement knowledge graph",
    record_history: bool = True,
) -> int:
    entities_dir = settings.vault_dir / "entities"
    docs_dir = settings.vault_dir / "documents"
    history_dir = settings.vault_dir / "history"
    for folder in (entities_dir, docs_dir, history_dir):
        folder.mkdir(parents=True, exist_ok=True)
    for old in (*entities_dir.glob("*.md"), *docs_dir.glob("*.md")):
        old.unlink()

    if entity_graph is None:
        entity_graph = SupplyChainGraph()
        entity_graph.build_from_corpus(corpus)

    overbill_map: dict[str, dict[str, Any]] = {}
    expired_set: set[str] = set()
    qc_fail_map: dict[str, dict[str, Any]] = {}
    flagged_docs: set[str] = set()
    if anomalies:
        for item in anomalies.get("overbilled_invoices", []):
            overbill_map[str(item["invoice_id"])] = item
            flagged_docs.update(str(s) for s in item.get("source_files", []))
        for item in anomalies.get("expired_certs", []):
            expired_set.add(str(item["vendor_id"]))
            flagged_docs.update(str(s) for s in item.get("source_files", []))
        for item in anomalies.get("qc_failures", []):
            qc_fail_map[str(item["vendor_id"])] = item
            flagged_docs.update(str(s) for s in item.get("source_files", []))

    written = 0

    for doc in corpus.documents:
        stem = Path(doc.source_file).stem
        tags = ["document", doc.doc_type]
        if doc.source_file in flagged_docs:
            tags.append("anomaly")
        typed_links: list[str] = []
        if doc.vendor_id:
            typed_links.append(f"BELONGS_TO:: [[{doc.vendor_id}]]")
        if doc.sku:
            typed_links.append(f"REFERENCES_SKU:: [[{doc.sku}]]")
        if doc.invoice_id:
            typed_links.append(f"DOCUMENTS_INVOICE:: [[{doc.invoice_id}]]")
        excerpt = doc.text[:600].replace("\n", "\n> ")
        content = (
            f"---\ntags: [{', '.join(tags)}]\ndoc_type: {doc.doc_type}\n---\n"
            f"# {doc.source_file}\n\n"
            + "\n".join(typed_links)
            + f"\n\n## Excerpt\n> {excerpt}\n\n"
            + "- Graph Map: [[Graph_Index]] | [[Home]]\n"
        )
        (docs_dir / f"{stem}.md").write_text(content, encoding="utf-8")
        written += 1

    docs_by_vendor: dict[str, dict[str, list[str]]] = {}
    doc_stem_by_inv: dict[str, str] = {}
    for doc in corpus.documents:
        stem = Path(doc.source_file).stem
        if doc.vendor_id:
            docs_by_vendor.setdefault(doc.vendor_id, {}).setdefault(doc.doc_type, []).append(
                f"[[{stem}]]"
            )
        if doc.invoice_id:
            doc_stem_by_inv[doc.invoice_id] = stem

    for row in corpus.materials_df.to_dict(orient="records"):
        sku = str(row["sku"])
        vendors = [
            f"[[{v['vendor_id']}]]"
            for v in corpus.vendors_df[corpus.vendors_df["primary_sku"] == sku].to_dict(
                orient="records"
            )
        ]
        fgs = [
            f"[[{p['product_id']}]]"
            for p in corpus.bom_df[corpus.bom_df["raw_material_sku"] == sku].to_dict(
                orient="records"
            )
        ]
        content = (
            f"---\ntags: [sku]\n---\n# {sku} - {row['material_name']}\n\n"
            f"- Market Rate: `${float(row['market_rate']):.2f}`\n"
            f"SUPPLIED_BY:: {', '.join(vendors) or 'None'}\n"
            f"USED_IN:: {', '.join(fgs) or 'None'}\n"
            f"- Simulated by: [[margin_simulator]] | [[Graph_Index]] | [[Home]]\n"
        )
        (entities_dir / f"{sku}.md").write_text(content, encoding="utf-8")
        written += 1

    for row in corpus.vendors_df.to_dict(orient="records"):
        vid = str(row["vendor_id"])
        tags = ["vendor"]
        flags: list[str] = []
        if vid in expired_set:
            tags.append("anomaly")
            flags.append(f"EXPIRED ISO-9001 (`{row['iso_expiry']}`)")
        if vid in qc_fail_map:
            tags.append("anomaly")
            flags.append(f"QC FAIL (`{qc_fail_map[vid]['defect_rate_pct']}%`)")

        inv_links = [
            f"[[{r['invoice_id']}]]"
            for r in corpus.invoices_df[corpus.invoices_df["vendor_id"] == vid].to_dict(
                orient="records"
            )
        ]
        fg_links = [
            f"[[{r['product_id']}]]"
            for r in corpus.bom_df[corpus.bom_df["primary_vendor_id"] == vid].to_dict(
                orient="records"
            )
        ]
        vdocs = docs_by_vendor.get(vid, {})
        content = (
            f"---\ntags: [{', '.join(tags)}]\n---\n# {vid} - {row['vendor_name']}\n\n"
            f"SUPPLIES:: [[{row['primary_sku']}]] (`${float(row['contracted_rate']):.2f}` contracted)\n"
            f"- Billing Contact: `{row['email']}` | Terms: `{row['payment_terms']}`\n"
            f"- ISO Expiry: `{row['iso_expiry']}` | Max Escalation: `{row['max_escalation_pct']}%` | Penalty: `{row['late_penalty_pct']}%`\n"
            f"- Risk Flags: {', '.join(flags) if flags else 'Clean'}\n"
            f"HAS_MSA:: {', '.join(vdocs.get('msa', [])) or 'None'}\n"
            f"HAS_MEETING_NOTES:: {', '.join(vdocs.get('meeting_notes', [])) or 'None'}\n"
            f"HAS_ISO_CERT:: {', '.join(vdocs.get('iso_cert', [])) or 'None'}\n"
            f"HAS_QC_REPORT:: {', '.join(vdocs.get('qc_report', [])) or 'None'}\n"
            f"ISSUED:: {', '.join(inv_links) or 'None'}\n"
            f"SUPPLIES_FOR:: {', '.join(fg_links) or 'None'}\n"
            f"- Audited by: [[audit_engine]] | [[notice_drafter]] | [[Graph_Index]] | [[Home]]\n"
        )
        (entities_dir / f"{vid}.md").write_text(content, encoding="utf-8")
        written += 1

    for row in corpus.bom_df.to_dict(orient="records"):
        fg = str(row["product_id"])
        content = (
            f"---\ntags: [product]\n---\n# {fg} - {row['product_name']}\n\n"
            f"PRIMARY_VENDOR:: [[{row['primary_vendor_id']}]]\n"
            f"USES_SKU:: [[{row['raw_material_sku']}]] (`{row['material_qty_per_unit']}` units/FG)\n"
            f"- Other Mfg Cost: `${float(row['other_mfg_cost_usd']):.2f}` | Selling Price: `${float(row['unit_selling_price_usd']):.2f}`\n"
            f"- Stock: `{row['current_stock_units']}` units\n"
            f"- Analyzed by: [[margin_simulator]] | [[Graph_Index]] | [[Home]]\n"
        )
        (entities_dir / f"{fg}.md").write_text(content, encoding="utf-8")
        written += 1

    for row in corpus.invoices_df.to_dict(orient="records"):
        inv_id = str(row["invoice_id"])
        over = overbill_map.get(inv_id)
        tags = ["invoice", "anomaly"] if over else ["invoice"]
        status_line = (
            f"OVERBILLED by `${over['overcharge_usd']:,.2f}` (contracted `${over['contracted_rate']:.2f}` vs billed `${over['billed_rate']:.2f}`)"
            if over
            else "Verified within contracted rate"
        )
        doc_stem = doc_stem_by_inv.get(inv_id, Path(str(row["source_file"])).stem)
        content = (
            f"---\ntags: [{', '.join(tags)}]\n---\n# {inv_id}\n\n"
            f"BILLED_BY:: [[{row['vendor_id']}]]\n"
            f"BILLS_SKU:: [[{row['sku']}]]\n"
            f"DOCUMENTED_BY:: [[{doc_stem}]]\n"
            f"- Date: `{row['invoice_date']}` | Qty: `{row['quantity']}` | Unit Rate: `${float(row['billed_unit_price']):.2f}` | Total: `${float(row['total_amount_due']):,.2f}`\n"
            f"- Audit Status: {status_line}\n"
            f"- Checked by: [[audit_engine]] | [[Graph_Index]] | [[Home]]\n"
        )
        (entities_dir / f"{inv_id}.md").write_text(content, encoding="utf-8")
        written += 1

    kind_counts = Counter(
        str(d.get("kind", "unknown")) for _, d in entity_graph.graph.nodes(data=True)
    )
    rel_counts = Counter(
        str(d.get("relation", "LINK")) for _, _, d in entity_graph.graph.edges(data=True)
    )
    flagged_links = sorted(
        {f"[[{v}]]" for v in expired_set}
        | {f"[[{v}]]" for v in qc_fail_map}
        | {f"[[{inv}]]" for inv in overbill_map}
    )
    vendor_links = [f"[[{v}]]" for v in sorted(corpus.vendors_df["vendor_id"].astype(str).tolist())]
    sku_links = [f"[[{s}]]" for s in sorted(corpus.materials_df["sku"].astype(str).tolist())]
    graph_index = (
        "---\ntags: [moc, graph]\n---\n# NetworkX 1:1 Obsidian Graph Index\n\n"
        "Open Obsidian Graph View (`Ctrl+G`) to explore every entity, source document, and typed edge.\n\n"
        "## Node Counts (1:1 with NetworkX)\n"
        + "\n".join(f"- **{k}**: `{v}`" for k, v in sorted(kind_counts.items()))
        + "\n\n## Edge Counts by Relation\n"
        + "\n".join(f"- `{k}`: `{v}`" for k, v in sorted(rel_counts.items()))
        + f"\n\n## Active Anomaly Nodes ({len(flagged_links)})\n"
        + (", ".join(flagged_links) or "None")
        + "\n\n## Vendors & Raw Material SKUs\n"
        + f"- Vendors: {', '.join(vendor_links)}\n"
        + f"- SKUs: {', '.join(sku_links)}\n\n"
        + "Back to [[Home]] | [[CHANGELOG]]\n"
    )
    (settings.vault_dir / "Graph_Index.md").write_text(graph_index, encoding="utf-8")

    if record_history:
        existing_snaps = sorted(history_dir.glob("snapshot_*.md"))
        next_ver = len(existing_snaps) + 1
        snap_name = f"snapshot_{next_ver:03d}"
        ts = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
        exposure = float(anomalies.get("total_exposure_usd", 0.0)) if anomalies else 0.0
        snap_body = (
            f"---\ntags: [history]\n---\n# Vault Snapshot v{next_ver:03d}\n\n"
            f"- Timestamp: `{ts}`\n"
            f"- Reason: {reason}\n"
            f"- Notes Synced: `{written}` | Exposure: `${exposure:,.2f}`\n"
            f"- Flagged Nodes: {', '.join(flagged_links) or 'None'}\n"
            f"- See: [[CHANGELOG]] | [[Graph_Index]] | [[Home]]\n"
        )
        (history_dir / f"{snap_name}.md").write_text(snap_body, encoding="utf-8")

        changelog_path = history_dir / "CHANGELOG.md"
        if not changelog_path.is_file():
            changelog_path.write_text(
                "---\ntags: [history]\n---\n# Obsidian Vault Version History\n\n"
                "| Version | Timestamp | Exposure (USD) | Summary |\n"
                "|---|---|---|---|\n",
                encoding="utf-8",
            )
        with changelog_path.open("a", encoding="utf-8") as handle:
            handle.write(f"| [[{snap_name}]] | `{ts}` | `${exposure:,.2f}` | {reason} |\n")

        commit_vault_snapshot(settings.vault_dir, f"v{next_ver:03d}: {reason}")

    return written
