"""Lightweight technical indicators implemented in pure pandas/numpy.

Avoids the `ta-lib` C dependency so the bot installs cleanly anywhere.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def vwap(df: pd.DataFrame) -> pd.Series:
    """Session VWAP from intraday bars. Resets each calendar day."""
    if df.empty:
        return pd.Series(dtype=float)
    typical = (df["high"] + df["low"] + df["close"]) / 3.0
    pv = typical * df["volume"]
    grouped = df.index.normalize() if hasattr(df.index, "normalize") else df.index
    cum_pv = pv.groupby(grouped).cumsum()
    cum_v = df["volume"].groupby(grouped).cumsum()
    return cum_pv / cum_v.replace(0, np.nan)


def rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    up = delta.clip(lower=0)
    down = -delta.clip(upper=0)
    roll_up = up.ewm(alpha=1 / period, adjust=False).mean()
    roll_down = down.ewm(alpha=1 / period, adjust=False).mean()
    rs = roll_up / roll_down.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high, low, close = df["high"], df["low"], df["close"]
    prev_close = close.shift(1)
    tr = pd.concat(
        [(high - low), (high - prev_close).abs(), (low - prev_close).abs()], axis=1
    ).max(axis=1)
    return tr.ewm(alpha=1 / period, adjust=False).mean()


def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()


def opening_range(df: pd.DataFrame, minutes: int = 15) -> tuple[float, float] | None:
    """High/low of the first `minutes` of the most recent session."""
    if df.empty:
        return None
    last_day = df.index[-1].date()
    today = df[df.index.date == last_day]
    if today.empty:
        return None
    cutoff = today.index[0] + pd.Timedelta(minutes=minutes)
    window = today[today.index <= cutoff]
    if window.empty:
        return None
    return float(window["high"].max()), float(window["low"].min())
