# Architecture technique proposée

## Datathon CNC × Ultia — Analyse et gestion d'une crise virale avec des agents IA

## 1. Résumé de la proposition

La solution recommandée combine :

- un pipeline analytique Python déterministe ;
- un moteur de découverte et de classification des narratifs ;
- des outils spécialisés exposés sous forme de fonctions ;
- trois agents aux responsabilités distinctes ;
- un orchestrateur conditionnel ;
- une validation humaine avant toute utilisation opérationnelle.

```text
                              QUESTION UTILISATEUR
                                      │
                                      ▼
                              ┌───────────────┐
                              │ Orchestrateur │
                              └───────┬───────┘
                                      │ sélection du parcours
                    ┌─────────────────┼─────────────────┐
                    ▼                 ▼                 ▼
            ┌──────────────┐  ┌──────────────┐  ┌──────────────┐
            │   Analyste   │  │   Stratège   │  │   Auditeur   │
            │ Que se       │  │ Que peut-on  │  │ Est-ce       │
            │ passe-t-il ? │  │ faire ?      │  │ défendable ? │
            └───────┬──────┘  └──────▲───────┘  └──────▲───────┘
                    │                diagnostic          │
                    ▼                                    │
          ┌──────────────────────┐                       │
          │ Outils analytiques   │───────────────────────┘
          │ Python vérifiables   │       preuves et contrôles
          └──────────┬───────────┘
                     ▼
          ┌──────────────────────┐
          │ Données préparées    │
          │ graphes, narratifs,  │
          │ métriques et index   │
          └──────────────────────┘
```

Le principe directeur est simple :

> Les outils calculent, les agents raisonnent, l'humain décide.

Les agents ne doivent jamais recalculer mentalement des statistiques, parcourir directement les 35 396 lignes ou inventer des preuves. Ils interrogent des fonctions testées qui retournent des résultats structurés.

## 2. Pourquoi cette architecture

### 2.1 Respect du brief

Le PDF demande :

- une analyse selon les acteurs, narratifs, propagation, coordination et sémantique ;
- des réponses concrètes et réutilisables ;
- 2 ou 3 agents spécialisés ;
- une orchestration ;
- une démonstration sur le corpus ;
- une architecture documentée, avec limites et scalabilité.

L'architecture proposée répond directement à ces attentes :

| Attente | Réponse proposée |
|---|---|
| Comprendre la crise | Agent Analyste et outils Python |
| Imaginer une réponse | Agent Stratège |
| Limiter les hallucinations | Agent Auditeur et preuves structurées |
| Construire 2/3 agents | Trois rôles spécialisés |
| Orchestrer | Routage conditionnel selon la demande |
| Réutiliser sur d'autres crises | Outils génériques et taxonomie configurable |

### 2.2 Cohérence avec le corpus

Le corpus contient :

- 35 396 publications ;
- 30 variables ;
- 10 432 identifiants d'auteurs ;
- 85,80 % de retweets ;
- 6 282 textes distincts ;
- des relations explicites de retweet et de réponse ;
- une forte concentration temporelle.

Ces propriétés favorisent :

- les calculs tabulaires avec pandas ou Polars ;
- l'analyse de graphes ;
- la déduplication avant le NLP ;
- les embeddings sur les textes distincts ;
- la classification des narratifs ;
- un agent qui interroge des agrégats plutôt que les données brutes.

## 3. Principes techniques

### 3.1 Séparation entre calcul et interprétation

Trois niveaux doivent rester distincts.

#### Niveau 1 — Faits calculés

Exemples :

- nombre de publications ;
- part de retweets ;
- heure d'un pic ;
- auteurs les plus actifs ;
- sources les plus retweetées.

Ils sont produits uniquement par du code déterministe.

#### Niveau 2 — Résultats de modèles

Exemples :

- appartenance probable à un narratif ;
- cluster sémantique ;
- score d'agressivité ;
- anomalie comportementale ;
- signal de coordination.

Ils doivent être accompagnés :

- du modèle utilisé ;
- d'un score ;
- d'exemples ;
- d'une limite explicite.

#### Niveau 3 — Interprétations

Exemples :

- le communiqué semble avoir accéléré la conversation ;
- le sujet s'est déplacé d'Ultia vers la légitimité du CNC ;
- une réponse publique aurait pu renforcer un narratif.

Ce sont des conclusions argumentées, et non des faits bruts.

### 3.2 Traçabilité

Chaque conclusion doit pouvoir être reliée à :

- une requête analytique ;
- une période ;
- un ensemble de publications ;
- des identifiants ou URLs ;
- une version du modèle ;
- un niveau de confiance.

### 3.3 Déduplication

Le corpus doit être analysé sous trois angles :

```text
Publications brutes     → mesure de l'amplification
Textes distincts        → mesure de la diversité des discours
Auteurs distincts       → mesure de la largeur de mobilisation
```

Un même indicateur peut produire des conclusions différentes selon l'unité choisie. Le système doit donc préciser son unité d'analyse.

### 3.4 Human-in-the-loop

L'utilisateur conserve la décision finale, particulièrement pour :

- nommer ou fusionner un narratif ;
- accuser ou non une coordination ;
- valider une stratégie ;
- rédiger une réponse institutionnelle ;
- publier un contenu.

## 4. Architecture logique

## 4.1 Couche de données

### Donnée source

- `data.xlsx`
- `dictionnaire_bdd.xlsx`

### Tables logiques recommandées

#### `posts`

Une ligne par publication :

```text
post_id
native_post_id
created_at
author_id
author_name
post_type
text
normalized_text
source_post_id
reply_to_post_id
likes
comments
shares
impressions
reach
sentiment_source
```

#### `authors`

Une ligne par compte :

```text
author_id
latest_author_name
followers
following
total_posts
verified
declared_city
```

#### `source_posts`

Une ligne par publication à l'origine d'une cascade :

```text
source_post_id
author_id
created_at
text
retweet_count_in_corpus
reply_count_in_corpus
quote_count_in_corpus
cascade_duration
```

#### `narratives`

```text
narrative_id
parent_narrative_id
name
description
status
created_at
validated_by_human
```

#### `post_narratives`

Relation multi-label :

```text
post_id
narrative_id
score
classification_method
model_version
```

#### `analysis_runs`

Traçabilité :

```text
run_id
tool_name
parameters
created_at
code_version
model_version
result_location
```

### Stockage pour le prototype

Pour trois jours :

- fichiers Parquet pour les données préparées ;
- DuckDB pour les requêtes analytiques ;
- NetworkX pour les graphes ;
- fichiers JSON pour les sorties ;
- FAISS ou Chroma uniquement si une recherche vectorielle est nécessaire.

Il n'est pas nécessaire de déployer Kafka, Neo4j ou une base vectorielle distante pour ce corpus figé.

## 4.2 Pipeline de préparation

```text
Excel
  │
  ▼
Chargement et validation du schéma
  │
  ▼
Conversion des dates et des identifiants
  │
  ▼
Normalisation des types de publication
  │
  ▼
Extraction des relations retweet/réponse
  │
  ▼
Déduplication des textes
  │
  ▼
Création des tables auteurs, sources et cascades
  │
  ▼
Embeddings et narratifs
  │
  ▼
Indicateurs temporels, réseau et coordination
```

### Contrôles de qualité

- unicité des URLs ;
- dates valides ;
- cohérence entre `RETWEET` et `X Repost of` ;
- cohérence entre `REPLY` et `X Reply to` ;
- détection des changements de pseudo pour un même identifiant ;
- détection des textes vides ;
- valeurs numériques négatives ;
- métriques extrêmes ;
- taux de valeurs manquantes.

## 5. Moteurs analytiques

## 5.1 Chronologie et détection des événements

### Objectif

Identifier les phases de la crise et les moments de rupture.

### Méthodes

Pour le prototype :

- agrégation par heure et par jour ;
- moyenne mobile ;
- comparaison à un niveau de référence ;
- score z robuste avec médiane et écart absolu médian ;
- variation relative ;
- détection de changement avec `ruptures`, en option.

Exemple de score :

```text
score_anomalie(t) =
    (volume(t) - médiane_locale)
    / écart_absolu_médian_local
```

### Outils exposés

```python
get_volume_timeseries(start, end, frequency, filters)
detect_peaks(start, end, frequency, sensitivity)
compare_time_windows(window_a, window_b)
get_crisis_phases()
```

### Apport de l'état de l'art

Les travaux CrisisLTLSum et LLM-TLS montrent l'intérêt :

- de sélectionner les informations nouvelles ;
- d'organiser les événements chronologiquement ;
- de mettre à jour une timeline de façon incrémentale ;
- de ne pas demander au LLM de reconstruire seul l'ordre temporel.

Application retenue :

> Python calcule et ordonne ; le LLM résume.

## 5.2 Analyse des acteurs

### Objectif

Identifier le rôle fonctionnel de chaque compte.

### Indicateurs

#### Activité

- nombre de publications ;
- nombre de retweets ;
- nombre de réponses ;
- fréquence de publication ;
- nombre de jours actifs.

#### Portée

- abonnés ;
- reach fourni, avec prudence ;
- engagement observé ;
- nombre d'auteurs distincts ayant relayé le compte.

#### Influence structurelle

- centralité entrante ;
- centralité de PageRank ;
- intermédiarité ;
- participation à plusieurs communautés ;
- précocité dans les cascades.

#### Rôle

Taxonomie proposée :

- initiateur ;
- amplificateur intensif ;
- amplificateur de portée ;
- commentateur ;
- pont entre communautés ;
- média ;
- institution ;
- cible de la controverse.

La catégorisation média, politique ou institutionnelle peut être initialisée manuellement pour les principaux comptes, puis complétée par le modèle.

### Outils exposés

```python
get_top_actors(metric, period, limit)
analyze_actor(author_id)
get_actor_role(author_id)
get_actor_narratives(author_id, period)
get_cross_community_bridges(period)
```

## 5.3 Propagation

### Objectif

Expliquer comment un message ou un narratif circule.

### Graphes

#### Graphe auteur → auteur

Une arête `A → B` signifie que A retweete, cite ou répond à B.

#### Graphe auteur → publication source

Graphe biparti adapté à la détection de co-retweets.

#### Graphe de similarité entre auteurs

Deux auteurs sont reliés s'ils partagent :

- les mêmes sources ;
- les mêmes URLs ;
- les mêmes hashtags ;
- des textes similaires ;
- des actions proches dans le temps.

### Indicateurs de cascade

- taille ;
- durée ;
- vitesse initiale ;
- temps pour atteindre 10 %, 50 % et 90 % des relais ;
- nombre d'auteurs ;
- portée potentielle ;
- communautés traversées.

### Outils exposés

```python
get_top_source_posts(period, limit)
analyze_cascade(source_post_id)
build_propagation_graph(period, relation_types)
compare_cascades(source_ids)
track_narrative_propagation(narrative_id, period)
```

## 5.4 Narratifs

### Objectif

Découvrir, nommer, classifier et suivre les récits.

### Étape A — Préparation

Travailler d'abord sur les textes distincts :

- suppression éventuelle du préfixe `RT @...` ;
- conservation des négations ;
- conservation de la ponctuation utile ;
- séparation éventuelle des URLs ;
- langue française connue.

### Étape B — Embeddings

Modèles possibles :

- `intfloat/multilingual-e5-base` ;
- `BAAI/bge-m3` ;
- un modèle Sentence Transformers multilingue plus léger si les ressources sont limitées.

Le modèle doit être évalué sur quelques paires françaises propres au corpus avant sélection.

### Étape C — Clustering exploratoire

Choix recommandé :

- UMAP pour la réduction de dimension ;
- HDBSCAN pour identifier des groupes de densité variable ;
- K-means comme baseline simple et reproductible.

Le clustering n'est pas utilisé comme vérité finale. Il sert à découvrir des familles de discours.

### Étape D — Nommage assisté par LLM

Pour chaque cluster :

1. sélectionner les textes les plus proches du centroïde ;
2. sélectionner quelques textes périphériques ;
3. fournir les mots ou expressions caractéristiques ;
4. demander au LLM un nom neutre ;
5. demander une définition et des critères d'inclusion/exclusion ;
6. faire valider par un humain.

Cette méthode reprend le principe de *Uncovering Latent Arguments in Social Media Messaging*.

### Étape E — Taxonomie multi-label

Taxonomie initiale :

```text
Partialité du CNC
├── exclusion de la droite
├── favoritisme idéologique
└── défaut de neutralité

Copinage et conflits d'intérêts
├── financement des proches
├── entre-soi
└── bénéficiaires liés aux jurés

Argent public et subventions
├── gaspillage
├── détournement allégué
├── financement de contenus contestés
└── critique générale du modèle culturel

Réponse institutionnelle
├── soutien à l'exclusion d'Ultia
├── sanction jugée insuffisante
├── suspension du fonds
└── critique de la communication du CNC

Défense et contre-discours
├── contextualisation des propos
├── défense d'Ultia
├── accusations de fausses affirmations
└── défense des bénéficiaires

Harcèlement et violence
├── cyberharcèlement
├── insultes
├── menaces
└── dénonciation de la polarisation
```

Un message peut recevoir plusieurs labels.

### Étape F — Classification

Trois options :

#### Option rapide

Classification zero-shot ou few-shot par LLM sur les textes distincts.

Avantages :

- rapide à prototyper ;
- bon pour établir la taxonomie.

Inconvénients :

- coût ;
- variabilité ;
- latence ;
- difficulté d'évaluer sans annotations.

#### Option équilibrée

- annotation humaine de 300 à 600 textes ;
- embeddings ;
- SetFit ou classifieur linéaire multi-label ;
- LLM réservé aux cas incertains.

Cette option s'inspire des systèmes Narrlangen et Irapuarani.

#### Option avancée

Fine-tuning d'un encodeur multilingue ou français avec un jeu annoté plus large.

### Outils exposés

```python
discover_narratives(period, method, min_cluster_size)
classify_narratives(post_ids)
get_narrative_examples(narrative_id, limit)
track_narrative(narrative_id, frequency)
compare_narratives(window_a, window_b)
detect_emerging_narratives(period)
```

## 5.5 Sémantique : posture, cible et agressivité

Le sentiment global fourni dans le fichier ne suffit pas.

### Variables recommandées

#### Cible

- CNC ;
- Ultia ;
- détracteurs d'Ultia ;
- bénéficiaires du CNC ;
- personnalité politique ;
- médias ;
- système de subventions ;
- cible indéterminée.

#### Posture

- soutien ;
- opposition ;
- neutre ou informationnel ;
- ambigu ;
- ironique.

#### Intensité

- factuel ;
- critique ;
- agressif ;
- insultant ;
- menaçant.

### Approche

- règles simples pour les cas explicites ;
- LLM ou classifieur supervisé pour les cas complexes ;
- validation manuelle d'un échantillon ;
- agrégation uniquement après mesure de la qualité.

### Outils exposés

```python
analyze_stance(post_ids, target)
analyze_toxicity(post_ids)
get_semantic_evolution(period, narrative_id)
```

## 5.6 Coordination

### Objectif

Identifier des comportements coordonnés potentiels sans confondre mobilisation collective et manipulation.

### Concepts issus de l'état de l'art

#### Co-retweet

Deux comptes relaient les mêmes sources.

#### Co-URL

Deux comptes partagent les mêmes liens externes.

#### Similarité textuelle

Deux comptes publient des textes identiques ou quasi identiques hors retweets natifs.

#### Synchronie

Des actions similaires surviennent dans une fenêtre temporelle courte.

#### Séquence

Des comptes relaient plusieurs contenus dans un ordre comparable.

#### Persistance

Le comportement se répète sur plusieurs périodes ou narratifs.

### Score multi-signal

Exemple de score exploratoire :

```text
coordination_score =
    w1 × co_retweet_similarity
  + w2 × co_url_similarity
  + w3 × text_similarity
  + w4 × temporal_synchrony
  + w5 × sequence_similarity
  + w6 × persistence
```

Les poids doivent être documentés et testés. Le score ne doit jamais être présenté comme une probabilité de manipulation.

### Backbone statistique

Le graphe de similarité peut être très dense. Les travaux CooRTweet et Coordinated Info Ops recommandent :

1. construire le réseau biparti comptes–contenus ;
2. projeter ce réseau en similarité comptes–comptes ;
3. supprimer les relations explicables par le hasard ou trop faibles ;
4. détecter des communautés ;
5. analyser leur comportement temporel et sémantique.

### Outils exposés

```python
detect_coordination(period, signals, thresholds)
analyze_coordination_cluster(cluster_id)
get_coordination_evidence(cluster_id)
compare_cluster_behavior(cluster_id, baseline)
```

### Formulation attendue

Bonne formulation :

> Un groupe de 34 comptes présente une similarité élevée de co-retweet et des délais de relais très courts. Cela constitue un signal de coordination potentielle, mais ne permet pas de conclure à une manipulation ou à une gestion commune.

Mauvaise formulation :

> Nous avons détecté 34 bots coordonnés.

## 6. Les trois agents

## 6.1 Orchestrateur

L'orchestrateur peut être :

- une fonction de routage avec sortie structurée ;
- un graphe LangGraph ;
- un workflow n8n ;
- un routeur LLM avec garde-fous.

Il ne compte pas nécessairement parmi les trois agents métier. Son rôle est de :

- comprendre l'intention ;
- sélectionner les agents ;
- gérer l'ordre d'exécution ;
- transmettre les sorties structurées ;
- arrêter le pipeline si les preuves sont insuffisantes.

### Intentions possibles

```text
DESCRIPTIVE_ANALYSIS
NARRATIVE_ANALYSIS
PROPAGATION_ANALYSIS
COORDINATION_ANALYSIS
STRATEGY_REQUEST
FULL_CRISIS_BRIEF
POST_SEARCH
OUT_OF_SCOPE
```

### Routage

| Demande | Parcours |
|---|---|
| « Quel est le pic principal ? » | Analyste |
| « Quels récits dominent ? » | Analyste |
| « Y a-t-il une coordination ? » | Analyste → Auditeur |
| « Comment répondre ? » | Analyste → Stratège → Auditeur |
| « Fais une note de crise » | Analyste → Stratège → Auditeur |
| « Écris un tweet » | Analyste → Stratège → Auditeur → validation humaine |

## 6.2 Agent Analyste

### Mission

Répondre à :

> Que se passe-t-il dans le corpus ?

### Accès

Il peut utiliser les outils :

- chronologie ;
- acteurs ;
- propagation ;
- narratifs ;
- sémantique ;
- coordination ;
- recherche de publications.

### Contraintes

- ne jamais inventer un chiffre ;
- citer les outils et paramètres ;
- retourner des preuves ;
- distinguer fait, modèle et interprétation ;
- signaler les limites ;
- ne pas proposer de stratégie sauf demande explicite.

### Sortie structurée

```json
{
  "question": "...",
  "scope": {
    "start": "2026-03-26T00:00:00",
    "end": "2026-03-27T00:00:00",
    "unit": "posts"
  },
  "direct_answer": "...",
  "computed_facts": [
    {
      "statement": "...",
      "value": 0,
      "tool": "detect_peaks",
      "parameters": {}
    }
  ],
  "model_results": [
    {
      "statement": "...",
      "method": "narrative_classifier_v1",
      "confidence": 0.82
    }
  ],
  "interpretations": [],
  "evidence": [
    {
      "post_id": "...",
      "url": "...",
      "excerpt": "..."
    }
  ],
  "limitations": []
}
```

## 6.3 Agent Stratège

### Mission

Répondre à :

> Quelles options la cellule de crise peut-elle envisager ?

### Entrée

Il reçoit uniquement un diagnostic validé et structuré. Il n'accède pas directement aux données brutes.

### Sorties

Pour chaque option :

- objectif ;
- public ;
- narratif ciblé ;
- message clé ;
- canal ;
- timing ;
- bénéfices ;
- risques ;
- conditions ;
- indicateur de suivi.

### Options types

- ne pas répondre ;
- surveiller ;
- clarifier un fait ;
- publier une FAQ ;
- publier une chronologie ;
- répondre à un acteur précis ;
- communiquer auprès des bénéficiaires ;
- renforcer la modération et le soutien aux personnes ciblées ;
- suspendre temporairement une communication ;
- publier un communiqué.

### Contraintes

- ne pas présenter une recommandation comme certaine ;
- proposer plusieurs scénarios ;
- expliciter le risque de renforcer le narratif ;
- ne jamais publier automatiquement ;
- ne pas produire de contre-attaque personnalisée.

### Sortie structurée

```json
{
  "diagnostic_summary": "...",
  "recommended_option": "FAQ_FACTUELLE",
  "options": [
    {
      "name": "...",
      "objective": "...",
      "target_audience": [],
      "target_narratives": [],
      "benefits": [],
      "risks": [],
      "conditions": [],
      "monitoring_metrics": []
    }
  ],
  "draft_messages": [],
  "requires_human_approval": true
}
```

## 6.4 Agent Auditeur

### Mission

Répondre à :

> Les conclusions et recommandations sont-elles vérifiables, neutres et proportionnées ?

### Contrôles

#### Fidélité aux données

- chaque chiffre provient-il d'un outil ?
- la période est-elle précisée ?
- l'unité est-elle précisée ?
- les URLs et extraits correspondent-ils ?

#### Qualité méthodologique

- le résultat d'un modèle est-il présenté comme tel ?
- la déduplication a-t-elle été prise en compte ?
- une fréquence de tweets est-elle confondue avec un nombre de personnes ?
- une corrélation est-elle présentée comme une causalité ?

#### Prudence

- coordination est-elle confondue avec manipulation ?
- activité élevée est-elle confondue avec automatisation ?
- sentiment négatif est-il attribué à la bonne cible ?
- les limites du corpus sont-elles présentes ?

#### Stratégie

- la réponse proposée cible-t-elle le bon narratif ?
- existe-t-il un risque d'amplification ?
- des contre-discours sont-ils ignorés ?
- une validation humaine est-elle prévue ?

### Sortie structurée

```json
{
  "status": "PASS_WITH_WARNINGS",
  "factual_errors": [],
  "unsupported_claims": [],
  "methodological_warnings": [],
  "missing_counter_evidence": [],
  "strategy_risks": [],
  "required_corrections": [],
  "approved_for_human_review": true
}
```

## 7. Orchestration

## 7.1 Graphe d'exécution

```text
START
  │
  ▼
Classer la demande
  │
  ├── Hors sujet ──────────────────────────────► Réponse de périmètre
  │
  ├── Question analytique ─► Analyste ─────────► Réponse
  │
  ├── Coordination ────────► Analyste ─► Auditeur ─► Réponse
  │
  └── Stratégie ───────────► Analyste ─► Stratège ─► Auditeur
                                                       │
                                                       ▼
                                              Validation humaine
```

## 7.2 Pourquoi une orchestration conditionnelle

Appeler les trois agents pour chaque question :

- augmente la latence ;
- augmente le coût ;
- multiplie les risques d'altération ;
- rend la démonstration artificielle.

L'orchestrateur doit activer uniquement les rôles nécessaires.

## 7.3 LangGraph ou n8n

### LangGraph

Avantages :

- contrôle fin de l'état ;
- sorties typées ;
- conditions explicites ;
- intégration naturelle avec Python ;
- tests automatisés ;
- meilleure traçabilité.

Inconvénients :

- davantage de code ;
- prise en main plus technique.

### n8n

Avantages :

- démonstration visuelle ;
- compréhension immédiate par le jury ;
- intégration rapide d'API ;
- orchestration facile à montrer.

Inconvénients :

- logique analytique complexe moins agréable ;
- versionnage et tests plus faibles ;
- transferts de gros objets à éviter.

### Recommandation

Pour le datathon :

- calculs et API en Python ;
- LangGraph si l'équipe maîtrise Python ;
- sinon n8n comme couche visuelle appelant l'API Python.

## 8. API des outils

Les outils doivent utiliser des schémas stricts avec Pydantic.

### Exemple

```python
class Period(BaseModel):
    start: datetime
    end: datetime


class PeakRequest(BaseModel):
    period: Period
    frequency: Literal["15min", "hour", "day"] = "hour"
    sensitivity: float = 3.0
    post_types: list[str] | None = None


class Peak(BaseModel):
    timestamp: datetime
    volume: int
    baseline: float
    anomaly_score: float


class PeakResponse(BaseModel):
    peaks: list[Peak]
    unit: Literal["posts", "unique_texts", "authors"]
    method: str
    limitations: list[str]
```

### Principes

- paramètres explicites ;
- dates ISO ;
- pas de DataFrame brut transmis au LLM ;
- nombre limité de preuves ;
- réponses JSON ;
- messages d'erreur exploitables ;
- résultats reproductibles.

## 9. Recherche dans le corpus

L'agent doit pouvoir rechercher des preuves de trois façons.

### Recherche structurée

Filtres :

- dates ;
- auteurs ;
- types de publication ;
- narratifs ;
- sentiment ;
- score d'engagement ;
- présence d'URL ou hashtag.

### Recherche lexicale

BM25 ou recherche plein texte pour les termes précis.

### Recherche sémantique

Embeddings pour les questions comme :

> Trouve les publications accusant le CNC de financer un entre-soi idéologique, même si le mot « copinage » n'est pas utilisé.

### Recherche hybride

Score combiné :

```text
score =
    α × score_lexical
  + β × score_sémantique
  + γ × récence
  + δ × importance_structurelle
```

Pour le prototype, une recherche lexicale DuckDB plus FAISS suffit.

## 10. Interface utilisateur

## 10.1 Chat d'investigation

Questions possibles :

- « Pourquoi le volume explose-t-il le 26 mars ? »
- « Quels comptes ont lancé la crise ? »
- « Quel narratif domine avant et après le communiqué ? »
- « Qui a fait passer le récit du copinage vers l'argent public ? »
- « Observe-t-on des signaux de coordination ? »
- « Résume les différences entre la première et la seconde vague. »
- « Quelles réponses le CNC aurait-il pu envisager ? »

## 10.2 Réponse attendue

Chaque réponse contient :

1. réponse directe ;
2. chiffres clés ;
3. interprétation ;
4. publications sources ;
5. niveau de confiance ;
6. limites ;
7. outils utilisés.

## 10.3 Dashboard

Visualisations minimales :

- timeline du volume ;
- répartition par type de publication ;
- évolution des narratifs ;
- top publications sources ;
- réseau de propagation simplifié ;
- tableau des acteurs ;
- signaux de coordination ;
- panneau des preuves.

Stack rapide :

- Streamlit ou Gradio ;
- Plotly ;
- PyVis ou Plotly pour les graphes ;
- FastAPI pour exposer les outils.

## 11. Évaluation

## 11.1 Qualité des données

- tests du schéma ;
- tests de cohérence ;
- couverture des relations ;
- reproductibilité des métriques.

## 11.2 Narratifs

Créer un échantillon annoté manuellement.

Mesures :

- précision ;
- rappel ;
- F1 micro et macro ;
- exactitude multi-label ;
- stabilité des clusters ;
- cohérence humaine des labels.

Il faut mesurer l'accord entre deux annotateurs sur un sous-échantillon.

## 11.3 Timeline

- précision de détection des événements connus ;
- taux de nouveautés dans les éléments sélectionnés ;
- redondance du résumé ;
- exactitude temporelle ;
- présence des preuves.

## 11.4 Coordination

Il n'existe probablement pas de vérité terrain dans le corpus.

Évaluation possible :

- inspection manuelle des principaux clusters ;
- tests synthétiques avec comportements injectés ;
- sensibilité aux seuils ;
- comparaison à un baseline aléatoire ;
- taux de faux positifs apparents.

## 11.5 Agents

Jeu de 20 à 30 questions de test couvrant :

- statistiques ;
- narratifs ;
- acteurs ;
- propagation ;
- coordination ;
- stratégie ;
- questions impossibles.

Critères :

- correction factuelle ;
- appel du bon outil ;
- fidélité aux preuves ;
- respect du périmètre ;
- qualité des limites ;
- absence d'accusation non étayée ;
- temps de réponse.

## 11.6 Auditeur

Créer volontairement des réponses contenant :

- un mauvais chiffre ;
- une URL absente ;
- une causalité abusive ;
- une accusation de bots non prouvée ;
- une recommandation sans diagnostic.

Mesurer la capacité de l'Auditeur à les identifier.

## 12. Sécurité et éthique

### Risques

- accusation erronée de coordination ;
- profilage politique ;
- exposition de comptes ordinaires ;
- interprétation abusive du genre ;
- confusion entre viralité et représentativité ;
- génération d'une réponse qui aggrave la crise ;
- hallucination de chiffres ou de citations.

### Garde-fous

- ne pas utiliser `Gender` dans les conclusions ;
- pseudonymiser les petits comptes dans certaines vues ;
- citer publiquement seulement les comptes déjà publics et structurants ;
- ne jamais qualifier automatiquement un compte de bot ;
- ne jamais conclure à une intention ;
- imposer une validation humaine ;
- journaliser les requêtes et sorties ;
- limiter les extraits aux éléments nécessaires ;
- préciser que le corpus n'est pas nécessairement exhaustif.

## 13. Scalabilité

### Prototype

```text
Excel → pandas/Polars → Parquet/DuckDB
      → NetworkX
      → embeddings locaux/API
      → FastAPI
      → LangGraph ou n8n
      → Streamlit
```

### Version industrialisée

```text
API/flux sociaux
      → Kafka/Redpanda
      → traitements stream/batch
      → ClickHouse/PostgreSQL
      → graphe dynamique
      → index vectoriel
      → registre de modèles
      → services analytiques
      → orchestrateur d'agents
      → dashboard et alertes
```

Les interfaces des outils restent identiques. Seule leur implémentation interne évolue.

## 14. Concepts de l'état de l'art retenus

| Source | Concept retenu | Adaptation au projet |
|---|---|---|
| CooRTweet | Co-retweets et réseaux de coordination | Graphe comptes–sources |
| Coordinated Info Ops | Projection bipartite, backbone et communautés | Détection multi-signal |
| Survey coordinated behavior | Coordination ≠ inauthenticité | Prudence des conclusions |
| Uncovering Latent Arguments | Embeddings, clusters, exemples centraux, résumé LLM | Découverte des narratifs |
| SemEval Narrative Classification | Taxonomie hiérarchique et multi-label | Classification des récits CNC |
| Irapuarani | Petit modèle puis LLM sur les cas complexes | Réduction du coût |
| DiNaM | Extraction et regroupement de narratifs | Nommage et consolidation |
| CrisisLTLSum | Sélection de nouveautés et timeline | Résumé des phases |
| LLM-TLS | Mise à jour incrémentale | Veille réutilisable |
| DISARM | Formalisation des incidents et contre-mesures | Structure de l'Agent Stratège |
| MARO | Spécialisation et validation entre agents | Séparation Analyste/Stratège/Auditeur |

## 15. Technologies proposées

### Essentielles

- Python 3.11+ ;
- pandas ou Polars ;
- DuckDB ;
- scikit-learn ;
- Sentence Transformers ;
- NetworkX ;
- Plotly ;
- FastAPI ;
- Pydantic ;
- Streamlit ;
- pytest.

### Optionnelles

- UMAP ;
- HDBSCAN ;
- FAISS ;
- LangGraph ;
- n8n ;
- MLflow ;
- `ruptures` ;
- Leidenalg ou Louvain.

### Modèle de langage

Le système doit rester indépendant du fournisseur.

Le LLM doit prendre en charge :

- sorties JSON structurées ;
- function calling ;
- français ;
- contexte suffisamment long ;
- faible température ;
- traçabilité des prompts.

## 16. Structure de projet possible

```text
DATATHON_2k26/
├── data/
│   ├── raw/
│   ├── processed/
│   └── artifacts/
├── src/
│   ├── ingestion/
│   ├── quality/
│   ├── analytics/
│   │   ├── timeline.py
│   │   ├── actors.py
│   │   ├── propagation.py
│   │   ├── narratives.py
│   │   ├── semantics.py
│   │   └── coordination.py
│   ├── search/
│   ├── tools/
│   ├── agents/
│   │   ├── orchestrator.py
│   │   ├── analyst.py
│   │   ├── strategist.py
│   │   └── auditor.py
│   ├── schemas/
│   └── api/
├── app/
│   └── streamlit_app.py
├── tests/
├── notebooks/
├── prompts/
├── reports/
└── README.md
```

## 17. Plan de réalisation en trois jours

## Jour 1 — Comprendre et construire le socle

### Matin

- ingestion ;
- nettoyage ;
- contrôles qualité ;
- tables analytiques ;
- timeline ;
- premiers acteurs ;
- top sources.

### Après-midi

- graphes de propagation ;
- première taxonomie des narratifs ;
- embeddings sur les textes distincts ;
- premiers clusters ;
- slides avec chiffres clés.

### Livrable

- pipeline reproductible ;
- timeline annotée ;
- 2 ou 3 chiffres clés ;
- premières familles narratives ;
- schéma d'architecture.

## Jour 2 — Construire les outils et les agents

### Matin

- classification narrative ;
- outils de recherche ;
- propagation ;
- signaux de coordination ;
- API FastAPI.

### Après-midi

- Agent Analyste ;
- Agent Stratège ;
- Agent Auditeur ;
- orchestrateur ;
- tests sur un échantillon.

### Livrable

- agents capables de produire des sorties structurées ;
- outils testés ;
- exemples de questions ;
- méthodologie et limites.

## Jour 3 — Intégrer, évaluer et démontrer

### Matin

- interface Streamlit ;
- orchestration conditionnelle ;
- tests de bout en bout ;
- correction des hallucinations ;
- préparation du scénario de démonstration.

### Démonstration

Trois questions suffisent :

1. « Pourquoi le volume explose-t-il le 26 mars ? »
2. « Quels narratifs ont permis à la crise de dépasser le cas Ultia ? »
3. « Quelles réponses le CNC aurait-il pu envisager, et quels en étaient les risques ? »

La troisième question active les trois agents et matérialise l'orchestration.

## 18. Priorités et périmètre minimal

### Must have

- timeline fiable ;
- top sources et acteurs ;
- narratifs ;
- recherche de preuves ;
- Agent Analyste ;
- Agent Stratège ;
- Agent Auditeur ;
- orchestration conditionnelle ;
- interface de démonstration.

### Should have

- graphe de propagation ;
- comparaison temporelle des narratifs ;
- score de coordination exploratoire ;
- exports JSON ou rapport.

### Could have

- classification supervisée ;
- détection de toxicité ;
- graphe interactif complet ;
- recherche hybride ;
- génération automatique de slides.

### À éviter pendant le datathon

- infrastructure temps réel ;
- fine-tuning lourd ;
- graphe distribué ;
- dix agents ;
- détection automatique de bots ;
- publication automatique ;
- interface trop sophistiquée avant d'avoir des analyses fiables.

## 19. Positionnement pour le jury

### Formulation synthétique

> Notre solution sépare trois responsabilités : observer, décider et contrôler. L'Agent Analyste utilise des outils Python vérifiables pour comprendre les acteurs, les narratifs, la propagation et les signaux de coordination. L'Agent Stratège transforme ce diagnostic en options de réponse. L'Agent Auditeur vérifie les preuves, la neutralité et les risques avant présentation à un humain. L'orchestration est conditionnelle : seuls les agents nécessaires sont mobilisés.

### Différenciation

La valeur du projet ne repose pas seulement sur un chatbot :

- calculs reproductibles ;
- preuves consultables ;
- narratifs mesurés dans le temps ;
- propagation reconstruite ;
- prudence sur la coordination ;
- stratégies comparées ;
- audit systématique ;
- architecture réutilisable sur d'autres crises.

## 20. Références

### GitHub

- CooRTweet : https://github.com/nicolarighetti/CooRTweet
- Coordinated behavior framework : https://github.com/srntrd/framework-to-identify-online-coordinated-behavior
- SocialED : https://github.com/RingBDStack/SocialED
- CrisisTimelines : https://github.com/CrisisLTLSum/CrisisTimelines
- LLM-TLS : https://github.com/nusnlp/LLM-TLS
- Narrlangen : https://github.com/fau-klue/narrlangen-semeval2025
- Irapuarani : https://github.com/MeLLL-UFF/irapuarani
- DiNaM : https://github.com/wsosnowski/DiNaM
- DISARM : https://github.com/DISARMFoundation/DISARMframeworks

### Papiers

- Coordinated behavior survey : https://arxiv.org/abs/2408.01257
- Coordinated Info Ops : https://arxiv.org/abs/2309.12729
- Coordinated behavior and spreading : https://arxiv.org/abs/2503.15720
- Uncovering Latent Arguments : https://aclanthology.org/2025.findings-naacl.413/
- SemEval 2025 Task 10 : https://aclanthology.org/2025.semeval-1.331/
- DiNaM : https://aclanthology.org/2025.emnlp-main.1537/
- CrisisLTLSum : https://aclanthology.org/2022.findings-emnlp.400/
- LLM-TLS : https://aclanthology.org/2024.acl-long.390/
- Temporal Reasoning for Timeline Summarisation : https://aclanthology.org/2025.acl-long.1362/
- MARO : https://aclanthology.org/2025.emnlp-main.291/

## 21. Décision finale

L'architecture cible du datathon est :

```text
Pipeline Python déterministe
        +
Embeddings, clustering et classification multi-label
        +
Outils spécialisés et typés
        +
Agent Analyste
        +
Agent Stratège
        +
Agent Auditeur
        +
Orchestration conditionnelle
        +
Validation humaine
```

Cette architecture respecte le brief tout en restant techniquement défendable. Elle évite deux écueils :

- une simple application analytique sans véritable orchestration ;
- un système multi-agent spectaculaire mais peu fiable.

Elle offre enfin une trajectoire claire : démonstrateur sur le corpus actuel, puis plateforme de veille réutilisable sur d'autres crises informationnelles.
