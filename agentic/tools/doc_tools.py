"""Document Retrieval tool: the retriever of the previous RAG project (src/retriever.py)."""

from __future__ import annotations

from langchain_core.tools import tool

from src import config as rag_config
from src.chunker import format_location
from src.retriever import retrieve_chunks


def search_corpus(query: str, top_k: int = rag_config.TOP_K) -> tuple[str, list[dict]]:
    """Plain function (also exposed through MCP): returns (text for the LLM, evidence items)."""
    if not query or not query.strip():
        return "ERROR: empty query.", []
    try:
        chunks = retrieve_chunks(query.strip(), top_k=top_k)
    except Exception as exc:  # index missing, embedding model unavailable...
        return f"ERROR: document search failed ({exc}).", []

    evidence, lines = [], []
    for chunk in chunks:
        meta = chunk["metadata"]
        relevant = chunk["similarity"] >= rag_config.MIN_SIMILARITY
        evidence.append({
            "type": "doc",
            "key": meta["chunk_id"],
            "title": meta["document"],
            "location": format_location(meta),
            "url": meta["source"],
            "content": chunk["text"],
            "similarity": chunk["similarity"],
            "relevant": relevant,
            "query": query,
        })
        flag = "" if relevant else "  (below relevance threshold)"
        lines.append(f"[{meta['chunk_id']}] {meta['document']} - {format_location(meta)} "
                     f"- similarity {chunk['similarity']:.2f}{flag}\n{chunk['text']}")

    best = chunks[0]["similarity"] if chunks else 0.0
    header = f"Query: {query!r} - best similarity {best:.2f} (threshold {rag_config.MIN_SIMILARITY:.2f})."
    if best < rag_config.MIN_SIMILARITY:
        header += (" LOW RELEVANCE: the corpus probably does not cover this query. Reformulate once "
                   "with other English keywords/synonyms, otherwise report that the documents do not "
                   "contain the information.")
    return header + "\n\n" + "\n\n---\n\n".join(lines), evidence


@tool(response_format="content_and_artifact")
def search_documents(query: str) -> tuple[str, list[dict]]:
    """Semantic search in the document corpus: Bitcoin whitepaper (Nakamoto 2008), Ethereum
    whitepaper (introduction, accounts, transactions, messages, state transition, code execution,
    mining) and the official Solana documentation on transactions, confirmation and finality.
    Write the query in ENGLISH with precise keywords. Returns the top passages with their
    similarity score (0-1)."""
    return search_corpus(query)
