"""Position sizing and account-level risk gates."""
from __future__ import annotations

import logging
import math

from broker import alpaca_client as broker
from config import settings
from strategies.base import Signal

log = logging.getLogger(__name__)


def position_size(signal: Signal, equity: float) -> int:
    """Risk a fixed % of equity per trade. Returns number of shares (>=0)."""
    risk_dollars = equity * settings.risk_per_trade_pct
    rps = signal.risk_per_share
    if rps <= 0:
        return 0
    qty = math.floor(risk_dollars / rps)
    return max(qty, 0)


def daily_loss_breached(account: dict) -> bool:
    """True if today's drawdown vs. last_equity exceeds the configured cap."""
    last_eq = account.get("last_equity") or 0
    eq = account.get("equity") or 0
    if last_eq <= 0:
        return False
    drawdown = (last_eq - eq) / last_eq
    if drawdown >= settings.daily_loss_limit_pct:
        log.warning(
            "daily loss limit hit: -%.2f%% (cap %.2f%%)",
            drawdown * 100,
            settings.daily_loss_limit_pct * 100,
        )
        return True
    return False


def position_count_breached() -> bool:
    return len(broker.open_positions()) >= settings.max_positions
