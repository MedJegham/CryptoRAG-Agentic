"""Web Search tools: DuckDuckGo search (ddgs, no API key) and page reading."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup
from langchain_core.tools import tool

from agentic import config

USER_AGENT = "Mozilla/5.0 (compatible; CryptoRAG-Agentic/1.0; student project)"
WEB_BACKENDS = ["duckduckgo", "bing", "google", "brave"]


def search_web(query: str, recent: bool = False,
               max_results: int = config.WEB_MAX_RESULTS) -> tuple[str, list[dict]]:
    """Plain function (also exposed through MCP): returns (text for the LLM, evidence items)."""
    if not query or not query.strip():
        return "ERROR: empty query.", []
    if "web" in config.FAULTS:                      # simulated outage (functional tests)
        return ("WEB SEARCH ERROR (ConnectError: search service unreachable). Retry once with a simpler "
                "query, otherwise report that the web search failed."), []
    raw, backend, errors = [], None, []
    try:
        from ddgs import DDGS
    except ImportError as exc:
        return f"WEB SEARCH ERROR: ddgs not installed ({exc}).", []
    # ddgs is a metasearch library: DuckDuckGo first, then other engines when
    # DuckDuckGo returns nothing or rate-limits the client.
    backends = ["news"] if recent else WEB_BACKENDS
    for name in backends:
        try:
            with DDGS(timeout=config.WEB_TIMEOUT_S) as ddgs:
                if name == "news":
                    found = ddgs.news(query, max_results=max_results, timelimit="m")
                else:
                    found = ddgs.text(query, max_results=max_results, backend=name)
            found = [r for r in (found or []) if (r.get("href") or r.get("url") or "").startswith("http")]
        except Exception as exc:  # no result, rate limit, timeout, no network...
            errors.append(f"{name}: {type(exc).__name__}")
            continue
        if found:
            raw, backend = found, name
            break
    if not raw and errors and len(errors) == len(backends):
        return (f"WEB SEARCH ERROR ({'; '.join(errors)}). Retry once with a simpler query, "
                "otherwise report that the web search failed.", [])

    evidence, lines = [], []
    for item in raw:
        url = item.get("href") or item.get("url") or ""
        snippet = (item.get("body") or "").strip()
        date = (item.get("date") or "")[:10]
        evidence.append({"type": "web", "key": url, "title": item.get("title", url), "url": url,
                         "date": date, "content": snippet, "query": query,
                         "publisher": item.get("source", ""), "backend": backend})
        lines.append(f"[{url}] {item.get('title', '')} {('(' + date + ')') if date else ''}\n{snippet}")
    if not evidence:
        return f"No web result for {query!r}. Reformulate (fewer or English keywords).", []
    return f"{len(evidence)} result(s) for {query!r}:\n\n" + "\n\n".join(lines), evidence


def _is_public_url(url: str) -> bool:
    """Guardrail against SSRF: only http(s) URLs resolving to public IP addresses."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    try:
        infos = socket.getaddrinfo(parsed.hostname, None)
    except socket.gaierror:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    return True


def read_page(url: str) -> tuple[str, list[dict]]:
    if not _is_public_url(url):
        return "REFUSED: only public http(s) URLs can be read.", []
    try:
        resp = httpx.get(url, headers={"User-Agent": USER_AGENT}, timeout=config.WEB_TIMEOUT_S,
                         follow_redirects=True)
        resp.raise_for_status()
    except Exception as exc:
        return f"PAGE ERROR: {type(exc).__name__}: {exc}", []
    if "html" not in resp.headers.get("content-type", ""):
        return "PAGE ERROR: not an HTML page.", []
    soup = BeautifulSoup(resp.text, "html.parser")
    for tag in soup(["script", "style", "nav", "header", "footer", "aside", "form", "noscript"]):
        tag.decompose()
    title = soup.title.get_text(strip=True) if soup.title else url
    root = soup.find("article") or soup.find("main") or soup.body or soup
    text = " ".join(root.get_text(" ", strip=True).split())[:config.WEB_PAGE_MAX_CHARS]
    if not text:
        return "PAGE ERROR: no readable text.", []
    evidence = [{"type": "web", "key": url, "title": title, "url": url, "date": "", "content": text,
                 "query": f"read {url}"}]
    return f"Content of {url} ({title}):\n{text}", evidence


@tool(response_format="content_and_artifact")
def web_search(query: str, recent: bool = False) -> tuple[str, list[dict]]:
    """Search the web (DuckDuckGo). Use for recent / current information (news, current price,
    latest upgrades, regulation) not available in the documents or the database.
    recent=True searches news of the last month. Returns titles, URLs, dates and snippets."""
    return search_web(query, recent=recent)


@tool(response_format="content_and_artifact")
def read_webpage(url: str) -> tuple[str, list[dict]]:
    """Read the main text of a public web page found with web_search (first 2,500 characters).
    Use only when the snippets are not precise enough."""
    return read_page(url)
