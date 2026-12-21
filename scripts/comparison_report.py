"""Builds results/comparison/comparison_report.md and the figures from the raw results and the judge."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results" / "comparison"
RAW, JUDGE, FIG = OUT / "raw", OUT / "judge", OUT / "figures"
QUESTIONS = json.loads((ROOT / "evaluation" / "questions.json").read_text(encoding="utf-8"))
REVIEW_PATH = ROOT / "evaluation" / "manual_review.json"
REVIEW = json.loads(REVIEW_PATH.read_text(encoding="utf-8")) if REVIEW_PATH.exists() else {}

SYSTEMS = ["classic", "agentic_docs", "agentic_full"]
LABELS = {"classic": "RAG classique", "agentic_docs": "Agentic (documents seuls)",
          "agentic_full": "Agentic (4 agents)"}
# Categorical slots 1-3 of the validated reference palette (fixed order, one colour per system).
COLORS = {"classic": "#257de0", "agentic_docs": "#f47230", "agentic_full": "#00b894"}
CATEGORIES = {"documents": "Documents", "sql": "SQL", "analyst": "Analyse", "web": "Web",
              "combo2": "2 sources", "combo3": "3 sources"}
TEXT, TEXT2, GRID = "#1f1f1f", "#6b6b6b", "#e7e7e7"


def load() -> dict:
    data: dict = defaultdict(dict)
    for path in RAW.glob("*.json"):
        r = json.loads(path.read_text(encoding="utf-8"))
        j = JUDGE / f"{r['question_id']}.json"
        if j.exists():
            raw = json.loads(j.read_text(encoding="utf-8"))["scores"].get(r["system"])
            r["judge_raw"] = raw
            review = REVIEW.get(r["question_id"], {}).get(r["system"], {})
            if raw:
                merged = {**raw, **{k: v for k, v in review.items() if k in (
                    "correctness", "completeness", "faithfulness", "relevance")}}
                # After review: explicitly kept judge flags (all of them if nothing was rejected) + missed ones.
                kept = review.get("kept", []) if review.get("rejected") else list(raw["hallucinations"])
                merged["hallucinations"] = kept + review.get("added", [])
                merged["review"] = review
                r["judge"] = merged
        data[r["question_id"]][r["system"]] = r
    return data


def quality(r: dict, raw: bool = False) -> float | None:
    """Judge score in % = (correctness + completeness + faithfulness + relevance) / 8.

    raw=False uses the scores after manual verification (evaluation/manual_review.json)."""
    j = r.get("judge_raw") if raw else r.get("judge")
    if not j:
        return None
    return 100 * (j["correctness"] + j["completeness"] + j["faithfulness"] + j["relevance"]) / 8


def _m(values, digits=1):
    values = [v for v in values if v is not None]
    return round(mean(values), digits) if values else None


def fmt(v, suffix=""):
    if v is None:
        return "—"
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return f"{v:,}{suffix}".replace(",", " ")


def summarize(rows: list[dict]) -> dict:
    js = [r.get("judge") or {} for r in rows]
    num = [r["numeric"]["accuracy"] for r in rows if r["numeric"]["accuracy"] is not None]
    return {
        "n": len(rows),
        "quality": _m([quality(r) for r in rows]),
        "quality_raw": _m([quality(r, raw=True) for r in rows]),
        "correctness": _m([j.get("correctness") for j in js], 2),
        "completeness": _m([j.get("completeness") for j in js], 2),
        "faithfulness": _m([j.get("faithfulness") for j in js], 2),
        "relevance": _m([j.get("relevance") for j in js], 2),
        "hallucinations": sum(len(j.get("hallucinations") or []) for j in js),
        "numeric": round(100 * mean(num), 1) if num else None,
        "latency": _m([r["latency_s"] for r in rows], 2),
        "wait": _m([r["usage"].get("rate_limit_wait_s", 0) for r in rows], 1),
        "calls": _m([r["usage"]["llm_calls"] for r in rows]),
        "tokens_in": _m([r["usage"]["input_tokens"] for r in rows], 0),
        "tokens_out": _m([r["usage"]["output_tokens"] for r in rows], 0),
        "total_in": sum(r["usage"]["input_tokens"] for r in rows),
        "total_out": sum(r["usage"]["output_tokens"] for r in rows),
        "total_calls": sum(r["usage"]["llm_calls"] for r in rows),
        "invalid_citations": sum(len(r.get("invalid_citations") or []) for r in rows),
    }


def summary_table(groups: dict[str, list[dict]]) -> list[str]:
    head = ("| Système | n | Qualité (vérifiée) | Qualité (juge brut) | Exactitude /2 | Complétude /2 | Fidélité /2 | Hallucinations | "
            "Valeurs exactes | Latence moy. (dont attente quota mesurée*) | Appels LLM moy. | Tokens entrée moy. | Tokens sortie moy. |")
    lines = [head, "|" + "---|" * 13]
    for system, rows in groups.items():
        if not rows:
            continue
        s = summarize(rows)
        lines.append(f"| {LABELS[system]} | {s['n']} | {fmt(s['quality'], ' %')} | {fmt(s['quality_raw'], ' %')} | "
                     f"{fmt(s['correctness'])} | "
                     f"{fmt(s['completeness'])} | {fmt(s['faithfulness'])} | {s['hallucinations']} | "
                     f"{fmt(s['numeric'], ' %')} | {fmt(s['latency'], ' s')} ({fmt(s['wait'], ' s')}) | {fmt(s['calls'])} | "
                     f"{fmt(s['tokens_in'])} | {fmt(s['tokens_out'])} |")
    return lines


# --------------------------------------------------------------------------- #
# Figures
# --------------------------------------------------------------------------- #
def _style(ax, title: str, ylabel: str) -> None:
    ax.set_title(title, loc="left", fontsize=11, color=TEXT, pad=10)
    ax.set_ylabel(ylabel, fontsize=9, color=TEXT2)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=TEXT2, labelsize=9, length=0)


def grouped_bars(path: Path, title: str, ylabel: str, groups: list[str], values: dict[str, list],
                 suffix: str = "", caption: str = "") -> None:
    systems = [s for s in SYSTEMS if s in values and any(v is not None for v in values[s])]
    if not systems:
        return
    fig, ax = plt.subplots(figsize=(8, 3.6), dpi=160)
    width = 0.8 / len(systems)
    for i, s in enumerate(systems):
        xs = [g + (i - (len(systems) - 1) / 2) * width for g in range(len(groups))]
        vals = values[s]
        bars = ax.bar([x for x, v in zip(xs, vals) if v is not None], [v for v in vals if v is not None],
                      width=width - 0.03, color=COLORS[s], label=LABELS[s], edgecolor="white", linewidth=1)
        for b, v in zip(bars, [v for v in vals if v is not None]):
            ax.annotate(f"{v:.3g}{suffix}", (b.get_x() + b.get_width() / 2, b.get_height()),
                        xytext=(0, 2), textcoords="offset points", ha="center", va="bottom", fontsize=7,
                        color=TEXT)
    ax.set_xticks(range(len(groups)), groups)
    _style(ax, title, ylabel)
    ax.legend(frameon=False, fontsize=8, loc="upper left", bbox_to_anchor=(0, -0.12), ncol=3)
    if caption:
        fig.text(0.01, 0.005, caption, fontsize=7, color=TEXT2)
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def build_figures(data: dict) -> list[str]:
    FIG.mkdir(parents=True, exist_ok=True)
    cats = [c for c in CATEGORIES if any(q["category"] == c for q in QUESTIONS)]
    by = {s: {c: [data[q["id"]][s] for q in QUESTIONS if q["category"] == c and s in data[q["id"]]]
              for c in cats} for s in SYSTEMS}
    figs = []

    def series(metric):
        return {s: [summarize(by[s][c])[metric] if by[s][c] else None for c in cats] for s in SYSTEMS}

    grouped_bars(FIG / "quality_by_category.png", "Qualité des réponses par type de question (juge LLM vérifié manuellement, %)",
                 "score moyen (%)", [CATEGORIES[c] for c in cats], series("quality"), " %",
                 "Score = (exactitude + complétude + fidélité + pertinence) / 8 ; juge gpt-oss-120b à l'aveugle, corrigé (manual_review.json).")
    figs.append("quality_by_category.png")
    grouped_bars(FIG / "latency_by_category.png", "Temps de réponse moyen par type de question (s)",
                 "secondes", [CATEGORIES[c] for c in cats], series("latency"), " s",
                 "Inclut les attentes de quota Groq éventuelles (offre gratuite).")
    figs.append("latency_by_category.png")

    # Cost per question: tokens in / out and LLM calls, one small chart each (no dual axis).
    fig, axes = plt.subplots(1, 3, figsize=(9, 3.2), dpi=160)
    systems = [s for s in SYSTEMS if any(by[s][c] for c in cats)]
    for ax, metric, title in zip(axes, ["tokens_in", "tokens_out", "calls"],
                                 ["Tokens d'entrée / question", "Tokens de sortie / question",
                                  "Appels LLM / question"]):
        vals = [summarize([r for c in cats for r in by[s][c]])[metric] for s in systems]
        bars = ax.bar(range(len(systems)), vals, color=[COLORS[s] for s in systems], width=0.65,
                      edgecolor="white", linewidth=1)
        for b, v in zip(bars, vals):
            ax.annotate(fmt(v), (b.get_x() + b.get_width() / 2, b.get_height()), xytext=(0, 2),
                        textcoords="offset points", ha="center", fontsize=8, color=TEXT)
        short = {"classic": "Classique", "agentic_docs": "Agentic\ndocuments", "agentic_full": "Agentic\n4 agents"}
        ax.set_xticks(range(len(systems)), [short[s] for s in systems], fontsize=8)
        _style(ax, title, "")
    fig.text(0.01, 0.01, "Moyenne sur toutes les questions exécutées par chaque système.", fontsize=7,
             color=TEXT2)
    fig.tight_layout()
    fig.savefig(FIG / "cost_per_question.png", facecolor="white")
    plt.close(fig)
    figs.append("cost_per_question.png")

    # Quality vs tokens per question (trade-off), one colour per system, direct labels on a few points.
    fig, ax = plt.subplots(figsize=(7, 3.8), dpi=160)
    for s in systems:
        pts = [(r["usage"]["input_tokens"] + r["usage"]["output_tokens"], quality(r), r["question_id"])
               for c in cats for r in by[s][c] if quality(r) is not None]
        if pts:
            ax.scatter([p[0] for p in pts], [p[1] for p in pts], s=42, color=COLORS[s], label=LABELS[s],
                       edgecolor="white", linewidth=1.5, zorder=3)
    ax.set_xscale("symlog", linthresh=1000)
    _style(ax, "Compromis qualité / coût par question", "qualité (%)")
    ax.set_xlabel("tokens consommés (entrée + sortie, échelle log)", fontsize=9, color=TEXT2)
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    fig.tight_layout()
    fig.savefig(FIG / "quality_vs_tokens.png", facecolor="white")
    plt.close(fig)
    figs.append("quality_vs_tokens.png")
    return figs


# --------------------------------------------------------------------------- #
# Report
# --------------------------------------------------------------------------- #
def build_report() -> None:
    data = load()
    figs = build_figures(data)
    docs = [q for q in QUESTIONS if q["category"] == "documents"]
    other = [q for q in QUESTIONS if q["category"] != "documents"]

    def rows(qs, system):
        return [data[q["id"]][system] for q in qs if system in data[q["id"]]]

    lines = ["# Analyse comparative : RAG classique vs Agentic RAG", "",
             "Résultats réels générés par `scripts/evaluate_comparison.py` (réponses brutes dans `raw/`, notes du "
             "juge dans `judge/`). Juge : `openai/gpt-oss-120b`, évaluation à l'aveugle (réponses anonymisées et "
             "mélangées). « Valeurs exactes » = part des chiffres et dates de référence, calculés directement "
             "depuis la base SQL, retrouvés dans la réponse.", "",
             "## 1. À sources identiques (documents uniquement, D1–D6)", ""]
    lines += summary_table({s: rows(docs, s) for s in SYSTEMS})
    lines += ["", "## 2. Valeur ajoutée des sources SQL, analyse et Web (S, A, W, C)", ""]
    lines += summary_table({s: rows(other, s) for s in ("classic", "agentic_full")})
    lines += ["", "### Par type de question", "",
              "| Type | Questions | Qualité RAG classique | Qualité Agentic | Valeurs exactes classique | "
              "Valeurs exactes Agentic |", "|---|---|---|---|---|---|"]
    for cat, label in CATEGORIES.items():
        qs = [q for q in QUESTIONS if q["category"] == cat]
        if not qs:
            continue
        c, a = summarize(rows(qs, "classic")), summarize(rows(qs, "agentic_full"))
        lines.append(f"| {label} | {', '.join(q['id'] for q in qs)} | {fmt(c['quality'], ' %')} | "
                     f"{fmt(a['quality'], ' %')} | {fmt(c['numeric'], ' %')} | {fmt(a['numeric'], ' %')} |")
    lines += ["", "## 3. Questions complexes vs simples", "",
              "| Système | Qualité questions simples | Qualité questions complexes |", "|---|---|---|"]
    for s in ("classic", "agentic_full"):
        simple = summarize(rows([q for q in QUESTIONS if not q["complex"]], s))
        complex_ = summarize(rows([q for q in QUESTIONS if q["complex"]], s))
        lines.append(f"| {LABELS[s]} | {fmt(simple['quality'], ' %')} | {fmt(complex_['quality'], ' %')} |")
    lines += ["", "## 4. Coût total de l'évaluation", "",
              "| Système | Questions | Appels LLM | Tokens entrée | Tokens sortie | Citations invalides |",
              "|---|---|---|---|---|---|"]
    for s in SYSTEMS:
        r = [data[q["id"]][s] for q in QUESTIONS if s in data[q["id"]]]
        if r:
            t = summarize(r)
            lines.append(f"| {LABELS[s]} | {t['n']} | {fmt(t['total_calls'])} | {fmt(t['total_in'])} | "
                         f"{fmt(t['total_out'])} | {t['invalid_citations']} |")
    lines += ["", "## 5. Détail par question", "",
              "| Question | Système | Statut | Agents | Qualité | Valeurs exactes | Hallucinations (juge) | "
              "Latence | Appels | Tokens in/out |", "|---|---|---|---|---|---|---|---|---|---|"]
    for q in QUESTIONS:
        for s in SYSTEMS:
            r = data[q["id"]].get(s)
            if not r:
                continue
            j = r.get("judge") or {}
            num = r["numeric"]
            num_cell = f"{num['hits']}/{num['total']}" if num["total"] else "—"
            lines.append(
                f"| {q['id']} | {LABELS[s]} | {r['status']} | {', '.join(a.replace('_agent', '') for a in r['agents_used']) or '—'} | "
                f"{fmt(_m([quality(r)]), ' %')} | {num_cell} | "
                f"{'; '.join(j.get('hallucinations') or []) or '—'} | {r['latency_s']} s | {r['usage']['llm_calls']} | "
                f"{r['usage']['input_tokens']}/{r['usage']['output_tokens']} |")
    lines += ["", "## 6. Vérification manuelle du juge", "",
              "Toutes les hallucinations signalées par le juge ont été contrôlées dans le corpus, la base et les preuves "
              "enregistrées. Corrections appliquées (`evaluation/manual_review.json`) :", ""]
    for qid, systems in REVIEW.items():
        if qid.startswith("_"):
            continue
        for system, rv in systems.items():
            items = [f"rejeté : {x}" for x in rv.get("rejected", [])] + [f"ajouté : {x}" for x in rv.get("added", [])]
            if rv.get("added_note"):
                items.append(rv["added_note"])
            lines.append(f"- **{qid} — {LABELS[system]}** : " + " ; ".join(items))
    after = OUT / "after_fix"
    if after.exists() and any(after.glob("*.json")):
        lines += ["", "## 7. Ré-exécution après correction des défauts", "",
                  "Les défauts révélés par l'évaluation (preuves perdues quand un agent atteint sa limite d'itérations, "
                  "déduplication des preuves Web qui gardait l'extrait au lieu de la page lue, synthèse qui comblait une "
                  "tâche échouée de mémoire) ont été corrigés ; les questions touchées ont été ré-exécutées. Ces "
                  "résultats ne remplacent pas ceux des sections 1–5.", "",
                  "| Question | Avant : statut / agents en échec / preuves | Après : statut / agents en échec / preuves | "
                  "Valeurs exactes avant → après | Latence avant → après | Appels avant → après |",
                  "|---|---|---|---|---|---|"]
        for path in sorted(after.glob("agentic_full__*.json")):
            new = json.loads(path.read_text(encoding="utf-8"))
            old = data[new["question_id"]].get("agentic_full")
            if not old:
                continue

            def desc(r):
                failed = [e["node"] for e in r.get("trace", []) if e.get("type") == "result"
                          and e.get("status") in ("error", "not_found")]
                n_ev = sum(1 for e in r.get("trace", []) if e.get("type") == "evidence") and \
                    [e for e in r["trace"] if e.get("type") == "evidence"][-1]["items"]
                return f"{r['status']} / {', '.join(failed) or 'aucun'} / {n_ev}"
            on, nn = old["numeric"], new["numeric"]
            lines.append(f"| {new['question_id']} | {desc(old)} | {desc(new)} | "
                         f"{on['hits']}/{on['total']} → {nn['hits']}/{nn['total']} | {old['latency_s']} → "
                         f"{new['latency_s']} s | {old['usage']['llm_calls']} → {new['usage']['llm_calls']} |")
        verdicts = REVIEW.get("_after_fix", {})
        if verdicts:
            lines += ["", "**Vérification manuelle des ré-exécutions :**", ""] + \
                     [f"- **{qid}** : {txt}" for qid, txt in sorted(verdicts.items())]
        for path in sorted(after.glob("agentic_full__*.json")):
            new = json.loads(path.read_text(encoding="utf-8"))
            lines += ["", f"**{new['question_id']} après correction** (modèle des agents : {new.get('agent_model')}) :", "",
                      "\n".join("> " + ln for ln in new["answer"].splitlines())]
    lines += ["", "## 8. Figures", ""] + [f"![{f}](figures/{f})" for f in figs if (FIG / f).exists()]
    lines += ["", "## 9. Réponses complètes", ""]
    for q in QUESTIONS:
        lines += [f"### {q['id']} — {q['question']}", ""]
        for s in SYSTEMS:
            r = data[q["id"]].get(s)
            if r:
                j = r.get("judge") or {}
                lines += [f"**{LABELS[s]}** — {r['status']} — modèle des agents : {r.get('agent_model') or '—'} — "
                          f"juge : {j.get('comment', '—')}", "",
                          "\n".join("> " + ln for ln in r["answer"].splitlines()), ""]
    (OUT / "comparison_report.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Saved {(OUT / 'comparison_report.md').relative_to(ROOT)} and {len(figs)} figures")


if __name__ == "__main__":
    build_report()
