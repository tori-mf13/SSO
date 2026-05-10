"""Strategy interface + the Signal data class returned by each strategy."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

Side = Literal["long", "short"]


@dataclass
class Signal:
    symbol: str
    side: Side
    entry: float
    stop: float
    target: float
    confidence: float  # 0..1
    rationale: str
    strategy: str

    @property
    def risk_per_share(self) -> float:
        return abs(self.entry - self.stop)

    @property
    def reward_per_share(self) -> float:
        return abs(self.target - self.entry)

    @property
    def rr(self) -> float:
        rps = self.risk_per_share
        return self.reward_per_share / rps if rps else 0.0


class Strategy(Protocol):
    name: str

    def evaluate(self, symbol: str) -> Signal | None: ...
