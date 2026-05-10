"""Central configuration loaded from environment variables."""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")


def _bool(name: str, default: bool) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _list(name: str, default: list[str]) -> list[str]:
    raw = os.getenv(name)
    if not raw:
        return default
    return [s.strip().upper() for s in raw.split(",") if s.strip()]


@dataclass
class Settings:
    alpaca_key: str = os.getenv("ALPACA_API_KEY", "")
    alpaca_secret: str = os.getenv("ALPACA_API_SECRET", "")
    alpaca_paper: bool = _bool("ALPACA_PAPER", True)

    finnhub_key: str = os.getenv("FINNHUB_API_KEY", "")

    watchlist: list[str] = field(
        default_factory=lambda: _list(
            "WATCHLIST",
            ["SPY", "QQQ", "AAPL", "MSFT", "NVDA", "TSLA", "AMD", "META", "AMZN", "GOOGL"],
        )
    )
    max_positions: int = _int("MAX_POSITIONS", 5)
    risk_per_trade_pct: float = _float("RISK_PER_TRADE_PCT", 0.01)
    daily_loss_limit_pct: float = _float("DAILY_LOSS_LIMIT_PCT", 0.03)
    enable_options: bool = _bool("ENABLE_OPTIONS", False)
    log_level: str = os.getenv("LOG_LEVEL", "INFO")

    def validate(self) -> None:
        missing = []
        if not self.alpaca_key:
            missing.append("ALPACA_API_KEY")
        if not self.alpaca_secret:
            missing.append("ALPACA_API_SECRET")
        if not self.finnhub_key:
            missing.append("FINNHUB_API_KEY")
        if missing:
            raise RuntimeError(
                f"Missing required env vars: {', '.join(missing)}. "
                "Copy .env.example -> .env and fill them in."
            )


settings = Settings()


def configure_logging() -> None:
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
