"""Tools used by the specialised agents (also exposed through the MCP server)."""

from agentic.tools.analyst_tools import compare_assets, event_price_impact, price_statistics
from agentic.tools.doc_tools import search_documents
from agentic.tools.sql_tools import run_sql
from agentic.tools.web_tools import read_webpage, web_search

DOC_TOOLS = [search_documents]
SQL_TOOLS = [run_sql]
WEB_TOOLS = [web_search, read_webpage]
ANALYST_TOOLS = [price_statistics, compare_assets, event_price_impact]
