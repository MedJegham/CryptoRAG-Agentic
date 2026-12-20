"""SQL Retrieval tool: read-only access to data/crypto.db.

Read-only access is enforced by four independent layers:
1. validate_sql(): a single SELECT / WITH statement, no write or admin keyword;
2. the database is opened with the SQLite URI flag mode=ro;
3. a SQLite authorizer rejects any action other than reading;
4. a progress handler aborts queries running longer than SQL_TIMEOUT_S.
"""

from __future__ import annotations

import re
import sqlite3
import time

from langchain_core.tools import tool

from agentic import config

FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|attach|detach|pragma|vacuum|reindex|truncate|"
    r"grant|revoke|replace\s+into|load_extension)\b", re.I)

_ALLOWED_ACTIONS = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION}
if hasattr(sqlite3, "SQLITE_RECURSIVE"):
    _ALLOWED_ACTIONS.add(sqlite3.SQLITE_RECURSIVE)


class SQLSafetyError(ValueError):
    """The query is not a single read-only SELECT statement."""


def _strip_comments(sql: str) -> str:
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)
    return re.sub(r"--[^\n]*", " ", sql)


def validate_sql(sql: str) -> str:
    """Return the cleaned query or raise SQLSafetyError."""
    if not sql or not sql.strip():
        raise SQLSafetyError("Empty query.")
    cleaned = _strip_comments(sql).strip().rstrip(";").strip()
    if ";" in cleaned:
        raise SQLSafetyError("Only one statement is allowed.")
    if not re.match(r"^(select|with)\b", cleaned, re.I):
        raise SQLSafetyError("Only SELECT queries are allowed (read-only access).")
    match = FORBIDDEN.search(cleaned)
    if match:
        raise SQLSafetyError(f"Forbidden keyword: {match.group(0).upper()} (read-only access).")
    return cleaned


def _authorizer(action, arg1, arg2, db_name, trigger):
    return sqlite3.SQLITE_OK if action in _ALLOWED_ACTIONS else sqlite3.SQLITE_DENY


def connect_readonly() -> sqlite3.Connection:
    if not config.DB_PATH.exists():
        raise FileNotFoundError(f"{config.DB_PATH.name} not found: run scripts/create_database.py")
    con = sqlite3.connect(f"file:{config.DB_PATH.as_posix()}?mode=ro", uri=True,
                          check_same_thread=False)
    con.set_authorizer(_authorizer)
    return con


def execute_readonly(sql: str, max_rows: int = config.SQL_MAX_ROWS) -> dict:
    """Run a validated read-only query; returns columns, rows and metadata."""
    query = validate_sql(sql)
    if "sql" in config.FAULTS:                      # simulated failure (functional tests)
        raise sqlite3.OperationalError("database is locked")
    con = connect_readonly()
    deadline = time.monotonic() + config.SQL_TIMEOUT_S
    con.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 10_000)
    try:
        cur = con.execute(query)
        columns = [d[0] for d in cur.description or []]
        rows = cur.fetchmany(max_rows + 1)
    finally:
        con.close()
    truncated = len(rows) > max_rows
    return {"query": query, "columns": columns, "rows": [list(r) for r in rows[:max_rows]],
            "row_count": min(len(rows), max_rows), "truncated": truncated}


def _format_table(result: dict) -> str:
    if not result["rows"]:
        return "(0 rows)"
    lines = [" | ".join(result["columns"])]
    for row in result["rows"]:
        lines.append(" | ".join("NULL" if v is None else (f"{v:.6g}" if isinstance(v, float) else str(v))
                                for v in row))
    if result["truncated"]:
        lines.append(f"... truncated to {config.SQL_MAX_ROWS} rows: aggregate or add LIMIT.")
    return "\n".join(lines)


def run_query(sql: str) -> tuple[str, list[dict]]:
    """Plain function (also exposed through MCP): returns (text for the LLM, evidence items)."""
    try:
        result = execute_readonly(sql)
    except SQLSafetyError as exc:
        return f"REFUSED: {exc}", []
    except sqlite3.DatabaseError as exc:
        msg = str(exc)
        if "interrupted" in msg:
            msg = f"query interrupted after {config.SQL_TIMEOUT_S:.0f}s"
        elif "not authorized" in msg:
            msg = "not authorized (read-only access)"
        return f"SQL ERROR: {msg}. Check table/column names against the schema and retry.", []
    except Exception as exc:
        return f"ERROR: {exc}", []
    evidence = [{
        "type": "sql",
        "key": result["query"],
        "title": "Base SQL crypto.db",
        "query": result["query"],
        "columns": result["columns"],
        "rows": result["rows"],
        "row_count": result["row_count"],
        "truncated": result["truncated"],
        "content": _format_table(result),
    }]
    return f"{result['row_count']} row(s)\n{_format_table(result)}", evidence


_SCHEMA_TEMPLATE = """SQLite database crypto.db (read-only):

cryptocurrencies(id INTEGER PK, symbol TEXT 'BTC'|'ETH'|'SOL', name TEXT 'Bitcoin'|'Ethereum'|'Solana',
    launch_date TEXT 'YYYY-MM-DD', consensus_mechanism TEXT, max_supply REAL (NULL = no cap), creator TEXT,
    block_time_seconds REAL, whitepaper_url TEXT, market_pair TEXT)
daily_prices(id INTEGER PK, crypto_id INTEGER FK -> cryptocurrencies.id, date TEXT 'YYYY-MM-DD' (UTC day),
    open_usd REAL, high_usd REAL, low_usd REAL, close_usd REAL, volume_base REAL, volume_usd REAL, trades INTEGER)
    -- one row per asset and day from {first_price} to {last_price} (Binance spot, USDT ~ USD)
network_events(id INTEGER PK, crypto_id INTEGER FK -> cryptocurrencies.id, event_date TEXT 'YYYY-MM-DD',
    name TEXT, category TEXT in ('launch','upgrade','halving','fork','outage','regulation','market'),
    description TEXT, block_height INTEGER, duration_hours REAL (outages only), source_url TEXT)
    -- {n_events} events from {first_event} to {last_event} (halvings, upgrades such as The Merge / Dencun, Solana outages, ETFs...)

Tips: dates are TEXT, use strftime('%Y', date) / BETWEEN 'YYYY-MM-DD' AND 'YYYY-MM-DD'; join on crypto_id;
prices exist only from {first_price}."""


def schema_description() -> str:
    """Schema given to the SQL agent (date ranges read from the database)."""
    try:
        con = connect_readonly()
        first_price, last_price = con.execute("SELECT MIN(date), MAX(date) FROM daily_prices").fetchone()
        n_events, first_event, last_event = con.execute(
            "SELECT COUNT(*), MIN(substr(event_date, 1, 4)), MAX(substr(event_date, 1, 4)) FROM network_events"
        ).fetchone()
        con.close()
    except Exception:
        first_price = last_price = first_event = last_event = "?"
        n_events = "?"
    return _SCHEMA_TEMPLATE.format(first_price=first_price, last_price=last_price, n_events=n_events,
                                   first_event=first_event, last_event=last_event)


@tool(response_format="content_and_artifact")
def run_sql(query: str) -> tuple[str, list[dict]]:
    """Execute ONE read-only SQLite SELECT query on crypto.db and return the rows (max 30).
    Use joins on crypto_id, filters and aggregations (COUNT, AVG, MIN, MAX, SUM, GROUP BY)."""
    return run_query(query)
