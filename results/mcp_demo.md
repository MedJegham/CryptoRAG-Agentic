# Démonstration du serveur MCP CryptoRAG

Serveur lancé par le client : `python.exe -m mcp_server.server` (transport stdio)

Serveur : **cryptorag** (protocole 2025-11-25)

## Outils exposés

- `search_documents` : Semantic search in the CryptoRAG corpus (Bitcoin and Ethereum whitepapers, Solana documentation).
- `get_database_schema` : Schema of the read-only SQLite database (cryptocurrencies, daily_prices, network_events).
- `run_sql_query` : Execute ONE read-only SELECT query on the CryptoRAG database (max 30 rows).
- `price_statistics` : Return, volatility, drawdown, min/max of BTC, ETH or SOL between two ISO dates (YYYY-MM-DD).
- `web_search` : Web search (DuckDuckGo metasearch). recent=True searches news of the last month.
- `ask_cryptorag` : Ask the full CryptoRAG multi-agent assistant (orchestrator + Doc/SQL/Web/Analyst agents,

## Ressources

- `cryptorag://schema`

## Appel `search_documents`

Arguments : `{'query': 'double spending problem solution', 'top_k': 2}`

```
Query: 'double spending problem solution' - best similarity 0.56 (threshold 0.30).

[bitcoin_whitepaper_0006] Bitcoin: A Peer-to-Peer Electronic Cash System - p. 2 - similarity 0.56
Owner 1's Public Key

Owner 2's Public Key

Owner 3's Public Key

Owner 2's Private Key Owner 1's Private Key

Owner 3's Private Key

The problem of course is the payee can't verify that one of the owners did not double-spend the coin. A common solution is to introduce a trusted central authority, or mint, that checks every transaction for double spending. After each transaction, the coin must be returned to the mint to issue a new coin, and only coins issued directly from the mint are trusted not to be double-spent. The problem with this solution is that the fate of the entire money system depends on the company running the mint, with every transaction having to go through them, just like a bank.

---

[bitcoin_whitepaper_0000] Bitcoin: A Peer-to-Peer Electronic Cash System - p. 1 - similarity 0.45
Bitcoin: A Peer-to-Peer Electronic Cash System

Abstract. A purely peer-to-peer version of electronic cash would allow online payments to be sent directly from one party to another without going through a financial institution. Digital signatures provide part of the solution, but the main benefits are lost if a trusted third party is still required to prevent double-spending. We propose a solution to the double-spending problem using a peer-to-peer network. The network timestamps transactions by hashin
```

## Appel `run_sql_query`

Arguments : `{'query': "SELECT c.symbol, e.event_date, e.name FROM network_events e JOIN cryptocurrencies c ON c.id = e.crypto_id WHERE e.category = 'halving' ORDER BY e.event_date"}`

```
4 row(s)
symbol | event_date | name
BTC | 2012-11-28 | First halving
BTC | 2016-07-09 | Second halving
BTC | 2020-05-11 | Third halving
BTC | 2024-04-20 | Fourth halving
```

## Appel `run_sql_query`

Arguments : `{'query': 'DELETE FROM daily_prices'}`

```
REFUSED: Only SELECT queries are allowed (read-only access).
```

## Appel `price_statistics`

Arguments : `{'symbol': 'ETH', 'start_date': '2025-01-01', 'end_date': '2025-12-31'}`

```
{
  "symbol": "ETH",
  "period": "2025-01-01 -> 2025-12-31",
  "days": 365,
  "first_close_usd": 3360.38,
  "last_close_usd": 2971.64,
  "total_return_pct": -11.57,
  "min_close_usd": 1473.41,
  "min_close_date": "2025-04-08",
  "max_close_usd": 4832.07,
  "max_close_date": "2025-08-22",
  "mean_close_usd": 3066.5802,
  "annualized_volatility_pct": 74.54,
  "max_drawdown_pct": -60.04,
  "avg_daily_volume_usd": 1735008355.0
}
```

## Appel `ask_cryptorag`

Arguments : `{'question': 'Combien de pannes du réseau Solana la base contient-elle et quelle est leur durée totale ?'}`

```
{
  "answer": "La base de données répertorie **5 pannes** du réseau Solana, pour une **durée totale de 52,5 heures** [S1].",
  "status": "answered",
  "agents_used": [
    "sql_agent"
  ],
  "sources": [
    {
      "id": "S1",
      "type": "sql",
      "title": "Base SQL crypto.db",
      "where": "SELECT COUNT(*) AS outage_count, SUM(duration_hours) AS total_duration FROM network_events ne JOIN cryptocurrencies c ON ne.crypto_id = c.id WHERE c.symbol = 'SOL' AND ne.category = 'outage'"
    }
  ],
  "latency_s": 6.24,
  "llm_calls": 6
}
```

## Intégration LangChain (langchain-mcp-adapters)

Outils chargés comme outils LangChain : search_documents, get_database_schema, run_sql_query, price_statistics, web_search, ask_cryptorag

`run_sql_query` invoqué via l'adaptateur :

```
[{'type': 'text', 'text': '1 row(s)\nn\n6537', 'id': 'lc_70784aef-4456-470e-8ca9-e68454cbf244'}]
```
