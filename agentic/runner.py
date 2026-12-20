"""High-level API used by the UI, the CLI and the evaluation scripts."""

from __future__ import annotations

import json
import os
import sqlite3
import time
import uuid
from functools import lru_cache
from typing import Callable, Iterable

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver

from agentic import config
from agentic.graph import build_graph
from agentic.llm import USAGE, usage_delta


@lru_cache(maxsize=2)
def get_graph(persistent: bool = False):
    """Compiled graph with a checkpointer: in memory, or SQLite (memory survives restarts)."""
    if persistent:
        from langgraph.checkpoint.sqlite import SqliteSaver
        con = sqlite3.connect(config.CHECKPOINT_DB, check_same_thread=False)
        return build_graph(SqliteSaver(con))
    return build_graph(InMemorySaver())


def new_thread_id() -> str:
    return uuid.uuid4().hex[:12]


def ask(question: str, thread_id: str | None = None, enabled_agents: Iterable[str] | None = None,
        graph=None, on_update: Callable[[str, dict], None] | None = None) -> dict:
    """Run one conversational turn and return the answer with sources, trace and metrics."""
    graph = graph or get_graph()
    thread_id = thread_id or new_thread_id()
    run_config = {"configurable": {"thread_id": thread_id}, "recursion_limit": config.GRAPH_RECURSION_LIMIT}
    inputs = {"messages": [HumanMessage(question)],
              "enabled_agents": list(enabled_agents or config.AGENTS)}
    before = USAGE.snapshot()
    start = time.perf_counter()
    error = None
    try:
        for chunk in graph.stream(inputs, run_config, stream_mode="updates"):
            for node, update in chunk.items():
                if on_update and isinstance(update, dict):
                    on_update(node, update)
    except Exception as exc:  # recursion limit or unexpected failure: report, never crash the UI
        error = f"{type(exc).__name__}: {exc}"
    latency = round(time.perf_counter() - start, 2)
    state = graph.get_state(run_config).values
    answer = state.get("final_answer") or ""
    if error and not answer:
        answer = ("Une erreur est survenue pendant le traitement de la question "
                  f"({error.split(':')[0]}). Réessayez ou reformulez.")
    usage = usage_delta(before, USAGE.snapshot())
    _append_ledger({"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "question": question[:100],
                    "status": state.get("status"), "latency_s": latency, **{k: usage[k] for k in (
                        "llm_calls", "input_tokens", "output_tokens")}, "per_model": usage["per_model"]})
    return {
        "question": question,
        "thread_id": thread_id,
        "standalone_question": state.get("standalone_question"),
        "answer": answer,
        "status": state.get("status") if not error else f"error:{error[:80]}",
        "plan": state.get("plan", {}),
        "agents_used": sorted({r["agent"] for r in state.get("agent_results", [])}),
        "agent_results": state.get("agent_results", []),
        "sources": state.get("sources", []),
        "evidence": state.get("evidence", []),
        "critique": state.get("critique", {}),
        "revisions": state.get("revisions", 0),
        "replans": state.get("replans", 0),
        "trace": state.get("trace", []),
        "latency_s": latency,
        "usage": usage,
        "error": error,
    }


def _append_ledger(entry: dict) -> None:
    """Every agentic run is logged in results/usage_ledger.jsonl (honest total cost of the project)."""
    if os.getenv("CRYPTORAG_LEDGER", "1") == "0":   # disabled by the unit tests (fake LLMs)
        return
    try:
        config.RESULTS_DIR.mkdir(exist_ok=True)
        with (config.RESULTS_DIR / "usage_ledger.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass


def to_json(result: dict) -> str:
    return json.dumps(result, ensure_ascii=False, indent=1, default=str)
