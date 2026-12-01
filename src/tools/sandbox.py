from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from src.data_factory import SUBDIRS
from src.tools.audit_engine import run_discrepancy_audit
from src.tools.registry import ProcureGuardRuntime
from src.vault_sync import sync_entities_to_vault


def _django_bound(runtime: ProcureGuardRuntime) -> bool:
    from django.apps import apps

    if not apps.ready:
        return False
    from backend.procurement.signals import is_runtime_django_bound

    return is_runtime_django_bound(runtime)


def update_vendor_contracted_rate(
    runtime: ProcureGuardRuntime,
    vendor_id: str,
    new_rate: float,
) -> dict[str, Any]:
    vid = vendor_id.strip().upper()
    mask = runtime.corpus.vendors_df["vendor_id"].astype(str) == vid
    if not bool(mask.any()):
        raise ValueError(f"Unknown vendor_id: {vid}")
    old_rate = float(runtime.corpus.vendors_df.loc[mask, "contracted_rate"].iloc[0])
    rounded = round(float(new_rate), 2)

    if _django_bound(runtime):
        from backend.procurement.models import Vendor
        from backend.procurement.signals import pause_auto_sync, sync_runtime_from_db

        with pause_auto_sync():
            Vendor.objects.filter(vendor_id=vid).update(contracted_rate=rounded)
        audit = sync_runtime_from_db(
            f"Sandbox: updated {vid} contracted_rate ${old_rate:.2f} -> ${rounded:.2f}"
        )
        assert audit is not None
    else:
        runtime.corpus.vendors_df.loc[mask, "contracted_rate"] = rounded
        excel_path = runtime.settings.dataset_dir / SUBDIRS["excel"] / "master_vendor_pricing.xlsx"
        runtime.corpus.vendors_df.to_excel(excel_path, index=False)
        audit = run_discrepancy_audit(
            runtime.corpus,
            qc_threshold_pct=runtime.settings.qc_defect_threshold_pct,
        )
        sync_entities_to_vault(
            runtime.settings,
            runtime.corpus,
            anomalies=audit,
            entity_graph=runtime.entity_graph,
            reason=f"Sandbox: updated {vid} contracted_rate ${old_rate:.2f} -> ${rounded:.2f}",
        )

    return {
        "vendor_id": vid,
        "old_rate": old_rate,
        "new_rate": rounded,
        "new_exposure_usd": audit["total_exposure_usd"],
        "anomaly_count": audit["critical_anomaly_count"],
    }


def renew_vendor_iso_cert(
    runtime: ProcureGuardRuntime,
    vendor_id: str,
    *,
    days_valid: int = 365,
) -> dict[str, Any]:
    vid = vendor_id.strip().upper()
    new_expiry = (date.today() + timedelta(days=days_valid)).isoformat()

    v_mask = runtime.corpus.vendors_df["vendor_id"].astype(str) == vid
    if not bool(v_mask.any()):
        raise ValueError(f"Unknown vendor_id: {vid}")

    if _django_bound(runtime):
        from backend.procurement.models import ComplianceCert, Vendor
        from backend.procurement.signals import pause_auto_sync, sync_runtime_from_db

        with pause_auto_sync():
            Vendor.objects.filter(vendor_id=vid).update(iso_expiry=new_expiry)
            ComplianceCert.objects.filter(vendor_id=vid).update(valid_until=new_expiry)
        audit = sync_runtime_from_db(f"Sandbox: renewed {vid} ISO-9001 cert until {new_expiry}")
        assert audit is not None
    else:
        runtime.corpus.vendors_df.loc[v_mask, "iso_expiry"] = new_expiry
        excel_path = runtime.settings.dataset_dir / SUBDIRS["excel"] / "master_vendor_pricing.xlsx"
        runtime.corpus.vendors_df.to_excel(excel_path, index=False)

        c_mask = runtime.corpus.certs_df["vendor_id"].astype(str) == vid
        if bool(c_mask.any()):
            runtime.corpus.certs_df.loc[c_mask, "valid_until"] = new_expiry

        audit = run_discrepancy_audit(
            runtime.corpus,
            qc_threshold_pct=runtime.settings.qc_defect_threshold_pct,
        )
        sync_entities_to_vault(
            runtime.settings,
            runtime.corpus,
            anomalies=audit,
            entity_graph=runtime.entity_graph,
            reason=f"Sandbox: renewed {vid} ISO-9001 cert until {new_expiry}",
        )

    return {
        "vendor_id": vid,
        "new_expiry": new_expiry,
        "remaining_expired_certs": len(audit["expired_certs"]),
        "new_exposure_usd": audit["total_exposure_usd"],
    }
