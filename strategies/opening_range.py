"""Opening Range Breakout (ORB) - 15 min OR, breakout entry on volume.

Entry: close above OR-high (long) or below OR-low (short) with volume >
       1.5x the average bar volume of the OR window.
Stop:  opposite OR boundary.
Target: 1R extension (= range width) beyond entry.
"""
from __future__ import annotations

import logging

from data import yahoo
from data.indicators import atr, opening_range
from .base import Signal

log = logging.getLogger(__name__)


class OpeningRangeBreakout:
    name = "opening_range"

    def __init__(self, or_minutes: int = 15, volume_mult: float = 1.5):
        self.or_minutes = or_minutes
        self.volume_mult = volume_mult

    def evaluate(self, symbol: str) -> Signal | None:
        df = yahoo.intraday_bars(symbol, lookback_days=2, interval="5m")
        if len(df) < 10:
            return None
        rng = opening_range(df, minutes=self.or_minutes)
        if not rng:
            return None
        or_high, or_low = rng
        today = df[df.index.date == df.index[-1].date()]
        or_window = today.iloc[: max(1, self.or_minutes // 5)]
        avg_or_vol = float(or_window["volume"].mean()) if len(or_window) else 0.0
        last = today.iloc[-1]
        last_close = float(last["close"])
        last_vol = float(last["volume"])
        a = atr(df, 14).iloc[-1]
        if a != a:  # NaN
            return None
        width = or_high - or_low
        if width <= 0 or avg_or_vol <= 0:
            return None
        if last_vol < self.volume_mult * avg_or_vol:
            return None
        if last_close > or_high:
            entry = last_close
            stop = or_low
            target = entry + width
            return Signal(
                symbol=symbol,
                side="long",
                entry=entry,
                stop=stop,
                target=target,
                confidence=min(1.0, last_vol / (avg_or_vol * 3)),
                rationale=f"break above OR-high {or_high:.2f} on {last_vol/avg_or_vol:.1f}x vol",
                strategy=self.name,
            )
        if last_close < or_low:
            entry = last_close
            stop = or_high
            target = entry - width
            return Signal(
                symbol=symbol,
                side="short",
                entry=entry,
                stop=stop,
                target=target,
                confidence=min(1.0, last_vol / (avg_or_vol * 3)),
                rationale=f"break below OR-low {or_low:.2f} on {last_vol/avg_or_vol:.1f}x vol",
                strategy=self.name,
            )
        return None
