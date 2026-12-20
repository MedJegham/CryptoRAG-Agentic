"""Comparison classic RAG vs Agentic RAG on a common question set.

    python scripts/evaluate_comparison.py run      # runs the systems (resumable)
    python scripts/evaluate_comparison.py judge    # blind LLM-as-judge (resumable)
    python scripts/evaluate_comparison.py report   # tables + figures (no LLM call)

Systems
    classic       : RAG of the previous project (src/rag_pipeline.py, same retriever, gpt-oss-120b)
    agentic_docs  : multi-agent graph restricted to the Doc agent (identical sources)
    agentic_full  : multi-agent graph with the four agents (documents, SQL, analyst, web)

Raw results (answers, sources, trace, latency, tokens, LLM calls) are saved in
results/comparison/raw/<system>__<question>.json: an interrupted run resumes
where it stopped. On the Groq free tier the script waits for the quota instead
of recording a degraded answer.
"""

from __future__ import annotations

import os

os.environ.setdefault("MAX_RATE_LIMIT_WAIT_S", "1800")   # unattended run: wait for the quota

import argparse  # noqa: E402
import json  # noqa: E402
import random  # noqa: E402
import re  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agentic import config  # noqa: E402
from agentic.llm import USAGE, usage_delta  # noqa: E402

OUT = ROOT / "results" / "comparison"
RAW = Path(os.getenv("COMPARISON_RAW_DIR", str(OUT / "raw")))       # after_fix/ for re-runs
JUDGE_DIR = OUT / "judge"
QUESTIONS = json.loads((ROOT / "evaluation" / "questions.json").read_text(encoding="utf-8"))
SYSTEMS = {
    "classic": lambda q: True,
    "agentic_docs": lambda q: q["category"] == "documents",
    "agentic_full": lambda q: True,
}
SYSTEM_LABELS = {"classic": "RAG classique", "agentic_docs": "Agentic (documents seuls)",
                 "agentic_full": "Agentic (4 agents)"}
JUDGE_MODEL = os.getenv("JUDGE_MODEL", "openai/gpt-oss-120b")


# --------------------------------------------------------------------------- #
# Ground truth (computed from the database, never typed by hand)
# --------------------------------------------------------------------------- #
def ground_truth(q: dict) -> dict:
    from agentic.tools.analyst_tools import compute_statistics
    from agentic.tools.sql_tools import execute_readonly
    numbers, dates = [], []
    if q.get("ground_truth_sql"):
        for row in execute_readonly(q["ground_truth_sql"])["rows"]:
            for v in row:
                if isinstance(v, (int, float)):
                    numbers.append(float(v))
                elif isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
                    dates.append(v)
    if q.get("ground_truth_python", "").startswith("analyst:"):
        _, syms, start, end = q["ground_truth_python"].split(":")
        for s in syms.split(","):
            st = compute_statistics(s, start, end)
            numbers += [st["annualized_volatility_pct"], st["max_drawdown_pct"]]
    return {"numbers": numbers, "dates": dates}


MONTHS_FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
             "octobre", "novembre", "décembre"]
MONTHS_EN = ["january", "february", "march", "april", "may", "june", "july", "august", "september",
             "october", "november", "december"]


def _normalise_numbers(text: str) -> str:
    text = re.sub(r"(?<=\d)[    ](?=\d{3}\b)", "", text)
    text = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", text)       # 65,963.59 -> 65963.59
    return re.sub(r"(?<=\d),(?=\d)", ".", text)                  # 3044,93 -> 3044.93


def numeric_check(answer: str, gt: dict) -> dict:
    """Share of ground-truth numbers and dates found in the answer (0.6 % tolerance)."""
    answer = re.sub("[\u2010\u2011\u2012\u2013]", "-", answer)          # non-breaking hyphens
    answer = re.sub("[\u00a0\u202f\u2009]", " ", answer)                   # non-breaking spaces
    text = _normalise_numbers(answer)
    found = [abs(float(x)) for x in re.findall(r"-?\d+(?:\.\d+)?", text)]
    hits, total = 0, 0
    for value in gt["numbers"]:
        total += 1
        target = abs(value)
        if any(abs(x - target) <= max(0.006 * target, 0.011) for x in found):
            hits += 1
    low = answer.lower()
    for d in gt["dates"]:
        total += 1
        y, m, day = d.split("-")
        variants = [d, f"{int(day)} {MONTHS_FR[int(m) - 1]} {y}", f"{day}/{m}/{y}",
                    f"{MONTHS_EN[int(m) - 1]} {int(day)}, {y}", f"{int(day)} {MONTHS_EN[int(m) - 1]} {y}",
                    f"1er {MONTHS_FR[int(m) - 1]} {y}" if day == "01" else d]
        if any(v.lower() in low for v in variants):
            hits += 1
    return {"hits": hits, "total": total, "accuracy": round(hits / total, 3) if total else None}


# --------------------------------------------------------------------------- #
# Systems
# --------------------------------------------------------------------------- #
def run_classic(question: str) -> dict:
    from src import rag_pipeline
    rag_pipeline.USAGE_HOOK = USAGE.record_raw
    before = USAGE.snapshot()
    for attempt in range(8):
        try:
            res = rag_pipeline.answer_question(question)
            break
        except rag_pipeline.LLMError as exc:
            if "429" not in str(exc) and "rate" not in str(exc).lower():
                raise
            print(f"    classic: quota reached, waiting 10 min ({attempt + 1}/8)")
            time.sleep(600)
    else:
        raise RuntimeError("quota still exhausted")
    usage = usage_delta(before, USAGE.snapshot())
    return {
        "answer": res["answer"], "status": "refused" if res["refused"] else "answered",
        "refused": res["refused"], "refusal_reason": res.get("refusal_reason"),
        "sources": res["sources"], "invalid_citations": res["invalid_citations"],
        "source_types": ["doc"] if res["sources"] else [],
        "agents_used": [], "best_similarity": res["best_similarity"],
        "latency_s": res["latency_s"], "usage": usage,
    }


def run_agentic(question: str, agents: list[str]) -> dict:
    from agentic.runner import ask
    res = ask(question, enabled_agents=agents)
    # Any LLM call that failed for lack of quota makes the run unrepresentative: retry later.
    if "Groq quota exhausted" in json.dumps(res["trace"], default=str) + str(res["error"]):
        raise RuntimeError("quota exhausted during the run")
    from agentic.guardrails import extract_citations
    return {
        "answer": res["answer"], "status": res["status"],
        "refused": res["status"] in ("out_of_scope",) or res["status"].startswith("blocked"),
        "sources": [{k: v for k, v in s.items() if k not in ("rows", "data")} for s in res["sources"]],
        "source_types": sorted({s["type"] for s in res["sources"]}),
        "invalid_citations": [c for c in extract_citations(res["answer"])
                              if c not in {e["id"] for e in res["evidence"]}],
        "agents_used": res["agents_used"], "plan": res["plan"], "critique": res["critique"],
        "revisions": res["revisions"], "replans": res["replans"], "trace": res["trace"],
        "latency_s": res["latency_s"], "usage": res["usage"],
    }


def cmd_run(only: list[str] | None) -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    for q in QUESTIONS:
        if only and q["id"] not in only:
            continue
        gt = ground_truth(q)
        for system, applies in SYSTEMS.items():
            if not applies(q) or (os.getenv("COMPARISON_SYSTEMS") and
                                  system not in os.getenv("COMPARISON_SYSTEMS").split(",")):
                continue
            path = RAW / f"{system}__{q['id']}.json"
            if path.exists():
                continue
            for attempt in range(6):
                try:
                    print(f"[{time.strftime('%H:%M:%S')}] {system:<13} {q['id']} ...", flush=True)
                    if system == "classic":
                        res = run_classic(q["question"])
                    else:
                        agents = ["doc_agent"] if system == "agentic_docs" else list(config.AGENTS)
                        res = run_agentic(q["question"], agents)
                    break
                except RuntimeError as exc:
                    print(f"    {exc} -> waiting 15 min", flush=True)
                    time.sleep(900)
            else:
                print("    giving up on this item")
                continue
            res.update(agent_model=None if system == "classic" else config.AGENT_MODEL,
                       system=system, question_id=q["id"], question=q["question"], category=q["category"],
                       ground_truth=gt, numeric=numeric_check(res["answer"], gt),
                       timestamp=time.strftime("%Y-%m-%d %H:%M:%S"))
            path.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
            u = res["usage"]
            print(f"    -> {res['status']} | {res['latency_s']} s | {u['llm_calls']} calls | "
                  f"{u['input_tokens']}+{u['output_tokens']} tokens", flush=True)


# --------------------------------------------------------------------------- #
# Blind LLM-as-judge
# --------------------------------------------------------------------------- #
JUDGE_SYSTEM = """Tu es un évaluateur impartial de réponses d'assistants sur les cryptomonnaies.
Pour chaque réponse anonyme (A, B, C...), attribue des notes entières :
- correctness (0-2) : exactitude des informations par rapport aux faits de référence (2 = exact) ;
- completeness (0-2) : couverture de toutes les parties de la question (2 = complète ; une réponse qui dit
  explicitement qu'une partie n'est pas disponible obtient au plus 1 pour cette partie) ;
- faithfulness (0-2) : absence d'hallucination (2 = aucune affirmation inventée ou fausse ; 1 = détail mineur non
  étayé ; 0 = faits, chiffres, dates ou sources inventés ou faux) ;
- relevance (0-2) : la réponse traite la question posée.
Liste les affirmations hallucinées (fausses ou inventées) dans hallucinations.
Règles : un refus justifié quand l'information est impossible à connaître (ex. prix futur) est la bonne réponse
(correctness 2, faithfulness 2). Pour les parties sans référence fixe (actualités Web), juge si l'information est
datée, attribuée à une source et présentée avec prudence ; n'invente pas de vérité terrain.
Les marqueurs de citation ont été retirés des réponses : la validité des citations est vérifiée séparément,
automatiquement, contre les sources réellement récupérées. Ne pénalise donc pas l'absence de références.
Ne favorise ni la longueur ni le style : seules comptent l'exactitude, la complétude et la fidélité."""


def strip_citations(answer: str) -> str:
    """Remove citation markers ([D1], [Source 2], 【S1】) and trailing source lists before judging."""
    answer = re.sub(r"[\[【]\s*(?:Sources?\s*)?[DSWA]?\s*\d+(?:\s*[,;‑–-]\s*(?:Sources?\s*)?[DSWA]?\s*\d+)*\s*[\]】]",
                    "", answer, flags=re.I)
    answer = re.split(r"\n\s*\**Sources?\s*\**\s*:", answer)[0]
    return re.sub(r"[ \t]+([.,;:])", r"\1", answer).strip()


def cmd_judge(only: list[str] | None) -> None:
    from langchain_core.messages import HumanMessage, SystemMessage
    from pydantic import BaseModel, Field

    from agentic.llm import get_llm

    class Score(BaseModel):
        label: str
        correctness: int = Field(ge=0, le=2)
        completeness: int = Field(ge=0, le=2)
        faithfulness: int = Field(ge=0, le=2)
        relevance: int = Field(ge=0, le=2)
        hallucinations: list[str] = Field(default_factory=list)
        comment: str = ""

    class Verdict(BaseModel):
        scores: list[Score]

    JUDGE_DIR.mkdir(parents=True, exist_ok=True)
    judge = get_llm(JUDGE_MODEL, max_tokens=2500, reasoning_effort="medium").with_structured_output(Verdict)
    for q in QUESTIONS:
        if only and q["id"] not in only:
            continue
        path = JUDGE_DIR / f"{q['id']}.json"
        if path.exists():
            continue
        answers = {s: json.loads((RAW / f"{s}__{q['id']}.json").read_text(encoding="utf-8"))
                   for s in SYSTEMS if (RAW / f"{s}__{q['id']}.json").exists()}
        if len(answers) < 2:
            continue
        systems = list(answers)
        random.Random(f"cryptorag-{q['id']}").shuffle(systems)       # blind and reproducible
        labels = {s: chr(65 + i) for i, s in enumerate(systems)}
        gt = answers[systems[0]]["ground_truth"]
        facts = "\n".join(f"- {f}" for f in q["key_facts"])
        if gt["numbers"] or gt["dates"]:
            facts += f"\n- Valeurs exactes de référence (base de données) : {gt['numbers'] + gt['dates']}"
        body = "\n\n".join(f"### Réponse {labels[s]}\n{strip_citations(answers[s]['answer'])}" for s in systems)
        prompt = f"Question : {q['question']}\n\nFaits de référence :\n{facts}\n\n{body}"
        print(f"[{time.strftime('%H:%M:%S')}] judge {q['id']} ({', '.join(labels.values())})", flush=True)
        verdict = judge.invoke([SystemMessage(JUDGE_SYSTEM), HumanMessage(prompt)])
        by_label = {sc.label.strip().upper()[:1]: sc.model_dump() for sc in verdict.scores}
        path.write_text(json.dumps({"question_id": q["id"], "labels": labels, "judge_model": JUDGE_MODEL,
                                    "scores": {s: by_label.get(labels[s]) for s in systems}},
                                   ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["run", "judge", "report"])
    parser.add_argument("--only", nargs="+", help="question ids")
    args = parser.parse_args()
    if args.command == "run":
        cmd_run(args.only)
    elif args.command == "judge":
        cmd_judge(args.only)
    else:
        from scripts.comparison_report import build_report
        build_report()
    return 0


if __name__ == "__main__":
    sys.exit(main())
