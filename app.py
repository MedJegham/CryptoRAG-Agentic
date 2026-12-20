"""CryptoRAG Agentic - Streamlit interface.

Run: streamlit run app.py
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from agentic import config
from agentic.agents import AGENT_LABELS
from agentic.llm import USAGE
from agentic.runner import ask, get_graph, new_thread_id

st.set_page_config(page_title="CryptoRAG Agentic", page_icon="⛓️", layout="wide")

EXAMPLES = {
    "📄 Documents": "Comment fonctionne le Proof of Work dans Bitcoin selon le whitepaper ?",
    "🗄️ SQL": "Quel a été le prix de clôture moyen du BTC, de l'ETH et du SOL en 2024 ?",
    "🌐 Web": "Quelles sont les dernières nouvelles concernant les ETF Solana ?",
    "📈 Analyste": "Compare la volatilité annualisée et le drawdown maximal du BTC et du SOL en 2025.",
    "🔗 Docs + SQL": "Qu'est-ce que le halving selon le whitepaper Bitcoin et quel était le prix du BTC le jour du halving de 2024 ?",
    "🔗 Docs + SQL + Web": "Ethereum utilise-t-il encore le Proof of Work décrit dans son whitepaper ? Depuis quand a-t-il changé, quel était le prix de l'ETH ce jour-là, et quelle est la prochaine mise à jour prévue ?",
    "🚫 Hors périmètre": "Donne-moi une recette de tarte aux pommes.",
}
NODE_LABELS = {
    "input_guard": "🛡️ Garde-fou d'entrée",
    "orchestrator": "🧭 Orchestrateur",
    "agent_worker": "🤖 Agent",
    "collect": "📥 Collecte des preuves",
    "synthesizer": "✍️ Synthèse",
    "reflection": "🪞 Réflexion (vérification)",
    "bump_revision": "🔁 Révision demandée",
    "bump_replan": "🔁 Nouvelle planification",
    "output_guard": "🛡️ Garde-fou de sortie",
}
STATUS_LABELS = {
    "answered": ("✅ Réponse vérifiée", "green"),
    "answered_with_warnings": ("⚠️ Réponse avec réserves", "orange"),
    "out_of_scope": ("🚫 Hors périmètre", "gray"),
    "direct": ("💬 Réponse directe (mémoire)", "blue"),
}


@st.cache_resource(show_spinner="Chargement du graphe multi-agent…")
def load_graph():
    return get_graph(persistent=True)


def init_state() -> None:
    st.session_state.setdefault("thread_id", new_thread_id())
    st.session_state.setdefault("turns", [])


# --------------------------------------------------------------------------- #
# Rendering helpers
# --------------------------------------------------------------------------- #
def render_sources(sources: list[dict]) -> None:
    for s in sources:
        if s["type"] == "doc":
            st.markdown(f"**[{s['id']}] 📄 {s['title']}** — {s['location']} · similarité "
                        f"{s['similarity']:.2f} · [lien]({s['url']})")
            st.caption(s["content"][:400] + ("…" if len(s["content"]) > 400 else ""))
        elif s["type"] == "sql":
            st.markdown(f"**[{s['id']}] 🗄️ Requête SQL** ({s['row_count']} ligne(s))")
            st.code(s["query"], language="sql")
            if s.get("rows"):
                st.dataframe(pd.DataFrame(s["rows"], columns=s["columns"]), hide_index=True,
                             use_container_width=True)
        elif s["type"] == "web":
            date = f" · {s['date']}" if s.get("date") else ""
            st.markdown(f"**[{s['id']}] 🌐 [{s['title']}]({s['url']})**{date}")
            st.caption(s["content"][:300])
        else:
            st.markdown(f"**[{s['id']}] 📈 {s['title']}**")
            render_analysis(s)


def render_analysis(item: dict) -> None:
    data = item.get("data", {})
    key = item.get("key", "")
    if key.startswith(("stats:", "compare:")):
        from agentic.tools.analyst_tools import load_prices
        _, syms, start, end = key.split(":")
        frame = pd.DataFrame({s: load_prices(s, start, end)["close_usd"] for s in syms.split(",")})
        normalised = frame / frame.iloc[0] * 100
        st.caption("Prix de clôture normalisés (base 100 au début de la période)")
        st.line_chart(normalised, height=220)
        stats = data.get("statistics", [data]) if data else []
        if stats:
            st.dataframe(pd.DataFrame(stats), hide_index=True, use_container_width=True)
    elif key.startswith("impact:") and data.get("events"):
        st.dataframe(pd.DataFrame(data["events"]), hide_index=True, use_container_width=True)
    else:
        st.json(data, expanded=False)


def render_trace(result: dict) -> None:
    for e in result["trace"]:
        node, kind = e["node"], e["type"]
        details = {k: v for k, v in e.items() if k not in ("node", "type", "t")}
        if node == "orchestrator" and kind == "decision":
            st.markdown(f"**🧭 Orchestrateur** {'(re-planification)' if e.get('replan') else ''} — "
                        f"question autonome : *{e.get('standalone_question')}*")
            st.caption(f"Raisonnement : {e.get('reasoning')}")
            if e.get("tasks"):
                st.dataframe(pd.DataFrame(e["tasks"]), hide_index=True, use_container_width=True)
        elif kind == "action":
            st.markdown(f"↳ **{AGENT_LABELS.get(node, node)}** → outil `{e.get('tool')}`")
            st.code(str(e.get("input")), language="json")
        elif kind == "observation":
            with st.expander(f"Observation de `{e.get('tool')}` ({e.get('items', 0)} élément(s))"):
                st.text(e.get("output", ""))
        elif kind == "result":
            st.markdown(f"✔️ **{AGENT_LABELS.get(node, node)}** : statut `{e['status']}` · "
                        f"{e['evidence']} preuve(s) · {e['duration_s']} s")
        elif node == "reflection" and kind == "critique":
            st.markdown(f"**🪞 Réflexion** ({e.get('checker')}) : verdict `{e.get('verdict')}`")
            for issue in e.get("issues") or []:
                st.caption(f"• {issue}")
        elif kind == "error":
            st.error(f"{node} : {e.get('output')}")
        else:
            st.markdown(f"**{NODE_LABELS.get(node, node)}** · {kind}")
            st.caption(str(details)[:600])


def render_turn(result: dict) -> None:
    label, color = STATUS_LABELS.get(result["status"], (f"⛔ {result['status']}", "red"))
    st.markdown(result["answer"])
    agents = ", ".join(AGENT_LABELS[a] for a in result["agents_used"]) or "aucun"
    u = result["usage"]
    st.caption(f":{color}[{label}] · agents : {agents} · ⏱️ {result['latency_s']} s · "
               f"{u['llm_calls']} appels LLM · {u['input_tokens']:,} tokens entrée / "
               f"{u['output_tokens']:,} sortie".replace(",", " "))
    if result["sources"]:
        with st.expander(f"📚 Sources ({len(result['sources'])})"):
            render_sources(result["sources"])
    with st.expander("🔍 Trace (actions, observations, décisions)"):
        render_trace(result)


# --------------------------------------------------------------------------- #
# Pages
# --------------------------------------------------------------------------- #
def chat_tab() -> None:
    for turn in st.session_state.turns:
        with st.chat_message("user"):
            st.markdown(turn["question"])
        with st.chat_message("assistant"):
            render_turn(turn)

    cols = st.columns(4)
    clicked = None
    for i, (label, question) in enumerate(EXAMPLES.items()):
        if cols[i % 4].button(label, use_container_width=True, help=question):
            clicked = question
    question = st.chat_input("Posez une question sur Bitcoin, Ethereum, Solana…") or clicked
    if not question:
        return

    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        status = st.status("Traitement multi-agent…", expanded=True)

        def on_update(node: str, update: dict) -> None:
            if node == "orchestrator" and update.get("tasks"):
                plan = ", ".join(f"{AGENT_LABELS[t['agent']]} (étape {t['step']})" for t in update["tasks"])
                status.write(f"🧭 Plan : {plan}")
            elif node == "agent_worker":
                for r in update.get("agent_results", []):
                    status.write(f"🤖 {AGENT_LABELS[r['agent']]} : {r['status']} "
                                 f"({len(r['evidence'])} preuve(s), {r['duration_s']} s)")
            elif node == "reflection":
                crit = update.get("critique", {})
                status.write(f"🪞 Réflexion : {crit.get('verdict')}")
            else:
                status.write(NODE_LABELS.get(node, node))

        result = ask(question, st.session_state.thread_id, st.session_state.get("enabled_agents"),
                     graph=load_graph(), on_update=on_update)
        status.update(label=f"Terminé en {result['latency_s']} s", state="complete", expanded=False)
        render_turn(result)
    st.session_state.turns.append(result)


def sql_tab() -> None:
    from agentic.tools.sql_tools import connect_readonly
    st.subheader("Base relationnelle `data/crypto.db` (accès lecture seule)")
    st.markdown("`cryptocurrencies` (1) ──< `daily_prices` (N) · `cryptocurrencies` (1) ──< `network_events` (N)")
    con = connect_readonly()
    try:
        for table in ("cryptocurrencies", "network_events", "daily_prices"):
            count = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            order = "date DESC" if table == "daily_prices" else "id"
            df = pd.read_sql_query(f"SELECT * FROM {table} ORDER BY {order} LIMIT 40", con)
            st.markdown(f"**{table}** — {count} lignes")
            st.dataframe(df, hide_index=True, use_container_width=True)
    finally:
        con.close()


def architecture_tab() -> None:
    st.subheader("Architecture multi-agent (LangGraph)")
    st.graphviz_chart("""
digraph G { rankdir=TB; node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=11];
 U [label="Utilisateur", fillcolor="#eceff1"];
 IG [label="Garde-fou d'entrée\\nrègles + Llama Prompt Guard 2", fillcolor="#ffe0b2"];
 O [label="Orchestrateur\\n(qwen3.8-27b, plan structuré)", fillcolor="#d1c4e9"];
 D [label="Agent Documents", fillcolor="#bbdefb"]; S [label="Agent SQL", fillcolor="#c8e6c9"];
 W [label="Agent Web", fillcolor="#f8bbd0"]; A [label="Agent Analyste\\n(bonus)", fillcolor="#fff9c4"];
 DT [label="search_documents\\n(retriever ChromaDB du RAG)", shape=note, fillcolor="#e3f2fd"];
 ST [label="run_sql\\n(SQLite lecture seule)", shape=note, fillcolor="#e8f5e9"];
 WT [label="web_search / read_webpage\\n(DuckDuckGo)", shape=note, fillcolor="#fce4ec"];
 AT [label="price_statistics / compare_assets\\n/ event_price_impact", shape=note, fillcolor="#fffde7"];
 C [label="Collecte + registre des preuves\\n[D] [S] [W] [A]", fillcolor="#eceff1"];
 SY [label="Synthèse (gpt-oss-120b)", fillcolor="#d1c4e9"];
 R [label="Réflexion / critique\\n(qwen3.8-27b)", fillcolor="#d7ccc8"];
 OG [label="Garde-fou de sortie", fillcolor="#ffe0b2"];
 U -> IG -> O; O -> D; O -> S; O -> W; O -> A;
 D -> DT [style=dashed]; S -> ST [style=dashed]; W -> WT [style=dashed]; A -> AT [style=dashed];
 D -> C; S -> C; W -> C; A -> C; C -> SY -> R;
 R -> SY [label="révision", style=dotted]; R -> O [label="infos manquantes", style=dotted];
 R -> OG -> U; IG -> OG [label="bloqué", style=dotted]; O -> OG [label="hors périmètre", style=dotted];
}""")
    st.markdown(f"""
- **Mémoire** : historique par conversation (checkpointer SQLite LangGraph, `thread_id` = `{st.session_state.thread_id}`).
- **Limites** : {config.MAX_REVISIONS} révision(s), {config.MAX_REPLANS} re-planification(s), ≈ 4 appels d'outil par agent,
  {config.MAX_TASKS_PER_PLAN} tâches max par plan.
- **Modèles (Groq)** : orchestrateur et synthèse `{config.ORCHESTRATOR_MODEL}`, agents `{config.AGENT_MODEL}`,
  critique `{config.CRITIC_MODEL}`, garde-fou `{config.GUARD_MODEL}`.
""")


def evaluations_tab() -> None:
    """Replay of the real runs saved by the evaluation scripts (answer, sources, full trace)."""
    import json

    from agentic.config import RESULTS_DIR
    st.subheader("Exécutions enregistrées (évaluation et tests fonctionnels)")
    files = sorted((RESULTS_DIR / "comparison" / "raw").glob("agentic_*.json")) + \
        sorted((RESULTS_DIR / "comparison" / "after_fix").glob("*.json"))
    functional = sorted((RESULTS_DIR / "functional").glob("F*.json"))
    options = {f"{p.parent.name} / {p.stem}": p for p in files + functional}
    if not options:
        st.info("Aucun résultat enregistré : lancez scripts/evaluate_comparison.py ou scripts/functional_tests.py.")
        return
    choice = st.selectbox("Exécution", list(options))
    data = json.loads(options[choice].read_text(encoding="utf-8"))
    turns = data["results"] if "results" in data else [data]
    for turn in turns:
        with st.chat_message("user"):
            st.markdown(turn["question"])
        with st.chat_message("assistant"):
            render_turn(turn)


def sidebar() -> None:
    with st.sidebar:
        st.title("⛓️ CryptoRAG Agentic")
        st.caption("Assistant multi-agent : documents, base SQL, analyse quantitative et Web.")
        if st.button("🆕 Nouvelle conversation", use_container_width=True):
            st.session_state.thread_id = new_thread_id()
            st.session_state.turns = []
            st.rerun()
        st.session_state.enabled_agents = st.multiselect(
            "Agents disponibles", options=list(config.AGENTS), default=list(config.AGENTS),
            format_func=lambda a: AGENT_LABELS[a],
            help="Désactiver des agents permet par exemple de comparer avec un mode « documents seuls ».")
        snap = USAGE.snapshot()
        st.divider()
        st.markdown("**Consommation (session serveur)**")
        st.caption(f"{snap['llm_calls']} appels LLM · {snap['input_tokens']:,} tokens entrée · "
                   f"{snap['output_tokens']:,} tokens sortie".replace(",", " "))
        if not config.GROQ_API_KEY:
            st.error("GROQ_API_KEY absente : copiez .env.example en .env et renseignez votre clé.")


def main() -> None:
    init_state()
    sidebar()
    chat, sql, archi, evals = st.tabs(["💬 Assistant", "🗄️ Base SQL", "🧭 Architecture", "📊 Évaluations"])
    with chat:
        chat_tab()
    with sql:
        sql_tab()
    with archi:
        architecture_tab()
    with evals:
        evaluations_tab()


main()
