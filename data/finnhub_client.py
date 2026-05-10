"""Finnhub adapter: news, sentiment, recommendations, earnings calendar."""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from functools import lru_cache

import finnhub

from config import settings

log = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _client() -> finnhub.Client:
    if not settings.finnhub_key:
        raise RuntimeError("FINNHUB_API_KEY not configured")
    return finnhub.Client(api_key=settings.finnhub_key)


def company_news(symbol: str, days: int = 3) -> list[dict]:
    today = date.today()
    start = today - timedelta(days=days)
    try:
        return _client().company_news(symbol, _from=start.isoformat(), to=today.isoformat()) or []
    except Exception as e:  # noqa: BLE001
        log.warning("finnhub: news failed for %s: %s", symbol, e)
        return []


def news_sentiment(symbol: str) -> dict:
    """Aggregated sentiment score from Finnhub (-1..1) plus buzz."""
    try:
        return _client().news_sentiment(symbol) or {}
    except Exception as e:  # noqa: BLE001
        log.warning("finnhub: sentiment failed for %s: %s", symbol, e)
        return {}


def recommendation(symbol: str) -> dict | None:
    """Most recent analyst recommendation tally."""
    try:
        recs = _client().recommendation_trends(symbol) or []
    except Exception as e:  # noqa: BLE001
        log.warning("finnhub: recommendations failed for %s: %s", symbol, e)
        return None
    return recs[0] if recs else None


def earnings_today(symbols: list[str] | None = None) -> list[str]:
    """Symbols with earnings due today (avoid trading these intraday)."""
    today = date.today().isoformat()
    try:
        cal = _client().earnings_calendar(_from=today, to=today, symbol="", international=False)
    except Exception as e:  # noqa: BLE001
        log.warning("finnhub: earnings calendar failed: %s", e)
        return []
    items = (cal or {}).get("earningsCalendar", []) or []
    syms = {row.get("symbol") for row in items if row.get("symbol")}
    if symbols:
        syms = syms.intersection(set(symbols))
    return sorted(syms)


def quote(symbol: str) -> dict:
    """Real-time quote (current, day high/low, prev close)."""
    try:
        q = _client().quote(symbol) or {}
    except Exception as e:  # noqa: BLE001
        log.warning("finnhub: quote failed for %s: %s", symbol, e)
        return {}
    return {
        "current": q.get("c"),
        "high": q.get("h"),
        "low": q.get("l"),
        "open": q.get("o"),
        "prev_close": q.get("pc"),
        "ts": datetime.utcfromtimestamp(q.get("t", 0)) if q.get("t") else None,
    }


def headline_score(symbol: str) -> float:
    """Convenience: collapse Finnhub sentiment into a single score in [-1,1].

    Uses bullishPercent - bearishPercent on the company news sentiment when
    available; falls back to 0.0 when Finnhub returns no sentiment data.
    """
    s = news_sentiment(symbol)
    sentiment = (s or {}).get("sentiment") or {}
    bull = sentiment.get("bullishPercent")
    bear = sentiment.get("bearishPercent")
    if bull is None or bear is None:
        return 0.0
    return float(bull) - float(bear)
