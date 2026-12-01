from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PROCUREGUARD_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ollama_host: str = "http://127.0.0.1:11434"
    default_chat_model: str = "gemma4-fast:latest"
    alt_chat_model: str = "qwen25-fast:latest"
    embed_model: str = "qwen3-embedding:0.6b"
    request_timeout_s: float = Field(default=120.0, ge=5.0, le=600.0)
    temperature: float = Field(default=0.1, ge=0.0, le=1.0)
    recursion_limit: int = Field(default=6, ge=2, le=12)

    project_root: Path = Field(default_factory=lambda: Path(__file__).resolve().parent.parent)
    data_dir: Path = Field(default_factory=lambda: Path(__file__).resolve().parent.parent / "data")
    exports_dir: Path = Field(
        default_factory=lambda: Path(__file__).resolve().parent.parent / "exports"
    )
    vault_dir: Path = Field(
        default_factory=lambda: Path(__file__).resolve().parent.parent / "obsidian_vault"
    )

    qc_defect_threshold_pct: float = 5.0
    default_margin_floor_pct: float = 15.0

    @property
    def dataset_dir(self) -> Path:
        return self.data_dir / "supply_chain_dataset"

    @property
    def incoming_dir(self) -> Path:
        return self.data_dir / "incoming"

    @property
    def chroma_dir(self) -> Path:
        return self.data_dir / "chroma"

    @property
    def ground_truth_path(self) -> Path:
        return self.data_dir / "audit_ground_truth.json"

    def ensure_dirs(self) -> None:
        for path in (
            self.data_dir,
            self.dataset_dir,
            self.incoming_dir,
            self.chroma_dir,
            self.exports_dir,
            self.vault_dir / "code",
            self.vault_dir / "entities",
        ):
            path.mkdir(parents=True, exist_ok=True)
