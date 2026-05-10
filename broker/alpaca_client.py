"""Alpaca broker adapter (stocks + options, paper or live).

Uses the official `alpaca-py` SDK. The default config points at the paper
trading endpoint, which gives every account a $100k simulated balance.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import lru_cache

from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockLatestQuoteRequest, StockBarsRequest
from alpaca.data.timeframe import TimeFrame
from alpaca.trading.client import TradingClient
from alpaca.trading.enums import (
    AssetClass,
    ContractType,
    OrderClass,
    OrderSide,
    OrderStatus,
    PositionIntent,
    TimeInForce,
)
from alpaca.trading.requests import (
    GetOptionContractsRequest,
    LimitOrderRequest,
    MarketOrderRequest,
    OptionLegRequest,
)

from config import settings

log = logging.getLogger(__name__)


@dataclass
class Quote:
    symbol: str
    bid: float
    ask: float
    mid: float
    ts: datetime


@lru_cache(maxsize=1)
def trading() -> TradingClient:
    return TradingClient(settings.alpaca_key, settings.alpaca_secret, paper=settings.alpaca_paper)


@lru_cache(maxsize=1)
def stock_data() -> StockHistoricalDataClient:
    return StockHistoricalDataClient(settings.alpaca_key, settings.alpaca_secret)


# --- Account / market state -------------------------------------------------

def account_snapshot() -> dict:
    a = trading().get_account()
    return {
        "equity": float(a.equity),
        "cash": float(a.cash),
        "buying_power": float(a.buying_power),
        "daytrade_count": int(a.daytrade_count or 0),
        "portfolio_value": float(a.portfolio_value),
        "last_equity": float(a.last_equity),
        "pattern_day_trader": bool(a.pattern_day_trader),
    }


def market_is_open() -> bool:
    return bool(trading().get_clock().is_open)


# --- Quotes -----------------------------------------------------------------

def latest_quote(symbol: str) -> Quote | None:
    req = StockLatestQuoteRequest(symbol_or_symbols=symbol)
    try:
        resp = stock_data().get_stock_latest_quote(req)
    except Exception as e:  # noqa: BLE001
        log.warning("alpaca: latest_quote failed for %s: %s", symbol, e)
        return None
    q = resp.get(symbol)
    if not q:
        return None
    bid, ask = float(q.bid_price or 0), float(q.ask_price or 0)
    mid = (bid + ask) / 2.0 if bid and ask else max(bid, ask)
    return Quote(symbol=symbol, bid=bid, ask=ask, mid=mid, ts=q.timestamp)


def recent_bars(symbol: str, minutes: int = 60) -> list[dict]:
    req = StockBarsRequest(
        symbol_or_symbols=symbol,
        timeframe=TimeFrame.Minute,
        start=datetime.utcnow() - timedelta(minutes=minutes),
    )
    try:
        bars = stock_data().get_stock_bars(req).data.get(symbol, [])
    except Exception as e:  # noqa: BLE001
        log.warning("alpaca: bars failed for %s: %s", symbol, e)
        return []
    return [
        {"t": b.timestamp, "o": b.open, "h": b.high, "l": b.low, "c": b.close, "v": b.volume}
        for b in bars
    ]


# --- Stock orders -----------------------------------------------------------

def submit_bracket(
    symbol: str,
    qty: int,
    side: OrderSide,
    take_profit: float,
    stop_loss: float,
    limit_price: float | None = None,
) -> str:
    """Submit a bracket order: entry + attached take-profit + stop-loss."""
    common = dict(
        symbol=symbol,
        qty=qty,
        side=side,
        time_in_force=TimeInForce.DAY,
        order_class=OrderClass.BRACKET,
        take_profit={"limit_price": round(take_profit, 2)},
        stop_loss={"stop_price": round(stop_loss, 2)},
    )
    req = (
        LimitOrderRequest(limit_price=round(limit_price, 2), **common)
        if limit_price is not None
        else MarketOrderRequest(**common)
    )
    order = trading().submit_order(req)
    log.info("submitted %s %d %s bracket id=%s", side.value, qty, symbol, order.id)
    return str(order.id)


def close_position(symbol: str) -> None:
    try:
        trading().close_position(symbol)
        log.info("closed position %s", symbol)
    except Exception as e:  # noqa: BLE001
        log.warning("close_position %s failed: %s", symbol, e)


def open_positions() -> list[dict]:
    rows = []
    for p in trading().get_all_positions():
        rows.append(
            {
                "symbol": p.symbol,
                "qty": float(p.qty),
                "side": p.side.value if hasattr(p.side, "value") else str(p.side),
                "avg_entry": float(p.avg_entry_price),
                "market_value": float(p.market_value),
                "unrealized_pl": float(p.unrealized_pl),
                "asset_class": p.asset_class.value if hasattr(p.asset_class, "value") else str(p.asset_class),
            }
        )
    return rows


def cancel_all_open_orders() -> None:
    try:
        trading().cancel_orders()
    except Exception as e:  # noqa: BLE001
        log.warning("cancel_orders failed: %s", e)


# --- Options ----------------------------------------------------------------

def find_option_contract(
    underlying: str,
    side: ContractType,
    target_dte: int = 0,
    delta_target: float = 0.40,
) -> str | None:
    """Pick a near-the-money option contract for an intraday directional play.

    Returns the OCC symbol (e.g. AAPL250516C00190000). For 0DTE, target_dte=0
    will bias toward the nearest expiry. Without delta from Alpaca's chain,
    we approximate ATM by absolute strike distance from spot.
    """
    today = date.today()
    expiry_from = today
    expiry_to = today + timedelta(days=max(target_dte, 7))
    req = GetOptionContractsRequest(
        underlying_symbols=[underlying],
        status="active",
        expiration_date_gte=expiry_from,
        expiration_date_lte=expiry_to,
        type=side,
    )
    try:
        contracts = trading().get_option_contracts(req).option_contracts or []
    except Exception as e:  # noqa: BLE001
        log.warning("alpaca: option chain failed for %s: %s", underlying, e)
        return None
    if not contracts:
        return None

    spot = latest_quote(underlying)
    if spot is None or not spot.mid:
        return contracts[0].symbol

    # Pick the soonest expiry, then the strike closest to spot.
    soonest = min(c.expiration_date for c in contracts)
    same_expiry = [c for c in contracts if c.expiration_date == soonest]
    same_expiry.sort(key=lambda c: abs(float(c.strike_price) - spot.mid))
    log.info(
        "option pick: %s %s exp=%s strike=%s spot=%.2f delta_target=%.2f",
        underlying,
        side.value,
        soonest,
        same_expiry[0].strike_price,
        spot.mid,
        delta_target,
    )
    return same_expiry[0].symbol


def buy_option(occ_symbol: str, qty: int = 1, limit_price: float | None = None) -> str:
    """Open a long single-leg option position."""
    common = dict(
        symbol=occ_symbol,
        qty=qty,
        side=OrderSide.BUY,
        time_in_force=TimeInForce.DAY,
        position_intent=PositionIntent.BUY_TO_OPEN,
    )
    req = (
        LimitOrderRequest(limit_price=round(limit_price, 2), **common)
        if limit_price is not None
        else MarketOrderRequest(**common)
    )
    order = trading().submit_order(req)
    log.info("submitted BUY %d %s id=%s", qty, occ_symbol, order.id)
    return str(order.id)


def sell_option(occ_symbol: str, qty: int = 1, limit_price: float | None = None) -> str:
    """Close a long option position (sell-to-close)."""
    common = dict(
        symbol=occ_symbol,
        qty=qty,
        side=OrderSide.SELL,
        time_in_force=TimeInForce.DAY,
        position_intent=PositionIntent.SELL_TO_CLOSE,
    )
    req = (
        LimitOrderRequest(limit_price=round(limit_price, 2), **common)
        if limit_price is not None
        else MarketOrderRequest(**common)
    )
    order = trading().submit_order(req)
    log.info("submitted SELL %d %s id=%s", qty, occ_symbol, order.id)
    return str(order.id)


def vertical_spread(
    underlying: str,
    side: ContractType,
    long_strike_offset: float = 0.0,
    width: float = 5.0,
    qty: int = 1,
) -> str | None:
    """Open a defined-risk vertical (call debit / put debit) using a multi-leg order.

    For calls: buy near-ATM, sell strike `width` higher.
    For puts:  buy near-ATM, sell strike `width` lower.
    """
    today = date.today()
    req = GetOptionContractsRequest(
        underlying_symbols=[underlying],
        status="active",
        expiration_date_gte=today,
        expiration_date_lte=today + timedelta(days=14),
        type=side,
    )
    contracts = trading().get_option_contracts(req).option_contracts or []
    if not contracts:
        return None
    spot = latest_quote(underlying)
    if spot is None:
        return None
    soonest = min(c.expiration_date for c in contracts)
    chain = [c for c in contracts if c.expiration_date == soonest]
    chain.sort(key=lambda c: float(c.strike_price))
    long_target = spot.mid + long_strike_offset
    long_leg = min(chain, key=lambda c: abs(float(c.strike_price) - long_target))
    if side == ContractType.CALL:
        short_target = float(long_leg.strike_price) + width
    else:
        short_target = float(long_leg.strike_price) - width
    short_leg = min(chain, key=lambda c: abs(float(c.strike_price) - short_target))
    if short_leg.symbol == long_leg.symbol:
        return None

    legs = [
        OptionLegRequest(symbol=long_leg.symbol, side=OrderSide.BUY, ratio_qty=1, position_intent=PositionIntent.BUY_TO_OPEN),
        OptionLegRequest(symbol=short_leg.symbol, side=OrderSide.SELL, ratio_qty=1, position_intent=PositionIntent.SELL_TO_OPEN),
    ]
    req = MarketOrderRequest(
        qty=qty,
        order_class=OrderClass.MLEG,
        time_in_force=TimeInForce.DAY,
        legs=legs,
    )
    order = trading().submit_order(req)
    log.info(
        "submitted vertical %s %s %s/%s id=%s",
        underlying,
        side.value,
        long_leg.strike_price,
        short_leg.strike_price,
        order.id,
    )
    return str(order.id)


def has_options_enabled() -> bool:
    """Best-effort check that the account is approved for options trading."""
    try:
        a = trading().get_account()
        level = getattr(a, "options_trading_level", None) or getattr(a, "options_approved_level", 0)
        return int(level or 0) > 0
    except Exception:  # noqa: BLE001
        return False


__all__ = [
    "AssetClass",
    "ContractType",
    "OrderSide",
    "OrderStatus",
    "Quote",
    "account_snapshot",
    "buy_option",
    "cancel_all_open_orders",
    "close_position",
    "find_option_contract",
    "has_options_enabled",
    "latest_quote",
    "market_is_open",
    "open_positions",
    "recent_bars",
    "sell_option",
    "submit_bracket",
    "trading",
    "vertical_spread",
]
