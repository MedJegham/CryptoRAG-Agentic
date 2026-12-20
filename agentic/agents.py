"""The specialised agents (Doc, SQL, Web, Analyst): ReAct agents built with LangChain create_agent.

run_agent() executes one agent on one task and returns a structured result:
findings (final text), evidence collected by its tools (tool artifacts), the
trace of its actions / observations, status and duration.
"""

from __future__ import annotations

import time
from functools import lru_cache

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from agentic import config, prompts
from agentic.llm import get_llm
from agentic.tools import ANALYST_TOOLS, DOC_TOOLS, SQL_TOOLS, WEB_TOOLS
from agentic.tools.sql_tools import schema_description

AGENT_LABELS = {
    "doc_agent": "Agent Documents",
    "sql_agent": "Agent SQL",
    "web_agent": "Agent Web",
    "analyst_agent": "Agent Analyste",
}


def _specs() -> dict:
    return {
        "doc_agent": (DOC_TOOLS, prompts.DOC_AGENT_SYSTEM),
        "sql_agent": (SQL_TOOLS, prompts.SQL_AGENT_SYSTEM_TEMPLATE.format(schema=schema_description())),
        "web_agent": (WEB_TOOLS, prompts.WEB_AGENT_SYSTEM),
        "analyst_agent": (ANALYST_TOOLS, prompts.ANALYST_AGENT_SYSTEM),
    }


@lru_cache(maxsize=None)
def build_agent(name: str):
    tools, system_prompt = _specs()[name]
    return create_agent(get_llm(config.AGENT_MODEL, max_tokens=1200), tools=tools,
                        system_prompt=system_prompt, name=name)


def _text(content) -> str:
    if isinstance(content, str):
        return content
    return " ".join(part.get("text", "") for part in content if isinstance(part, dict))


def _status(name: str, evidence: list[dict], findings: str) -> str:
    useful = [e for e in evidence if e.get("relevant", True)]
    if name == "sql_agent":
        useful = [e for e in evidence if e.get("row_count", 0) > 0]
    if not useful or "NOT FOUND" in findings.upper()[:200]:
        return "not_found" if not useful else "partial"
    return "ok"


def run_agent(name: str, instruction: str) -> dict:
    """Run one specialised agent; never raises (errors are reported in the result)."""
    start = time.perf_counter()
    result = {"agent": name, "instruction": instruction, "findings": "", "evidence": [],
              "trace": [], "status": "error", "duration_s": 0.0}
    messages: list = []
    limit_reached = False
    try:
        agent = build_agent(name)
        # Streaming the agent's state keeps the messages (and therefore the evidence)
        # collected so far, even if the iteration limit interrupts the agent.
        try:
            for state in agent.stream({"messages": [HumanMessage(instruction)]},
                                      config={"recursion_limit": config.AGENT_RECURSION_LIMIT},
                                      stream_mode="values"):
                messages = state["messages"]
        except Exception as exc:
            if type(exc).__name__ != "GraphRecursionError":
                raise
            limit_reached = True
            result["trace"].append({"type": "error", "agent": name, "output": "iteration limit reached"})
        for msg in messages:
            if isinstance(msg, AIMessage) and msg.tool_calls:
                for call in msg.tool_calls:
                    result["trace"].append({"type": "action", "agent": name, "tool": call["name"],
                                            "input": call["args"]})
            elif isinstance(msg, ToolMessage):
                artifact = msg.artifact if isinstance(msg.artifact, list) else []
                result["evidence"].extend(artifact)
                result["trace"].append({"type": "observation", "agent": name, "tool": msg.name,
                                        "output": _text(msg.content)[:1500],
                                        "items": len(artifact)})
        final = None if limit_reached else next(
            (m for m in reversed(messages) if isinstance(m, AIMessage) and not m.tool_calls), None)
        result["findings"] = _text(final.content).strip() if final else ""
        if limit_reached:
            result["findings"] = ("ITERATION LIMIT reached before a final summary: only the raw evidence "
                                  f"collected by the tools ({len(result['evidence'])} item(s)) is available.")
        elif not result["findings"]:
            result["findings"] = "NOT FOUND (the agent stopped without a final answer)."
        result["status"] = _status(name, result["evidence"], result["findings"])
        if limit_reached and result["status"] == "ok":
            result["status"] = "partial"
    except Exception as exc:  # LLM unavailable, unexpected tool failure
        msg = f"{type(exc).__name__}: {exc}"
        result["findings"] = f"AGENT ERROR: {msg}"
        result["trace"].append({"type": "error", "agent": name, "output": msg[:500]})
    result["duration_s"] = round(time.perf_counter() - start, 2)
    return result
