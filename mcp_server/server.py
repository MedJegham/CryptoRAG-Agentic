"""MCP server (bonus): exposes the CryptoRAG tools through the Model Context Protocol.

Any MCP client (Claude Desktop, Claude Code, an IDE, LangChain via
langchain-mcp-adapters...) can use the document retriever, the read-only SQL
database, the quantitative analysis and the web search - or the whole
multi-agent assistant.

Run (stdio transport):   python -m mcp_server.server
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mcp.server.fastmcp import FastMCP  # noqa: E402

from agentic.tools import analyst_tools  # noqa: E402
from agentic.tools.doc_tools import search_corpus  # noqa: E402
from agentic.tools.sql_tools import run_query, schema_description  # noqa: E402
from agentic.tools.web_tools import search_web  # noqa: E402

mcp = FastMCP("cryptorag", instructions=(
    "CryptoRAG tools about Bitcoin, Ethereum and Solana: document corpus (whitepapers, Solana docs), "
    "read-only SQL database of daily prices and network events, quantitative analysis, web search."))


@mcp.tool()
def search_documents(query: str, top_k: int = 4) -> str:
    """Semantic search in the CryptoRAG corpus (Bitcoin and Ethereum whitepapers, Solana documentation).
    Write the query in English. Returns passages with document, page/section and similarity."""
    return search_corpus(query, top_k=max(1, min(top_k, 8)))[0]


@mcp.tool()
def get_database_schema() -> str:
    """Schema of the read-only SQLite database (cryptocurrencies, daily_prices, network_events)."""
    return schema_description()


@mcp.tool()
def run_sql_query(query: str) -> str:
    """Execute ONE read-only SELECT query on the CryptoRAG database (max 30 rows).
    Write statements are refused."""
    return run_query(query)[0]


@mcp.tool()
def price_statistics(symbol: str, start_date: str, end_date: str) -> dict:
    """Return, volatility, drawdown, min/max of BTC, ETH or SOL between two ISO dates (YYYY-MM-DD)."""
    try:
        return analyst_tools.compute_statistics(symbol, start_date, end_date)
    except ValueError as exc:
        return {"error": str(exc)}


@mcp.tool()
def web_search(query: str, recent: bool = False) -> str:
    """Web search (DuckDuckGo metasearch). recent=True searches news of the last month."""
    return search_web(query, recent=recent)[0]


@mcp.tool()
def ask_cryptorag(question: str) -> dict:
    """Ask the full CryptoRAG multi-agent assistant (orchestrator + Doc/SQL/Web/Analyst agents,
    Reflection, guardrails). Returns the answer, its sources and cost metrics. Slow (10-60 s)."""
    from agentic.runner import ask
    res = ask(question)
    return {
        "answer": res["answer"],
        "status": res["status"],
        "agents_used": res["agents_used"],
        "sources": [{"id": s["id"], "type": s["type"], "title": s.get("title"),
                     "where": s.get("location") or s.get("url") or s.get("query")} for s in res["sources"]],
        "latency_s": res["latency_s"],
        "llm_calls": res["usage"]["llm_calls"],
    }


@mcp.resource("cryptorag://schema")
def schema_resource() -> str:
    """Database schema as an MCP resource."""
    return schema_description()


if __name__ == "__main__":
    mcp.run()          # stdio transport
