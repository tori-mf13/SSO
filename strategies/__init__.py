from .base import Signal, Strategy
from .vwap_reversion import VWAPReversion
from .opening_range import OpeningRangeBreakout
from .news_momentum import NewsMomentum

ALL_STRATEGIES: list[type[Strategy]] = [VWAPReversion, OpeningRangeBreakout, NewsMomentum]
