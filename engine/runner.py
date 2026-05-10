"""Main trading loop: scan watchlist, score signals, place orders.

Run as `python -m engine.runner` or via `main.py`. Uses paper trading by
default. The loop sleeps between scans and exits all positions before the
close to keep the bot intraday-only.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, time as dtime

from alpaca.trading.enums import ContractType, OrderSide

from broker import alpaca_client as broker
from config import settings
from data import finnhub_client
from engine import risk
from strategies import ALL_STRATEGIES
from strategies.base import Signal

log = logging.getLogger(__name__)

SCAN_INTERVAL_SEC = 60
FLATTEN_AT = dtime(15, 50)  # 15:50 ET


def best_signal(symbol: str) -> Signal | None:
    """Pick the highest-confidence signal across all strategies for one symbol."""
    candidates: list[Signal] = []
    for cls in ALL_STRATEGIES:
        try:
            sig = cls().evaluate(symbol)
        except Exception as e:  # noqa: BLE001
            log.warning("%s eval failed for %s: %s", cls.__name__, symbol, e)
            continue
        if sig and sig.rr >= 1.2:
            candidates.append(sig)
    if not candidates:
        return None
    return max(candidates, key=lambda s: s.confidence * s.rr)


def execute_signal(sig: Signal, equity: float, held_symbols: set[str]) -> None:
    if sig.symbol in held_symbols:
        log.info("skip %s: already holding", sig.symbol)
        return

    qty = risk.position_size(sig, equity)
    if qty <= 0:
        log.info("skip %s: position size 0 (risk too tight)", sig.symbol)
        return

    side = OrderSide.BUY if sig.side == "long" else OrderSide.SELL
    log.info(
        "TRADE %s %s qty=%d entry=%.2f stop=%.2f target=%.2f conf=%.2f rr=%.2f [%s] %s",
        side.value,
        sig.symbol,
        qty,
        sig.entry,
        sig.stop,
        sig.target,
        sig.confidence,
        sig.rr,
        sig.strategy,
        sig.rationale,
    )

    if settings.enable_options and broker.has_options_enabled():
        contract_type = ContractType.CALL if sig.side == "long" else ContractType.PUT
        occ = broker.find_option_contract(sig.symbol, contract_type, target_dte=1)
        if occ:
            broker.buy_option(occ, qty=1)
            return
        log.info("options enabled but no contract found for %s, falling back to shares", sig.symbol)

    broker.submit_bracket(
        symbol=sig.symbol,
        qty=qty,
        side=side,
        take_profit=sig.target,
        stop_loss=sig.stop,
    )


def scan_once() -> None:
    if not broker.market_is_open():
        log.info("market closed - sleeping")
        return

    account = broker.account_snapshot()
    log.info(
        "account: equity=$%.2f cash=$%.2f bp=$%.2f dt_count=%d",
        account["equity"],
        account["cash"],
        account["buying_power"],
        account["daytrade_count"],
    )

    if risk.daily_loss_breached(account):
        log.warning("daily loss limit reached, flattening and halting for the day")
        flatten_all()
        return

    if datetime.now().time() >= FLATTEN_AT:
        log.info("end-of-day flatten")
        flatten_all()
        return

    if risk.position_count_breached():
        log.info("max positions reached (%d), no new entries", settings.max_positions)
        return

    held = {p["symbol"] for p in broker.open_positions()}

    earnings_today = set(finnhub_client.earnings_today(settings.watchlist))
    if earnings_today:
        log.info("skipping symbols with earnings today: %s", sorted(earnings_today))

    for symbol in settings.watchlist:
        if symbol in earnings_today:
            continue
        sig = best_signal(symbol)
        if not sig:
            continue
        execute_signal(sig, account["equity"], held)
        held.add(symbol)
        if risk.position_count_breached():
            break


def flatten_all() -> None:
    broker.cancel_all_open_orders()
    for p in broker.open_positions():
        broker.close_position(p["symbol"])


def run() -> None:
    settings.validate()
    log.info(
        "starting trading bot - paper=%s watchlist=%s options=%s",
        settings.alpaca_paper,
        settings.watchlist,
        settings.enable_options,
    )
    while True:
        try:
            scan_once()
        except KeyboardInterrupt:
            log.info("interrupted, flattening")
            flatten_all()
            break
        except Exception as e:  # noqa: BLE001
            log.exception("scan_once failed: %s", e)
        time.sleep(SCAN_INTERVAL_SEC)


if __name__ == "__main__":
    from config import configure_logging

    configure_logging()
    run()
