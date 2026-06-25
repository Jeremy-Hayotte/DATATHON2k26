# Catalogue des outils des agents

## Datathon CNC × Ultia — Implémentation Python et orchestration n8n

## 1. Architecture fonctionnelle retenue

```text
Question utilisateur
        │
        ▼
Orchestrateur n8n
        │
        ▼
Agent Analyste
        │ diagnostic sourcé
        ▼
Agent Stratège
        │ stratégie validée
        ▼
Validation humaine
        │
        ▼
Agent Rédacteur
        │ projet de contenu
        ▼
Validation humaine finale
```

Les rôles sont :

- **Agent Analyste** : mesure et explique la crise ;
- **Agent Stratège** : transforme le diagnostic en options de réponse ;
- **Agent Rédacteur** : rédige les contenus correspondant à la stratégie validée.

Les calculs sont effectués par des fonctions Python exposées par une API FastAPI. Dans n8n, chaque outil peut être représenté par un sous-workflow contenant principalement :

```text
Call n8n Workflow Tool
        ↓
Validation des paramètres
        ↓
HTTP Request vers FastAPI
        ↓
Normalisation du JSON
        ↓
Retour à l'agent
```

## 2. Trois catégories de composants

### A. Traitements préparatoires

Ils sont exécutés avant les questions utilisateurs. Ils préparent les données, les graphes, les embeddings et les classifications.

Ils ne doivent pas être directement proposés au LLM comme outils.

### B. Outils appelables

Ils répondent à une question analytique précise et retournent un JSON compact. Ils sont exposés aux agents dans n8n.

### C. Garde-fous d'orchestration

Ils gèrent le routage, les validations, les erreurs, la traçabilité et les autorisations humaines.

## 3. Traitements préparatoires indispensables

## 3.1 `prepare_dataset`

### Fonction

Charger les fichiers Excel et créer un dataset propre.

### Traitements

- conversion de `Date` en datetime ;
- recodage des valeurs vides de `Engagement Type` en `ORIGINAL` ;
- extraction des identifiants natifs depuis les URLs ;
- normalisation des auteurs ;
- création des variables heure, jour et semaine ;
- nettoyage des listes de hashtags, mentions et URLs ;
- conservation de `Full Text` comme texte de référence ;
- création d'un texte normalisé pour l'analyse.

### Sortie

- `posts.parquet`
- table DuckDB `posts`

### Priorité

**MVP obligatoire**

## 3.2 `validate_dataset`

### Fonction

Contrôler la qualité des données.

### Contrôles

- colonnes attendues ;
- identifiants et URLs uniques ;
- dates invalides ;
- valeurs manquantes ;
- cohérence des retweets et réponses ;
- valeurs négatives ;
- métriques extrêmes ;
- changements de pseudonyme pour un même identifiant.

### Sortie

```json
{
  "status": "PASS_WITH_WARNINGS",
  "row_count": 35396,
  "errors": [],
  "warnings": [],
  "missing_rates": {}
}
```

### Priorité

**MVP obligatoire**

## 3.3 `build_derived_tables`

### Fonction

Construire les tables analytiques :

- `authors` ;
- `unique_texts` ;
- `source_posts` ;
- `post_relations` ;
- `hourly_metrics` ;
- `daily_metrics`.

### Priorité

**MVP obligatoire**

## 3.4 `compute_text_embeddings`

### Fonction

Calculer les embeddings des textes distincts.

### Utilisation

- clustering ;
- recherche sémantique ;
- détection de textes similaires ;
- classification des narratifs.

### Priorité

**MVP recommandé**

## 3.5 `build_narrative_taxonomy`

### Fonction

Initialiser et stocker la taxonomie validée :

- partialité politique ;
- copinage et conflits d'intérêts ;
- argent public et subventions ;
- réponse institutionnelle ;
- défense et contre-discours ;
- harcèlement et violence.

### Sortie

Table `narratives`.

### Priorité

**MVP obligatoire**

## 3.6 `classify_all_posts`

### Fonction

Classer les textes distincts dans un ou plusieurs narratifs, puis rattacher les retweets au texte source.

### Sortie

Table `post_narratives` :

```text
post_id
narrative_id
confidence
method
model_version
```

### Priorité

**MVP recommandé**

## 3.7 `build_propagation_graphs`

### Fonction

Préparer :

- graphe auteur → auteur ;
- graphe auteur → publication source ;
- graphe des cascades ;
- communautés de propagation.

### Priorité

**MVP recommandé**

## 3.8 `compute_coordination_features`

### Fonction

Pré-calculer :

- co-retweets ;
- co-URLs ;
- similarités textuelles ;
- synchronies temporelles ;
- séquences de relais.

### Priorité

**Avancé**, sauf version simplifiée pour la démonstration.

---

# 4. Outils de l'Agent Analyste

L'Agent Analyste doit pouvoir couvrir la chronologie, les acteurs, les narratifs, la sémantique, la propagation et les signaux de coordination.

## 4.1 Outils de cadrage et de recherche

### `get_corpus_overview`

#### Question traitée

> Que contient le corpus ?

#### Entrées

```json
{
  "start": null,
  "end": null
}
```

#### Sorties

- période couverte ;
- publications ;
- textes distincts ;
- auteurs distincts ;
- part des types de publication ;
- taux de données manquantes importants ;
- limites principales.

#### Priorité

**MVP obligatoire**

---

### `search_posts`

#### Question traitée

> Quelles publications correspondent à cette recherche ?

#### Entrées

```json
{
  "query": "argent public",
  "start": null,
  "end": null,
  "authors": [],
  "post_types": [],
  "narrative_ids": [],
  "search_mode": "hybrid",
  "limit": 10
}
```

#### Modes

- lexical ;
- sémantique ;
- hybride.

#### Sorties

- identifiant ;
- date ;
- auteur ;
- type ;
- extrait ;
- URL ;
- score de pertinence ;
- narratifs associés.

#### Priorité

**MVP obligatoire**, au moins en recherche lexicale.

---

### `get_post_details`

#### Question traitée

> Donne-moi le contexte et les métriques de cette publication.

#### Entrée

`post_id` ou `url`.

#### Sorties

- texte complet ;
- auteur ;
- date ;
- métriques ;
- publication source ;
- réponse parent ;
- narratifs ;
- cascade associée ;
- limites.

#### Priorité

**MVP obligatoire**

---

### `get_evidence_pack`

#### Fonction

Retourner un ensemble compact de preuves pour une affirmation.

#### Entrées

- période ;
- narratif éventuel ;
- acteur éventuel ;
- type de preuve ;
- nombre maximum.

#### Sorties

- chiffres ;
- exemples représentatifs ;
- contre-exemples ;
- URLs ;
- unité d'analyse.

#### Priorité

**MVP recommandé**

## 4.2 Outils de chronologie

### `get_volume_timeseries`

#### Question traitée

> Comment le volume évolue-t-il ?

#### Entrées

```json
{
  "start": "2026-03-26T00:00:00",
  "end": "2026-03-27T00:00:00",
  "frequency": "hour",
  "unit": "posts",
  "post_types": [],
  "narrative_ids": []
}
```

#### Unités possibles

- publications ;
- textes distincts ;
- auteurs distincts.

#### Sorties

- série temporelle ;
- total ;
- minimum et maximum ;
- évolution relative ;
- métadonnées.

#### Priorité

**MVP obligatoire**

---

### `detect_peaks`

#### Question traitée

> Quels sont les pics anormaux ?

#### Méthode

- médiane glissante ;
- MAD ou score z robuste ;
- comparaison au bruit de fond ;
- variation entre fenêtres.

#### Sorties

```json
{
  "peaks": [
    {
      "timestamp": "2026-03-26T16:00:00",
      "volume": 751,
      "baseline": 250,
      "anomaly_score": 8.4
    }
  ],
  "method": "robust_zscore",
  "limitations": []
}
```

#### Priorité

**MVP obligatoire**

---

### `get_crisis_phases`

#### Question traitée

> Quelles sont les grandes phases de la crise ?

#### Sorties

- bruit de fond ;
- vague principale ;
- décrue ;
- seconde vague ;
- longue traîne ;
- statistiques par phase.

#### Priorité

**MVP obligatoire**

---

### `compare_time_windows`

#### Question traitée

> Qu'est-ce qui change avant et après cet événement ?

#### Comparaisons

- volume ;
- auteurs ;
- types de publication ;
- narratifs ;
- sentiment et posture ;
- sources ;
- portée potentielle.

#### Priorité

**MVP obligatoire**

---

### `detect_viral_event`

#### Question traitée

> Quel événement a fait changer la crise d'échelle ?

#### Signaux

- anomalie de volume ;
- hausse des auteurs distincts ;
- part des retweets ;
- vitesse des premières cascades ;
- arrivée de comptes influents ;
- apparition ou croissance d'un narratif.

#### Sorties

```json
{
  "peak_period": "...",
  "probable_sources": [],
  "early_amplifiers": [],
  "scale_change_events": [],
  "volume_growth": 0,
  "repost_share": 0,
  "affected_narratives": [],
  "confidence": 0,
  "limitations": []
}
```

#### Priorité

**MVP recommandé**

## 4.3 Outils de propagation

### `get_top_source_posts`

#### Question traitée

> Quelles publications structurent la diffusion ?

#### Classements possibles

- nombre de retweets dans le corpus ;
- engagement ;
- vitesse initiale ;
- auteurs distincts ;
- portée potentielle ;
- communautés touchées.

#### Priorité

**MVP obligatoire**

---

### `find_probable_sources`

#### Question traitée

> Quelles sont les publications sources ou déclencheurs probables ?

#### Important

L'outil ne recherche pas un unique « patient zéro ». Il distingue :

- source initiale ;
- premier accélérateur ;
- pivot institutionnel ;
- amplificateurs de masse.

#### Score indicatif

- précocité ;
- vitesse initiale ;
- taille de cascade ;
- auteurs distincts ;
- communautés atteintes ;
- hausse de volume après publication.

#### Priorité

**MVP obligatoire**

---

### `analyze_cascade`

#### Question traitée

> Comment cette publication s'est-elle diffusée ?

#### Sorties

- source ;
- taille ;
- durée ;
- vitesse initiale ;
- temps vers 10 %, 50 % et 90 % ;
- principaux relais ;
- communautés ;
- distribution temporelle ;
- portée potentielle ;
- limites.

#### Priorité

**MVP recommandé**

---

### `compare_cascades`

#### Question traitée

> Pourquoi une publication a-t-elle mieux circulé qu'une autre ?

#### Priorité

**Avancé**

---

### `track_narrative_propagation`

#### Question traitée

> Comment ce narratif circule-t-il entre acteurs et communautés ?

#### Sorties

- sources ;
- premiers relais ;
- principaux amplificateurs ;
- vitesse ;
- communautés successives ;
- évolution temporelle.

#### Priorité

**MVP recommandé**

---

### `get_propagation_graph`

#### Fonction

Retourner une version compacte ou un fichier de visualisation du graphe.

#### Sorties

- nœuds ;
- arêtes ;
- poids ;
- communautés ;
- métriques centrales ;
- chemin du fichier HTML/JSON.

Le LLM ne doit pas recevoir le graphe complet.

#### Priorité

**MVP visuel recommandé**

## 4.4 Outils d'analyse des acteurs

### `get_top_actors`

#### Question traitée

> Quels comptes sont les plus importants selon ce critère ?

#### Métriques

- activité ;
- abonnés ;
- engagement ;
- portée ;
- retweets reçus ;
- centralité ;
- précocité ;
- diversité des communautés.

#### Priorité

**MVP obligatoire**

---

### `analyze_actor`

#### Question traitée

> Quel rôle ce compte joue-t-il dans la crise ?

#### Sorties

- activité ;
- audience ;
- publications structurantes ;
- narratifs portés ;
- cascades initiées ;
- communautés ;
- rôle probable ;
- preuves.

#### Priorité

**MVP obligatoire**

---

### `classify_actor_role`

#### Rôles

- initiateur ;
- amplificateur intensif ;
- amplificateur de portée ;
- commentateur ;
- pont intercommunautaire ;
- média ;
- institution ;
- cible de la controverse.

#### Nature

Résultat heuristique ou de modèle, jamais vérité absolue.

#### Priorité

**MVP recommandé**

---

### `get_early_amplifiers`

#### Question traitée

> Quels comptes ont accéléré la diffusion au début ?

#### Signaux

- délai après la source ;
- audience ;
- engagement obtenu ;
- croissance observée après le relais ;
- nouvelle communauté atteinte.

#### Priorité

**MVP recommandé**

---

### `get_cross_community_bridges`

#### Question traitée

> Quels comptes font passer le sujet d'une communauté à une autre ?

#### Priorité

**Avancé**

## 4.5 Outils de narratifs

### `discover_narratives`

#### Question traitée

> Quels récits apparaissent dans les textes sans taxonomie préalable ?

#### Méthode

- embeddings ;
- réduction de dimension ;
- clustering ;
- extraction de termes caractéristiques ;
- sélection des exemples centraux.

#### Sorties

- clusters ;
- taille brute et dédupliquée ;
- termes ;
- exemples ;
- proposition de nom ;
- cohérence du cluster.

#### Priorité

**MVP recommandé**, principalement pendant la phase exploratoire.

---

### `classify_narratives`

#### Question traitée

> À quels narratifs appartiennent ces messages ?

#### Sorties

- labels multi-label ;
- scores ;
- méthode ;
- version du modèle ;
- cas incertains.

#### Priorité

**MVP obligatoire**

---

### `get_narrative_distribution`

#### Question traitée

> Quels sont les narratifs dominants sur cette période ?

#### Entrées

- période ;
- unité d'analyse ;
- types de publication ;
- auteurs ou communautés.

#### Sorties

- volume ;
- part ;
- textes distincts ;
- auteurs distincts ;
- exemples ;
- niveau de confiance.

#### Priorité

**MVP obligatoire**

---

### `get_narrative_examples`

#### Question traitée

> Donne-moi des exemples représentatifs de ce narratif.

#### Types d'exemples

- centraux ;
- fortement engagés ;
- précoces ;
- contre-exemples ;
- cas incertains.

#### Priorité

**MVP obligatoire**

---

### `track_narrative`

#### Question traitée

> Comment ce narratif évolue-t-il ?

#### Sorties

- série temporelle ;
- croissance ;
- auteurs ;
- sources ;
- sentiment et posture ;
- phases de vie.

#### Priorité

**MVP obligatoire**

---

### `compare_narratives`

#### Question traitée

> Quels récits gagnent ou perdent du terrain entre deux périodes ?

#### Priorité

**MVP obligatoire**

---

### `detect_emerging_narratives`

#### Question traitée

> Un nouveau récit apparaît-il ?

#### Signaux

- croissance forte ;
- nouveaux termes ;
- faible présence dans la période précédente ;
- nouveaux acteurs ;
- nouveau cluster sémantique.

#### Priorité

**Avancé**, ou version simple fondée sur la croissance.

---

### `get_recurring_phrases`

#### Question traitée

> Quelles formulations reviennent le plus ?

#### Méthodes

- n-grammes ;
- TF-IDF ;
- filtrage des retweets ;
- comparaison brute/dédupliquée ;
- regroupement de variantes proches.

#### Sorties

- expression ;
- fréquence brute ;
- fréquence sur textes distincts ;
- auteurs distincts ;
- narratifs ;
- exemples.

#### Priorité

**MVP obligatoire**, car explicitement prévu par le groupe.

## 4.6 Outils sémantiques

### `get_sentiment_distribution`

#### Question traitée

> Quel est le sentiment observé ?

#### Entrées

- période ;
- narratif ;
- cible ;
- unité d'analyse ;
- type de publication.

#### Important

L'outil doit afficher le sentiment fourni dans la base comme un indicateur imparfait.

#### Priorité

**MVP obligatoire**

---

### `analyze_stance`

#### Question traitée

> Le message soutient-il ou critique-t-il une cible ?

#### Cibles

- CNC ;
- Ultia ;
- détracteurs ;
- bénéficiaires ;
- système de subventions.

#### Postures

- soutien ;
- opposition ;
- neutre ;
- ambigu ;
- ironique.

#### Priorité

**MVP recommandé**

---

### `analyze_toxicity`

#### Question traitée

> Le ton devient-il agressif ou menaçant ?

#### Niveaux

- factuel ;
- critique ;
- agressif ;
- insultant ;
- menaçant.

#### Priorité

**MVP recommandé**, surtout pour la stratégie de protection.

---

### `get_semantic_evolution`

#### Question traitée

> Comment le ton, les cibles et le vocabulaire changent-ils ?

#### Priorité

**Avancé**

## 4.7 Outils de coordination

### `detect_coordination_signals`

#### Question traitée

> Existe-t-il des comportements similaires ou synchronisés ?

#### Signaux

- co-retweets ;
- co-URLs ;
- textes identiques hors retweets ;
- synchronie ;
- séquences similaires ;
- persistance.

#### Sorties

- clusters potentiels ;
- scores par signal ;
- comptes ;
- contenus communs ;
- fenêtres temporelles ;
- limitations.

#### Formulation obligatoire

L'outil retourne des **signaux de coordination potentielle**, jamais une conclusion de manipulation.

#### Priorité

**MVP simplifié recommandé**

---

### `analyze_coordination_cluster`

#### Question traitée

> Pourquoi ce groupe a-t-il été signalé ?

#### Sorties

- taille ;
- signaux déclenchés ;
- contenus partagés ;
- délais ;
- séquences ;
- activité normale comparée ;
- communautés ;
- preuves.

#### Priorité

**MVP recommandé si la détection est implémentée**

---

### `get_coordination_evidence`

#### Fonction

Retourner les exemples nécessaires à l'examen humain :

- comptes ;
- timestamps ;
- URLs ;
- textes ;
- actions communes ;
- métriques.

#### Priorité

**MVP recommandé**

---

### `compare_cluster_to_baseline`

#### Question traitée

> Le comportement de ce groupe est-il réellement atypique ?

#### Priorité

**Avancé**

---

# 5. Outils de l'Agent Stratège

Le Stratège ne doit pas recalculer les statistiques. Il reçoit le diagnostic de l'Analyste et utilise des outils d'aide à la décision.

## 5.1 `get_response_playbook`

### Fonction

Récupérer les options de réponse autorisées en fonction :

- du type de crise ;
- du narratif ;
- de la vitesse ;
- du risque ;
- du niveau de preuve ;
- du public.

### Options

- surveillance ;
- silence ;
- clarification factuelle ;
- FAQ ;
- chronologie ;
- communiqué ;
- réponse ciblée ;
- communication interne ;
- soutien et modération.

### Priorité

**MVP obligatoire**

---

## 5.2 `assess_crisis_risk`

### Question traitée

> Quel est le niveau de risque opérationnel ?

### Dimensions

- vélocité ;
- portée potentielle ;
- persistance ;
- nombre d'auteurs ;
- franchissement communautaire ;
- présence médiatique ou politique ;
- agressivité et menaces ;
- exposition juridique ;
- solidité factuelle du narratif ;
- risque réputationnel.

### Sortie

```json
{
  "overall_level": "HIGH",
  "dimensions": {
    "velocity": "HIGH",
    "reach": "MEDIUM",
    "persistence": "HIGH",
    "safety": "LOW"
  },
  "drivers": [],
  "uncertainties": []
}
```

### Priorité

**MVP obligatoire**

---

## 5.3 `map_narrative_to_response`

### Fonction

Associer un narratif à des objectifs de réponse possibles.

### Exemple

```text
Narratif : manque de transparence
Objectif : rendre vérifiables les procédures
Formats : FAQ, méthodologie, chiffres sourcés
Risque : relancer des accusations secondaires
```

### Priorité

**MVP obligatoire**

---

## 5.4 `evaluate_response_option`

### Question traitée

> Quels sont les bénéfices et risques de cette option ?

### Évaluation

- pertinence ;
- faisabilité ;
- délai ;
- risque d'amplification ;
- risque de contradiction ;
- besoin de preuves ;
- public touché ;
- métriques de suivi.

### Priorité

**MVP obligatoire**

---

## 5.5 `compare_response_options`

### Fonction

Comparer plusieurs réponses dans une matrice.

### Sortie

| Option | Bénéfice | Risque | Délai | Preuves requises |
|---|---|---|---|---|

### Priorité

**MVP obligatoire**

---

## 5.6 `get_validated_facts`

### Fonction

Récupérer uniquement les faits validés issus du diagnostic.

### Utilité

Empêcher le Stratège de construire une recommandation à partir d'une interprétation incertaine.

### Priorité

**MVP obligatoire**

---

## 5.7 `get_counter_evidence`

### Fonction

Rechercher les éléments susceptibles de contredire ou nuancer la stratégie.

### Exemples

- contre-narratifs ;
- publics défavorables à la réponse ;
- faits manquants ;
- évolution montrant que la crise décroît déjà.

### Priorité

**MVP recommandé**

---

## 5.8 `simulate_amplification_risk`

### Fonction

Estimer qualitativement le risque qu'une réponse :

- réactive un narratif ;
- introduise une nouvelle information sensible ;
- cite inutilement un compte viral ;
- attire une nouvelle audience.

### Important

Il s'agit d'une grille heuristique, pas d'une prédiction causale fiable.

### Priorité

**Avancé**

---

## 5.9 `define_monitoring_plan`

### Fonction

Définir les indicateurs à suivre après une action :

- volume ;
- sentiment ciblé ;
- part d'un narratif ;
- nouveaux relais ;
- engagement sur la réponse ;
- menaces ;
- reprises médiatiques.

### Priorité

**MVP recommandé**

---

# 6. Outils de l'Agent Rédacteur

Le Rédacteur intervient uniquement après validation humaine de la stratégie.

## 6.1 `get_approved_strategy`

### Fonction

Récupérer la stratégie explicitement approuvée :

- objectif ;
- public ;
- message clé ;
- canal ;
- ton ;
- points obligatoires ;
- éléments interdits.

### Priorité

**MVP obligatoire**

---

## 6.2 `get_validated_fact_sheet`

### Fonction

Récupérer les seuls faits et chiffres autorisés pour la rédaction.

### Sorties

- formulation factuelle ;
- source ;
- date ;
- niveau de validation ;
- éventuelles restrictions.

### Priorité

**MVP obligatoire**

---

## 6.3 `get_editorial_guidelines`

### Fonction

Récupérer la charte rédactionnelle :

- ton institutionnel ;
- vocabulaire ;
- mots à éviter ;
- niveau de technicité ;
- politique de citation ;
- règles de neutralité.

### Priorité

**MVP obligatoire**

---

## 6.4 `get_channel_constraints`

### Fonction

Retourner les contraintes du format demandé.

### Canaux

- publication X ;
- thread X ;
- communiqué ;
- FAQ ;
- note interne ;
- éléments de langage ;
- questions-réponses.

### Contraintes

- longueur ;
- structure ;
- nombre de messages ;
- présence de liens ;
- appel à l'action ;
- niveau de détail.

### Priorité

**MVP obligatoire**

---

## 6.5 `generate_draft`

### Fonction

Générer un projet à partir de :

- stratégie approuvée ;
- faits validés ;
- charte ;
- canal.

### Sorties

- brouillon ;
- faits utilisés ;
- éléments non utilisés ;
- avertissements.

### Priorité

**MVP obligatoire**

---

## 6.6 `adapt_draft_to_channel`

### Fonction

Décliner un même message en :

- communiqué ;
- publication X ;
- FAQ ;
- note interne.

### Priorité

**MVP recommandé**

---

## 6.7 `check_claims_against_facts`

### Fonction

Vérifier phrase par phrase :

- quelles affirmations sont factuelles ;
- si elles existent dans la fiche validée ;
- si les chiffres correspondent ;
- si une formulation dépasse la preuve.

### Sortie

```json
{
  "status": "FAIL",
  "supported_claims": [],
  "unsupported_claims": [],
  "required_corrections": []
}
```

### Priorité

**MVP obligatoire**

---

## 6.8 `check_tone_and_risk`

### Fonction

Contrôler :

- neutralité ;
- agressivité ;
- personnalisation excessive ;
- risque juridique ;
- risque d'amplification ;
- reprise inutile d'une formule virale ;
- cohérence avec la stratégie.

### Priorité

**MVP obligatoire**

---

## 6.9 `check_platform_compliance`

### Fonction

Vérifier :

- longueur ;
- format ;
- liens ;
- hashtags ;
- découpage du thread ;
- caractères spéciaux.

### Priorité

**MVP recommandé**

---

## 6.10 `produce_final_draft_package`

### Fonction

Préparer pour validation :

- contenu final ;
- canal ;
- stratégie associée ;
- faits utilisés ;
- sources internes ;
- avertissements ;
- version ;
- statut `AWAITING_HUMAN_APPROVAL`.

### Priorité

**MVP obligatoire**

---

# 7. Outils de l'orchestrateur n8n

## 7.1 `classify_user_intent`

### Intentions

- analyse générale ;
- chronologie ;
- acteurs ;
- narratifs ;
- propagation ;
- coordination ;
- stratégie ;
- rédaction ;
- hors périmètre.

### Priorité

**MVP obligatoire**

## 7.2 `extract_scope`

### Fonction

Extraire :

- période ;
- unité d'analyse ;
- narratif ;
- auteur ;
- publication ;
- canal ;
- niveau de détail.

### Priorité

**MVP obligatoire**

## 7.3 `route_workflow`

### Routage

```text
Analyse → Analyste
Stratégie → Analyste → Stratège
Rédaction → Analyste → Stratège → validation → Rédacteur
Coordination → Analyste → avertissement méthodologique
```

### Priorité

**MVP obligatoire**

## 7.4 `request_human_approval`

### Points d'approbation

- validation de la stratégie ;
- validation du projet de contenu ;
- toute action externe éventuelle.

### Implémentation n8n

Human-in-the-loop pour les appels d'outils ou workflow d'attente et approbation.

### Priorité

**MVP obligatoire**

## 7.5 `log_analysis_run`

### Fonction

Journaliser :

- question ;
- agent ;
- outils ;
- paramètres ;
- résultats ;
- modèles ;
- durée ;
- erreurs ;
- validation humaine.

### Priorité

**MVP recommandé**

## 7.6 `handle_workflow_error`

### Fonction

Workflow n8n déclenché par `Error Trigger` :

- capture de l'erreur ;
- identification du workflow ;
- journalisation ;
- notification ;
- réponse utilisateur maîtrisée.

### Priorité

**MVP obligatoire**

## 7.7 `format_final_response`

### Fonction

Assembler :

- réponse directe ;
- chiffres ;
- interprétation ;
- preuves ;
- limites ;
- statut de validation.

### Priorité

**MVP obligatoire**

---

# 8. Répartition n8n conseillée

## Workflow 00 — Préparation

- lancement manuel ;
- appel de l'API `/prepare` ;
- validation ;
- création des artefacts ;
- confirmation.

## Workflow 01 — Orchestrateur

- Chat Trigger ou Webhook ;
- extraction de la demande ;
- classification ;
- Switch ;
- appel des agents ;
- réponse finale.

## Workflow 10 — Agent Analyste

Outils connectés :

- `get_corpus_overview` ;
- `search_posts` ;
- `get_post_details` ;
- `get_volume_timeseries` ;
- `detect_peaks` ;
- `get_crisis_phases` ;
- `compare_time_windows` ;
- `detect_viral_event` ;
- `get_top_source_posts` ;
- `find_probable_sources` ;
- `analyze_cascade` ;
- `get_top_actors` ;
- `analyze_actor` ;
- `get_narrative_distribution` ;
- `get_narrative_examples` ;
- `track_narrative` ;
- `compare_narratives` ;
- `get_recurring_phrases` ;
- `get_sentiment_distribution` ;
- `analyze_stance` ;
- `analyze_toxicity` ;
- `detect_coordination_signals` ;
- `get_coordination_evidence`.

## Workflow 20 — Agent Stratège

Outils connectés :

- `get_validated_facts` ;
- `assess_crisis_risk` ;
- `get_response_playbook` ;
- `map_narrative_to_response` ;
- `evaluate_response_option` ;
- `compare_response_options` ;
- `get_counter_evidence` ;
- `define_monitoring_plan`.

## Workflow 30 — Validation stratégique

- affichage du diagnostic ;
- affichage des options ;
- approbation ou refus ;
- commentaire humain ;
- stockage de la décision.

## Workflow 40 — Agent Rédacteur

Outils connectés :

- `get_approved_strategy` ;
- `get_validated_fact_sheet` ;
- `get_editorial_guidelines` ;
- `get_channel_constraints` ;
- `generate_draft` ;
- `adapt_draft_to_channel` ;
- `check_claims_against_facts` ;
- `check_tone_and_risk` ;
- `check_platform_compliance` ;
- `produce_final_draft_package`.

## Workflow 50 — Validation finale

- affichage du contenu ;
- sources et faits utilisés ;
- avertissements ;
- approbation ou demande de correction ;
- aucun outil de publication automatique pour le MVP.

## Workflow 90 — Gestion des erreurs

- Error Trigger ;
- journalisation ;
- notification ;
- message contrôlé.

---

# 9. Liste MVP réduite

La liste complète ne doit pas être entièrement développée avant la démonstration. Le MVP devrait contenir les outils suivants.

## Analyste — 15 outils

1. `get_corpus_overview`
2. `search_posts`
3. `get_post_details`
4. `get_volume_timeseries`
5. `detect_peaks`
6. `get_crisis_phases`
7. `compare_time_windows`
8. `get_top_source_posts`
9. `find_probable_sources`
10. `get_top_actors`
11. `analyze_actor`
12. `get_narrative_distribution`
13. `track_narrative`
14. `get_recurring_phrases`
15. `get_sentiment_distribution`

Si le temps le permet :

16. `analyze_cascade`
17. `detect_coordination_signals`
18. `get_coordination_evidence`
19. `analyze_stance`
20. `analyze_toxicity`

## Stratège — 6 outils

1. `get_validated_facts`
2. `assess_crisis_risk`
3. `get_response_playbook`
4. `map_narrative_to_response`
5. `evaluate_response_option`
6. `compare_response_options`

## Rédacteur — 7 outils

1. `get_approved_strategy`
2. `get_validated_fact_sheet`
3. `get_editorial_guidelines`
4. `get_channel_constraints`
5. `generate_draft`
6. `check_claims_against_facts`
7. `check_tone_and_risk`

## Orchestration — 6 outils ou fonctions

1. `classify_user_intent`
2. `extract_scope`
3. `route_workflow`
4. `request_human_approval`
5. `handle_workflow_error`
6. `format_final_response`

---

# 10. Priorité d'implémentation

## Étape 1 — Données

1. `prepare_dataset`
2. `validate_dataset`
3. `build_derived_tables`

## Étape 2 — Socle analytique

4. `get_corpus_overview`
5. `get_volume_timeseries`
6. `detect_peaks`
7. `get_crisis_phases`
8. `get_top_source_posts`
9. `find_probable_sources`
10. `get_top_actors`

## Étape 3 — Narratifs

11. `compute_text_embeddings`
12. `build_narrative_taxonomy`
13. `classify_all_posts`
14. `get_narrative_distribution`
15. `track_narrative`
16. `get_recurring_phrases`

## Étape 4 — Investigation

17. `search_posts`
18. `get_post_details`
19. `compare_time_windows`
20. `analyze_actor`
21. `analyze_cascade`

## Étape 5 — Coordination et sémantique avancée

22. `analyze_stance`
23. `analyze_toxicity`
24. `detect_coordination_signals`
25. `get_coordination_evidence`

## Étape 6 — Agents

26. Agent Analyste n8n
27. Agent Stratège n8n
28. validation humaine
29. Agent Rédacteur n8n
30. validation finale

---

# 11. Règles de conception des outils

Chaque outil doit :

- répondre à une seule question principale ;
- avoir un nom non ambigu ;
- utiliser des paramètres typés ;
- retourner du JSON ;
- préciser la période ;
- préciser l'unité d'analyse ;
- limiter les preuves à 5–20 éléments ;
- distinguer résultats calculés et résultats de modèle ;
- indiquer la méthode ;
- indiquer les limites ;
- ne jamais retourner le dataset complet ;
- être testable sans agent ;
- être journalisé.

Structure commune recommandée :

```json
{
  "status": "success",
  "scope": {
    "start": null,
    "end": null,
    "unit": "posts"
  },
  "result": {},
  "evidence": [],
  "method": {
    "name": "",
    "version": ""
  },
  "limitations": [],
  "generated_at": ""
}
```

## 12. Décision

Le développement ne doit pas commencer par les prompts des agents. L'ordre correct est :

```text
Données propres
    ↓
Fonctions Python testées
    ↓
API FastAPI
    ↓
Sous-workflows outils n8n
    ↓
Agents
    ↓
Orchestration et validations humaines
```

La priorité absolue est de disposer d'un petit nombre d'outils fiables couvrant la chronologie, les publications sources, les acteurs et les narratifs. Les outils avancés de coordination peuvent ensuite enrichir le diagnostic, sans devenir un obstacle à la démonstration.
