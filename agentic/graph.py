"""Multi-agent graph (LangGraph): orchestrator + specialised agents + synthesis + Reflection.

    START -> input_guard --(blocked)--------------------------------> output_guard -> END
                 |
                 v
            orchestrator --(direct answer / out of scope)-----------> output_guard
                 |  Send(...) x N   (parallel, step 1)
                 v
            agent_worker (Doc | SQL | Web | Analyst)
                 |
                 v
              collect --(step 2 tasks)--> agent_worker ...
                 |
                 v
            synthesizer <--(revise)-- reflection --(more_info)--> orchestrator (re-plan)
                 |                        |
                 +----------------------->+--(accept / limits)--> output_guard -> END

The conversation memory is the `messages` channel, persisted by a checkpointer
per thread_id. Per-turn channels are reset by input_guard.
"""

from __future__ import annotations

import operator
import time
from typing import Annotated, Literal, Optional, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.types import Send
from pydantic import BaseModel, Field

from agentic import config, guardrails, prompts
from agentic.agents import AGENT_LABELS, run_agent
from agentic.llm import get_llm

RESET = {"__reset__": True}


def merge_or_reset(left: list | None, right: list | None) -> list:
    """List reducer that appends, or empties the channel when it receives [RESET]."""
    if right and right[0] == RESET:
        return list(right[1:])
    return (left or []) + (right or [])


# --------------------------------------------------------------------------- #
# State and structured outputs
# --------------------------------------------------------------------------- #
class GraphState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]      # conversation memory (persisted)
    question: str
    enabled_agents: list[str]                                # e.g. documents only for the comparison
    standalone_question: str
    guard: dict
    plan: dict
    tasks: list[dict]
    current_step: int
    agent_results: Annotated[list[dict], merge_or_reset]
    evidence: list[dict]
    draft: str
    critique: dict
    revisions: int
    replans: int
    final_answer: str
    sources: list[dict]
    status: str
    trace: Annotated[list[dict], merge_or_reset]


class AgentTask(BaseModel):
    agent: Literal["doc_agent", "sql_agent", "web_agent", "analyst_agent"]
    instruction: str = Field(description="Precise, self-contained instruction for the agent")
    step: int = Field(default=1, description="1 = run now in parallel; 2 = needs the results of step 1")


class Plan(BaseModel):
    standalone_question: str = Field(description="The user message rewritten as a self-contained question")
    in_scope: bool = Field(description="False if unrelated to crypto / blockchain / their markets")
    reasoning: str = Field(description="One or two sentences justifying the choice of agents")
    tasks: list[AgentTask] = Field(default_factory=list)
    direct_answer: Optional[str] = Field(
        default=None, description="Answer without agents: out-of-scope refusal, greeting, question about history")


class Critique(BaseModel):
    verdict: Literal["accept", "revise", "more_info"]
    grounded: bool = Field(description="All statements supported by the evidence")
    complete: bool = Field(description="All parts of the question answered or explicitly declared missing")
    issues: list[str] = Field(default_factory=list)
    missing_info: Optional[str] = Field(default=None, description="What to search if verdict = more_info")


def _event(node: str, kind: str, **data) -> dict:
    return {"node": node, "type": kind, "t": round(time.time(), 3), **data}


def _history(messages: list[AnyMessage], limit: int = config.HISTORY_MESSAGES) -> str:
    past = messages[:-1][-limit:]          # the last message is the current question
    if not past:
        return "(no previous message)"
    lines = []
    for msg in past:
        role = "User" if isinstance(msg, HumanMessage) else "Assistant"
        text = msg.content if isinstance(msg.content, str) else str(msg.content)
        lines.append(f"{role}: {text[:700]}")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Nodes
# --------------------------------------------------------------------------- #
def input_guard(state: GraphState) -> dict:
    question = state["messages"][-1].content
    result = guardrails.check_input(question)
    update = {
        "question": question, "standalone_question": question, "guard": result.__dict__,
        "plan": {}, "tasks": [], "current_step": 1, "agent_results": [RESET], "evidence": [],
        "draft": "", "critique": {}, "revisions": 0, "replans": 0, "final_answer": "", "sources": [],
        "status": "running",
        "trace": [RESET, _event("input_guard", "guardrail", allowed=result.allowed, reason=result.reason,
                                checks=result.checks, prompt_guard_score=result.prompt_guard_score)],
    }
    if not result.allowed:
        update.update(draft=result.message, status=f"blocked:{result.reason}")
        if result.reason == "secret":
            # Never keep a private key / seed phrase in the conversation memory.
            last = state["messages"][-1]
            update["messages"] = [HumanMessage("[message masqué : secret détecté par le garde-fou]", id=last.id)]
            update["question"] = update["standalone_question"] = "[secret masqué]"
    return update


def orchestrator(state: GraphState) -> dict:
    enabled = state.get("enabled_agents") or list(config.AGENTS)
    feedback = ""
    if state.get("replans"):
        feedback = prompts.REPLAN_FEEDBACK.format(
            findings=_findings_text(state.get("agent_results", [])),
            missing=state.get("critique", {}).get("missing_info") or "unspecified")
    restriction = ""
    if set(enabled) != set(config.AGENTS):
        restriction = (f"\nIMPORTANT: only these agents are available in this configuration: "
                       f"{', '.join(enabled)}.")
    llm = get_llm(config.ORCHESTRATOR_MODEL, max_tokens=1200).with_structured_output(Plan)
    start = time.perf_counter()
    try:
        plan: Plan = llm.invoke([
            SystemMessage(prompts.ORCHESTRATOR_SYSTEM + restriction),
            HumanMessage(prompts.ORCHESTRATOR_USER.format(history=_history(state["messages"]),
                                                          question=state["question"], feedback=feedback)),
        ])
    except Exception as exc:
        # Fallback plan: without the orchestrator, ask every enabled agent (except Web) the raw question.
        tasks = [{"agent": a, "instruction": state["question"], "step": 1}
                 for a in enabled if a != "web_agent"][:2] if not state.get("replans") else []
        return {"tasks": tasks, "current_step": 1,
                "trace": [_event("orchestrator", "error", output=f"{type(exc).__name__}: {exc}"[:400],
                                 fallback=[t["agent"] for t in tasks])],
                **({} if tasks else {"draft": f"Le service LLM est indisponible ({type(exc).__name__}). "
                                              "Réessayez dans quelques instants.", "status": "error:llm"})}

    tasks = [t.model_dump() for t in plan.tasks if t.agent in enabled][:config.MAX_TASKS_PER_PLAN]
    if tasks and not any(t["step"] == 1 for t in tasks):
        for t in tasks:
            t["step"] = 1
    for t in tasks:
        t["step"] = 1 if t["step"] <= 1 else 2
    update = {
        "plan": plan.model_dump(),
        "standalone_question": plan.standalone_question or state["question"],
        "tasks": tasks,
        "current_step": 1,
        "trace": [_event("orchestrator", "decision", replan=bool(state.get("replans")),
                         standalone_question=plan.standalone_question, in_scope=plan.in_scope,
                         reasoning=plan.reasoning, tasks=tasks, direct_answer=plan.direct_answer,
                         duration_s=round(time.perf_counter() - start, 2))],
    }
    if not plan.in_scope:
        update.update(tasks=[], draft=plan.direct_answer or guardrails.REFUSALS["out_of_scope"],
                      status="out_of_scope")
    elif not tasks and not state.get("replans"):
        update.update(draft=plan.direct_answer or "Je n'ai pas trouvé comment traiter cette demande.",
                      status="direct")
    return update


def agent_worker(payload: dict) -> dict:
    task = payload["task"]
    instruction = task["instruction"]
    if payload.get("context"):
        instruction += f"\n\nResults from previous agents (use them):\n{payload['context']}"
    result = run_agent(task["agent"], instruction)
    result["step"] = task["step"]
    result["round"] = payload.get("round", 0)
    events = [_event("agent_worker", "delegation", agent=task["agent"], step=task["step"],
                     instruction=task["instruction"])]
    events += [_event(task["agent"], e.pop("type"), **e) for e in result["trace"]]
    events.append(_event(task["agent"], "result", status=result["status"], findings=result["findings"][:1500],
                         evidence=len(result["evidence"]), duration_s=result["duration_s"]))
    result.pop("trace")
    return {"agent_results": [result], "trace": events}


def _findings_text(results: list[dict]) -> str:
    if not results:
        return "(none)"
    return "\n\n".join(f"[{AGENT_LABELS.get(r['agent'], r['agent'])} - {r['status']}] task: {r['instruction']}\n"
                       f"{r['findings']}" for r in results)


def _failed_tasks_note(state: GraphState) -> str:
    failed = [r for r in state.get("agent_results", []) if r["status"] in ("error", "not_found")]
    if not failed:
        return ""
    lines = [f"- {AGENT_LABELS.get(r['agent'], r['agent'])}: {r['instruction'][:200]}" for r in failed]
    return ("\n\nWARNING - these tasks FAILED or found nothing; there is NO evidence for them. Say explicitly that "
            "this part could not be verified and do NOT answer it from your own knowledge:\n" + "\n".join(lines))


PREFIX = {"doc": "D", "sql": "S", "web": "W", "analysis": "A"}


def build_evidence(results: list[dict]) -> list[dict]:
    """Deduplicate the evidence of all agents and give it stable ids D1.., S1.., W1.., A1..

    Document passages below the relevance threshold and failed queries are dropped:
    they cannot be cited."""
    registry, seen, counters = [], set(), {k: 0 for k in PREFIX}
    for res in results:
        for item in res.get("evidence", []):
            if item.get("relevant") is False:
                continue
            if item["type"] == "sql" and not item.get("rows"):
                continue
            key = (item["type"], item["key"])
            if key in seen:
                # Same URL / chunk seen twice (e.g. a search snippet, then the full page read):
                # keep the richer content so that what the agent read stays verifiable.
                prev = next(e for e in registry if (e["type"], e["key"]) == key)
                if len(item.get("content", "")) > len(prev.get("content", "")):
                    prev.update({k: v for k, v in item.items() if k not in ("id",)})
                continue
            seen.add(key)
            counters[item["type"]] += 1
            registry.append({**item, "id": f"{PREFIX[item['type']]}{counters[item['type']]}",
                             "agent": res["agent"]})
    return registry


EVIDENCE_CHARS = {"doc": 900, "sql": 1800, "analysis": 2600, "web": 450}


def evidence_text(evidence: list[dict], max_chars: int = 11000) -> str:
    """Evidence block given to the synthesizer and the critic.

    Bounded for the token budget (8k tokens / minute on the free tier), with a
    per-type cap: SQL tables and analyses are dense and keep more characters."""
    blocks, used = [], 0
    for e in evidence:
        if e["type"] == "doc":
            head = f"[{e['id']}] Document: {e['title']} - {e['location']}"
        elif e["type"] == "sql":
            head = f"[{e['id']}] SQL query: {e['query']}"
        elif e["type"] == "web":
            head = f"[{e['id']}] Web: {e['title']} - {e['url']}" + (f" ({e['date']})" if e.get("date") else "")
        else:
            head = f"[{e['id']}] Analysis: {e['title']}"
        block = f"{head}\n{e['content'][:EVIDENCE_CHARS[e['type']]]}"
        if used + len(block) > max_chars:
            blocks.append(f"... {len(evidence) - len(blocks)} more evidence item(s) truncated")
            break
        blocks.append(block)
        used += len(block)
    return "\n\n".join(blocks) if blocks else "(no evidence collected)"


def critic_evidence(evidence: list[dict], draft: str) -> list[dict]:
    """Evidence order for the critic: the items cited in the draft first (they are what must be checked),
    so the character budget never truncates a cited item in favour of an uncited one."""
    cited = set(guardrails.extract_citations(draft))
    return [e for e in evidence if e["id"] in cited] + [e for e in evidence if e["id"] not in cited]


def collect(state: GraphState) -> dict:
    results = state.get("agent_results", [])
    evidence = build_evidence(results)
    step = state.get("current_step", 1)
    has_next = any(t["step"] > step for t in state.get("tasks", []))
    return {"evidence": evidence, "current_step": step + 1 if has_next else step,
            "trace": [_event("collect", "evidence", step=step, items=len(evidence),
                             by_type={k: sum(e["type"] == k for e in evidence) for k in PREFIX})]}


def synthesizer(state: GraphState) -> dict:
    evidence = state.get("evidence", [])
    revision = ""
    if state.get("revisions") and state.get("critique", {}).get("issues"):
        revision = prompts.REVISION_BLOCK.format(draft=state["draft"],
                                                 issues="; ".join(state["critique"]["issues"]))
    llm = get_llm(config.SYNTHESIZER_MODEL, max_tokens=1400)
    start = time.perf_counter()
    try:
        if "synthesizer" in config.FAULTS:          # simulated LLM outage (functional tests)
            raise ConnectionError("synthesizer LLM unreachable (fault injection)")
        msg = llm.invoke([
            SystemMessage(prompts.SYNTHESIZER_SYSTEM),
            HumanMessage(prompts.SYNTHESIZER_USER.format(
                question=state.get("standalone_question") or state["question"],
                findings=_findings_text(state.get("agent_results", [])) + _failed_tasks_note(state),
                evidence=evidence_text(evidence), revision=revision)),
        ])
        draft = guardrails.normalize_citations((msg.content or "").strip())
        status = "running"
    except Exception as exc:
        draft = ("Je n'ai pas pu rédiger la réponse finale (service LLM indisponible). Résultats bruts des "
                 "agents :\n\n" + _findings_text(state.get("agent_results", [])))
        status = "error:synthesizer"
        return {"draft": draft, "status": status,
                "trace": [_event("synthesizer", "error", output=f"{type(exc).__name__}: {exc}"[:300])]}
    return {"draft": draft, "status": status,
            "trace": [_event("synthesizer", "draft", revision=state.get("revisions", 0), chars=len(draft),
                             draft=draft[:3000], duration_s=round(time.perf_counter() - start, 2))]}


def reflection(state: GraphState) -> dict:
    """Reflection: deterministic citation check, then an LLM critic (different model family)."""
    draft = state.get("draft", "")
    evidence = state.get("evidence", [])
    ids = {e["id"] for e in evidence}
    bad = guardrails.invalid_citations(draft, ids)
    start = time.perf_counter()
    if bad:
        critique = {"verdict": "revise", "grounded": False, "complete": True,
                    "issues": [f"Citations {bad} do not exist in EVIDENCE: remove or replace them."],
                    "missing_info": None, "checker": "rules"}
    elif not evidence:
        # Nothing was found: the honest answer is "not found"; another round is useful once.
        critique = {"verdict": "more_info", "grounded": True, "complete": False,
                    "issues": ["No evidence collected."],
                    "missing_info": "No source returned usable information: reformulate the searches.",
                    "checker": "rules"}
    else:
        llm = get_llm(config.CRITIC_MODEL, max_tokens=900).with_structured_output(Critique)
        try:
            crit: Critique = llm.invoke([
                SystemMessage(prompts.CRITIC_SYSTEM),
                HumanMessage(prompts.CRITIC_USER.format(question=state.get("standalone_question"),
                                                        evidence=evidence_text(critic_evidence(evidence, draft), 7000),
                                                        draft=draft)),
            ])
            critique = {**crit.model_dump(), "checker": config.CRITIC_MODEL}
        except Exception as exc:
            critique = {"verdict": "accept", "grounded": None, "complete": None,
                        "issues": [f"reflection unavailable ({type(exc).__name__}: {str(exc)[:150]})"],
                        "missing_info": None,
                        "checker": "none"}
    return {"critique": critique,
            "trace": [_event("reflection", "critique", **critique,
                             duration_s=round(time.perf_counter() - start, 2))]}


def output_guard(state: GraphState) -> dict:
    evidence = state.get("evidence", [])
    answer, notes = guardrails.check_output(state.get("draft", ""), state.get("question", ""),
                                            {e["id"] for e in evidence})
    status = state.get("status", "running")
    if status == "running":
        crit = state.get("critique", {})
        status = "answered" if crit.get("verdict", "accept") == "accept" else "answered_with_warnings"
        if status == "answered_with_warnings" and crit.get("issues"):
            # Transparency: the remaining doubts of the reviewer are shown, not hidden.
            answer += ("\n\n> ⚠️ Contrôle qualité : points non entièrement vérifiés après "
                       f"{state.get('revisions', 0)} révision(s) : " + " ; ".join(crit["issues"][:3]))
            notes.append("reflection warnings shown")
    cited = guardrails.extract_citations(answer)
    sources = [e for e in evidence if e["id"] in cited]
    return {"final_answer": answer, "sources": sources, "status": status,
            "messages": [AIMessage(answer)],
            "trace": [_event("output_guard", "guardrail", checks=notes, cited=cited)]}


# --------------------------------------------------------------------------- #
# Routing
# --------------------------------------------------------------------------- #
def _dispatch(state: GraphState, step: int):
    tasks = [t for t in state.get("tasks", []) if t["step"] == step]
    context = ""
    if step > 1:
        context = _findings_text([r for r in state.get("agent_results", [])
                                  if r.get("step", 1) < step and r.get("round", 0) == state.get("replans", 0)])
    return [Send("agent_worker", {"task": t, "context": context, "round": state.get("replans", 0)})
            for t in tasks]


def route_after_guard(state: GraphState):
    return "orchestrator" if state["guard"]["allowed"] else "output_guard"


def route_after_orchestrator(state: GraphState):
    if state.get("draft") and not state.get("tasks"):
        return "output_guard"
    if not state.get("tasks"):                     # re-plan produced nothing new
        return "synthesizer"
    return _dispatch(state, 1)


def route_after_collect(state: GraphState):
    step = state.get("current_step", 1)
    current_round = state.get("replans", 0)
    if step > 1 and any(t["step"] == step for t in state.get("tasks", [])) and not any(
            r.get("step") == step and r.get("round", 0) == current_round
            for r in state.get("agent_results", [])):
        return _dispatch(state, step)
    return "synthesizer"


def route_after_synthesizer(state: GraphState):
    return "output_guard" if state.get("status", "").startswith("error") else "reflection"


def route_after_reflection(state: GraphState):
    verdict = state.get("critique", {}).get("verdict", "accept")
    if verdict == "revise" and state.get("revisions", 0) < config.MAX_REVISIONS:
        return "bump_revision"
    if verdict == "more_info" and state.get("replans", 0) < config.MAX_REPLANS:
        return "bump_replan"
    return "output_guard"


def bump_revision(state: GraphState) -> dict:
    return {"revisions": state.get("revisions", 0) + 1,
            "trace": [_event("reflection", "loop", action="revise", count=state.get("revisions", 0) + 1)]}


def bump_replan(state: GraphState) -> dict:
    return {"replans": state.get("replans", 0) + 1,
            "trace": [_event("reflection", "loop", action="re-plan", count=state.get("replans", 0) + 1)]}


# --------------------------------------------------------------------------- #
# Graph
# --------------------------------------------------------------------------- #
def build_graph(checkpointer=None):
    g = StateGraph(GraphState)
    g.add_node("input_guard", input_guard)
    g.add_node("orchestrator", orchestrator)
    g.add_node("agent_worker", agent_worker)
    g.add_node("collect", collect)
    g.add_node("synthesizer", synthesizer)
    g.add_node("reflection", reflection)
    g.add_node("bump_revision", bump_revision)
    g.add_node("bump_replan", bump_replan)
    g.add_node("output_guard", output_guard)

    g.add_edge(START, "input_guard")
    g.add_conditional_edges("input_guard", route_after_guard, ["orchestrator", "output_guard"])
    g.add_conditional_edges("orchestrator", route_after_orchestrator,
                            ["agent_worker", "synthesizer", "output_guard"])
    g.add_edge("agent_worker", "collect")
    g.add_conditional_edges("collect", route_after_collect, ["agent_worker", "synthesizer"])
    g.add_conditional_edges("synthesizer", route_after_synthesizer, ["reflection", "output_guard"])
    g.add_conditional_edges("reflection", route_after_reflection,
                            ["bump_revision", "bump_replan", "output_guard"])
    g.add_edge("bump_revision", "synthesizer")
    g.add_edge("bump_replan", "orchestrator")
    g.add_edge("output_guard", END)
    return g.compile(checkpointer=checkpointer)
