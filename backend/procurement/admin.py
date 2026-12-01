from __future__ import annotations

from django.contrib import admin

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


@admin.register(RawMaterial)
class RawMaterialAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("sku", "material_name", "market_rate", "updated_at")
    search_fields = ("sku", "material_name")


@admin.register(Vendor)
class VendorAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("vendor_id", "vendor_name", "primary_sku", "contracted_rate", "iso_expiry")
    search_fields = ("vendor_id", "vendor_name", "email")


@admin.register(FinishedGood)
class FinishedGoodAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = (
        "product_id",
        "product_name",
        "primary_vendor",
        "raw_material",
        "unit_selling_price_usd",
        "current_stock_units",
    )
    search_fields = ("product_id", "product_name")


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = (
        "invoice_id",
        "vendor",
        "sku",
        "invoice_date",
        "quantity",
        "billed_unit_price",
        "total_amount_due",
    )
    search_fields = ("invoice_id", "vendor__vendor_id", "sku__sku")


@admin.register(ComplianceCert)
class ComplianceCertAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("cert_id", "vendor", "sku", "valid_until")
    search_fields = ("cert_id", "vendor__vendor_id")


@admin.register(QCReport)
class QCReportAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("batch_id", "vendor", "sku", "defect_rate_pct", "verdict")
    search_fields = ("batch_id", "vendor__vendor_id")


@admin.register(DocumentRecord)
class DocumentRecordAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("source_file", "doc_type", "vendor", "sku", "invoice_id", "updated_at")
    search_fields = ("source_file", "rel_path", "vendor__vendor_id")


@admin.register(AuditAnomaly)
class AuditAnomalyAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = (
        "anomaly_key",
        "category",
        "vendor_id",
        "invoice_id",
        "exposure_usd",
        "detected_at",
    )
    search_fields = ("anomaly_key", "vendor_id", "invoice_id")
