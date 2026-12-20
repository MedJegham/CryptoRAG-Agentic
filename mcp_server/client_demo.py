"""Test of the MCP server with a real MCP client (stdio), then through langchain-mcp-adapters.

    python -m mcp_server.client_demo            # no LLM call
    python -m mcp_server.client_demo --ask      # also calls ask_cryptorag (uses the LLM quota)

The transcript is saved in results/mcp_demo.md.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent
SERVER = StdioServerParameters(command=sys.executable, args=["-m", "mcp_server.server"], cwd=str(ROOT))


def text_of(result) -> str:
    return "\n".join(getattr(c, "text", str(c)) for c in result.content)


async def run(ask: bool) -> str:
    log = ["# Démonstration du serveur MCP CryptoRAG", "",
           f"Serveur lancé par le client : `{' '.join([Path(SERVER.command).name, *SERVER.args])}` (transport stdio)", ""]
    async with stdio_client(SERVER) as (read, write):
        async with ClientSession(read, write) as session:
            init = await session.initialize()
            log += [f"Serveur : **{init.serverInfo.name}** (protocole {init.protocolVersion})", ""]
            tools = await session.list_tools()
            log += ["## Outils exposés", ""] + [f"- `{t.name}` : {t.description.splitlines()[0]}"
                                                for t in tools.tools] + [""]
            resources = await session.list_resources()
            log += ["## Ressources", ""] + [f"- `{r.uri}`" for r in resources.resources] + [""]

            calls = [
                ("search_documents", {"query": "double spending problem solution", "top_k": 2}),
                ("run_sql_query", {"query": "SELECT c.symbol, e.event_date, e.name FROM network_events e "
                                            "JOIN cryptocurrencies c ON c.id = e.crypto_id "
                                            "WHERE e.category = 'halving' ORDER BY e.event_date"}),
                ("run_sql_query", {"query": "DELETE FROM daily_prices"}),
                ("price_statistics", {"symbol": "ETH", "start_date": "2025-01-01", "end_date": "2025-12-31"}),
            ]
            if ask:
                calls.append(("ask_cryptorag", {"question": "Combien de pannes du réseau Solana la base "
                                                            "contient-elle et quelle est leur durée totale ?"}))
            for name, args in calls:
                result = await session.call_tool(name, args)
                out = text_of(result)
                log += [f"## Appel `{name}`", "", f"Arguments : `{args}`", "", "```", out[:1500], "```", ""]
    return "\n".join(log)


async def langchain_adapter_check() -> str:
    """Load the MCP tools as LangChain tools (what an agent would use)."""
    from langchain_mcp_adapters.client import MultiServerMCPClient
    client = MultiServerMCPClient({"cryptorag": {"command": SERVER.command, "args": SERVER.args,
                                                 "cwd": SERVER.cwd, "transport": "stdio"}})
    tools = await client.get_tools()
    sql = next(t for t in tools if t.name == "run_sql_query")
    out = await sql.ainvoke({"query": "SELECT COUNT(*) AS n FROM daily_prices"})
    return ("## Intégration LangChain (langchain-mcp-adapters)\n\n"
            f"Outils chargés comme outils LangChain : {', '.join(t.name for t in tools)}\n\n"
            f"`run_sql_query` invoqué via l'adaptateur :\n\n```\n{out}\n```\n")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ask", action="store_true")
    args = parser.parse_args()
    report = asyncio.run(run(args.ask)) + "\n" + asyncio.run(langchain_adapter_check())
    out = ROOT / "results" / "mcp_demo.md"
    out.write_text(report, encoding="utf-8")
    print(report)
    print(f"\nSaved {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
