from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.agent.graph import ProcureGuardAgent
from src.config import Settings
from src.data_factory import generate_dataset
from src.ingestion.entity_graph import SupplyChainGraph
from src.ingestion.parsers import load_corpus
from src.ingestion.vector_store import DocumentVectorStore
from src.tools.audit_engine import run_discrepancy_audit
from src.tools.margin_simulator import simulate_margin_impact
from src.tools.registry import ProcureGuardRuntime
from src.vault_sync import sync_entities_to_vault
from src.watcher import simulate_incoming_invoice

WIKILINK_RE = re.compile(r"\[\[([^\]]+)\]\]")

MULTI_HOP_PROMPTS: list[tuple[str, list[str]]] = [
    (
        "Audit INV-2026-003 and state exact overcharge USD and vendor ID.",
        ["INV-2026-003", "VND-003"],
    ),
    ("Audit INV-2026-008 and state billed vs contracted unit rate.", ["INV-2026-008", "VND-008"]),
    ("Which vendors have an expired ISO-9001 certificate?", ["VND-003", "VND-007"]),
    ("Which vendors failed quality inspection above 5% defect rate?", ["VND-004", "VND-008"]),
    (
        "If VND-001 raises Aluminum prices by 12%, which finished goods drop below 15% margin?",
        ["FG-101"],
    ),
    ("Resolve all documents linked to INV-2026-008.", ["MSA_VND-008.docx"]),
    ("Which vendors warned about a 12% surcharge in quarterly meeting notes?", ["VND-001"]),
    (
        "Draft a dispute notice for INV-2026-008 referencing Clause 4.1.",
        ["Clause 4.1", "INV-2026-008"],
    ),
    ("Draft a compliance hold notice for VND-003 citing Clause 6.2.", ["Clause 6.2", "VND-003"]),
    ("What is the total financial exposure across all audited anomalies?", ["$"]),
    ("Which SKU does VND-001 supply and what is its contracted rate?", ["RM-AL6061"]),
    ("Simulate a 20% price shock on RM-AL6061 with a 15% margin floor.", ["RM-AL6061"]),
    ("Audit INV-2026-014 and identify the overcharge.", ["INV-2026-014"]),
    ("Audit INV-2026-019 and identify the overcharge.", ["INV-2026-019"]),
    ("Audit INV-2026-024 and identify the overcharge.", ["INV-2026-024"]),
]


def validate_obsidian_vault(settings: Settings) -> dict[str, Any]:
    vault = settings.vault_dir
    md_files = list(vault.rglob("*.md"))
    stems = {p.stem for p in md_files}
    broken: list[tuple[str, str]] = []
    for fp in md_files:
        rel = fp.relative_to(vault).as_posix()
        if rel.startswith("history/snapshot_"):
            continue
        text = fp.read_text(encoding="utf-8")
        for target in WIKILINK_RE.findall(text):
            clean = target.split("|")[0].split("#")[0].strip()
            if clean not in stems:
                broken.append((rel, clean))

    py_modules = [
        p.stem
        for p in [
            *settings.project_root.joinpath("src").rglob("*.py"),
            *settings.project_root.joinpath("backend", "procurement").glob("*.py"),
            settings.project_root / "app.py",
            settings.project_root / "eval" / "run_benchmark.py",
        ]
        if p.is_file() and p.name != "__init__.py"
    ]
    missing_docs = [
        m for m in sorted(set(py_modules)) if not (vault / "code" / f"{m}.md").is_file()
    ]
    return {
        "total_notes": len(md_files),
        "broken_wikilinks": broken,
        "missing_code_docs": missing_docs,
    }


def run_benchmark(*, live_agent: bool = False) -> dict[str, Any]:
    settings = Settings()
    ref_date = date.today()
    gt = generate_dataset(settings, seed=42, offline_only=True, reference_date=ref_date)
    corpus = load_corpus(settings)
    graph = SupplyChainGraph()
    graph.build_from_corpus(corpus)
    vstore = DocumentVectorStore(settings)
    t0 = time.perf_counter()
    vstore.index_documents(corpus.documents)
    index_seconds = round(time.perf_counter() - t0, 2)

    audit = run_discrepancy_audit(corpus, reference_date=ref_date)
    sync_entities_to_vault(settings, corpus, anomalies=audit)

    expected_keys = (
        {("overbill", x["invoice_id"]) for x in gt["overbilled_invoices"]}
        | {("iso", v) for v in gt["expired_compliance_vendors"]}
        | {("qc", x["vendor_id"]) for x in gt["quality_failures"]}
    )
    found_keys = (
        {("overbill", x["invoice_id"]) for x in audit["overbilled_invoices"]}
        | {("iso", x["vendor_id"]) for x in audit["expired_certs"]}
        | {("qc", x["vendor_id"]) for x in audit["qc_failures"]}
    )
    tp = len(expected_keys & found_keys)
    recall = round((tp / len(expected_keys)) * 100.0, 2) if expected_keys else 100.0
    precision = round((tp / len(found_keys)) * 100.0, 2) if found_keys else 100.0

    sim = simulate_margin_impact(corpus, "VND-001", pct_change=12.0, floor_pct=15.0)
    margin_ok = sim["breached_count"] >= 1

    runtime = ProcureGuardRuntime(
        settings=settings, corpus=corpus, entity_graph=graph, vector_store=vstore
    )
    inc = simulate_incoming_invoice(runtime, vendor_id="VND-002", overbill=True)
    # Clean simulated file after latency check so corpus stays deterministic
    sim_file = settings.incoming_dir / inc["source_file"]
    if sim_file.is_file():
        sim_file.unlink()
    fresh_corpus = load_corpus(settings)
    fresh_audit = run_discrepancy_audit(fresh_corpus, reference_date=ref_date)
    sync_entities_to_vault(settings, fresh_corpus, anomalies=fresh_audit)

    vault_check = validate_obsidian_vault(settings)

    agent_score: dict[str, Any] | None = None
    if live_agent:
        agent = ProcureGuardAgent(runtime)
        passed = 0
        for prompt, must_contain in MULTI_HOP_PROMPTS:
            res = agent.run(prompt)
            if all(tok.lower() in res.answer.lower() for tok in must_contain):
                passed += 1
        agent_score = {
            "total": len(MULTI_HOP_PROMPTS),
            "passed": passed,
            "pass_rate_pct": round((passed / len(MULTI_HOP_PROMPTS)) * 100.0, 2),
        }

    return {
        "index_seconds": index_seconds,
        "incremental_pdf_seconds": inc["ingest_seconds"],
        "anomaly_recall_pct": recall,
        "anomaly_precision_pct": precision,
        "margin_simulation_ok": margin_ok,
        "vault_check": vault_check,
        "live_agent": agent_score,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live-agent", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run_benchmark(live_agent=args.live_agent), indent=2))
