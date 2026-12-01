from __future__ import annotations

from django.apps import AppConfig


class ProcurementConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "backend.procurement"

    def ready(self) -> None:
        import backend.procurement.signals  # noqa: F401
