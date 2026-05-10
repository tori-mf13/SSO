"""CLI entry point.

Subcommands:
  run        - start the live (paper) trading loop
  scan       - run a single signal scan and print results, no orders placed
  account    - print Alpaca account snapshot
  positions  - print current positions
  flatten    - cancel orders + close all positions
"""
from __future__ import annotations

import argparse
import json
import sys

from broker import alpaca_client as broker
from config import configure_logging, settings
from engine import runner
from strategies import ALL_STRATEGIES


def cmd_run(_args) -> int:
    runner.run()
    return 0


def cmd_scan(_args) -> int:
    settings.validate()
    rows = []
    for symbol in settings.watchlist:
        for cls in ALL_STRATEGIES:
            sig = cls().evaluate(symbol)
            if not sig:
                continue
            rows.append(
                {
                    "symbol": sig.symbol,
                    "side": sig.side,
                    "strategy": sig.strategy,
                    "entry": round(sig.entry, 2),
                    "stop": round(sig.stop, 2),
                    "target": round(sig.target, 2),
                    "rr": round(sig.rr, 2),
                    "confidence": sig.confidence,
                    "rationale": sig.rationale,
                }
            )
    if not rows:
        print("no signals")
        return 0
    rows.sort(key=lambda r: r["confidence"] * r["rr"], reverse=True)
    print(json.dumps(rows, indent=2))
    return 0


def cmd_account(_args) -> int:
    settings.validate()
    print(json.dumps(broker.account_snapshot(), indent=2, default=str))
    return 0


def cmd_positions(_args) -> int:
    settings.validate()
    print(json.dumps(broker.open_positions(), indent=2, default=str))
    return 0


def cmd_flatten(_args) -> int:
    settings.validate()
    runner.flatten_all()
    print("flattened")
    return 0


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    parser = argparse.ArgumentParser(prog="trader")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run").set_defaults(func=cmd_run)
    sub.add_parser("scan").set_defaults(func=cmd_scan)
    sub.add_parser("account").set_defaults(func=cmd_account)
    sub.add_parser("positions").set_defaults(func=cmd_positions)
    sub.add_parser("flatten").set_defaults(func=cmd_flatten)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
