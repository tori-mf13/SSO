# SSO Day Trading Bot

A modular intraday trading system that:

- Pulls **Yahoo Finance** OHLCV data (via `yfinance`) for signal research
- Pulls **Finnhub** news, sentiment, recommendations, and earnings calendar
- Executes trades through the **Alpaca** paper-trading API (stocks + options)
- Sizes positions with fixed-fractional risk and enforces daily loss limits
- Auto-flattens before the close (intraday-only)

> Default config trades a **paper** account ($100k simulated balance). Flip
> `ALPACA_PAPER=false` only when you have explicitly tested the strategies.

## Strategies

| Strategy            | Setup                                                              |
| ------------------- | ------------------------------------------------------------------ |
| `vwap_reversion`    | Long pullbacks below VWAP with RSI < 30, target = VWAP             |
| `opening_range`     | 15-min opening-range breakout on >1.5x average OR-volume           |
| `news_momentum`     | Finnhub bullish/bearish sentiment + price/EMA confirmation         |

The engine evaluates every strategy on every watchlist symbol each scan and
picks the highest `confidence * R:R` signal per symbol. Reward-to-risk must
be at least 1.2 to fire.

## Options

When `ENABLE_OPTIONS=true` and the Alpaca account is options-approved, long
signals buy a near-ATM short-dated **call**, short signals buy a near-ATM
**put** (1 contract). A defined-risk vertical helper is also wired up
(`broker.alpaca_client.vertical_spread`) if you'd rather cap premium.

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# edit .env -> add ALPACA_API_KEY, ALPACA_API_SECRET, FINNHUB_API_KEY
```

Get free keys:

- Alpaca paper trading: <https://alpaca.markets/> (Sign up → "Paper Trading" → API Keys)
- Finnhub: <https://finnhub.io/> (free tier is fine for news/sentiment)

## Usage

```bash
# one-shot scan, prints ranked signals as JSON, no orders placed
python main.py scan

# account snapshot
python main.py account

# open positions
python main.py positions

# start the live (paper) loop - scans every 60s, flattens at 15:50
python main.py run

# emergency: cancel all open orders + close all positions
python main.py flatten
```

## Config (`.env`)

| Var                    | Purpose                                          |
| ---------------------- | ------------------------------------------------ |
| `ALPACA_API_KEY`       | Alpaca API key id                                |
| `ALPACA_API_SECRET`    | Alpaca API secret                                |
| `ALPACA_PAPER`         | `true` = paper endpoint (default)                |
| `FINNHUB_API_KEY`      | Finnhub API key                                  |
| `WATCHLIST`            | Comma-separated tickers                          |
| `MAX_POSITIONS`        | Max concurrent positions (default 5)             |
| `RISK_PER_TRADE_PCT`   | Equity fraction risked per trade (default 0.01)  |
| `DAILY_LOSS_LIMIT_PCT` | Halts trading if today's drawdown exceeds this   |
| `ENABLE_OPTIONS`       | Route signals through long calls/puts            |
| `LOG_LEVEL`            | `INFO`, `DEBUG`, etc.                            |

## Layout

```
config.py               # env-driven settings
data/yahoo.py           # Yahoo Finance via yfinance
data/finnhub_client.py  # Finnhub news / sentiment / earnings
data/indicators.py      # VWAP / RSI / ATR / EMA / OR
broker/alpaca_client.py # Alpaca trading (stocks + options)
strategies/             # signal generators
engine/risk.py          # sizing + loss limits
engine/runner.py        # main loop
main.py                 # CLI entry
```

## Disclaimer

This is research/educational software. Trading carries risk. Use the paper
endpoint until you've reviewed the strategies and run them on enough days to
trust the behavior. Do not trade real capital with a strategy you haven't
validated.
