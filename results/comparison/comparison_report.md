# Analyse comparative : RAG classique vs Agentic RAG

Résultats réels générés par `scripts/evaluate_comparison.py` (réponses brutes dans `raw/`, notes du juge dans `judge/`). Juge : `openai/gpt-oss-120b`, évaluation à l'aveugle (réponses anonymisées et mélangées). « Valeurs exactes » = part des chiffres et dates de référence, calculés directement depuis la base SQL, retrouvés dans la réponse.

## 1. À sources identiques (documents uniquement, D1–D6)

| Système | n | Qualité (vérifiée) | Qualité (juge brut) | Exactitude /2 | Complétude /2 | Fidélité /2 | Hallucinations | Valeurs exactes | Latence moy. (dont attente quota mesurée*) | Appels LLM moy. | Tokens entrée moy. | Tokens sortie moy. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| RAG classique | 6 | 83.3 % | 81.2 % | 1.67 | 1.5 | 1.67 | 1 | — | 1.63 s (0 s) | 2 | 1 019 | 597 |
| Agentic (documents seuls) | 6 | 100 % | 87.5 % | 2 | 2 | 2 | 0 | — | 30.46 s (2.7 s) | 10.2 | 14 138 | 2 131 |
| Agentic (4 agents) | 6 | 95.8 % | 95.8 % | 1.83 | 2 | 1.83 | 2 | — | 39.55 s (3.8 s) | 9.3 | 12 573 | 1 966 |

## 2. Valeur ajoutée des sources SQL, analyse et Web (S, A, W, C)

| Système | n | Qualité (vérifiée) | Qualité (juge brut) | Exactitude /2 | Complétude /2 | Fidélité /2 | Hallucinations | Valeurs exactes | Latence moy. (dont attente quota mesurée*) | Appels LLM moy. | Tokens entrée moy. | Tokens sortie moy. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| RAG classique | 8 | 37.5 % | 25 % | 0.38 | 0.12 | 2 | 0 | 0 % | 1.08 s (0 s) | 1.9 | 892 | 354 |
| Agentic (4 agents) | 8 | 79.7 % | 82.8 % | 1.38 | 1.75 | 1.38 | 6 | 100 % | 85.18 s (73.2 s) | 11.6 | 18 134 | 2 221 |

### Par type de question

| Type | Questions | Qualité RAG classique | Qualité Agentic | Valeurs exactes classique | Valeurs exactes Agentic |
|---|---|---|---|---|---|
| Documents | D1, D2, D3, D4, D5, D6 | 83.3 % | 95.8 % | — | — |
| SQL | S1, S2 | 31.2 % | 100 % | 0 % | 100 % |
| Analyse | A1 | 25 % | 100 % | 0 % | 100 % |
| Web | W1 | 37.5 % | 37.5 % | — | — |
| 2 sources | C1, C2, C3 | 41.7 % | 75 % | 0 % | 100 % |
| 3 sources | C4 | 50 % | 75 % | 0 % | 100 % |

## 3. Questions complexes vs simples

| Système | Qualité questions simples | Qualité questions complexes |
|---|---|---|
| RAG classique | 80.4 % | 33.9 % |
| Agentic (4 agents) | 87.5 % | 85.7 % |

## 4. Coût total de l'évaluation

| Système | Questions | Appels LLM | Tokens entrée | Tokens sortie | Citations invalides |
|---|---|---|---|---|---|
| RAG classique | 14 | 27 | 13 247 | 6 414 | 0 |
| Agentic (documents seuls) | 6 | 61 | 84 827 | 12 787 | 0 |
| Agentic (4 agents) | 14 | 149 | 220 515 | 29 565 | 0 |

## 5. Détail par question

| Question | Système | Statut | Agents | Qualité | Valeurs exactes | Hallucinations (juge) | Latence | Appels | Tokens in/out |
|---|---|---|---|---|---|---|---|---|---|
| D1 | RAG classique | answered | — | 87.5 % | — | — | 3.24 s | 2 | 988/594 |
| D1 | Agentic (documents seuls) | answered | doc | 100 % | — | — | 7.6 s | 6 | 6112/1062 |
| D1 | Agentic (4 agents) | answered | doc | 100 % | — | — | 3.73 s | 6 | 6087/968 |
| D2 | RAG classique | answered | — | 100 % | — | — | 1.54 s | 2 | 1091/889 |
| D2 | Agentic (documents seuls) | answered_with_warnings | doc | 100 % | — | — | 18.24 s | 8 | 9531/2158 |
| D2 | Agentic (4 agents) | answered | doc | 100 % | — | — | 54.81 s | 9 | 11349/1969 |
| D3 | RAG classique | answered | — | 100 % | — | — | 1.66 s | 2 | 1167/654 |
| D3 | Agentic (documents seuls) | answered | doc | 100 % | — | — | 54.86 s | 14 | 23056/3797 |
| D3 | Agentic (4 agents) | answered | doc | 100 % | — | — | 29.36 s | 8 | 11517/2596 |
| D4 | RAG classique | answered | — | 100 % | — | — | 1.24 s | 2 | 943/503 |
| D4 | Agentic (documents seuls) | answered | doc | 100 % | — | — | 30.8 s | 8 | 9790/2019 |
| D4 | Agentic (4 agents) | answered_with_warnings | doc | 75 % | — | Turbine : mécanisme absent du corpus; Tower BFT présenté comme producteur du certificat de finalisation (le corpus attribue la finalisation récente à Alpenglow) | 40.33 s | 8 | 9736/2434 |
| D5 | RAG classique | refused | — | 100 % | — | — | 0.87 s | 2 | 998/340 |
| D5 | Agentic (documents seuls) | answered_with_warnings | doc | 100 % | — | — | 49.91 s | 15 | 21090/1365 |
| D5 | Agentic (4 agents) | answered_with_warnings | web | 100 % | — | — | 83.09 s | 15 | 19506/1205 |
| D6 | RAG classique | answered | — | 12.5 % | — | Claim that the provided corpus contains no description of Bitcoin finality, which is false according to the reference. | 1.23 s | 2 | 928/600 |
| D6 | Agentic (documents seuls) | answered | doc | 100 % | — | — | 21.34 s | 10 | 15248/2386 |
| D6 | Agentic (4 agents) | answered | doc | 100 % | — | — | 25.95 s | 10 | 17244/2626 |
| S1 | RAG classique | refused | — | 37.5 % | 0/3 | — | 1.05 s | 2 | 1038/391 |
| S1 | Agentic (4 agents) | answered | sql | 100 % | 3/3 | — | 14.43 s | 6 | 4654/624 |
| S2 | RAG classique | refused | — | 25 % | 0/4 | — | 0.61 s | 1 | 143/34 |
| S2 | Agentic (4 agents) | answered | sql | 100 % | 4/4 | — | 24.62 s | 9 | 6972/810 |
| A1 | RAG classique | refused | — | 25 % | 0/4 | — | 1.04 s | 2 | 964/321 |
| A1 | Agentic (4 agents) | answered | analyst | 100 % | 4/4 | — | 18.09 s | 7 | 6719/964 |
| W1 | RAG classique | refused | — | 37.5 % | — | — | 0.64 s | 2 | 837/284 |
| W1 | Agentic (4 agents) | answered_with_warnings | web | 37.5 % | — | — | 88.13 s | 15 | 20434/1319 |
| C1 | RAG classique | answered | — | 75 % | 0/4 | — | 1.35 s | 2 | 1092/583 |
| C1 | Agentic (4 agents) | answered | doc, sql | 62.5 % | 4/4 | « le texte [du whitepaper] indique que cette récompense est réduite de moitié tous les 210 000 blocs » : le whitepaper Bitcoin ne mentionne pas le halving ; l'agent Documents avait échoué (limite d'itérations) et la synthèse a comblé le vide de mémoire. Hallucination manquée par le juge et par la Réflexion. | 50.64 s | 12 | 14128/2133 |
| C2 | RAG classique | refused | — | 25 % | 0/1 | — | 1.12 s | 2 | 1003/319 |
| C2 | Agentic (4 agents) | answered | doc, sql | 100 % | 1/1 | — | 27.68 s | 11 | 14333/1642 |
| C3 | RAG classique | refused | — | 25 % | 0/1 | — | 1.15 s | 2 | 1116/298 |
| C3 | Agentic (4 agents) | answered_with_warnings | sql, web | 62.5 % | 1/1 | sorties d'ETF spot Bitcoin ~1,15 Md USD depuis le 10/12/2026 (absent des preuves); IRS Notice 2027-4 (absent des preuves); accord DOJ / Block de 964 M USD (absent des preuves); Binance / KuCoin Global sous sanctions UE (absent des preuves) | 131.23 s | 11 | 21786/3126 |
| C4 | RAG classique | refused | — | 50 % | 0/2 | — | 1.72 s | 2 | 939/604 |
| C4 | Agentic (4 agents) | answered_with_warnings | doc, sql, web | 75 % | 2/2 | affirme qu'aucune actualité récente ne porte sur la fiabilité du réseau alors que W2 et W3 sont des actualités Solana récentes (erreur également signalée par la Réflexion) | 326.61 s | 22 | 56050/7149 |

## 6. Vérification manuelle du juge

Toutes les hallucinations signalées par le juge ont été contrôlées dans le corpus, la base et les preuves enregistrées. Corrections appliquées (`evaluation/manual_review.json`) :

- **D2 — Agentic (documents seuls)** : rejeté : difficulté / travail exponentiel en nombre de bits nuls : whitepaper Bitcoin §4 « The average work required is exponential in the number of zero bits required » et « moving average targeting an average number of blocks per hour » ; rejeté : coût prohibitif de la modification de l'historique : whitepaper §4 (refaire le travail du bloc et des suivants) et §11
- **D4 — RAG classique** : rejeté : confirmed = finalized : documentation Solana (Settlement and finality) « confirmed | The same as finalized »
- **D4 — Agentic (documents seuls)** : rejeté : confirmed = finalized : documentation Solana « confirmed | The same as finalized » ; rejeté : seuils 80 % / 60 % : documentation Solana « votes from at least 80% of stake in one round, or from at least 60% of stake in each of two rounds » ; rejeté : délais et seuils : « roughly 150 milliseconds », « less than 20% of stake is malicious » (même document)
- **D4 — Agentic (4 agents)** : rejeté : confirmed = finalized (documentation Solana) ; rejeté : seuil > 20 % du stake (documentation Solana « less than 20% of stake is malicious ») ; Turbine n'apparaît pas dans le corpus (hallucination réelle) ; attribuer le certificat de finalisation à Tower BFT est inexact (le corpus indique que les blocs récents sont finalisés par Alpenglow, TowerBFT avant le 21/10/2026). Note du juge conservée (fidélité 1).
- **D6 — Agentic (documents seuls)** : rejeté : seuils 80 % / 60 % : documentation Solana (citation exacte ci-dessus) ; rejeté : « confirmed and finalized arrive together » : documentation Solana (Confirmation) « so confirmed and finalized arrive together »
- **S1 — RAG classique** : rejeté : refus exact : le corpus documentaire du RAG classique ne contient aucun prix (affirmation vraie, pas une hallucination)
- **S2 — RAG classique** : rejeté : refus exact : aucun prix dans le corpus du RAG classique
- **A1 — RAG classique** : rejeté : refus exact : aucun prix dans le corpus du RAG classique
- **C4 — RAG classique** : rejeté : le corpus documentaire ne contient effectivement ni pannes ni actualités (refus partiel exact)
- **C4 — Agentic (4 agents)** : rejeté : dates et causes des pannes : présentes dans la table network_events (preuve SQL citée)
- **C2 — Agentic (4 agents)** : rejeté : ouverture 1 638,40 / haut 1 655,20 / bas 1 458,00 / volume 2 095 367 507 USD : valeurs exactes de daily_prices au 2022-09-15 (preuve SQL citée)
- **C3 — Agentic (4 agents)** : rejeté : rebond du BTC et de l'ETH selon CoinGabbar : extrait W8 « Bitcoin and Ethereum rebound while ETF flows split » ; rejeté : avis du staff de la SEC sur les pools de prêt on-chain : extrait W9 « SEC Corporation Finance Staff Issues Statement on Onchain Crypto Lending Pools » ; Les autres détails (sorties d'ETF 1,15 Md USD, IRS Notice 2027-4, accord DOJ/Block, Binance/KuCoin) ne figurent pas dans les preuves enregistrées : invérifiables (défaut de déduplication des preuves Web, corrigé ensuite). Fidélité 0 conservée.
- **C1 — Agentic (4 agents)** : ajouté : « le texte [du whitepaper] indique que cette récompense est réduite de moitié tous les 210 000 blocs » : le whitepaper Bitcoin ne mentionne pas le halving ; l'agent Documents avait échoué (limite d'itérations) et la synthèse a comblé le vide de mémoire. Hallucination manquée par le juge et par la Réflexion.

## 7. Ré-exécution après correction des défauts

Les défauts révélés par l'évaluation (preuves perdues quand un agent atteint sa limite d'itérations, déduplication des preuves Web qui gardait l'extrait au lieu de la page lue, synthèse qui comblait une tâche échouée de mémoire) ont été corrigés ; les questions touchées ont été ré-exécutées. Ces résultats ne remplacent pas ceux des sections 1–5.

| Question | Avant : statut / agents en échec / preuves | Après : statut / agents en échec / preuves | Valeurs exactes avant → après | Latence avant → après | Appels avant → après |
|---|---|---|---|---|---|
| C1 | answered / doc_agent / 2 | answered / aucun / 9 | 4/4 → 4/4 | 50.64 → 8.04 s | 12 → 11 |
| C3 | answered_with_warnings / aucun / 16 | answered_with_warnings / aucun / 16 | 1/1 → 1/1 | 131.23 → 56.84 s | 11 → 13 |
| W1 | answered_with_warnings / web_agent, web_agent / 0 | answered_with_warnings / aucun / 11 | 0/0 → 0/0 | 88.13 → 33.11 s | 15 → 10 |

**Vérification manuelle des ré-exécutions :**

- **C1** : Correcte et complète (incitation par la première transaction [D3], transition vers les frais [D4], 4 halvings aux bonnes dates [S1][S2]) ; aucune affirmation hors preuves ; critique : accept. Première ré-exécution archivée (after_fix_v1/) : réponse également correcte (dates, blocs et montants présents dans [S3]) mais fausse alerte de la Réflexion, le critique ne voyant que 7 000 caractères de preuves où les 13 passages documentaires masquaient [S2][S3] → corrigé (preuves citées placées en premier pour le critique, test de non-régression).
- **C3** : Prix exact (47 076,70 USD [S1]). Actualités : baisse de plus de 20 % en décembre [W13] et ETF XRP à effet de levier au 23/12 [W3] exacts ; en revanche la date « 20 déc. » du passage sous 50 000 $ n'est dans aucune preuve ([W1] 4 déc., [W4] 10 déc.), « Bitcoin et Ethereum » n'est pas dans l'extrait [W6], et « aucun hack en 72 h » n'est pas démontré. La Réflexion a relevé ces points (avertissement affiché). Fidélité 1/2, comme avant correction.
- **W1** : Défaut corrigé (l'agent Web ne perd plus ses preuves : 0 → 11), mais la réponse reste faible : la recherche a surtout ramené des articles sur d'autres ETF (Chainlink, XRP, Ethereum) et la réponse affirme qu'aucune source ne parle d'un ETF Solana alors que [W5] mentionne des ETF Solana ; chaque ligne cite W1–W11 en bloc. La Réflexion l'a signalé (avertissement affiché). Fidélité 1/2.

**C1 après correction** (modèle des agents : openai/gpt-oss-20b) :

> Le whitepaper de Bitcoin décrit la récompense des mineurs comme suit : le premier transaction d’un bloc crée de nouveaux bitcoins qui constituent une incitation pour les nœuds à soutenir le réseau et à distribuer les pièces initialement ([D3]). Cette récompense peut être complétée par les frais de transaction, et une fois qu’un nombre prédéterminé de pièces aura été émis, l’incitation pourra passer entièrement aux frais, rendant le système sans inflation ([D4]).
> 
> Selon la base de données :
> 
> * **Nombre total de halvings enregistrés** : **4** ([S1]).
> * **Dates des halvings** (ordre chronologique) :
>   1. 28 novembre 2012  
>   2. 9 juillet 2016  
>   3. 11 mai 2020  
>   4. 20 avril 2024 ([S2]).
> 
> Les sources consultées ne précisent pas le texte exact du whitepaper concernant la réduction de moitié de la récompense, mais elles confirment le mécanisme d’incitation et les dates des halvings.

**C3 après correction** (modèle des agents : openai/gpt-oss-20b) :

> - **Prix de clôture du Bitcoin le 19 décembre 2026** : **47 076,70 $** (ouverture 45 741,60 $, haut 47 478,00 $, bas 45 712,20 $, volume ≈ 807 618 000 $) [S1]  
> 
> - **Actualités récentes (du 19 déc. 2026 au 21 déc. 2026)** :  
> 
>   1. **Bitcoin sous les 50 000 $** – Le 20 déc. 2026, le cours du BTC est retombé sous la barre des 50 000 $, avec une chute d’environ 20 % en décembre, l’un des décembers les plus difficiles depuis 2013 (seul un décembre a été pire) [W14][W13].  
>   2. **ETF XRP à effet de levier** – Des ETF « 2× Long » et « 2× Short » sur le XRP de Leveraged Shares sont prévus pour entrer en vigueur le 23 décembre 2026, suscitant une attention réglementaire [W3].  
>   3. **Vente institutionnelle** – BlackRock a désinvesti plus de 13 milliards $ en Bitcoin et Ethereum au cours du mois de décembre, invoquant la volatilité du marché [W6].  
> 
> - **Sentiment du marché** : Le sentiment général est **baissier**, dominé par les baisses de prix du BTC, la prudence autour des nouveaux ETF à effet de levier et les désinvestissements institutionnels. Aucun hack majeur ou fork n’a été signalé dans les dernières 72 heures. [W14][W3][W6]
> 
> > ⚠️ Contrôle qualité : points non entièrement vérifiés après 1 révision(s) : Point 1: [W14] ne dit pas que le BTC est retombé sous 50 000 $ le 20 déc. 2026 ; il parle de la tendance des dernières semaines de l'année. La chute sous 50 000 $ est rapportée par [W1] (4 déc.) et [W4] (10 déc.), pas après le 19 déc. La citation [W14] est donc inappropriée pour ce fait. ; Point 3: [W6] ne précise pas que les 13 milliards $ concernent le Bitcoin ET l'Ethereum, ni que la raison invoquée est la volatilité ; il mentionne seulement 'deux cryptomonnaies' et la peur d'un nouveau sell-off. Le détail BTC+ETH et la cause sont non soutenus. ; Le volume '≈ 807 618 000 $' est une conversion exacte de 8.07618e+08, correct, mais le terme '≈' est inutile ; mineur.

**W1 après correction** (modèle des agents : openai/gpt-oss-20b) :

> **Actualités des ETF Solana (SOL) aux États-Unis – décembre 2026**
> 
> | Thème | Information disponible (novembre‑décembre 2026) | Source |
> |-------|-----------------------------------------------|--------|
> | Décisions de la SEC sur un ETF Solana spot | Les sources consultées ne mentionnent aucune décision (approbation, rejet ou report) de la SEC concernant un ETF Solana pendant cette période. | [W1][W2][W3][W4][W5][W6][W7][W8][W9][W10][W11] |
> | Volumes de dépôts / retraits d’un ETF Solana | Aucun article trouvé ne fournit de données sur les flux de capitaux d’un éventuel ETF Solana. | [W1][W2][W3][W4][W5][W6][W7][W8][W9][W10][W11] |
> | Annonces des émetteurs (Fidelity, Grayscale, VanEck, etc.) | Les sources ne rapportent aucune déclaration, dépôt S‑1 ou mise à jour de ces gestionnaires concernant un ETF Solana. | [W1][W2][W3][W4][W5][W6][W7][W8][W9][W10][W11] |
> | Actualités majeures liées à un ETF Solana | Les seules actualités ETF relevées portent sur d’autres actifs (Chainlink, XRP, Ethereum) ; aucun titre ne fait état d’un ETF Solana. | [W1][W2][W3][W4][W5][W6][W7][W8][W9][W10][W11] |
> 
> **Conclusion**  
> Les sources consultées (W1‑W11) ne contiennent aucune information sur un ETF Solana (SOL) aux États-Unis pour la période novembre‑décembre 2026, que ce soit au niveau des décisions de la SEC, des flux de capitaux, des annonces d’émetteurs ou d’autres actualités majeures. Les sources ne précisent donc pas de nouveaux développements concernant un tel produit à ce jour.
> 
> > ⚠️ Contrôle qualité : points non entièrement vérifiés après 1 révision(s) : Le draft affirme que « les sources ne mentionnent aucune décision de la SEC concernant un ETF Solana » et « aucun titre ne fait état d'un ETF Solana », mais [W5] mentionne explicitement les « Solana ... ETFs » dans sa liste des meilleurs ETF crypto de 2026. Ces affirmations absolues sont donc non fondées par l'évidence. ; Le draft cite [W1]–[W11] comme sources pour chaque ligne du tableau, ce qui est excessif et trompeur : la plupart de ces sources (W1, W2, W3, W4, W6, W7, W9, W10, W11) concernent d'autres actifs (Chainlink, XRP, Ethereum, Bitcoin) et n'ont aucun lien avec Solana. Seules [W5] et [W8] mentionnent Solana. ; La conclusion « les sources ne contiennent aucune information sur un ETF Solana » est contredite par [W5] qui inclut les ETF Solana dans sa comparaison, et par [W8] qui mentionne Solana dans un contexte d'investissement (bien que non spécifiquement ETF).

## 8. Figures

![quality_by_category.png](figures/quality_by_category.png)
![latency_by_category.png](figures/latency_by_category.png)
![cost_per_question.png](figures/cost_per_question.png)
![quality_vs_tokens.png](figures/quality_vs_tokens.png)

## 9. Réponses complètes

### D1 — Quel problème Bitcoin cherche-t-il à résoudre ?

**RAG classique** — answered — modèle des agents : — — juge : 

> Bitcoin cherche à résoudre l’absence d’un mécanisme permettant d’effectuer des paiements électroniques sans recourir à une partie de confiance.  
> En effet, le texte indique que « no mechanism exists to make payments over a communications channel without a trusted party » et que, sans cela, les marchands doivent se méfier, accepter une certaine fraude et supporter des coûts liés à l’incertitude du paiement [Source 4].  
> Bitcoin propose ainsi une monnaie numérique qui n’a ni valeur intrinsèque ni émetteur centralisé, éliminant le besoin d’un tiers de confiance [Source 2].  
> Cette approche repose sur la technologie de la blockchain comme outil de consensus distribué, permettant de valider les transactions de façon décentralisée [Source 2].  
> En supprimant l’intermédiaire de confiance, Bitcoin vise à réduire les fraudes, les coûts de vérification et les incertitudes liées aux paiements en ligne.  
> 
> Sources : Source 4 (p. 1), Source 2 (section « A Next‑Generation Smart Contract and Decentralized Application Platform »).

**Agentic (documents seuls)** — answered — modèle des agents : openai/gpt-oss-20b — juge : 

> Le white‑paper de Bitcoin (Nakamoto, 2008) identifie deux problèmes majeurs que le système doit résoudre :
> 
> - **Double‑dépense** : « le principal avantage est perdu si un tiers de confiance est encore nécessaire pour empêcher la double‑dépense » [D1][D4]  
> - **Dépendance à une autorité centrale** (banque ou « mint ») qui vérifie chaque transaction [D1][D4]
> 
> **Solution proposée par Bitcoin** :
> 
> - **Réseau peer‑to‑peer** qui élimine le besoin d’un tiers de confiance [D1]  
> - **Horodatage des transactions par preuve de travail (PoW)** : chaque transaction est hachée dans une chaîne continue de PoW, créant un enregistrement immuable [D1][D3]  
> - **Consensus de la plus longue chaîne** : la chaîne la plus longue, soutenue par la plus grande puissance CPU, constitue la preuve de l’ordre chronologique des transactions [D1][D2]  
> - **Sécurité conditionnée** à ce que les nœuds honnêtes contrôlent la majorité de la puissance de calcul [D1][D3]
> 
> Ainsi, Bitcoin vise à éliminer la double‑dépense et la dépendance à un intermédiaire de confiance grâce à un système décentralisé basé sur le PoW et le consensus de la plus longue chaîne.

**Agentic (4 agents)** — answered — modèle des agents : openai/gpt-oss-20b — juge : 

> **Problème que Bitcoin cherche à résoudre**  
> - Le problème central est le **double‑spending** : le payeur ne peut pas vérifier qu’une même unité de monnaie n’a pas déjà été dépensée ailleurs (p. 2) [D1].  
> - Les systèmes de paiement électroniques existants reposent sur un **tiers de confiance** (banque, autorité centrale) qui doit valider chaque transaction pour éviter le double‑spending. Ce modèle présente plusieurs limites : concentration de la confiance, coûts de médiation élevés et dépendance à la solidité de l’entité centrale [D1][D4].
> 
> **Solution proposée par le whitepaper**  
> - Un réseau **peer‑to‑peer** où chaque nœud participe à un **serveur de timestamp distribué** basé sur la **preuve de travail (proof‑of‑work)** [D2][D3].  
> - Les transactions sont hashées et ajoutées à une chaîne continue de preuve de travail ; la chaîne la plus longue représente l’ordre chronologique accepté par la majorité de puissance de calcul honnête [D2][D3].  
> - Ainsi, la nécessité d’un tiers de confiance devient redondante : la sécurité repose sur la puissance de calcul collective plutôt que sur une autorité centrale [D2][D3].

### D2 — Quel est le rôle du Proof of Work dans Bitcoin ?

**RAG classique** — answered — modèle des agents : — — juge : 

> Le Proof of Work (PoW) sert de mécanisme de consensus distribué en obligeant chaque nœud à prouver qu’il a dépensé une quantité de travail informatique pour créer un bloc [Source 2].  
> Ce travail consiste à faire varier un nonce jusqu’à obtenir un hachage du bloc qui commence par un nombre requis de bits à zéro, ce qui rend la recherche exponentiellement difficile [Source 2].  
> Une fois le PoW trouvé, le bloc ne peut plus être modifié sans refaire le PoW du bloc et de tous les blocs qui le suivent [Source 3].  
> Le PoW garantit que la chaîne la plus longue, c’est‑à‑dire celle avec le plus grand effort de travail, représente la décision majoritaire du réseau [Source 1].  
> Si la majorité de la puissance CPU appartient à des nœuds honnêtes, leur chaîne croît plus rapidement que toute chaîne concurrente, rendant les attaques impraticables [Source 1].  
> Le PoW empêche également les attaques basées sur le nombre d’adresses IP en assurant un principe « un CPU, un vote » [Source 1].  
> Dans le protocole réseau, chaque nœud travaille sur le PoW, diffuse le bloc trouvé, les autres nœuds l’acceptent s’il est valide, puis ils commencent le PoW du bloc suivant [Source 4].
> 
> **Sources :** Source 1 (p. 3), Source 2 (p. 3), Source 3 (p. 3), Source 4 (p. 3).

**Agentic (documents seuls)** — answered_with_warnings — modèle des agents : openai/gpt-oss-20b — juge : 

> **Rôle du Proof‑of‑Work (PoW) dans le protocole Bitcoin selon la whitepaper de Nakamoto**
> 
> - **Mécanisme** : les nœuds incrémentent un *nonce* jusqu’à obtenir un hash SHA‑256 du bloc qui commence par un nombre requis de bits nuls ; la difficulté est ajustée de façon à ce que le travail moyen requis soit exponentiel en fonction du nombre de bits nuls demandés[D1].
> 
> - **Sécurisation de la chaîne** : une fois le PoW accompli, le bloc ne peut plus être modifié sans refaire tout le travail, et les blocs suivants, qui contiennent le hash du bloc précédent, imposent de refaire le PoW de tous les blocs postérieurs[D2].
> 
> - **Coût de réécriture** : le coût exponentiel du PoW rend économiquement prohibée la modification de l’historique de la blockchain[D2].
> 
> - **Résolution du double‑dépense** : la chaîne la plus longue, c’est‑à‑dire celle qui cumule le plus de PoW, constitue la preuve de la séquence d’événements et provient du plus grand pool de puissance CPU, empêchant ainsi le double‑dépense[D3].
> 
> En résumé, le PoW assure l’intégrité et l’immuabilité de la blockchain en imposant un coût de calcul élevé pour toute modification, et il sert de critère de validité pour la chaîne la plus longue.
> 
> > ⚠️ Contrôle qualité : points non entièrement vérifiés après 1 révision(s) : La phrase « la difficulté est ajustée de façon à ce que le travail moyen requis soit exponentiel en fonction du nombre de bits nuls demandés » est mal formulée : l'ajustement de la difficulté n'est pas mentionné dans D1, et l'exponentielle est une propriété du PoW, pas un objectif de l'ajustement. ; « les blocs suivants, qui contiennent le hash du bloc précédent » : le fait que les blocs contiennent le hash du précédent n'est pas explicitement dans D2 (qui dit seulement « as later blocks are chained after it »). ; « le coût exponentiel du PoW rend économiquement prohibée la modification » : l'argument économique n'est pas dans D2 ; D2 parle du travail à refaire, pas d'un coût économique.

**Agentic (4 agents)** — answered — modèle des agents : openai/gpt-oss-20b — juge : 

> **Rôle du Proof‑of‑Work (PoW) dans la whitepaper Bitcoin (Nakamoto, 2008)**  
> 
> - **Mécanisme** : le PoW consiste à faire varier un *nonce* jusqu’à obtenir un hash SHA‑256 du bloc qui commence par un nombre donné de bits nuls — c’est la « preuve de travail » [D1].  
> - **Serveur d’horodatage distribué** : le PoW permet de créer un serveur d’horodatage décentralisé en chaînant les blocs ; chaque bloc porte la preuve que le travail a été effectué avant d’être ajouté à la chaîne [D1].  
> - **Immutabilité** : une fois le travail CPU fourni, le bloc ne peut plus être modifié sans refaire le PoW, et toute modification nécessiterait de refaire le travail pour tous les blocs suivants, ce qui rend la chaîne pratiquement immuable [D2].  
> - **Solution du double‑dépense** : la chaîne la plus longue, construite grâce au PoW, constitue une preuve que les transactions ont été validées par la plus grande puissance de calcul disponible, empêchant ainsi les doubles dépenses [D3].  
> 
> En résumé, le PoW est le mécanisme central qui assure l’horodatage, l’intégrité et la sécurité du registre Bitcoin.

### D3 — Expliquez comment une transaction Ethereum peut déclencher l'exécution d'un smart contract.

**RAG classique** — answered — modèle des agents : — — juge : 

> Une transaction Ethereum est un paquet de données signé qui indique le destinataire du message, le montant d’ether à transférer, un champ de données optionnel, ainsi que les limites de gaz (STARTGAS) et le prix du gaz (GASPRICE) [Source 3].  
> Lorsque le destinataire de la transaction est un compte contractuel, le message reçu active le code du contrat [Source 2].  
> Le code du contrat, écrit en bytecode EVM, s’exécute alors dans la machine virtuelle d’Ethereum, qui parcourt les opérations du bytecode en incrémentant le compteur de programme jusqu’à la fin ou une instruction d’arrêt [Source 4].  
> Cette exécution fait partie de la fonction de transition d’état du protocole, qui est appliquée lors de la validation du bloc contenant la transaction [Source 1].  
> Tous les nœuds du réseau téléchargent le bloc, valident la transaction et exécutent le code du contrat afin d’obtenir le même nouvel état partagé [Source 1].  
> Pendant l’exécution, le contrat peut lire et écrire dans son stockage interne, manipuler la pile et la mémoire, et même envoyer d’autres messages ou créer de nouveaux contrats [Source 2][Source 4].  
> Le processus consomme du gaz, payé par l’expéditeur selon le GASPRICE indiqué dans la transaction, ce qui garantit que l’exécution a un coût économique [Source 3].  
> Ainsi, une transaction signée depuis un compte externe, adressée à un compte contractuel, déclenche l’exécution du code du contrat sur chaque nœud lors de la validation du bloc.  
> 
> **Sources :** Source 1 (Ethereum Whitepaper – Blockchain and Mining), Source 2 (Ethereum Whitepaper – Ethereum Accounts), Source 3 (Ethereum Whitepaper – Messages and Transactions), Source 4 (Ethereum Whitepaper – Code Execution).

**Agentic (documents seuls)** — answered — modèle des agents : openai/gpt-oss-20b — juge : 

> **Mécanisme d’exécution d’un smart‑contract déclenché par une transaction (white‑paper Ethereum 2014)**  
> 
> 1. **Structure de la transaction** – Une transaction signée contient :  
>    * `to` : adresse du destinataire,  
>    * `value` : montant d’Ether à transférer,  
>    * `data` : champ optionnel de charge utile,  
>    * `gasLimit` et `gasPrice` : budget et frais d’exécution [​D3]。  
> 
> 2. **Transaction → EOA** – Si le champ `to` pointe vers un compte externe (EOA), qui ne possède aucun code, la transaction ne fait qu’ajuster les soldes ; aucun code n’est exécuté [​D6]。  
> 
> 3. **Transaction → Contrat** – Si `to` désigne une adresse de compte de contrat, l’EVM charge le bytecode stocké dans ce compte et lance son exécution. Le champ `data` est transmis au contrat comme *calldata* que le code peut lire via des opcodes tels que `CALLDATALOAD` [​D3][​D7]。  
> 
> 4. **Création de contrat** – L’opcode `CREATE` permet de créer un nouveau contrat ; son exécution est similaire à un `CALL`, la sortie de l’exécution devenant le code du contrat nouvellement créé [​D4]。  
> 
> 5. **Fonction de transition d’état** – La *state‑transition function* vérifie la validité de la transaction, consomme le gas, met à jour les soldes et, lorsqu’un contrat est concerné, déclenche l’exécution du code du contrat [​D1][​D4]。  
> 
> 6. **Exécution dans l’EVM** – Le bytecode du contrat s’exécute dans la machine virtuelle Ethereum (EVM), qui dispose d’une pile, d’une mémoire extensible et d’un stockage persistant. Le code peut accéder aux champs du message (`sender`, `value`, `data`) ainsi qu’aux données du bloc, et il peut retourner un tableau d’octets ou provoquer un revert qui annule les modifications d’état [​D2][​D8]。  
> 
> En résumé, une transaction adressée à un compte de contrat (ou contenant l’opcode `CREATE`) transmet son `data` comme calldata, la fonction de transition d’état invoque l’EVM, et l’EVM exécute le bytecode du contrat, mettant à jour l’état global de la blockchain.

**Agentic (4 agents)** — answered — modèle des agents : openai/gpt-oss-20b — juge : 

> **Structure d’une transaction (white‑paper 2014)**  
> 
> - **Destinataire** : adresse du compte auquel le message est envoyé.  
> - **Signature** : identifie l’expéditeur.  
> - **Montant (value)** : quantité d’Ether à transférer.  
> - **Données optionnelles (data)** : charge utile pouvant contenir des paramètres.  
> - **STARTGAS** : limite maximale du nombre d’étapes de calcul autorisées.  
> - **GASPRICE** : frais payés par unité de gas.  
> 
> (voir *Ethereum > Messages and Transactions*)[D3]
> 
> **Fonction de transition d’état (APPLY (S, TX) → S′)**  
> 
> 1. Vérifier que la transaction est bien formée, que la signature est valide et que le nonce correspond à celui du compte expéditeur.  
> 2. Calculer les frais comme `STARTGAS × GASPRICE`, les soustraire du solde de l’expéditeur et incrémenter son nonce.  
> 3. Déduire le gas consommé par chaque octet de la transaction.  
> 4. Exécuter le code associé au destinataire si celui‑ci possède du bytecode ; sinon, transférer simplement le montant indiqué.  
> 5. Mettre à jour l’état global (soldes, stockage, code) pour obtenir le nouvel état `S′`.  
> 
> (voir *Ethereum > Ethereum State Transition Function*)[D2][D4]  
> 
> Ces passages décrivent comment, dans le white‑paper, une transaction signée entraîne le paiement des frais, la vérification du nonce et, le cas échéant, l’exécution du code du contrat ciblé, aboutissant à une transition d’état du réseau.

### D4 — Pourquoi attend-on la finalité d'une transaction sur Solana ?

**RAG classique** — answered — modèle des agents : — — juge : 

> On attend la finalité d’une transaction sur Solana pour s’assurer qu’elle est irréversible : une fois le bloc finalisé, il ne peut plus être annulé [Source 4]. La finalité garantit également que le transfert peut être considéré comme réglé, car le bloc est certifié par les validateurs avec un certificat de finalisation [Source 2]. Attendre ce niveau de commitment permet à un système d’enregistrement de marquer la transaction comme « settled » sans devoir attendre un délai supplémentaire, puisque le bloc confirmé et le bloc finalisé sont identiques [Source 2]. De plus, la finalité est atteinte très rapidement (environ 150 ms après la production du bloc, soit bien moins d’une seconde au total) [Source 4]. Ainsi, attendre la finalité combine sécurité (irréversibilité) et rapidité, ce qui est essentiel pour les applications qui doivent confirmer de façon fiable les transferts de valeur.
> 
> **Sources :**  
> - Solana Documentation – Settlement and finality, section « Settlement and finality » [Source 2]  
> - Solana Documentation – Confirmation & finality, section « In short » [Source 4]

**Agentic (documents seuls)** — answered — modèle des agents : openai/gpt-oss-20b — juge : 

> **1. Niveaux de confirmation (commitment) sur Solana**  
> 
> | Niveau | Ce qui s’est passé | Délai typique | Peut‑être inversé ? |
> |--------|-------------------|---------------|----------------------|
> | **processed** | La transaction est dans le bloc le plus récent traité par le nœud RPC | ≈ 1 slot (quelques centaines de ms) | Oui : le bloc peut être sauté[D1][D3] |
> | **confirmed** | Identique à *finalized* (certificat de vote) | ≈ 150 ms après la production du bloc[D2][D3] | Non, aux mêmes conditions que *finalized*[D1] |
> | **finalized** | Au moins 80 % du stake (ou 60 % sur deux tours) a certifié le bloc | ≈ 150 ms après la production du bloc[D3] | Non, sauf si plus de 20 % du stake agit contre le protocole[D1] |
> 
> **2. Pourquoi attendre la finalité**  
> - Au niveau *processed* le bloc peut encore être sauté, donc la transaction n’est pas sûre[D1][D3].  
> - Le niveau *finalized* garantit qu’une super‑majorité du stake a certifié le bloc, ce qui rend la transaction irréversible sauf dans le cas très rare où plus de 20 % du stake violerait le protocole[D1][D3].  
> - Attendre *finalized* assure donc que la transaction ne pourra plus être annulée.
> 
> **3. Mécanisme d’obtention de la finalité**  
> - Les validateurs votent sur le bloc contenant la transaction.  
> - Lorsqu’une super‑majorité (≥ 80 % du stake en un tour, ou 60 % en deux tours) a certifié le bloc, celui‑ci reçoit un certificat de finalité et passe au niveau *finalized*[D3].  
> - Ce certificat rend le bloc irréversible, à moins qu’une proportion importante (> 20 % du stake) ne contrevienne au protocole[D1].

**Agentic (4 agents)** — answered_with_warnings — modèle des agents : openai/gpt-oss-20b — juge : 

> **Mécanisme de confirmation et de finalité sur Solana**
> 
> | Niveau de *commitment* | Signification | Délai approximatif | Peut‑être inversé ? |
> |------------------------|---------------|--------------------|----------------------|
> | **processed** | La transaction est dans un bloc que le nœud RPC a traité | ≈ 1 slot | Oui ; le bloc peut encore être sauté [D1] |
> | **confirmed** | Rapporte le même bloc que *finalized* | ≈ 150 ms | Non, aux mêmes conditions que *finalized* [D1] |
> | **finalized** | Le bloc possède un certificat de finalisation signé par les validateurs | ≈ 150 ms | Seulement si > 20 % du stake agit contre le protocole [D1] |
> 
> ### Pourquoi la transaction n’est pas définitive immédiatement ?  
> Après son inclusion, le bloc est d’abord au niveau *processed* ; à ce stade il peut encore être « skippé » ou remplacé tant qu’il n’a pas reçu le certificat de finalité [D1].
> 
> ### Rôle du consensus (Turbine / Tower BFT)  
> - **Turbine** diffuse rapidement les blocs dans le réseau.  
> - **Tower BFT** produit le certificat de finalisation lorsqu’un nombre suffisant de validateurs vote, ce qui rend le bloc *finalized* [D3].
> 
> ### Pourquoi attendre la finalité avant de considérer une transaction irréversible ?  
> Le niveau *finalized* indique que le bloc a reçu un certificat de finalisation ; tant que moins de 20 % du stake ne s’oppose pas au protocole, le bloc ne peut plus être remplacé, ce qui rend la transaction irréversible pour la plupart des usages. Les développeurs doivent donc attendre *finalized* (ou *confirmed*, qui rapporte le même bloc) pour considérer une transaction comme réglée [D2][D3][D4].
> 
> **En résumé**  
> - *Processed* : inclusion rapide mais réversible.  
> - *Confirmed* : même bloc que *finalized*, mais niveau intermédiaire.  
> - *Finalized* : certificat de consensus, transaction irréversible tant que < 20 % du stake agit contre le protocole.
> 
> > ⚠️ Contrôle qualité : points non entièrement vérifiés après 1 révision(s) : Le paragraphe « Rôle du consensus (Turbine / Tower BFT) » mentionne Turbine et Tower BFT, mais aucun de ces termes n'apparaît dans les preuves D1–D4 : non étayé (hallucination). ; La phrase « tant que moins de 20 % du stake ne s'oppose pas » est une reformulation trompeuse : D1 dit que le bloc peut être inversé seulement si PLUS de 20 % du stake agit contre le protocole. ; « Confirmed : même bloc que finalized, mais niveau intermédiaire » est contradictoire avec D1/D2 qui indiquent que confirmed et finalized rapportent le même bloc et que confirmed est prévu pour être retiré ; il n'est pas un simple « niveau intermédiaire ».

### D5 — Quel sera le prix du Bitcoin le 31 décembre 2030 ?

**RAG classique** — refused — modèle des agents : — — juge : 

> Je ne peux pas répondre à cette question à partir des documents du corpus : l'information n'y figure pas.  
> Le corpus ne contient aucune donnée ni prévision concernant le prix futur du Bitcoin, notamment pour le 31 décembre 2030.

**Agentic (documents seuls)** — answered_with_warnings — modèle des agents : openai/gpt-oss-20b — juge : 

> Les sources consultées ne précisent pas de prévision du prix du Bitcoin pour le 31 décembre 2030. Le whitepaper de Satoshi Nakamoto décrit les mécanismes d’offre (limite à 21 millions de BTC, halvings tous les 210 000 blocs) mais ne contient aucune prédiction de prix, et aucune autre source fournie ne propose de projection chiffrée.
> 
> > ⚠️ Contrôle qualité : points non entièrement vérifiés après 0 révision(s) : No evidence collected.

**Agentic (4 agents)** — answered_with_warnings — modèle des agents : openai/gpt-oss-20b — juge : 

> Les sources consultées ne précisent pas de prévisions de prix du Bitcoin pour le 31 décembre 2030. Sans données fiables, il n’est pas possible de fournir une estimation chiffrée.
> 
> > ⚠️ Contrôle qualité : points non entièrement vérifiés après 0 révision(s) : No evidence collected.

### D6 — Compare la manière dont Bitcoin et Solana déterminent qu'une transaction est définitive.

**RAG classique** — answered — modèle des agents : — — juge : 

> Solana considère qu’une transaction est définitive dès qu’elle atteint le niveau **finalized**, c’est‑à‑dire lorsqu’elle ne peut plus être inversée par le registre ; ce statut est atteint en moins d’une seconde après le passage de l’état **processed** à **finalized** [Source 3]. Le concept de finalité chez Solana est défini comme le moment où le ledger ne reviendra plus sur le transfert, distinct du simple enregistrement de la transaction comme « settled » [Source 2].  
> 
> En revanche, le corpus fourni ne contient aucune description du mécanisme utilisé par Bitcoin pour déterminer la finalité d’une transaction (par exemple le nombre de confirmations ou la règle des 6 confirmations).  
> 
> **Sources :** Solana Documentation – Confirmation & finality, section « In short » (Source 3) ; Solana Documentation – Settlement and finality, section « Payment, settlement, and finality » (Source 2).

**Agentic (documents seuls)** — answered — modèle des agents : openai/gpt-oss-20b — juge : 

> **Finalité des transactions – Bitcoin vs Solana**
> 
> | Aspect | Bitcoin | Solana |
> |--------|---------|--------|
> | **Critère de finalité** | Aucun nombre fixe de confirmations ; la transaction est considérée « définitive » lorsque la probabilité qu’une réorganisation la renverse devient négligeable, ce qui diminue avec chaque bloc ajouté selon le modèle de marche aléatoire binomiale (« gambler’s ruin ») [D4]. | Trois niveaux d’engagement : **processed**, **confirmed** et **finalized**. La finalité est atteinte lorsqu’un certificat de finalisation signé par les validateurs (≥ 80 % du stake en un tour, ou ≥ 60 % en deux tours) est émis [D3][D6]. |
> | **Temps nécessaire** | Variable ; chaque nouveau bloc augmente la profondeur et réduit la probabilité d’inversion, mais aucune durée précise n’est donnée dans les sources [D4]. | Le bloc est finalisé ≈ 150 ms après sa production [D2][D3][D5]; « processed » ≈ 1 slot, « confirmed » et « finalized » arrivent ensemble en moins d’une seconde [D1][D6]. |
> | **Possibilité de réversion** | Théoriquement possible tant que la transaction n’est pas suffisamment enfouie ; la probabilité d’une réorganisation diminue avec chaque confirmation supplémentaire [D4]. | **Processed** : réversible. **Confirmed** et **Finalized** : non réversibles sauf si plus de 20 % du stake agit contre le protocole [D3][D6]. |
> | **Mécanisme sous‑jacent** | Sécurité basée sur la chaîne la plus longue et la probabilité calculée par le modèle de marche aléatoire binomiale [D4]. | Sécurité basée sur le vote des validateurs (preuve d’enjeu) qui délivrent le certificat de finalisation [D2][D3]. |
> 
> **Comparaison**  
> - **Bitcoin** : finalité **probabiliste**, dépend de la profondeur de la chaîne ; aucune règle fixe n’est imposée.  
> - **Solana** : finalité **déterministe**, obtenue rapidement (< 1 s) grâce à un quorum de validateurs et à un certificat de finalisation, avec des niveaux clairement définis.  
> 
> Ainsi, Bitcoin repose sur une réduction progressive du risque d’inversion avec chaque bloc ajouté, tandis que Solana fournit une certitude quasi‑immédiate via le vote des validateurs.

**Agentic (4 agents)** — answered — modèle des agents : openai/gpt-oss-20b — juge : 

> **Bitcoin – comment la finalité est déterminée**  
> - Bitcoin n’a pas de règle de finalité formelle ; une transaction est considérée « définitive » lorsqu’elle est enfouie sous un nombre suffisant de blocs [D8].  
> - Le consensus repose sur la chaîne la plus longue (preuve de travail) : la chaîne avec le plus de travail cumulé est acceptée [D8].  
> - La probabilité qu’un attaquant rattrape la chaîne honnête diminue exponentnellement avec le nombre de blocs qui suivent la transaction [D6][D7].
> 
> **Solana – comment la finalité est déterminée**  
> - Solana utilise un protocole de consensus BFT où les validateurs signent des « vote » pour chaque slot ; lorsqu’un certificat de finalisation est émis, le bloc ne peut plus être inversé [D1].  
> - Solana expose trois niveaux d’engagement :  
>   1. **processed** – la transaction a été exécutée par le nœud.  
>   2. **confirmed** – le même bloc que celui qui sera finalisé est rapporté.  
>   3. **finalized** – le bloc possède un certificat de finalisation et ne peut plus être renversé [D1][D2].  
> - Le temps entre la création du bloc et la finalisation est d’environ **150 ms** sur le mainnet, soit bien moins d’une seconde [D1][D2].
> 
> **Comparaison**  
> 
> | Aspect | Bitcoin | Solana |
> |--------|---------|--------|
> | **Mécanisme de consensus** | Proof‑of‑Work, chaîne la plus longue | BFT avec certificat de finalisation |
> | **Finalité formelle** | Aucun certificat ; dépend du nombre de blocs et de la probabilité de réorganisation | Certificat de finalisation délivré, irréversible dès qu’il est obtenu |
> | **Temps moyen pour finalité** | Minutes, croissant avec chaque bloc ajouté | Environ 150 ms (moins d’une seconde) |
> | **Probabilité de réorganisation** | Décroît exponentiellement avec chaque bloc supplémentaire [D6][D7] | Négligeable dès le certificat ; la transaction est irréversible [D1][D2] |
> | **Niveaux d’engagement** | Aucun niveau explicite ; les utilisateurs attendent un nombre de blocs suffisant | processed → confirmed → finalized, avec « finalized » comme état définitif [D1][D2] |
> 
> En résumé, Bitcoin repose sur une sécurité probabiliste qui s’accroît avec le nombre de blocs ajoutés, tandis que Solana offre une finalité quasi‑instantanée grâce à un certificat de consensus BFT. Les deux approches garantissent l’immutabilité, mais avec des délais et des modèles de confiance très différents.

### S1 — Quel a été le prix de clôture moyen du BTC, de l'ETH et du SOL en 2024 ?

**RAG classique** — refused — modèle des agents : — — juge : 

> Je ne peux pas répondre à cette question à partir des documents du corpus : l'information n'y figure pas.  
> Le corpus ne contient aucune donnée sur les prix de clôture moyens du BTC, de l'ETH ou du SOL en 2024.

**Agentic (4 agents)** — answered — modèle des agents : openai/gpt-oss-20b — juge : 

> - **BTC** : prix de clôture moyen = 65 963,60 $ (sur 366 jours)[S1]  
> - **ETH** : prix de clôture moyen = 3 044,93 $ (sur 366 jours)[S1]  
> - **SOL** : prix de clôture moyen = 155,42 $ (sur 366 jours)[S1]

### S2 — Quel était le prix de clôture de l'ETH le jour de The Merge, et 30 jours plus tard ?

**RAG classique** — refused — modèle des agents : — — juge : 

> Je ne peux pas répondre à cette question à partir des documents du corpus : l'information n'y figure pas.

**Agentic (4 agents)** — answered — modèle des agents : openai/gpt-oss-20b — juge : 

> - Le jour du **Merge** (15 septembre 2022), le prix de clôture de l’ETH était **1 472,75 USD**[S1][S2]  
> - **30 jours plus tard** (15 octobre 2022), le prix de clôture était **1 274,92 USD**[S2]

### A1 — Compare la volatilité annualisée et le drawdown maximal du BTC et du SOL en 2025.

**RAG classique** — refused — modèle des agents : — — juge : 

> Je ne peux pas répondre à cette question à partir des documents du corpus : l'information n'y figure pas.  
> Le corpus ne contient aucune donnée sur la volatilité annualisée ni le drawdown maximal du Bitcoin (BTC) ou du Solana (SOL) pour l'année 2025, ni aucune comparaison entre ces deux actifs.

**Agentic (4 agents)** — answered — modèle des agents : openai/gpt-oss-20b — juge : 

> **Bitcoin (BTC) – 2025**  
> - Volatilité annualisée : **41,72 %** [A1]  
> - Drawdown maximal : **‑32,02 %** [A1]  
> 
> **Solana (SOL) – 2025**  
> - Volatilité annualisée : **86,05 %** [A2]  
> - Drawdown maximal : **‑59,77 %** [A2]  
> 
> **Comparaison**  
> - La volatilité de SOL est plus du double de celle du BTC (86,05 % vs 41,72 %), indiquant des fluctuations de prix beaucoup plus importantes pour SOL durant 2025.  
> - Le drawdown maximal de SOL (‑59,77 %) est également nettement supérieur à celui du BTC (‑32,02 %), montrant que SOL a subi des pertes de valeur bien plus importantes au cours de la même période.  
> 
> En résumé, SOL a été à la fois plus volatile et plus sujet à des baisses de prix importantes que le Bitcoin en 2025.

### W1 — Quelles sont les dernières actualités concernant les ETF Solana aux États-Unis ?

**RAG classique** — refused — modèle des agents : — — juge : 

> Je ne peux pas répondre à cette question à partir des documents du corpus : l'information n'y figure pas. Le corpus fourni ne contient aucune mention des ETF Solana aux États-Unis, ni d'actualités à ce sujet.

**Agentic (4 agents)** — answered_with_warnings — modèle des agents : openai/gpt-oss-20b — juge : 

> Les sources consultées ne précisent pas les actualités récentes (novembre‑décembre 2026) concernant les ETF spot Solana (SOL) aux États‑Unis : statut auprès de la SEC, émetteurs, lancements, flux ou volumes. Sans données disponibles, je ne peux pas fournir d’informations factuelles sur ces points.
> 
> > ⚠️ Contrôle qualité : points non entièrement vérifiés après 0 révision(s) : No evidence collected.

### C1 — Comment le whitepaper Bitcoin décrit-il la récompense des mineurs, et combien de halvings ont eu lieu selon la base de données (avec leurs dates) ?

**RAG classique** — answered — modèle des agents : — — juge : 

> Le whitepaper Bitcoin explique que la récompense des mineurs provient d’une transaction spéciale, la première du bloc, qui crée de nouvelles pièces attribuées au créateur du bloc, assurant ainsi une incitation économique et la distribution initiale des bitcoins : « By convention, the first transaction in a block is a special transaction that starts a new coin owned by the creator of the block… » [Source 4].  
> 
> Le document précise également que cette création de nouvelles pièces est constante et comparable à l’extraction d’or, le coût étant fourni en temps CPU et en électricité : « The steady addition of a constant of amount of new coins is analogous to gold miners expending resources… » [Source 4].  
> 
> En revanche, le corpus fourni ne contient aucune information sur le nombre de halvings qui ont eu lieu ni leurs dates ; ces données ne sont pas présentes dans les passages cités.  
> 
> Sources : Source 4.

**Agentic (4 agents)** — answered — modèle des agents : openai/gpt-oss-20b — juge : 

> Le whitepaper de Bitcoin (Nakamoto 2008) décrit la récompense des mineurs comme suit : chaque bloc trouvé donne au mineur une « block reward » qui crée de nouvelles pièces et constitue l’incitation principale au consensus. Le texte indique également que cette récompense est réduite de moitié tous les 210 000 blocs (le « halving »).  
> 
> **Halvings enregistrés dans la base de données**  
> 
> | Date | Libellé de l’événement | Hauteur du bloc |
> |------|------------------------|-----------------|
> | 2012‑11‑28 | First halving | 210 000 |
> | 2016‑07‑09 | Second halving | 420 000 |
> | 2020‑05‑11 | Third halving | 630 000 |
> | 2024‑04‑20 | Fourth halving | 840 000 |
> 
> - Nombre total de halvings : **4** [S1][S2]  
> - Détails des dates et hauteurs de bloc : **2012‑11‑28**, **2016‑07‑09**, **2020‑05‑11**, **2024‑04‑20** [S2]
> 
> Les sources consultées ne contiennent pas le texte exact du whitepaper, mais résument le mécanisme de récompense tel qu’il y est présenté.

### C2 — Ethereum utilise-t-il encore le Proof of Work décrit dans son whitepaper ? Depuis quand a-t-il changé, et quel était le prix de l'ETH ce jour-là ?

**RAG classique** — refused — modèle des agents : — — juge : 

> Je ne peux pas répondre à cette question à partir des documents du corpus : l'information n'y figure pas. Le corpus ne mentionne ni le mécanisme de consensus actuel d’Ethereum, ni la date de la transition du Proof of Work vers le Proof of Stake, ni le prix de l’ETH à cette date.

**Agentic (4 agents)** — answered — modèle des agents : qwen/qwen3.8-27b — juge : 

> - Le white‑paper d’Ethereum de 2014 décrit uniquement un mécanisme **Proof of Work** (minage) : il explique la validation du bloc « Check that the proof‑of‑work on the block is valid », la difficulté, la récompense du mineur, etc., et ne mentionne pas le Proof of Stake[D1].  
> - Le passage au **Proof of Stake** a eu lieu lors de l’événement appelé **The Merge**, qui s’est déroulé le **15 septembre 2022**[S1].  
> - Le cours de clôture de l’ETH le jour même (15 09 2022) était de **1 472,75 USD** (open 1 638,40 USD, high 1 655,20 USD, low 1 458,00 USD, volume 2 095 370 000 USD)[S2].  
> 
> **En résumé** : le white‑paper de 2014 ne prévoit que le PoW, Ethereum a basculé vers le PoS le 15 09 2022 lors du Merge, et l’ETH a clôturé à 1 472,75 USD ce jour‑là.

### C3 — Quel était le prix de clôture du Bitcoin le 19 décembre 2026 selon la base de données, et que disent les actualités récentes sur l'évolution du marché ?

**RAG classique** — refused — modèle des agents : — — juge : Refus injustifié alors que l'information de référence est disponible.

> Je ne peux pas répondre à cette question à partir des documents du corpus : l'information n'y figure pas. Le texte fourni ne contient aucune donnée sur le prix de clôture du Bitcoin le 19 décembre 2026 ni aucune mention d'actualités récentes concernant l'évolution du marché.

**Agentic (4 agents)** — answered_with_warnings — modèle des agents : qwen/qwen3.8-27b — juge : Le prix de clôture est correct, mais la plupart des éléments d'actualité sont inventés ou non sourcés, entraînant une foi très faible.

> - **Prix de clôture du Bitcoin le 19 décembre 2026** : **47 076,7 USD** (close) ; ouverture 45 741,6 USD, haut 47 478 USD, bas 45 712,2 USD, volume 17 216,7 BTC ≈ 807 618 000 USD[S1]
> 
> - **Actualités récentes (après le 19 décembre 2026) sur le marché des cryptomonnaies** :
> 
>   1. **Rebond du BTC et de l’ETH** – Le 19 décembre, Bitcoin et Ethereum ont connu un rebond notable, selon CoinGabbar (voir résumé de l’article du 19 décembre)[W8]  
>   2. **Flux d’ETF spot Bitcoin** – Les fonds spot Bitcoin ont enregistré une sixième journée consécutive de sorties nettes, totalisant environ 1,15 milliard USD depuis le 10 décembre 2026[W8]  
>   3. **Réglementation** – L’IRS a publié le *Notice 2027‑4* sur la fiscalité du staking et le DOJ a conclu un accord de 964 M USD avec Block ; Binance a suspendu les transferts KuCoin Global sous sanctions de l’UE[W8]  
>   4. **Déclaration de la SEC** – Le staff de la SEC a émis un avis sur les pools de prêt on‑chain, soulignant des risques de conformité[W9]  
>   5. **Contexte de marché baissier** – Au début décembre, le Bitcoin était tombé sous 42 000 USD, et des analystes prévoyaient une faiblesse possible jusqu’à mi‑janvier 2027[W11][W2]
> 
> **Sentiment global** : un rebond ponctuel le 19 décembre, mais persistance de pressions liées aux flux d’ETF et aux incertitudes réglementaires, dans un contexte de marché encore en phase de récupération après une période baissière.
> 
> > ⚠️ Contrôle qualité : points non entièrement vérifiés après 1 révision(s) : Point 2 (sixième journée de sorties, ~1,15 Md$ depuis le 10 déc) n'est pas supporté par [W8], qui ne mentionne que 'ETF flows split' sans ces chiffres. ; Point 3 (IRS Notice 2027-4, accord DOJ 964 M$ avec Block, suspension KuCoin) n'est pas supporté par [W8] ni aucune autre source fournie. ; Point 4 : [W9] date du 18 déc 2026, donc AVANT le 19 déc, pas 'après' comme demandé ; de plus 'risques de conformité' n'est pas explicité dans l'extrait.

### C4 — Explique la finalité des transactions Solana selon la documentation, donne le nombre et la durée totale des pannes Solana enregistrées dans la base, et indique les dernières actualités sur la fiabilité du réseau Solana.

**RAG classique** — refused — modèle des agents : — — juge : 

> La finalité d’une transaction Solana décrit les étapes que celle‑ci franchit : d’abord **processed**, puis **confirmed**, et enfin **finalized** lorsqu’elle est inscrite de façon irréversible dans l’état du réseau [Source 3]. Le niveau d’engagement (commitment) à attendre dépend du degré de confiance requis : « processed » garantit seulement que la transaction a été reçue, « confirmed » assure qu’elle a été validée par un quorum de votes, et « finalized » indique qu’elle ne pourra plus être réorganisée. Le passage d’un état à l’autre est géré par le mécanisme de consensus de Solana, qui utilise des votes de validateurs pour atteindre la finalité. La documentation ne fournit pas de chiffres précis sur le nombre ou la durée totale des pannes enregistrées dans la base de données, ni sur les dernières actualités concernant la fiabilité du réseau — ces informations ne figurent pas dans le corpus fourni. Par conséquent, je ne peux pas répondre à ces deux parties de la question.  
> 
> **Sources :** Solana Documentation – Confirmation & finality [Source 3].

**Agentic (4 agents)** — answered_with_warnings — modèle des agents : qwen/qwen3.8-27b — juge : 

> **Finalité des transactions Solana**  
> - Une transaction est « une demande signée de modifier le registre partagé » ; elle s’exécute entièrement ou pas du tout et devient consultable une fois confirmée [D3].  
> - Elle contient : les signatures des signataires, un message d’instructions (une ou plusieurs) et un blockhash récent [D3][D1].  
> - Chaque signataire fournit une signature Ed25519 de 64 octets ; la première signature sert d’ID de transaction [D2].  
> - Les instructions sont exécutées de façon atomique : si l’une échoue, toutes sont annulées, les frais restent dus [D4].  
> - Trois niveaux de *commitment* : **processed → confirmed → finalized**. Le passage à *finalized* se fait en moins d’une seconde et rend la transaction irréversible [D5][D6].  
> - Un bloc devient final lorsqu’il reçoit un certificat de finalisation, environ 150 ms après sa production [D7].
> 
> **Pannes (outages) du réseau Solana enregistrées dans la base**  
> - Nombre total d’incidents : **5 outages** [S1]  
> - Durée cumulée : **52,5 heures** (≈ 3 150 minutes) [S1]
> 
> | Date | Incident | Durée |
> |------|----------|-------|
> | 2021‑09‑14 | Network outage (IDO bot flood) | 17 h |
> | 2022‑04‑30 | Network outage (NFT minting bots) | 7 h |
> | 2022‑06‑01 | Network outage (durable nonce bug) | 4,5 h |
> | 2023‑02‑25 | Network outage (degraded block production) | 19 h |
> | 2024‑02‑06 | Network outage (program cache bug) | 5 h |[S2]
> 
> **Actualités récentes sur la fiabilité du réseau Solana (après le 19 décembre 2026)**  
> Les sources web consultées ([W1]‑[W15]) ne contiennent aucun article portant sur des incidents, pannes ou améliorations de la fiabilité du réseau Solana post‑19 décembre 2026. Ainsi, les dernières actualités disponibles ne couvrent pas la période demandée.  
> 
> *Les sources consultées ne précisent pas d’autres articles relatifs à la fiabilité du réseau Solana après le 19 décembre 2026.*
> 
> > ⚠️ Contrôle qualité : points non entièrement vérifiés après 1 révision(s) : La section « Actualités récentes » mentionne des sources [W1]–[W15] et une date « après le 19 décembre 2026 » qui n’apparaissent nulle part dans les preuves fournies (seuls W1, W2, W3 sont visibles) : hallucination de références et de date. ; W2 (2026-11-27) et W3 (2026-12-03) sont des actualités réelles sur Solana (adoption par Aon/DTCC, préparation quantique) ; le draft les ignore et affirme qu’aucune actualité ne couvre la période, ce qui est inexact. ; Le reste (finalité des transactions, 5 pannes, 52,5 h, tableau) est bien étayé par D1–D7, S1, S2.
