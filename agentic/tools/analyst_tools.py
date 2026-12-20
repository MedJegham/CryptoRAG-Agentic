"""Tools of the additional agent: the quantitative analyst.

LLMs are unreliable at arithmetic and SQLite has no standard deviation, so the
financial indicators are computed deterministically in Python (pandas / numpy)
from the read-only database. The LLM only chooses the computation and explains it.
"""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd
from langchain_core.tools import tool

from agentic.tools.sql_tools import connect_readonly

SYMBOLS = ("BTC", "ETH", "SOL")


def _check_symbol(symbol: str) -> str:
    sym = (symbol or "").upper().strip()
    if sym not in SYMBOLS:
        raise ValueError(f"unknown symbol {symbol!r}; use one of {', '.join(SYMBOLS)}")
    return sym


def _check_date(value: str, name: str) -> str:
    try:
        return date.fromisoformat(value).isoformat()
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be an ISO date YYYY-MM-DD, got {value!r}") from None


def load_prices(symbol: str, start: str | None = None, end: str | None = None) -> pd.DataFrame:
    sym = _check_symbol(symbol)
    con = connect_readonly()
    try:
        df = pd.read_sql_query(
            "SELECT p.date, p.close_usd, p.volume_usd FROM daily_prices p "
            "JOIN cryptocurrencies c ON c.id = p.crypto_id WHERE c.symbol = ? "
            "AND p.date >= COALESCE(?, '0000') AND p.date <= COALESCE(?, '9999') ORDER BY p.date",
            con, params=(sym, start, end))
    finally:
        con.close()
    df["date"] = pd.to_datetime(df["date"])
    return df.set_index("date")


def compute_statistics(symbol: str, start_date: str, end_date: str) -> dict:
    sym = _check_symbol(symbol)
    start, end = _check_date(start_date, "start_date"), _check_date(end_date, "end_date")
    df = load_prices(sym, start, end)
    if len(df) < 2:
        raise ValueError(f"not enough price data for {sym} between {start} and {end} "
                         "(prices are available from 2021-01-01)")
    close = df["close_usd"]
    log_ret = np.log(close).diff().dropna()
    drawdown = close / close.cummax() - 1
    return {
        "symbol": sym,
        "period": f"{close.index[0].date()} -> {close.index[-1].date()}",
        "days": int(len(close)),
        "first_close_usd": round(float(close.iloc[0]), 4),
        "last_close_usd": round(float(close.iloc[-1]), 4),
        "total_return_pct": round(float(close.iloc[-1] / close.iloc[0] - 1) * 100, 2),
        "min_close_usd": round(float(close.min()), 4),
        "min_close_date": str(close.idxmin().date()),
        "max_close_usd": round(float(close.max()), 4),
        "max_close_date": str(close.idxmax().date()),
        "mean_close_usd": round(float(close.mean()), 4),
        "annualized_volatility_pct": round(float(log_ret.std() * np.sqrt(365)) * 100, 2),
        "max_drawdown_pct": round(float(drawdown.min()) * 100, 2),
        "avg_daily_volume_usd": round(float(df["volume_usd"].mean()), 0),
    }


def compute_comparison(symbols: list[str], start_date: str, end_date: str) -> dict:
    syms = [_check_symbol(s) for s in symbols]
    if len(syms) < 2:
        raise ValueError("give at least two symbols")
    stats = [compute_statistics(s, start_date, end_date) for s in syms]
    returns = pd.DataFrame({s: np.log(load_prices(s, start_date, end_date)["close_usd"]).diff()
                            for s in syms}).dropna()
    corr = returns.corr().round(3)
    return {"statistics": stats,
            "daily_return_correlation": {a: {b: float(corr.loc[a, b]) for b in syms} for a in syms}}


def _close_on_or_before(df: pd.DataFrame, day: pd.Timestamp) -> tuple[str, float] | None:
    sub = df.loc[:day]
    if sub.empty:
        return None
    return str(sub.index[-1].date()), float(sub["close_usd"].iloc[-1])


def compute_event_impact(symbol: str, category: str | None = None, event_name: str | None = None,
                         window_days: int = 7) -> dict:
    sym = _check_symbol(symbol)
    window_days = max(1, min(int(window_days), 90))
    con = connect_readonly()
    try:
        query = ("SELECT e.event_date, e.name, e.category FROM network_events e "
                 "JOIN cryptocurrencies c ON c.id = e.crypto_id WHERE c.symbol = ?")
        params: list = [sym]
        if category:
            query += " AND e.category = ?"
            params.append(category.lower().strip())
        if event_name:
            query += " AND lower(e.name) LIKE ?"
            params.append(f"%{event_name.lower().strip()}%")
        events = con.execute(query + " ORDER BY e.event_date", params).fetchall()
    finally:
        con.close()
    if not events:
        raise ValueError("no matching event in network_events (check category or name)")

    prices = load_prices(sym)
    first_day = prices.index[0]
    rows, skipped = [], []
    for ev_date, name, cat in events:
        day = pd.Timestamp(ev_date)
        before_day = day - timedelta(days=window_days)
        after_day = day + timedelta(days=window_days)
        if before_day < first_day or after_day > prices.index[-1]:
            skipped.append(f"{ev_date} {name} (outside price history)")
            continue
        before = _close_on_or_before(prices, before_day)
        on = _close_on_or_before(prices, day)
        after = _close_on_or_before(prices, after_day)
        rows.append({
            "event_date": ev_date, "event": name, "category": cat,
            "close_before_usd": round(before[1], 4), "close_event_day_usd": round(on[1], 4),
            "close_after_usd": round(after[1], 4),
            "change_before_to_event_pct": round((on[1] / before[1] - 1) * 100, 2),
            "change_event_to_after_pct": round((after[1] / on[1] - 1) * 100, 2),
            "change_before_to_after_pct": round((after[1] / before[1] - 1) * 100, 2),
        })
    result: dict = {"symbol": sym, "window_days": window_days, "events_measured": len(rows)}
    if rows:   # averages first: they must survive any truncation of the evidence text
        for key in ("change_before_to_event_pct", "change_event_to_after_pct", "change_before_to_after_pct"):
            result[f"average_{key}"] = round(float(np.mean([r[key] for r in rows])), 2)
    result.update(events=rows, skipped=skipped)
    return result


def _as_evidence(title: str, key: str, payload: dict) -> tuple[str, list[dict]]:
    import json
    text = json.dumps(payload, ensure_ascii=False, separators=(", ", ": "))
    return text, [{"type": "analysis", "key": key, "title": title, "content": text, "data": payload}]


def _safe(fn, title: str, key: str, **kwargs) -> tuple[str, list[dict]]:
    try:
        return _as_evidence(title, key, fn(**kwargs))
    except Exception as exc:
        return f"ANALYSIS ERROR: {exc}", []


@tool(response_format="content_and_artifact")
def price_statistics(symbol: str, start_date: str, end_date: str) -> tuple[str, list[dict]]:
    """Compute market indicators for BTC, ETH or SOL between two ISO dates (YYYY-MM-DD):
    total return %, min / max / mean close, annualized volatility % (daily log returns x sqrt(365)),
    maximum drawdown %, average daily volume. Price data cover 2021-01-01 onwards."""
    return _safe(compute_statistics, f"Statistiques {symbol.upper()} {start_date} → {end_date}",
                 f"stats:{symbol.upper()}:{start_date}:{end_date}",
                 symbol=symbol, start_date=start_date, end_date=end_date)


@tool(response_format="content_and_artifact")
def compare_assets(symbols: list[str], start_date: str, end_date: str) -> tuple[str, list[dict]]:
    """Compare several assets (e.g. ["BTC", "ETH", "SOL"]) over the same period: statistics of
    each asset and correlation matrix of daily log returns."""
    return _safe(compute_comparison, f"Comparaison {', '.join(s.upper() for s in symbols)} "
                 f"{start_date} → {end_date}", f"compare:{','.join(symbols)}:{start_date}:{end_date}",
                 symbols=symbols, start_date=start_date, end_date=end_date)


@tool(response_format="content_and_artifact")
def event_price_impact(symbol: str, category: str = "", event_name: str = "",
                       window_days: int = 7) -> tuple[str, list[dict]]:
    """Measure the price change of an asset around events stored in network_events: close
    `window_days` before the event, on the event day and `window_days` after, plus the average
    change. Filter by category ('halving', 'upgrade', 'outage', 'regulation', 'market', 'fork',
    'launch') and/or a part of the event name (e.g. 'Merge', 'Dencun')."""
    return _safe(compute_event_impact, f"Impact des événements {symbol.upper()} "
                 f"{category or event_name or ''} (±{window_days} j)",
                 f"impact:{symbol.upper()}:{category}:{event_name}:{window_days}",
                 symbol=symbol, category=category or None, event_name=event_name or None,
                 window_days=window_days)
