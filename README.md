# CryptoRAG Agentic

**Assistant Agentic RAG multi-sources sur les cryptomonnaies (Bitcoin, Ethereum, Solana)**
— évolution agentique du mini-projet [CryptoRAG AI](https://github.com/MedJegham/CryptoRAG-AI).

Mini-projet du module *Prompt Engineering & Agentic IA* — 5ᵉ année Génie Informatique, spécialité Data Science
(AU 2026/2027). **Auteur :** Mohamed Jegham — **Enseignante :** Dr Ing Rihab LAAJILI.
**Rapport :** [`docs/RAPPORT.md`](docs/RAPPORT.md)

---

## 1. Problématique

Le RAG du projet précédent répond à partir d'un seul retriever documentaire (whitepapers Bitcoin et Ethereum,
documentation Solana). Il ne sait ni donner un prix à une date, ni calculer une volatilité, ni connaître
l'actualité : il refuse. **CryptoRAG Agentic** décide lui-même quelles sources interroger (documents, base SQL,
calculs, Web), les combine, vérifie sa réponse (Reflection) et cite chaque affirmation.

## 2. Architecture retenue : Multi-Agent (orchestrateur + agents spécialisés)

```
Utilisateur ─► Garde-fou d'entrée ─► Orchestrateur (plan structuré, mémoire)
                (règles + Llama        │  Send() en parallèle (étape 1), puis étape 2 si dépendance
                 Prompt Guard 2)       ├─► Agent Documents ─► search_documents (retriever ChromaDB du RAG)
                                       ├─► Agent SQL ───────► run_sql (SQLite, lecture seule)
                                       ├─► Agent Web ───────► web_search / read_webpage (DuckDuckGo)
                                       └─► Agent Analyste ──► price_statistics / compare_assets / event_price_impact
                                                   │                                  (agent supplémentaire, bonus)
                                                   ▼
                              Collecte : registre de preuves dédupliqué [D1] [S1] [W1] [A1]
                                                   ▼
                    Synthèse ◄── révision ── Réflexion (critique, autre famille de modèle)
                                                   │   └── infos manquantes ──► re-planification
                                                   ▼
                                     Garde-fou de sortie ─► réponse + sources + trace
```

| Rôle | Modèle (Groq) | Pourquoi |
|---|---|---|
| Orchestrateur (plan JSON structuré) | `qwen/qwen3.8-27b` | planification rapide (≈ 1–2 s), bonne résolution des références conversationnelles |
| Agents Documents / SQL / Web / Analyste | `openai/gpt-oss-20b` | appels d'outils fiables, peu coûteux |
| Synthèse | `openai/gpt-oss-120b` | même modèle que le générateur du RAG classique → comparaison équitable |
| Réflexion (critique) | `qwen/qwen3.8-27b` | famille différente du rédacteur : limite l'auto-complaisance |
| Garde-fou d'injection | `meta-llama/llama-prompt-guard-2-86m` | classifieur dédié (score 0–1) |

La répartition des rôles sur plusieurs modèles est aussi imposée par l'offre gratuite de Groq : chaque modèle a son
propre quota (100 requêtes/jour, 8 000 tokens/min).

## 3. Sources d'information

| Source | Contenu | Outil |
|---|---|---|
| **Documents** | corpus du projet RAG (103 chunks, ChromaDB, `all-MiniLM-L6-v2`) réutilisé tel quel (`src/`) | `search_documents` |
| **SQL** | `data/crypto.db` : 3 tables liées par clés étrangères — `cryptocurrencies` (3), `daily_prices` (6 537 prix journaliers réels BTC/ETH/SOL 2021-01-01 → 2026-12-19, Binance), `network_events` (30 événements datés et sourcés : halvings, upgrades, pannes Solana, ETF…) | `run_sql` |
| **Web** | DuckDuckGo via `ddgs` (repli Bing/Google/Brave du même paquet si DuckDuckGo ne répond pas), lecture de page | `web_search`, `read_webpage` |
| **Calculs** (bonus) | indicateurs financiers calculés en Python sur la base (rendement, volatilité, drawdown, corrélation, impact d'événements) | `price_statistics`, `compare_assets`, `event_price_impact` |

Accès SQL **en lecture seule**, garanti par 4 couches indépendantes : validation (un seul `SELECT`/`WITH`, mots-clés
d'écriture interdits), connexion SQLite `mode=ro`, *authorizer* SQLite qui refuse toute action autre que la lecture,
délai maximal de 5 s ; résultats limités à 30 lignes.

## 4. Exigences couvertes

| Exigence | Implémentation |
|---|---|
| LangChain + LangGraph | agents `langchain.agents.create_agent`, graphe `langgraph` `StateGraph` + `Send` (`agentic/graph.py`) |
| Sélection dynamique, enchaînement, combinaison | plan structuré de l'orchestrateur (agents + instructions + étape 1/2), exécution parallèle puis séquentielle |
| Reformulation si résultats insuffisants | l'agent Documents reformule quand la similarité < 0,30 ; l'agent SQL corrige sa requête après une erreur ; la Réflexion peut demander une re-planification |
| Reflection | vérification déterministe des citations + critique LLM (fidélité, complétude, pertinence) → révision |
| État, mémoire, erreurs, limites | `GraphState` typé, mémoire par `thread_id` (checkpointer SQLite), erreurs capturées à chaque niveau (outil, agent, orchestrateur, synthèse), 1 révision, 1 re-planification, ≈ 4 appels d'outil par agent, 5 tâches par plan, `recursion_limit` |
| Guardrails | entrée : longueur, clé privée / phrase de récupération (jamais transmise au LLM et masquée dans la mémoire), injection (règles + Prompt Guard 2), demande d'écriture ; périmètre (orchestrateur) ; outils : SQL lecture seule, anti-SSRF ; sortie : citations valides, secrets masqués, avertissement « pas un conseil en investissement » |
| Traçabilité | trace horodatée de chaque décision, action (outil + arguments), observation, critique ; sources numérotées ; journal de consommation `results/usage_ledger.jsonl` |
| Interface | Streamlit : chat avec mémoire, progression en direct, sources, trace, base SQL, architecture |

## 5. Installation et exécution

Prérequis : Python 3.11, une clé API Groq (https://console.groq.com/keys).

```bash
git clone https://github.com/MedJegham/CryptoRAG-Agentic.git
cd CryptoRAG-Agentic
python -m venv .venv
# Windows : .venv\Scripts\activate      Linux/macOS : source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # Windows : copy .env.example .env  — puis renseigner GROQ_API_KEY

streamlit run app.py            # interface : http://localhost:8501
python -m agentic.cli -v "Quel était le prix de l'ETH le jour de The Merge ?"   # ligne de commande + trace
python -m agentic.cli --chat    # conversation avec mémoire
```

La base `data/crypto.db` et l'index `chroma_db/` sont fournis. Pour les reconstruire :

```bash
python scripts/fetch_prices.py      # prix réels (API publique Binance, sans clé) -> data/sql/daily_prices.csv
python scripts/create_database.py   # schema.sql + seed_reference.sql + CSV -> data/crypto.db
python scripts/build_index.py       # index vectoriel du projet RAG
```

## 6. Tests et évaluation

```bash
pytest -q                                          # tests unitaires et tests du graphe (sans appel LLM)
python scripts/evaluate_comparison.py run          # RAG classique vs Agentic (reprise automatique)
python scripts/evaluate_comparison.py judge        # juge LLM à l'aveugle
python scripts/evaluate_comparison.py report       # tableaux + figures -> results/comparison/
python scripts/functional_tests.py                 # tests fonctionnels -> results/functional_tests.md
python -m mcp_server.client_demo                   # test du serveur MCP -> results/mcp_demo.md
```

### Résultats (réels, détail dans `results/comparison/comparison_report.md`)

14 questions communes, juge LLM à l'aveugle puis vérification manuelle de chaque hallucination signalée :

| | RAG classique | Agentic (documents seuls) | Agentic (4 agents) |
|---|---|---|---|
| Qualité — questions documentaires (D1–D6) | 83,3 % | 100 % | 95,8 % |
| Qualité — questions SQL / calcul / Web / combinées | 37,5 % | — | 79,7 % |
| Valeurs de référence retrouvées (calculées depuis la base) | 0 % | — | 100 % |
| Appels LLM / question | 1,9 | 10,2 | 10,6 |
| Tokens d'entrée / question | 946 | 14 138 | 15 751 |
| Latence moyenne (offre gratuite Groq, quotas inclus) | 1,3 s | 30,5 s | 65,6 s |

Tests fonctionnels (15 scénarios : sources seules, 2 et 3 sources, recherche infructueuse, pannes, hors périmètre,
garde-fous, mémoire) : **14 réussis dont 3 avec réserves, 1 échec** (F03, Web seul, défaut corrigé et ré-exécuté) —
`results/functional_tests.md`. Ré-exécutions après correction : section 7 de `comparison_report.md`.
Démonstration MCP : `results/mcp_demo.md`. Tests automatisés : 63 (`pytest -q`, sans appel LLM).

## 7. Bonus réalisés

- **Serveur MCP** (`mcp_server/server.py`, FastMCP, transport stdio) : `search_documents`, `get_database_schema`,
  `run_sql_query`, `price_statistics`, `web_search`, `ask_cryptorag` (assistant complet) + ressource
  `cryptorag://schema`. Testé avec un vrai client MCP et via `langchain-mcp-adapters` (`results/mcp_demo.md`).
- **Agent supplémentaire : Analyste quantitatif** — les LLM calculent mal et SQLite n'a pas d'écart-type : l'agent
  choisit le calcul, le code Python le fait de façon déterministe (volatilité annualisée, drawdown, corrélations,
  variation du prix autour des halvings / pannes / upgrades).

## 8. Structure

```
├── app.py                  # interface Streamlit
├── agentic/                # couche agentique
│   ├── graph.py            # graphe LangGraph (orchestrateur, agents, collecte, synthèse, réflexion, garde-fous)
│   ├── agents.py           # 4 agents ReAct (create_agent)
│   ├── tools/              # doc_tools, sql_tools, web_tools, analyst_tools
│   ├── guardrails.py, prompts.py, llm.py (modèles, quotas, comptage tokens), runner.py, cli.py, config.py
├── src/                    # RAG classique du projet précédent (retriever réutilisé, baseline de comparaison)
├── mcp_server/             # serveur MCP + client de démonstration
├── data/                   # corpus, crypto.db, scripts SQL (schema.sql, seed_reference.sql, daily_prices.csv)
├── evaluation/questions.json
├── scripts/                # création BDD, évaluation comparative, tests fonctionnels, rapport
├── tests/                  # pytest
├── results/                # résultats réels (comparaison, tests fonctionnels, MCP, consommation)
└── docs/RAPPORT.md         # rapport
```

## 9. Sécurité

La clé API est lue depuis `.env` (ignoré par Git). Aucun secret n'est présent dans le code ni dans les résultats.
