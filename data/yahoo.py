"""Yahoo Finance data adapter (yfinance).

Used for historical bars, intraday bars, and quick fundamental snapshots.
Yahoo data is delayed ~15 min and not authoritative, so the engine uses it
for signal research; live entry decisions also confirm against Alpaca's
real-time stream where available.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Iterable

import pandas as pd
import yfinance as yf

log = logging.getLogger(__name__)


def intraday_bars(symbol: str, lookback_days: int = 5, interval: str = "5m") -> pd.DataFrame:
    """Return OHLCV intraday bars indexed by tz-aware timestamp."""
    end = datetime.utcnow()
    start = end - timedelta(days=lookback_days)
    df = yf.download(
        symbol,
        start=start,
        end=end,
        interval=interval,
        progress=False,
        auto_adjust=False,
        prepost=False,
    )
    if df.empty:
        log.warning("yahoo: no intraday data for %s (%s)", symbol, interval)
        return df
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df.columns = [c.lower() for c in df.columns]
    return df


def daily_bars(symbol: str, lookback_days: int = 90) -> pd.DataFrame:
    end = datetime.utcnow()
    start = end - timedelta(days=lookback_days)
    df = yf.download(symbol, start=start, end=end, interval="1d", progress=False, auto_adjust=False)
    if df.empty:
        log.warning("yahoo: no daily data for %s", symbol)
        return df
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df.columns = [c.lower() for c in df.columns]
    return df


def last_price(symbol: str) -> float | None:
    df = intraday_bars(symbol, lookback_days=2, interval="1m")
    if df.empty:
        return None
    return float(df["close"].iloc[-1])


def fundamentals(symbol: str) -> dict:
    """Snapshot of metadata: market cap, pe, sector, etc."""
    try:
        info = yf.Ticker(symbol).info or {}
    except Exception as e:  # noqa: BLE001
        log.warning("yahoo: fundamentals failed for %s: %s", symbol, e)
        return {}
    return {
        "symbol": symbol,
        "market_cap": info.get("marketCap"),
        "pe": info.get("trailingPE"),
        "sector": info.get("sector"),
        "beta": info.get("beta"),
        "avg_volume": info.get("averageVolume"),
        "shares_float": info.get("floatShares"),
    }


def gap_pct(symbol: str) -> float | None:
    """Today's open vs. prior close gap in percent."""
    df = daily_bars(symbol, lookback_days=10)
    if len(df) < 2:
        return None
    prior_close = float(df["close"].iloc[-2])
    today_open = float(df["open"].iloc[-1])
    if prior_close == 0:
        return None
    return (today_open - prior_close) / prior_close * 100.0


def batch_intraday(symbols: Iterable[str], interval: str = "5m") -> dict[str, pd.DataFrame]:
    return {s: intraday_bars(s, interval=interval) for s in symbols}
