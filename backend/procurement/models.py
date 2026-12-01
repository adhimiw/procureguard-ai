from __future__ import annotations

from django.db import models


class RawMaterial(models.Model):
    sku = models.CharField(max_length=32, primary_key=True)
    material_name = models.CharField(max_length=128)
    market_rate = models.FloatField()
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"{self.sku} ({self.material_name})"


class Vendor(models.Model):
    vendor_id = models.CharField(max_length=32, primary_key=True)
    vendor_name = models.CharField(max_length=200)
    email = models.EmailField()
    primary_sku = models.ForeignKey(RawMaterial, on_delete=models.PROTECT, related_name="vendors")
    contracted_rate = models.FloatField()
    max_escalation_pct = models.FloatField()
    late_penalty_pct = models.FloatField()
    payment_terms = models.CharField(max_length=32)
    iso_expiry = models.CharField(max_length=16)

    def __str__(self) -> str:
        return f"{self.vendor_id} - {self.vendor_name}"


class FinishedGood(models.Model):
    product_id = models.CharField(max_length=32, primary_key=True)
    product_name = models.CharField(max_length=200)
    primary_vendor = models.ForeignKey(
        Vendor, on_delete=models.CASCADE, related_name="finished_goods"
    )
    raw_material = models.ForeignKey(
        RawMaterial, on_delete=models.PROTECT, related_name="finished_goods"
    )
    material_qty_per_unit = models.FloatField()
    other_mfg_cost_usd = models.FloatField()
    unit_selling_price_usd = models.FloatField()
    current_stock_units = models.IntegerField()

    def __str__(self) -> str:
        return f"{self.product_id} - {self.product_name}"


class Invoice(models.Model):
    invoice_id = models.CharField(max_length=48, primary_key=True)
    vendor = models.ForeignKey(Vendor, on_delete=models.CASCADE, related_name="invoices")
    sku = models.ForeignKey(RawMaterial, on_delete=models.PROTECT, related_name="invoices")
    invoice_date = models.CharField(max_length=16)
    quantity = models.IntegerField()
    billed_unit_price = models.FloatField()
    total_amount_due = models.FloatField()
    math_valid = models.BooleanField(default=True)
    source_file = models.CharField(max_length=200)
    rel_path = models.CharField(max_length=300)

    def __str__(self) -> str:
        return f"{self.invoice_id} ({self.vendor_id})"


class ComplianceCert(models.Model):
    cert_id = models.CharField(max_length=64, primary_key=True)
    vendor = models.ForeignKey(Vendor, on_delete=models.CASCADE, related_name="certs")
    sku = models.ForeignKey(RawMaterial, on_delete=models.PROTECT, related_name="certs")
    valid_until = models.CharField(max_length=16)
    source_file = models.CharField(max_length=200)
    rel_path = models.CharField(max_length=300)

    def __str__(self) -> str:
        return f"{self.cert_id} ({self.vendor_id})"


class QCReport(models.Model):
    batch_id = models.CharField(max_length=64, primary_key=True)
    vendor = models.ForeignKey(Vendor, on_delete=models.CASCADE, related_name="qc_reports")
    sku = models.ForeignKey(RawMaterial, on_delete=models.PROTECT, related_name="qc_reports")
    defect_rate_pct = models.FloatField()
    verdict = models.CharField(max_length=128)
    source_file = models.CharField(max_length=200)
    rel_path = models.CharField(max_length=300)

    def __str__(self) -> str:
        return f"{self.batch_id} ({self.vendor_id})"


class DocumentRecord(models.Model):
    rel_path = models.CharField(max_length=300, primary_key=True)
    source_file = models.CharField(max_length=200)
    doc_type = models.CharField(max_length=32)
    vendor = models.ForeignKey(
        Vendor, on_delete=models.SET_NULL, null=True, blank=True, related_name="documents"
    )
    sku = models.ForeignKey(
        RawMaterial, on_delete=models.SET_NULL, null=True, blank=True, related_name="documents"
    )
    invoice_id = models.CharField(max_length=48, blank=True, default="")
    content_text = models.TextField()
    sha256 = models.CharField(max_length=64)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"{self.source_file} [{self.doc_type}]"


class AuditAnomaly(models.Model):
    anomaly_key = models.CharField(max_length=128, primary_key=True)
    category = models.CharField(max_length=32)
    vendor_id = models.CharField(max_length=32)
    invoice_id = models.CharField(max_length=48, blank=True, default="")
    exposure_usd = models.FloatField(default=0.0)
    details_json = models.TextField()
    detected_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"{self.category}: {self.vendor_id} ({self.invoice_id or 'vendor'})"
