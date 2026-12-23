"""Settings, from environment variables or a .env file. All are optional."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional

from pydantic_settings import BaseSettings, SettingsConfigDict

ScannerMode = Literal["auto", "continuous", "on_request"]
BACKEND = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",  # an old .env with keys that no longer exist still loads
    )

    # continuous: this process sweeps, watches, records and alerts (your machine).
    # on_request: it does nothing between requests (Vercel); the scheduled job
    #             sweeps and records, and a request re-prices what it found.
    # auto:       on_request on Vercel, else continuous.
    scanner_mode: ScannerMode = "auto"

    # How long an answer is reused, in seconds. On Vercel also the CDN's s-maxage.
    cache_ttl_seconds: int = 20

    # Continuous mode: seconds between readings of the best baskets' books, and
    # between full passes over every market.
    live_interval_seconds: int = 20
    sweep_interval_seconds: int = 600

    # Where continuous mode keeps its files.
    data_dir: Path = BACKEND / "data"

    # Where the scheduled job publishes. Unset: the `data` branch of the GitHub
    # repository this was deployed from.
    data_url: Optional[str] = None

    # Telegram alerts, continuous mode only. Both, or none.
    telegram_bot_token: Optional[str] = None
    telegram_chat_id: Optional[str] = None
    # Alert when a gap of at least this many dollars opens.
    alert_min_profit: float = 5.0

    @property
    def on_vercel(self) -> bool:
        return bool(os.environ.get("VERCEL"))

    @property
    def mode(self) -> Literal["continuous", "on_request"]:
        if self.scanner_mode == "auto":
            return "on_request" if self.on_vercel else "continuous"
        return self.scanner_mode

    @property
    def published_at(self) -> Optional[str]:
        if self.data_url:
            return self.data_url
        owner, repo = os.environ.get("VERCEL_GIT_REPO_OWNER"), os.environ.get("VERCEL_GIT_REPO_SLUG")
        return f"https://raw.githubusercontent.com/{owner}/{repo}/data" if owner and repo else None


@lru_cache
def get_settings() -> Settings:
    return Settings()
