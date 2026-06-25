# Synthèse — Choix de l'architecture des agents

## 1. Architecture retenue

La solution repose sur :

- des **outils Python déterministes** pour analyser le corpus ;
- trois **agents spécialisés** ;
- un **orchestrateur conditionnel** ;
- une **validation humaine** avant toute réponse opérationnelle.

```text
Question utilisateur
        │
        ▼
  Orchestrateur
        │
        ├──► Agent Analyste
        │       │
        │       ▼
        │   Outils Python
        │   ├─ chronologie et pics
        │   ├─ acteurs
        │   ├─ narratifs
        │   ├─ propagation
        │   └─ coordination
        │
        ├──► Agent Stratège
        │
        └──► Agent Auditeur
                │
                ▼
        Validation humaine
```

Principe central :

> Les outils calculent, l'Analyste observe, le Stratège propose, l'Auditeur contrôle et l'humain décide.

## 2. Responsabilité des agents

### Agent Analyste — « Que se passe-t-il ? »

Il interroge les outils Python pour :

- détecter les pics et phases de la crise ;
- identifier les acteurs et publications structurantes ;
- suivre les narratifs ;
- reconstruire la propagation ;
- rechercher des signaux de coordination.

Il produit un diagnostic sourcé comprenant :

- faits calculés ;
- résultats de modèles ;
- interprétations ;
- publications servant de preuves ;
- limites de l'analyse.

### Agent Stratège — « Que peut faire le CNC ? »

Il transforme le diagnostic validé en plusieurs options :

- ne pas répondre ou continuer la veille ;
- clarifier certains faits ;
- publier une FAQ ou une chronologie ;
- répondre à un narratif précis ;
- adapter le canal et le moment de communication.

Pour chaque option, il précise :

- objectif et public ;
- avantages ;
- risques d'amplification ;
- conditions de mise en œuvre ;
- indicateurs à surveiller.

Il ne publie jamais automatiquement.

### Agent Auditeur — « Est-ce défendable ? »

Il contrôle :

- l'exactitude des chiffres ;
- la présence des sources ;
- la distinction entre fait, modèle et interprétation ;
- les conclusions abusives ;
- la neutralité ;
- les risques des recommandations.

Il vérifie notamment qu'un signal de coordination n'est pas présenté comme une preuve de manipulation ou d'automatisation.

## 3. Rôle de l'orchestrateur

L'orchestrateur comprend la demande et n'appelle que les agents nécessaires.

| Question | Parcours |
|---|---|
| « Quel est le pic principal ? » | Analyste |
| « Quels narratifs dominent ? » | Analyste |
| « Existe-t-il une coordination ? » | Analyste → Auditeur |
| « Comment le CNC pourrait-il répondre ? » | Analyste → Stratège → Auditeur |
| « Prépare une note de crise » | Analyste → Stratège → Auditeur |

Cette orchestration conditionnelle réduit les coûts, la latence et la propagation d'erreurs.

## 4. Pourquoi ne pas confier l'analyse directement aux agents ?

Les statistiques, graphes et classements doivent être calculés en Python, car ces traitements doivent être :

- exacts ;
- reproductibles ;
- rapides ;
- testables ;
- traçables.

Les agents ne reçoivent pas directement les 35 396 publications. Ils appellent des outils comme :

```python
detect_peaks()
get_top_actors()
find_top_source_posts()
compare_periods()
discover_narratives()
track_narrative()
analyze_cascade()
detect_coordination()
search_posts()
```

Les outils retournent des résultats structurés et des publications servant de preuves.

## 5. Traitement des narratifs

Les narratifs sont construits en trois étapes :

1. **Embeddings et clustering** pour découvrir les familles de discours ;
2. **validation humaine** pour définir une taxonomie neutre ;
3. **classification multi-label** pour mesurer chaque narratif dans le temps.

Un message peut appartenir à plusieurs narratifs, par exemple :

- partialité politique ;
- copinage ;
- argent public ;
- défense d'Ultia ;
- cyberharcèlement.

Le LLM aide à nommer, résumer et interpréter les groupes. Il ne remplace pas la validation humaine.

## 6. Pourquoi trois agents ?

Un seul agent outillé serait techniquement suffisant pour l'analyse, mais le brief demande 2 ou 3 agents orchestrés.

Les trois agents retenus ne sont pas artificiels : ils séparent des responsabilités incompatibles.

| Agent | Responsabilité |
|---|---|
| Analyste | Établir le diagnostic |
| Stratège | Proposer des actions |
| Auditeur | Rechercher les erreurs et risques |

Cette séparation évite qu'un même agent :

- produise une hypothèse ;
- la transforme immédiatement en stratégie ;
- puis valide lui-même son propre raisonnement.

## 7. Technologies proposées

### Analyse

- Python ;
- pandas ou Polars ;
- DuckDB ;
- scikit-learn ;
- NetworkX ;
- Sentence Transformers ;
- UMAP/HDBSCAN si nécessaire.

### Agents et orchestration

- FastAPI et Pydantic pour exposer les outils ;
- LangGraph pour une orchestration codée et testable ;
- ou n8n si une démonstration visuelle est prioritaire.

### Interface

- Streamlit ;
- Plotly ;
- espace conversationnel accompagné de graphiques et de preuves.

## 8. Périmètre réaliste en trois jours

### Indispensable

- préparation et déduplication des données ;
- timeline et détection des pics ;
- principaux acteurs et messages sources ;
- premiers narratifs ;
- outils Python réutilisables ;
- trois agents avec sorties structurées ;
- orchestration conditionnelle ;
- démonstration sur quelques questions clés.

### Optionnel

- graphe interactif avancé ;
- classification supervisée complète ;
- détection sophistiquée de coordination ;
- recherche vectorielle avancée ;
- fonctionnement en temps réel.

## 9. Scénario de démonstration

La démonstration peut utiliser trois questions :

1. **« Pourquoi la crise explose-t-elle le 26 mars ? »**  
   L'Analyste utilise la timeline, les sources et les acteurs.

2. **« Quels récits ont permis à la crise de dépasser le cas Ultia ? »**  
   L'Analyste compare les narratifs dans le temps.

3. **« Comment le CNC aurait-il pu répondre ? »**  
   L'Analyste établit le diagnostic, le Stratège propose plusieurs options et l'Auditeur vérifie les conclusions et les risques.

## 10. Décision

L'architecture retenue est :

```text
Outils Python fiables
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

Elle respecte les attentes du datathon tout en évitant un système multi-agent purement démonstratif. Elle est réalisable en trois jours et pourra ensuite être réutilisée sur d'autres crises informationnelles.
