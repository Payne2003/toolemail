"""Pydantic-validated runtime settings for HanaMedia Email Finder Pro."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def get_default_data_dir() -> Path:
    """Return per-user OS-appropriate persistent data directory (outside repo/install dir)."""
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
        return base / "HanaMedia" / "EmailFinderPro"
    xdg = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg) if xdg else (Path.home() / ".local" / "share")
    return base / "hanamedia-email-finder-pro"


class AppSettings(BaseSettings):
    """Typed application settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_prefix="HANAMEDIA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    auth_api_url: str = Field(
        default="https://raw.githubusercontent.com/Payne2003/hanamedia/license-revocations/revoked.txt",
        description="Real HanaMedia Auth/Revocation HTTPS endpoint (or HanaPower Supabase / REST Auth URL).",
    )
    auth_provider: Literal["hanamedia_license", "hanapower_supabase", "hanamedia_api"] = Field(
        default="hanamedia_license"
    )
    supabase_anon_key: str = Field(default="", description="Optional anon key when using hanapower_supabase.")
    cloudflare_default_domain: str = Field(default="xaykenhyoutube.vn")

    app_language: Literal["vi", "en"] = Field(default="vi")
    app_theme: Literal["dark", "light"] = Field(default="dark")
    data_dir: str = Field(default="")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(default="INFO")

    default_max_depth: int = Field(default=2, ge=0, le=5)
    default_max_pages: int = Field(default=10, ge=1, le=200)
    default_rate_limit_rps: float = Field(default=1.5, ge=0.1, le=20.0)
    default_concurrency: int = Field(default=4, ge=1, le=20)
    http_timeout_seconds: float = Field(default=15.0, ge=2.0, le=120.0)
    data_retention_days: int = Field(default=180, ge=7, le=3650)

    session_verify_interval: int = Field(default=120, ge=15, le=900)

    directory_api_url: str = Field(default="")
    email_verifier_api_url: str = Field(default="")
    enable_playwright: bool = Field(default=False)

    # Allow loopback auth URL ONLY for automated test harnesses when explicitly enabled via env
    allow_insecure_test_auth_url: bool = Field(default=False)

    @field_validator("auth_api_url", "directory_api_url", "email_verifier_api_url", mode="before")
    @classmethod
    def _strip_url(cls, v: object) -> str:
        return str(v or "").strip().rstrip("/")

    @property
    def resolved_data_dir(self) -> Path:
        path = Path(self.data_dir).expanduser().resolve() if self.data_dir else get_default_data_dir()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def database_path(self) -> Path:
        return self.resolved_data_dir / "hanamedia_email_finder.db"

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.database_path.as_posix()}"

    @property
    def logs_dir(self) -> Path:
        path = self.resolved_data_dir / "logs"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def default_export_dir(self) -> Path:
        path = self.resolved_data_dir / "exports"
        path.mkdir(parents=True, exist_ok=True)
        return path
