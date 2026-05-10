"""VWAP mean-reversion: fade extended pullbacks back to session VWAP.

Entry: price >= 0.5% below VWAP and RSI(14) < 30 on 5-minute bars,
       and the most recent bar prints higher-low (reversal candle).
Stop:  recent swing low minus 1 ATR.
Target: VWAP.
"""
from __future__ import annotations

import logging

from data import yahoo
from data.indicators import atr, rsi, vwap
from .base import Signal

log = logging.getLogger(__name__)


class VWAPReversion:
    name = "vwap_reversion"

    def __init__(self, dist_pct: float = 0.5, rsi_threshold: float = 30.0):
        self.dist_pct = dist_pct
        self.rsi_threshold = rsi_threshold

    def evaluate(self, symbol: str) -> Signal | None:
        df = yahoo.intraday_bars(symbol, lookback_days=2, interval="5m")
        if len(df) < 30:
            return None
        v = vwap(df)
        r = rsi(df["close"], 14)
        a = atr(df, 14)
        last = df.iloc[-1]
        prev = df.iloc[-2]
        last_close = float(last["close"])
        last_vwap = float(v.iloc[-1])
        last_rsi = float(r.iloc[-1])
        last_atr = float(a.iloc[-1])
        if any(map(lambda x: x != x, (last_vwap, last_rsi, last_atr))):  # NaN guard
            return None
        dist = (last_vwap - last_close) / last_vwap * 100.0
        if dist < self.dist_pct:
            return None
        if last_rsi >= self.rsi_threshold:
            return None
        # Reversal confirmation: current low > prev low and current close > current open.
        if not (float(last["low"]) > float(prev["low"]) and last_close > float(last["open"])):
            return None
        stop = float(last["low"]) - last_atr
        target = last_vwap
        if target <= last_close:
            return None
        confidence = min(1.0, (self.rsi_threshold - last_rsi) / self.rsi_threshold + dist / 5.0)
        return Signal(
            symbol=symbol,
            side="long",
            entry=last_close,
            stop=stop,
            target=target,
            confidence=round(confidence, 3),
            rationale=f"{dist:.2f}% below VWAP, RSI={last_rsi:.1f}",
            strategy=self.name,
        )
