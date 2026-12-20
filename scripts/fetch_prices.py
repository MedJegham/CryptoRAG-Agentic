"""Download real daily prices (Binance public market-data API, no key) into a CSV.

The CSV is archived in data/sql/daily_prices.csv so the database can be rebuilt
offline and the data are traceable. Usage:

    python scripts/fetch_prices.py                    # 2021-01-01 -> yesterday (UTC)
    python scripts/fetch_prices.py --start 2022-01-01
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "sql" / "daily_prices.csv"
API = "https://data-api.binance.vision/api/v3/klines"
PAIRS = {"BTC": "BTCUSDT", "ETH": "ETHUSDT", "SOL": "SOLUSDT"}


def to_ms(day: datetime) -> int:
    return int(day.replace(tzinfo=timezone.utc).timestamp() * 1000)


def fetch_pair(pair: str, start: datetime, end: datetime) -> list[list]:
    rows, cursor = [], to_ms(start)
    end_ms = to_ms(end)
    with httpx.Client(timeout=30) as client:
        while cursor < end_ms:
            resp = client.get(API, params={"symbol": pair, "interval": "1d",
                                           "startTime": cursor, "endTime": end_ms, "limit": 1000})
            resp.raise_for_status()
            batch = resp.json()
            if not batch:
                break
            rows.extend(batch)
            cursor = batch[-1][0] + 86_400_000
            time.sleep(0.3)
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", default="2021-01-01")
    args = parser.parse_args()
    start = datetime.strptime(args.start, "%Y-%m-%d")
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
    end = today - timedelta(milliseconds=1)  # only fully closed daily candles

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["symbol", "date", "open_usd", "high_usd", "low_usd", "close_usd",
                         "volume_base", "volume_usd", "trades"])
        for symbol, pair in PAIRS.items():
            klines = fetch_pair(pair, start, end)
            for k in klines:
                day = datetime.fromtimestamp(k[0] / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
                writer.writerow([symbol, day, k[1], k[2], k[3], k[4], k[5], k[7], k[8]])
            first = datetime.fromtimestamp(klines[0][0] / 1000, tz=timezone.utc).date()
            last = datetime.fromtimestamp(klines[-1][0] / 1000, tz=timezone.utc).date()
            print(f"{pair}: {len(klines)} days ({first} -> {last})")
    print(f"Saved {OUT.relative_to(ROOT)} (source: {API}, retrieved {today.date()})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
