# Datathon CNC × Ultia — MVP de gestion de crise

Application d'analyse d'une crise virale sur X :

- outils Python déterministes ;
- stockage DuckDB/Parquet ;
- classification narrative avec Gemini ;
- agents Analyste, Stratège et Rédacteur ;
- orchestration n8n ;
- interface Streamlit ;
- validations humaines avant toute rédaction finale.

## Démarrage rapide

1. Copier la configuration :

```powershell
Copy-Item .env.example .env
```

2. Ajouter `GEMINI_API_KEY` dans `.env`.

3. Lancer les services :

```powershell
docker compose up --build
```

4. Ouvrir :

- Streamlit : http://localhost:8501
- FastAPI : http://localhost:8000/docs
- n8n : http://localhost:5678

5. Préparer les données depuis Streamlit ou :

```powershell
docker compose exec api python -m app.pipeline prepare
```

6. Classifier les narratifs avec le pipeline hybride recommandé :

```powershell
docker compose exec api python -m app.pipeline classify-hybrid-narratives --size 300 --resume
```

Ce pipeline :

1. calcule localement les embeddings E5 ;
2. sélectionne 300 textes représentatifs, dont les textes à fort impact et des représentants de la diversité sémantique ;
3. préannote ces textes avec Gemini par lots de 15, soit environ 20 requêtes ;
4. entraîne un classifieur multi-label local par régression logistique ;
5. classifie localement les autres textes ;
6. marque les prédictions peu confiantes comme `uncertain`.

Les étapes peuvent aussi être exécutées séparément :

```powershell
docker compose exec api python -m app.pipeline embeddings
docker compose exec api python -m app.pipeline preannotate-narratives --size 300 --resume
docker compose exec api python -m app.pipeline train-local-narratives
docker compose exec api python -m app.pipeline classify-local-narratives --resume
```

Un fichier de contrôle humain est produit dans
`data/artifacts/narrative_preannotations_review.csv`. Après correction de la
colonne `labels` avec des identifiants séparés par `;`, il peut être réimporté :

```powershell
docker compose exec api python -m app.pipeline import-reviewed-narratives `
  --path data/artifacts/narrative_preannotations_review.csv
docker compose exec api python -m app.pipeline train-local-narratives --require-reviewed
```

La classification Gemini intégrale reste disponible explicitement, mais n'est
plus le mode par défaut :

```powershell
docker compose exec api python -m app.pipeline classify-narratives --resume
```

Toutes les étapes sont mises en cache et reprennent les éléments `pending` ou
`failed`.

### Deuxième vague d'active learning

Pour enrichir le modèle avec 300 textes parmi les prédictions incertaines :

```powershell
docker compose exec api python -m app.pipeline active-learn-narratives --size 300 --resume
```

La sélection combine l'incertitude du modèle, la rareté des narratifs, l'impact
du texte et la diversité des embeddings. La commande ajoute les nouvelles
préannotations aux précédentes, réentraîne le modèle local puis reclassifie tout
le corpus. Elle ne remplace pas la première vague.

En cas de quota Gemini ou de crédits épuisés, la vague est conservée et la
commande s'arrête proprement. Après réactivation du quota, relancer exactement
la même commande reprend les textes restants. Pour créer volontairement une
troisième vague après la deuxième, ajouter `--new-wave`.

Exploration facultative par clustering :

```powershell
docker compose exec api python -m app.pipeline cluster-narratives
```

## Utilisation sans Gemini

Les outils statistiques, la propagation, les acteurs, les n-grammes, le sentiment et la coordination fonctionnent sans clé.

Sans `GEMINI_API_KEY` :

- l'Analyste retourne les résultats structurés sans synthèse générative ;
- la classification narrative Gemini n'est pas lancée ;
- le Stratège et le Rédacteur ne peuvent pas générer leurs sorties.

## Workflows n8n

Les exports sont dans `n8n/workflows/`.

Après le premier lancement :

1. ouvrir n8n ;
2. importer les huit fichiers JSON ;
3. activer les workflows webhook nécessaires ;
4. configurer le workflow `90_error_handler` comme Error Workflow ;
5. utiliser `01_main_orchestrator` comme entrée principale.

Les workflows orchestrent les agents via l'API FastAPI. Gemini est encapsulé côté API afin de centraliser :

- la validation Pydantic ;
- les retries ;
- le cache ;
- la limitation de débit ;
- la protection des données ;
- la journalisation.

L'Agent Analyste choisit désormais lui-même les outils à appeler via le
function calling Gemini. Les calculs et recherches restent exécutés par
FastAPI/DuckDB dans une liste fermée d'outils. Une question sur l'absence ou la
présence d'un terme doit passer par `count_term_mentions`; aucune absence ne
peut être conclue à partir de quelques exemples seulement.

Le workflow `02_complete_crisis_journey` présente tout le parcours sur un seul
canvas n8n. Il utilise trois webhooks, car chaque validation humaine démarre une
nouvelle exécution :

```text
POST /webhook/complete-crisis-flow/start
POST /webhook/complete-crisis-flow/approve-strategy
POST /webhook/complete-crisis-flow/approve-draft
```

Le parcours est : dossier → Analyste → Stratège → validation humaine →
Rédacteur → validation finale. Aucune publication automatique n'est réalisée.

## API principale

### Outils

```text
POST /tools/get_corpus_overview
POST /tools/get_volume_timeseries
POST /tools/detect_peaks
POST /tools/get_crisis_phases
POST /tools/compare_time_windows
POST /tools/get_top_source_posts
POST /tools/find_probable_sources
POST /tools/analyze_cascade
POST /tools/detect_viral_event
POST /tools/get_top_actors
POST /tools/analyze_actor
POST /tools/get_early_amplifiers
POST /tools/get_recurring_phrases
POST /tools/get_sentiment_distribution
POST /tools/detect_coordination_signals
POST /tools/get_coordination_evidence
POST /tools/get_narrative_distribution
POST /tools/get_narrative_examples
POST /tools/track_narrative
POST /tools/compare_narratives
```

### Agents et dossiers

```text
POST /cases
GET  /cases/{case_id}
POST /agents/analyze
POST /agents/strategize
POST /cases/{case_id}/approve-strategy
POST /agents/write
POST /cases/{case_id}/approve-draft
```

Le Rédacteur refuse de fonctionner tant que la stratégie n'est pas approuvée.

## Données et confidentialité

La classification envoie uniquement :

- un identifiant interne de texte ;
- le texte nécessaire à la classification.

Elle n'envoie pas :

- l'identifiant de l'auteur ;
- l'audience ;
- la localisation ;
- le genre supposé ;
- les métriques ;
- l'URL complète.

Le free tier Gemini implique néanmoins un traitement externe soumis aux conditions de Google. Vérifiez ces conditions et le quota du projet avant le traitement intégral.

## Tests

```powershell
docker compose run --rm api pytest -q
```

Les tests vérifient notamment :

- 35 396 publications ;
- environ 6 282 textes distincts ;
- 85,8 % de retweets ;
- outils FastAPI principaux ;
- prudence des conclusions de coordination ;
- bornage du score de risque.

## Limites

- le corpus n'est pas nécessairement exhaustif ;
- les métriques `Reach` et `Impressions` contiennent beaucoup de zéros ;
- le sentiment source n'est pas documenté ;
- un retweet n'indique pas nécessairement une adhésion ;
- la coordination détectée reste un signal exploratoire ;
- aucune publication externe n'est automatique.
