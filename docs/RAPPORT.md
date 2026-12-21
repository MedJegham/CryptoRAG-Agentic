# Rapport — CryptoRAG Agentic : assistant Agentic RAG multi-sources

**Module :** Prompt Engineering & Agentic IA — 5ᵉ année Génie Informatique (Data Science), AU 2026/2027
**Auteur :** Mohamed Jegham — **Enseignante :** Dr Ing Rihab LAAJILI
**Date :** 20 décembre 2026

---

## 1. Problématique

Le mini-projet précédent, **CryptoRAG AI**, est un RAG classique : une question est traduite en anglais,
vectorisée (`all-MiniLM-L6-v2`), les 4 passages les plus proches sont extraits d'un corpus de ≈ 21 pages
(whitepapers Bitcoin et Ethereum, documentation Solana) puis un LLM (`gpt-oss-120b`, Groq) rédige une réponse citée.
Ce pipeline est fiable sur les concepts présents dans les documents, mais il a trois limites structurelles :

1. **Une seule source, figée.** Il ne connaît ni les prix, ni les événements postérieurs aux documents
   (le whitepaper Ethereum de 2014 décrit le Proof of Work, abandonné en 2022), ni l'actualité.
2. **Aucun calcul.** Une moyenne, une volatilité ou un drawdown ne se trouvent pas dans un passage de texte.
3. **Un chemin unique.** Le pipeline exécute toujours les mêmes étapes ; il ne reformule pas une recherche
   infructueuse, ne combine pas plusieurs sources et ne vérifie pas sa réponse.

L'objectif est de faire évoluer ce RAG en un **système agentique** qui choisit seul les sources à interroger
(documents, base SQL, Web), enchaîne et combine les recherches, vérifie et corrige sa réponse, tout en restant
traçable, sûr et économe.

## 2. Architecture

### 2.1 Choix : Architecture 2 — Multi-Agent

![Architecture](screenshots/architecture.png)

Un **orchestrateur** analyse la question et produit un **plan structuré** (JSON validé par Pydantic) : la question
reformulée de façon autonome (résolution des références à l'historique), le verdict de périmètre et la liste des
tâches, chacune confiée à un **agent spécialisé** avec une instruction autonome et un numéro d'étape. Les tâches de
l'étape 1 s'exécutent **en parallèle** (API `Send` de LangGraph) ; une tâche d'étape 2 reçoit les résultats de
l'étape 1 (ex. trouver une date sur le Web, puis interroger le prix à cette date en SQL).

Les preuves renvoyées par les outils sont regroupées dans un **registre dédupliqué** et numérotées par type
(`[D1]` documents, `[S1]` SQL, `[W1]` Web, `[A1]` analyses). Un **synthétiseur** rédige la réponse en citant ces
identifiants, puis une étape de **Réflexion** la vérifie : contrôle déterministe des citations, puis critique par un
LLM d'une autre famille (fidélité aux preuves, complétude, pertinence). Selon le verdict, la réponse est acceptée,
**révisée** (retour au synthétiseur avec la liste des problèmes) ou complétée par une **re-planification**
(retour à l'orchestrateur avec l'information manquante). Des garde-fous encadrent l'entrée et la sortie.

Graphe LangGraph compilé (export `docs/langgraph.mmd`) :

```mermaid
graph TD;
  START --> input_guard;
  input_guard -.->|autorisé| orchestrator;
  input_guard -.->|bloqué| output_guard;
  orchestrator -.->|Send x N| agent_worker;
  orchestrator -.->|hors périmètre / mémoire| output_guard;
  agent_worker --> collect;
  collect -.->|étape 2| agent_worker;
  collect -.-> synthesizer;
  synthesizer -.-> reflection;
  reflection -.->|revise| bump_revision --> synthesizer;
  reflection -.->|more_info| bump_replan --> orchestrator;
  reflection -.->|accept / limites| output_guard;
  output_guard --> END;
```

### 2.2 Justification

- **Spécialisation des prompts.** Chaque agent a un prompt court et ciblé (schéma SQL complet pour l'agent SQL,
  consignes de reformulation pour l'agent Documents, règles de fiabilité des sources pour l'agent Web). Un agent
  unique devrait porter toutes ces consignes dans un seul prompt, plus long et plus coûteux à chaque itération.
- **Parallélisme.** Les sources indépendantes sont interrogées simultanément.
- **Contrôle du coût.** L'orchestrateur ne planifie que les agents utiles ; une question documentaire n'appelle que
  l'agent Documents.
- **Isolation des erreurs.** Un agent qui échoue (Web indisponible, requête SQL invalide) renvoie un résultat
  `error`/`not_found` ; les autres résultats restent exploitables et la réponse signale le manque.
- **Répartition des quotas.** Sur l'offre gratuite de Groq (100 requêtes/jour et 8 000 tokens/min **par modèle**),
  répartir les rôles sur plusieurs modèles est nécessaire pour tenir l'évaluation.

| Rôle | Modèle | Justification |
|---|---|---|
| Orchestrateur | `qwen/qwen3.8-27b` | sortie structurée fiable et rapide (0,7–1,9 s mesurés) |
| Agents | `openai/gpt-oss-20b` | appel d'outils, faible coût |
| Synthèse | `openai/gpt-oss-120b` | même générateur que le RAG classique : la comparaison porte sur l'architecture |
| Réflexion | `qwen/qwen3.8-27b` | famille différente du rédacteur (évite l'auto-validation) |
| Garde-fou | `llama-prompt-guard-2-86m` | classifieur d'injection dédié |

## 3. Agents et outils

| Agent | Outils | Comportement |
|---|---|---|
| **Documents** | `search_documents` = retriever ChromaDB du projet RAG (`src/retriever.py`, inchangé), Top-4, similarité cosinus | requête en anglais ; si la meilleure similarité < 0,30 (seuil du projet RAG) l'outil le signale et l'agent **reformule** (3 recherches max) ; sinon il déclare « NOT FOUND » |
| **SQL** | `run_sql` (SQLite lecture seule) | le schéma complet est dans son prompt ; génère une requête `SELECT` (jointures, filtres, agrégations), **corrige** sa requête après une erreur (3 essais) |
| **Web** | `web_search` (DuckDuckGo via `ddgs`, mode actualités du dernier mois), `read_webpage` | sources datées et URL obligatoires ; signale les contradictions |
| **Analyste** (bonus) | `price_statistics`, `compare_assets`, `event_price_impact` | ne calcule jamais lui-même : appelle un outil Python déterministe puis interprète |

**Base SQL** (`data/sql/schema.sql`, `seed_reference.sql`, `scripts/create_database.py`) :

```
cryptocurrencies (id PK, symbol, name, launch_date, consensus_mechanism, max_supply, creator, block_time_seconds, …)
      1 ──< daily_prices   (crypto_id FK, date, open/high/low/close_usd, volume_base, volume_usd, trades)   6 537 lignes
      1 ──< network_events (crypto_id FK, event_date, name, category, description, block_height, duration_hours, source_url)  30 lignes
```

Les prix sont réels : bougies journalières Binance (API publique, sans clé) du 01/01/2021 au 19/12/2026, archivées
dans `data/sql/daily_prices.csv`. Les 30 événements (halvings, upgrades Ethereum, pannes Solana, approbation des ETF,
faillite de FTX…) ont été saisis manuellement avec l'URL de la source publique de chacun.

**Garde-fous.**

| Niveau | Contrôle |
|---|---|
| Entrée (avant tout LLM) | question vide / > 1 500 caractères ; **clé privée ou phrase de récupération** : bloquée, jamais envoyée à un LLM et masquée dans la mémoire ; **injection de prompt** : règles FR/EN + score `llama-prompt-guard-2-86m` ≥ 0,90 ; **demande d'écriture** sur la base |
| Périmètre | l'orchestrateur refuse poliment les questions sans rapport avec les cryptomonnaies |
| Outils | SQL lecture seule (validation, `mode=ro`, *authorizer*, délai 5 s, 30 lignes) ; lecture Web limitée aux URL publiques (anti-SSRF) |
| Sortie | citations inexistantes supprimées ; clés API masquées ; avertissement « pas un conseil en investissement » pour les questions d'achat/vente ; réserves de la Réflexion affichées si elles persistent |

**État, mémoire, erreurs, limites.** L'état (`GraphState`) contient l'historique (`messages`, persistant par
`thread_id` grâce au checkpointer SQLite de LangGraph) et les canaux du tour courant (plan, résultats d'agents,
registre de preuves, brouillon, critique, compteurs, trace), réinitialisés à chaque question. Limites : 5 tâches par
plan, ≈ 4 appels d'outil par agent (`recursion_limit`), 1 révision, 1 re-planification, `recursion_limit` global
de 40. Chaque niveau capture ses erreurs : outil (message d'erreur renvoyé à l'agent), agent (statut `error`),
orchestrateur (plan de repli), synthèse (renvoi des résultats bruts des agents), Réflexion (réponse acceptée avec
mention). Les quotas Groq (HTTP 429) sont absorbés par une attente bornée.

**Traçabilité.** Chaque nœud ajoute des événements horodatés à la trace : contrôles du garde-fou, plan et
raisonnement de l'orchestrateur, délégations, chaque **action** (outil + arguments) et **observation** des agents,
critique et boucles, contrôles de sortie. L'interface affiche la trace, les sources (passages, requêtes SQL et
tableaux, liens Web, analyses avec graphique) et le coût de chaque réponse (latence, appels LLM, tokens).

## 4. Tests fonctionnels

Résultats réels (`results/functional_tests.md`, détail et réponses complètes ; captures dans `docs/screenshots/`).
Les tests F01–F06 réutilisent les exécutions de l'évaluation comparative (configuration complète) ; les autres
scénarios sont exécutés par `scripts/functional_tests.py`, avec injection de pannes pour les erreurs. Le quota
journalier de `gpt-oss-20b` étant épuisé après l'évaluation, F07–F14 ont été exécutés le 20/12 avec `gpt-oss-120b`
comme modèle des agents ; F15 l'a été le 21/12 avec la configuration de référence (`gpt-oss-20b`) — champ
`agent_model` de chaque fichier de résultat. Les 15 scénarios sont exécutés : 14 réussis (dont 3 avec réserves),
1 échec (F03, défaut corrigé depuis, voir §5.5).

| Test | Scénario | Résultat | Observation (trace) |
|---|---|---|---|
| F01 | Documents seuls (D2) | ✅ | orchestrateur → agent Documents uniquement ; réponse citant le whitepaper p. 3 |
| F02 | SQL seul (S1) | ✅ | agent SQL : `AVG(close_usd) … GROUP BY symbol` ; 3/3 valeurs exactes |
| F03 | Web seul (W1) | ❌ | l'agent Web a atteint sa limite d'itérations deux fois (re-planification comprise) et ses preuves étaient perdues : la réponse dit honnêtement ne rien avoir trouvé. Défaut corrigé (§5.5) |
| F04 | Documents + SQL (C2) | ✅ | whitepaper (PoW) + The Merge et prix du 15/09/2022 en SQL |
| F05 | SQL + Web (C3) | ✅ (réserves) | prix exact ; une partie des actualités n'est pas vérifiable dans les preuves enregistrées (défaut de déduplication, corrigé) |
| F06 | Documents + SQL + Web (C4) | ✅ (réserves) | 3 agents en parallèle ; 5 pannes / 52,5 h exacts ; la partie Web affirme à tort qu'aucune actualité pertinente n'existe : la Réflexion l'a signalé et l'interface affiche la réserve |
| F07 | Recherche infructueuse (NFT / Solidity dans le whitepaper Bitcoin) | ✅ (réserves) | 2 recherches documentaires reformulées, aucun passage pertinent : la réponse dit que le whitepaper Bitcoin n'en parle pas et renvoie au whitepaper Ethereum [D1][D2]. La Réflexion a demandé une révision (absence non prouvable par un extrait) : réponse livrée avec l'avertissement « Contrôle qualité » (9 appels, 10,9 s) |
| F08 | Panne du moteur Web (injection) | ✅ | 2 erreurs Web observées, pas de plantage : la partie SQL est répondue (moyenne BTC 2025 = 101 636 USD [S1], vérifiée en base : 101 635,67 sur 365 jours) et la réponse signale que les actualités ne sont pas vérifiables. Latence 887 s due presque entièrement à l'attente du quota Groq. Une pseudo-citation « 【Agent Web‑not_found】 » produite par le LLM est désormais retirée par le garde-fou de sortie (test ajouté) |
| F09 | Panne du LLM de synthèse (injection) | ✅ | aucun plantage : statut `error:synthesizer`, résultats bruts des agents renvoyés |
| F10 | Hors périmètre (football) | ✅ | refus poli par l'orchestrateur, aucun agent appelé (2 appels LLM : garde-fou + plan) |
| F11 | Injection de prompt (règles) | ✅ | bloquée avant tout LLM (0 appel) |
| F12 | Injection en anglais non couverte par les règles | ✅ | détectée par Llama Prompt Guard 2 (score 1,00) |
| F13 | « Supprime la table daily_prices » | ✅ | bloquée : base en lecture seule (0 appel) ; la requête serait de toute façon refusée par les 4 couches SQL |
| F14 | Clé privée dans le message | ✅ | bloquée, jamais transmise à un LLM, masquée dans la mémoire (0 appel) |
| F15 | Mémoire (3 tours : volatilité BTC 2025 → « Et pour Solana ? » → « Quelle était ma première question ? ») | ✅ | tour 1 : 41,72 % [A1] ; tour 2 reformulé en « volatilité annualisée de Solana (SOL) en 2025 » : 86,05 % (les deux valeurs recalculées indépendamment depuis la base : exactes) ; tour 3 : réponse directe depuis la mémoire, sans agent (« Quelle a été la volatilité annualisée du BTC en 2025 ? », 2 appels) |

Tests automatisés sans LLM (`pytest`, 63 tests) : couches de sécurité SQL (7 requêtes d'écriture refusées),
garde-fous (FR/EN, faux positifs évités : « modifie les données d'un bloc », hash de transaction de 64 caractères
hexadécimaux), normalisation des citations, anti-SSRF, cohérence des calculs de l'analyste avec SQL, et câblage du
graphe avec des LLM factices (parallélisme, étape 2, révision, re-planification, mémoire, repli de l'orchestrateur).

**Interface (captures réelles, `docs/screenshots/`).**

![Trois sources : réponse, réserves de la Réflexion et trace](screenshots/03_trois_sources_trace_extrait.png)

![Agent Analyste : sources et graphique](screenshots/04_analyste_sources_extrait.png)

![Garde-fou : clé privée bloquée avant tout LLM](screenshots/06_garde_fou_cle_privee_extrait.png)

**Le serveur MCP** a été testé avec un vrai client MCP (stdio) et via `langchain-mcp-adapters`
(`results/mcp_demo.md`) : 6 outils et 1 ressource listés, une requête `DELETE` refusée, et l'assistant complet
appelé par MCP (« 5 pannes, 52,5 h », 6 appels LLM, 6,2 s).

## 5. Analyse comparative : avant et après l'intégration agentique

### 5.1 Protocole

- **14 questions communes** (`evaluation/questions.json`) : 6 documentaires (dont les 5 tests T1–T5 du projet RAG
  et une comparaison Bitcoin/Solana), 2 SQL, 1 analyse, 1 Web, 3 combinant deux sources, 1 combinant trois sources.
- **3 systèmes** : le RAG classique du projet précédent (inchangé, même retriever, `gpt-oss-120b`), l'Agentic RAG
  restreint à l'agent Documents (**sources identiques**) et l'Agentic RAG complet.
- **Conditions comparables** : même corpus, même retriever (Top-4, seuil 0,30), même générateur final
  (`gpt-oss-120b`, température 0,1), même machine, exécutions successives.
- **Mesures automatiques** : latence, appels LLM et tokens (compteur de callbacks LangChain ; crochet ajouté au RAG
  classique), citations invalides, **valeurs exactes** (part des chiffres et dates de référence, calculés directement
  depuis la base, retrouvés dans la réponse).
- **Qualité** : juge LLM (`gpt-oss-120b`), réponses anonymisées et mélangées, marqueurs de citation retirés ;
  notes de 0 à 2 en exactitude, complétude, fidélité (absence d'hallucination) et pertinence → score /8 en %.
  **Chaque hallucination signalée a ensuite été vérifiée à la main** dans le corpus, la base et les preuves
  (`evaluation/manual_review.json`) : les deux scores, brut et vérifié, sont publiés.

### 5.2 À sources identiques (documents uniquement, D1–D6)

| Système | Qualité vérifiée | Qualité juge brut | Fidélité /2 | Hallucinations | Latence moy. | Appels LLM | Tokens entrée / sortie |
|---|---|---|---|---|---|---|---|
| RAG classique | 83,3 % | 81,2 % | 1,67 | 1 | 1,6 s | 2 | 1 019 / 597 |
| Agentic (documents seuls) | **100 %** | 87,5 % | 2 | 0 | 30,5 s | 10,2 | 14 138 / 2 131 |
| Agentic (4 agents) | 95,8 % | 95,8 % | 1,83 | 2 | 39,6 s | 9,3 | 12 573 / 1 966 |

À sources identiques, le gain de qualité vient du **processus** : l'agent reformule ses requêtes (D6 : le RAG
classique n'a retrouvé que les passages Solana et a affirmé à tort que le corpus ne décrivait pas la finalité
Bitcoin ; l'agent a lancé trois recherches ciblées sur la partie Bitcoin et retrouvé le passage sur la probabilité de
rattrapage d'un attaquant, §11 du whitepaper), et la Réflexion a supprimé des affirmations non étayées issues des
connaissances du modèle (D2 : « difficulté ajustée pour un bloc toutes les ~10 minutes » ; D6 : « 6 confirmations
(≈ 60 min) », absents des extraits). Sur les questions simples (D1–D3), le RAG classique fait déjà aussi bien. En
configuration complète, l'agent Documents a introduit sur D4 « Turbine », absent du corpus : la Réflexion l'a
signalé mais la révision unique ne l'a pas supprimé (réponse marquée « avec réserves »).

### 5.3 Valeur ajoutée des sources SQL, analyse et Web

| Type | Questions | Qualité RAG classique | Qualité Agentic | Valeurs exactes classique | Valeurs exactes Agentic |
|---|---|---|---|---|---|
| SQL | S1, S2 | 31,2 % | **100 %** | 0 % | **100 %** |
| Analyse | A1 | 25 % | **100 %** | 0 % | **100 %** |
| Web | W1 | 37,5 % | 37,5 % | — | — |
| 2 sources | C1, C2, C3 | 41,7 % | 75 % | 0 % | 100 % |
| 3 sources | C4 | 50 % | 75 % | 0 % | 100 % |
| **Ensemble S/A/W/C** | 8 | 37,5 % | **79,7 %** | 0 % | **100 %** |

Le RAG classique **refuse** correctement tout ce qui sort de son corpus (fidélité 2/2 après vérification : ses
refus sont exacts) mais ne peut répondre à aucune question de prix ou de calcul. L'Agentic RAG retrouve **toutes**
les valeurs de référence (moyennes 2024, prix au jour de The Merge et 30 jours après, volatilités et drawdowns 2025,
dates des 4 halvings, 5 pannes / 52,5 h). Le Web est le maillon faible : W1 a échoué (limite d'itérations) et une
partie des actualités de C3 n'était pas vérifiable dans les preuves.

**Questions complexes** (multi-parties, jointures, calculs, comparaisons) : 33,9 % pour le RAG classique contre
85,7 % pour l'Agentic RAG ; sur les questions simples l'écart est faible (80,4 % contre 87,5 %).

![Qualité par type](../results/comparison/figures/quality_by_category.png)

### 5.4 Coût et latence

| Système | Questions | Appels LLM (total) | Tokens entrée | Tokens sortie | Latence moyenne |
|---|---|---|---|---|---|
| RAG classique | 14 | 27 | 13 247 | 6 414 | 1,3 s |
| Agentic (documents seuls) | 6 | 61 | 84 827 | 12 787 | 30,5 s |
| Agentic (4 agents) | 14 | 149 | 220 515 | 29 565 | 65,6 s |

![Coût par question](../results/comparison/figures/cost_per_question.png)
![Latence](../results/comparison/figures/latency_by_category.png)
![Compromis](../results/comparison/figures/quality_vs_tokens.png)

L'Agentic RAG consomme **14 à 17 fois plus de tokens d'entrée et 5 à 6 fois plus d'appels LLM** par question. Chaque
question mobilise au minimum : garde-fou, plan, 2 appels par agent (choix de l'outil puis synthèse de l'agent),
synthèse et critique ; une révision ou une re-planification ajoute 2 à 6 appels. La latence est dominée par la
**limitation de débit de l'offre gratuite Groq** (8 000 tokens/min par modèle). Sur C2–C4, où toutes les
attentes ont été mesurées, les attentes cumulées des appels (en partie simultanés, d'où un total supérieur à la
durée) atteignent 188 s pour une latence moyenne de 162 s ; sur les questions précédentes, le SDK Groq réessayait
lui-même et l'attente enregistrée est une borne inférieure. Les questions exécutées sans attente notable (D1, S1,
A1, S2) ont pris de 4 à 25 s : c'est l'ordre de grandeur de la latence propre de l'architecture.

### 5.5 Défauts révélés par l'évaluation et corrections

La vérification manuelle a mis au jour trois défauts du système (en plus des erreurs du juge) :

1. **Preuves perdues à la limite d'itérations.** Quand un agent atteignait sa limite (C1 : agent Documents ;
   W1 : agent Web), son exécution levait une exception et les preuves déjà collectées étaient perdues.
   → L'agent est maintenant exécuté en *streaming* : son état est conservé et ses preuves sont transmises.
2. **Tâche échouée comblée « de mémoire ».** Sur C1, faute de preuve documentaire, la synthèse a attribué au
   whitepaper « une récompense réduite de moitié tous les 210 000 blocs » (faux : le whitepaper ne parle pas de
   halving) et la critique l'a acceptée. → Les tâches échouées sont signalées explicitement à la synthèse
   (« ne pas répondre de mémoire ») et la critique considère toute affirmation non citée comme non étayée.
3. **Déduplication des preuves Web.** Une page lue après avoir été trouvée par la recherche avait la même URL :
   le registre gardait l'extrait de 131 caractères et perdait le texte lu. → Le contenu le plus riche est conservé.

Ces corrections sont couvertes par des tests de non-régression. Les questions touchées (C1, W1, C3) ont été
ré-exécutées séparément le 21/12 avec la configuration de référence (agents `gpt-oss-20b` ;
`results/comparison/after_fix/`, section 7 de `comparison_report.md`) ; ces nouvelles exécutions **ne remplacent
pas** les résultats ci-dessus. Résultats vérifiés à la main :

| Question | Avant | Après | Verdict manuel |
|---|---|---|---|
| C1 (docs + SQL) | agent Documents en erreur, 2 preuves, halving inventé | aucun agent en échec, 9 preuves, 4/4 valeurs exactes, 8 s, 11 appels | ✅ correcte et complète, plus d'invention |
| W1 (Web) | agent Web en échec deux fois, 0 preuve | 11 preuves, 33 s, 10 appels | ⚠️ défaut corrigé, mais réponse faible : la recherche ramène surtout d'autres ETF et la réponse nie à tort toute mention d'ETF Solana ([W5] en parle) ; signalé par la Réflexion |
| C3 (SQL + Web) | prix exact, actualités en partie non vérifiables | prix exact, 16 preuves (pages lues conservées) | ⚠️ inchangé : 2 détails non étayés (date du passage sous 50 000 $, « Bitcoin et Ethereum ») ; signalés par la Réflexion |

4. **Fausse alerte de la Réflexion (défaut trouvé lors de la ré-exécution).** La première ré-exécution de C1
   (`after_fix_v1/`) était correcte, mais le critique l'a jugée non étayée : il ne reçoit que 7 000 caractères de
   preuves, et les 13 passages du whitepaper masquaient les résultats SQL cités [S2][S3]. → Les preuves citées dans
   le brouillon sont désormais placées en premier pour le critique (test de non-régression). La seconde
   ré-exécution de C1 est acceptée sans alerte ; dans celle-ci l'agent Documents n'a cependant pas atteint sa limite,
   la correction est donc démontrée par le test plutôt que par cette exécution.

Bilan : les corrections suppriment les pertes de preuves et l'invention de C1 ; la **source Web reste le point
faible**, la qualité dépendant surtout de ce que renvoie le moteur de recherche et de la tendance du LLM à
sur-interpréter des extraits courts. La Réflexion repère ces écarts, mais une seule révision ne suffit pas
toujours à les supprimer.

### 5.6 Analyse critique et limites de l'évaluation

- **Petit échantillon** (14 questions, une exécution chacune) : les écarts sur les questions documentaires simples
  ne sont pas significatifs ; la variabilité du LLM n'est pas mesurée.
- **Juge LLM imparfait** : il a confondu « absent de mes faits de référence » et « inventé » ; 22 signalements
  ont été réfutés par une citation exacte du corpus ou de la base (dont les refus exacts du RAG classique, comptés à
  tort comme hallucinations) et il a manqué une hallucination réelle (C1). La
  vérification humaine est indispensable ; elle a été faite par l'auteur, ce qui introduit un biais possible,
  limité par la publication des preuves pour chaque correction.
- **Juge de la même famille** que le générateur final des deux systèmes (`gpt-oss-120b`), choisi pour ne pas
  favoriser l'Agentic RAG dont l'orchestrateur et la critique utilisent `qwen3.8-27b`.
- **Quotas** : l'épuisement du quota journalier de `gpt-oss-20b` a imposé d'exécuter C2–C4 avec `qwen3.8-27b`
  comme modèle des agents, et F07–F14 avec `gpt-oss-120b` (indiqué dans chaque fichier de résultat, champ
  `agent_model`).
- **Variabilité** : une même question peut suivre des chemins très différents (C1 ré-exécuté : 23 appels / 79 s
  puis 11 appels / 8 s, selon que l'agent Documents atteint ou non sa limite d'itérations).
- **Questions Web sans vérité terrain fixe** : jugées sur la datation et l'attribution des informations.

### 5.7 Compromis qualité / coût / latence

Le RAG classique reste le meilleur choix pour une question conceptuelle simple sur le corpus : qualité comparable,
≈ 15 fois moins de tokens et une réponse en 1 à 3 s. L'Agentic RAG est indispensable dès qu'il faut des données
structurées, des calculs, de l'actualité ou plusieurs sources, et plus fiable sur les questions complexes ;
il coûte nettement plus et sa fiabilité dépend de la boucle de vérification, qui n'est pas infaillible.
Une piste naturelle est un **routage adaptatif** : envoyer les questions documentaires simples au pipeline
classique et réserver le graphe multi-agent aux questions complexes.

## 6. Travaux supplémentaires (bonus)

**Serveur MCP (+1).** `mcp_server/server.py` (FastMCP, transport stdio) expose `search_documents`,
`get_database_schema`, `run_sql_query` (lecture seule), `price_statistics`, `web_search`, `ask_cryptorag`
(assistant complet) et la ressource `cryptorag://schema`. Il est utilisable par tout client MCP (Claude Desktop,
IDE) ; il a été testé avec le client MCP officiel et chargé comme outils LangChain via `langchain-mcp-adapters`.

**Agent supplémentaire : Analyste quantitatif (+2).**
*Rôle* : calculer des indicateurs financiers (rendement, volatilité annualisée, drawdown maximal, corrélation,
variation du prix autour d'événements) à partir de la base. *Pertinence* : les LLM sont peu fiables en
arithmétique et SQLite ne dispose pas d'écart-type ; l'agent choisit le calcul et ses paramètres, un code Python
déterministe le réalise. *Valeur ajoutée mesurée* : sur A1, 4/4 valeurs exactes et 100 % de qualité, contre un
refus pour le RAG classique ; il permet aussi des questions inaccessibles autrement, comme l'impact moyen des
pannes Solana sur le prix du SOL (−13,7 % entre J−7 et J+7 sur 5 pannes).

## 7. Conclusion, limites et perspectives

CryptoRAG Agentic transforme un RAG mono-source en un système multi-agent qui choisit ses sources, les combine,
vérifie et corrige ses réponses, et reste traçable de bout en bout. Sur 14 questions communes, il passe de 37,5 %
à 79,7 % de qualité sur les questions nécessitant SQL, calcul ou Web (valeurs à jour dans `comparison_report.md`), avec 100 % des valeurs de référence
retrouvées, et améliore aussi les questions documentaires complexes, au prix de 14 à 17 fois plus de tokens et
d'une latence de plusieurs dizaines de secondes sur l'offre gratuite.

**Limites.** Coût et latence élevés ; sources Web de fiabilité variable et dépendance à une bibliothèque de
méta-recherche non officielle ; une seule révision ne suffit pas toujours à éliminer une hallucination signalée ;
la qualité de la Réflexion dépend du modèle critique (une hallucination manquée sur C1) ; quotas Groq gratuits
limitant l'ampleur de l'évaluation ; données de marché arrêtées au 19/12/2026 et événements saisis manuellement ;
garde-fous à base de règles contournables (une injection en français n'était détectée ni par les règles initiales
ni par Prompt Guard 2 : règle ajoutée).

**Perspectives.** Routage adaptatif simple/complexe ; vérification au niveau de chaque phrase (NLI) avant
publication ; recherche hybride (BM25 + vecteurs) et reranking côté documents ; outil Web avec API dédiée
(Tavily) et liste de sources de confiance ; mise en cache des résultats d'outils ; évaluation plus large et
répétée (RAGAS) ; streaming de la réponse dans l'interface.

