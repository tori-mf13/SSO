"""News-driven momentum: Finnhub sentiment + price confirmation.

Entry: Finnhub bullish sentiment > 0.55 AND today's price is above the
       prior close AND price is above the 20-period EMA on 5-min bars.
Stop:  EMA(20) on the entry bar.
Target: 2R from entry.
"""
from __future__ import annotations

import logging

from data import finnhub_client, yahoo
from data.indicators import ema
from .base import Signal

log = logging.getLogger(__name__)


class NewsMomentum:
    name = "news_momentum"

    def __init__(self, sentiment_threshold: float = 0.55):
        self.sentiment_threshold = sentiment_threshold

    def evaluate(self, symbol: str) -> Signal | None:
        s = finnhub_client.news_sentiment(symbol).get("sentiment", {}) or {}
        bull = s.get("bullishPercent")
        bear = s.get("bearishPercent")
        if bull is None:
            return None
        if bull < self.sentiment_threshold:
            # Allow a strong bearish signal too.
            if bear is None or bear < self.sentiment_threshold:
                return None
            side = "short"
        else:
            side = "long"

        df = yahoo.intraday_bars(symbol, lookback_days=2, interval="5m")
        if len(df) < 25:
            return None
        e20 = ema(df["close"], 20)
        last = df.iloc[-1]
        last_close = float(last["close"])
        last_ema = float(e20.iloc[-1])
        if last_ema != last_ema:
            return None

        daily = yahoo.daily_bars(symbol, lookback_days=5)
        if len(daily) < 2:
            return None
        prior_close = float(daily["close"].iloc[-2])

        if side == "long":
            if not (last_close > prior_close and last_close > last_ema):
                return None
            stop = last_ema
            risk = last_close - stop
            if risk <= 0:
                return None
            target = last_close + 2 * risk
            confidence = min(1.0, float(bull))
            return Signal(
                symbol=symbol,
                side="long",
                entry=last_close,
                stop=stop,
                target=target,
                confidence=round(confidence, 3),
                rationale=f"bull sentiment={bull:.2f}, above prior close & EMA20",
                strategy=self.name,
            )

        # short
        if not (last_close < prior_close and last_close < last_ema):
            return None
        stop = last_ema
        risk = stop - last_close
        if risk <= 0:
            return None
        target = last_close - 2 * risk
        confidence = min(1.0, float(bear))
        return Signal(
            symbol=symbol,
            side="short",
            entry=last_close,
            stop=stop,
            target=target,
            confidence=round(confidence, 3),
            rationale=f"bear sentiment={bear:.2f}, below prior close & EMA20",
            strategy=self.name,
        )
