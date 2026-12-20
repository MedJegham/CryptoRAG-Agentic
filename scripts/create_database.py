"""Create and populate the SQLite database data/crypto.db.

    schema.sql          -> tables, foreign keys, constraints, indexes
    seed_reference.sql  -> cryptocurrencies + network events
    daily_prices.csv    -> daily market data (see scripts/fetch_prices.py)

Usage: python scripts/create_database.py
"""

from __future__ import annotations

import csv
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SQL_DIR = ROOT / "data" / "sql"
DB_PATH = ROOT / "data" / "crypto.db"


def main() -> int:
    if DB_PATH.exists():
        DB_PATH.unlink()
    con = sqlite3.connect(DB_PATH)
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript((SQL_DIR / "schema.sql").read_text(encoding="utf-8"))
    con.executescript((SQL_DIR / "seed_reference.sql").read_text(encoding="utf-8"))

    ids = dict(con.execute("SELECT symbol, id FROM cryptocurrencies"))
    with (SQL_DIR / "daily_prices.csv").open(encoding="utf-8") as fh:
        rows = [(ids[r["symbol"]], r["date"], float(r["open_usd"]), float(r["high_usd"]),
                 float(r["low_usd"]), float(r["close_usd"]), float(r["volume_base"]),
                 float(r["volume_usd"]), int(r["trades"])) for r in csv.DictReader(fh)]
    con.executemany(
        "INSERT INTO daily_prices (crypto_id, date, open_usd, high_usd, low_usd, close_usd, "
        "volume_base, volume_usd, trades) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
    con.commit()

    problems = con.execute("PRAGMA foreign_key_check").fetchall()
    print(f"Database: {DB_PATH.relative_to(ROOT)}")
    for table in ("cryptocurrencies", "daily_prices", "network_events"):
        print(f"  {table:<17} {con.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]:>6} rows")
    for sym, first, last, n in con.execute(
            "SELECT c.symbol, MIN(p.date), MAX(p.date), COUNT(*) FROM daily_prices p "
            "JOIN cryptocurrencies c ON c.id = p.crypto_id GROUP BY c.symbol ORDER BY c.id"):
        print(f"  prices {sym}: {first} -> {last} ({n} days)")
    print(f"  foreign key violations: {len(problems)}")
    con.close()
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
