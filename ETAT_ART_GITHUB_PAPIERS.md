# État de l'art — crise virale, narratifs, coordination et agents IA

Recherche effectuée le 24 juin 2026.

## Conclusion rapide

Il n'existe pas, parmi les projets examinés, de solution open source mature couvrant directement toute la chaîne :

`corpus X → timeline → propagation → narratifs → coordination → stratégie de réponse`.

Les projets sérieux sont spécialisés. L'architecture la plus crédible pour le datathon consiste donc à assembler quatre familles de travaux :

1. analyse de propagation et de coordination ;
2. détection d'événements et construction de timeline ;
3. découverte et classification de narratifs ;
4. synthèse et aide à la décision par LLM, sous contrôle humain.

## 1. Projets GitHub les plus utiles

### 1.1 CooRTweet — détection de coordination

- Dépôt : https://github.com/nicolarighetti/CooRTweet
- Technologie : R
- Publication associée : *CooRTweet: A Generalized R Software for Coordinated Network Detection* (2025)
- Maturité : élevée pour un projet académique ; paquet CRAN, tests, documentation et environ 260 commits observés.

Fonctions :

- création de réseaux de coordination ;
- détection de co-retweets, co-hashtags ou partages similaires ;
- prise en charge de données X/Twitter ou d'autres plateformes après formatage ;
- production de réseaux d'utilisateurs coordonnés.

Adéquation au corpus :

- `Author` ou `X Author ID` fournit les comptes ;
- `X Repost of` fournit les objets co-retweetés ;
- `Hashtags`, `Expanded URLs` et `Date` fournissent d'autres signaux.

Verdict : **meilleure référence immédiatement applicable pour l'axe coordination**. Son principal inconvénient est l'utilisation de R alors que le reste du projet sera probablement en Python.

### 1.2 Framework to identify online coordinated behavior

- Dépôt : https://github.com/srntrd/framework-to-identify-online-coordinated-behavior
- Technologie : Python
- Maturité : prototype de recherche ; 11 commits et pas de publication clairement liée dans le README.

Pipeline :

- réseau de similarité entre utilisateurs ;
- similarité de retweets comme proxy de coordination ;
- extraction du backbone ;
- détection de communautés Louvain ;
- statistiques et visualisations des communautés les plus coordonnées.

Verdict : **très proche de la structure du fichier `data.xlsx` et facile à adapter**, mais moins mature et moins documenté que CooRTweet. Il vaut mieux réutiliser ses idées et certaines fonctions que le considérer comme une dépendance centrale.

### 1.3 SocialED — détection d'événements sociaux

- Dépôt : https://github.com/RingBDStack/SocialED
- Technologie : Python, PyTorch, DGL, NetworkX
- Installation : paquet `SocialED`
- Contenu : 19 algorithmes et 15 datasets.

Fonctions :

- détection d'événements émergents ;
- construction de graphes ;
- méthodes classiques et profondes ;
- jeux de données CrisisNLP, HumAID et autres benchmarks.

Verdict : **bonne boîte à outils de recherche**, mais probablement trop lourde pour trois jours si l'objectif est seulement d'identifier les deux pics déjà visibles. Elle est plus utile comme inspiration scientifique ou pour tester un détecteur d'événements que comme cœur du prototype.

### 1.4 CrisisLTLSum / CrisisTimelines — extraction et résumé de timeline

- Dépôt : https://github.com/CrisisLTLSum/CrisisTimelines
- Papier : https://aclanthology.org/2022.findings-emnlp.400/
- Technologie : Python, BERT, BART
- Licence : MIT

Le projet contient :

- un benchmark de 1 000 timelines de crise ;
- du code et des modèles préentraînés ;
- une tâche de sélection des publications apportant une nouvelle information ;
- une tâche de résumé chronologique.

Verdict : **excellente référence pour concevoir l'agent qui résume un pic**, mais le code de 2022 utilise des versions anciennes de PyTorch et Transformers. Il faut reprendre la méthode, pas nécessairement exécuter le dépôt tel quel.

### 1.5 LLM-TLS — résumé incrémental de timeline par LLM

- Dépôt : https://github.com/nusnlp/LLM-TLS
- Papier : https://aclanthology.org/2024.acl-long.390/

Le projet modernise la timeline summarization :

- sélection incrémentale des événements importants ;
- résumé d'une timeline au fil de l'arrivée de nouvelles données ;
- utilisation de LLM pour réduire l'effort d'annotation.

Verdict : **plus proche du démonstrateur attendu que CrisisLTLSum**. L'idée d'un état de crise mis à jour à chaque nouvelle fenêtre temporelle est directement réutilisable.

### 1.6 Narrlangen — classification de narratifs

- Dépôt : https://github.com/fau-klue/narrlangen-semeval2025
- Papier : https://aclanthology.org/2025.semeval-1.291/
- Tâche : SemEval 2025 Task 10.

Approches disponibles :

- bag-of-words ;
- prompting de LLM ;
- similarité de phrases en zero-shot ;
- SetFit ;
- fine-tuning d'encodeurs ;
- classification hiérarchique.

Verdict : **très utile pour comparer plusieurs niveaux de complexité**. Il montre qu'un système simple avec embeddings ou SetFit peut concurrencer un pipeline LLM plus coûteux.

Limite : la tâche porte sur des articles de presse multilingues, pas sur des tweets français très courts. La taxonomie et les modèles doivent être adaptés.

### 1.7 Irapuarani — approche hybride SLM + LLM

- Dépôt : https://github.com/MeLLL-UFF/irapuarani
- Papier : https://aclanthology.org/2025.semeval-1.7/
- Licence : MIT

Trois stratégies sont comparées :

1. petit modèle multilingue ;
2. traduction puis petit modèle monolingue ;
3. petit modèle pour filtrer le domaine, puis LLM pour affecter les labels hiérarchiques.

Verdict : **la troisième stratégie est particulièrement pertinente pour le datathon** : le modèle peu coûteux filtre et préclasse, puis le LLM ne traite que les cas complexes.

### 1.8 DiNaM — extraction de narratifs par LLM

- Dépôt : https://github.com/wsosnowski/DiNaM
- Papier : https://aclanthology.org/2025.emnlp-main.1537/
- Technologie : Python, LLM et clustering.

Le système :

- filtre des contenus ;
- extrait des éléments narratifs ;
- regroupe les formulations similaires ;
- produit des narratifs structurés.

Verdict : **référence forte pour la découverte automatique de narratifs**, mais son entrée est constituée d'articles de fact-checking et son but concerne la désinformation. Le cas CNC contient surtout des interprétations concurrentes de faits réels. Il faut donc retirer la présupposition « contenu faux » et conserver le pipeline extraction → embedding → clustering → nommage.

### 1.9 Topic Intelligence Service — BERTopic temporel avec analyste humain

- Dépôt : https://github.com/krishnagajera45/Topic-Intelligence-Service
- Technologie : BERTopic, FastAPI, Streamlit, Prefect et MLflow.

Fonctions :

- ingestion de lots temporels ;
- détection de naissance, disparition et dérive de thèmes ;
- comparaison BERTopic, LDA et NMF ;
- fusion ou renommage humain des thèmes ;
- versionnage et rollback.

Verdict : **architecture opérationnelle très proche d'un outil de veille**, mais projet non spécifiquement scientifique et probablement surdimensionné pour trois jours. Les notions de dérive, fenêtre temporelle et validation humaine sont à reprendre.

### 1.10 Hoaxy — visualisation historique de diffusion

- Dépôt : https://github.com/osome-iu/hoaxy-backend
- Technologie : Python
- Licence : GPL-3.0
- Statut : archivé et non maintenu depuis novembre 2022.

Hoaxy suivait la diffusion de claims et de fact-checks sur Twitter.

Verdict : **bonne référence conceptuelle pour les visualisations de propagation**, mais mauvais choix comme fondation technique moderne.

### 1.11 DISARM — formalisation des incidents informationnels

- Dépôt : https://github.com/DISARMFoundation/DISARMframeworks
- Licence : CC-BY-SA-4.0

DISARM transpose l'esprit de MITRE ATT&CK aux opérations informationnelles :

- tactiques et techniques ;
- description structurée des incidents ;
- contre-mesures « Blue Team » ;
- formats interopérables.

Verdict : **utile pour structurer les sorties de l'agent stratège**, mais pas pour calculer la propagation ou les narratifs. Le cas CNC n'étant pas nécessairement une opération de désinformation, la qualification doit rester prudente.

## 2. Papiers scientifiques particulièrement pertinents

### 2.1 Coordination

#### Detection and Characterization of Coordinated Online Behavior: A Survey

- Papier : https://arxiv.org/abs/2408.01257

Apport :

- synthèse des définitions académiques et industrielles ;
- taxonomie des signaux de coordination ;
- distinction entre coordination authentique et coordination malveillante ;
- discussion des limites et faux positifs.

Conclusion importante : **coordination ne signifie pas automatiquement inauthenticité ou manipulation**.

#### Coordinated Info Ops: A Framework for Detection and Analysis

- Papier : https://arxiv.org/abs/2309.12729

Pipeline proposé :

- réseau biparti comptes–informations ;
- projection en réseau de co-partage ;
- extraction d'un backbone statistique ;
- communautés Louvain ;
- variables de contenu, temps et réseau ;
- détection d'anomalies.

Adéquation : très forte avec les colonnes `X Author ID`, `X Repost of`, `Hashtags`, `Expanded URLs`, `Date` et `message_normalizer`.

#### Coordinated Inauthentic Behavior and Information Spreading on Twitter

- Papier : https://arxiv.org/abs/2503.15720

Résultats :

- les comptes coordonnés apparaissent plus près de la racine des cascades ;
- ils diffusent plus rapidement ;
- ils impliquent légèrement plus d'utilisateurs ;
- leur influence doit être étudiée dans la cascade, et pas seulement par leur activité brute.

Conséquence : mesurer pour chaque groupe suspect le délai après la source et sa position dans la propagation.

### 2.2 Narratifs et arguments

#### Uncovering Latent Arguments in Social Media Messaging by Employing LLMs-in-the-Loop

- Papier : https://aclanthology.org/2025.findings-naacl.413/

Méthode :

1. embeddings Sentence-BERT ;
2. clustering K-means ;
3. sélection des messages proches du centroïde ;
4. résumé de chaque sous-cluster par LLM ;
5. génération et fusion des arguments redondants ;
6. rattachement des messages aux arguments.

Verdict : **c'est probablement le papier le plus directement transposable au corpus CNC**, car il traite de messages sociaux et d'arguments latents sans exiger que chaque message soit faux.

#### SemEval 2025 Task 10 — Multilingual Narrative Classification

- Papier de présentation : https://aclanthology.org/2025.semeval-1.331/
- Dépôts associés : Narrlangen et Irapuarani.

Apports :

- classification multi-label ;
- taxonomie hiérarchique narratif / sous-narratif ;
- explication du narratif dominant ;
- comparaison entre modèles classiques, encodeurs et LLM.

Conséquence : construire une taxonomie CNC à deux niveaux et autoriser plusieurs labels par message.

#### DiNaM: Disinformation Narrative Mining with Large Language Models

- Papier : https://aclanthology.org/2025.emnlp-main.1537/
- Code : https://github.com/wsosnowski/DiNaM

Apport : pipeline complet pour passer de contenus individuels à des narratifs regroupés.

Limite : conçu autour de contenus fact-checkés. Il faut l'adapter à une crise de cadrage où les faits initiaux sont réels.

#### EU DisinfoTest

- Papier : https://aclanthology.org/2024.findings-emnlp.862/

Apports :

- benchmark de détection de narratifs ;
- plusieurs formulations rhétoriques d'un même narratif ;
- processus humain + IA ;
- revue systématique de toutes les sorties par des experts.

Conséquence : ne pas évaluer un classifieur uniquement sur des formulations littérales. Tester paraphrases, ironie et formulations émotionnelles.

### 2.3 Timeline et résumé

#### CrisisLTLSum

- Papier : https://aclanthology.org/2022.findings-emnlp.400/
- Code : https://github.com/CrisisLTLSum/CrisisTimelines

Apport :

- sélection des messages qui apportent une nouvelle information ;
- construction de timelines ;
- résumé abstractive ;
- benchmark avec résumés humains.

Le papier observe un écart important entre modèles et humains. Le résumé final doit donc conserver les liens vers les preuves.

#### Incremental Timeline Summarization Leveraging LLMs

- Papier : https://aclanthology.org/2024.acl-long.390/
- Code : https://github.com/nusnlp/LLM-TLS

Apport : mise à jour incrémentale d'une timeline sans tout résumer à nouveau.

Application : un agent de veille peut comparer la dernière fenêtre aux états précédents et ne signaler que les nouveautés.

#### Temporal Reasoning for Timeline Summarisation in Social Media

- Papier : https://aclanthology.org/2025.acl-long.1362/

Apport : montre que le raisonnement temporel du LLM est une difficulté propre, qui doit être explicitement travaillé.

Conséquence : ordonner et calculer les événements en Python avant de fournir les données au LLM.

### 2.4 Agents IA

#### MARO — Multi-Agent Framework for Cross-Domain Misinformation Detection

- Papier : https://aclanthology.org/2025.emnlp-main.291/

Architecture :

- plusieurs agents experts ;
- agent de questionnement/réflexion ;
- optimisation des règles de décision ;
- validation entre domaines.

Intérêt : démontre qu'un système multi-agent peut être utile lorsqu'il existe de vraies perspectives spécialisées et une procédure d'évaluation.

Limite pour le datathon : il traite la détection de désinformation, alors que le brief indique explicitement que les faits de départ sont vrais. Son architecture peut être citée, mais son objectif ne doit pas être copié.

#### Psychology-driven LLM Agents for Explainable Panic Prediction

- Papier : https://aclanthology.org/2025.emnlp-main.865/

Apport : agents explicables pour prévoir des émotions collectives à partir de caractéristiques sociales et psychologiques.

Limite : objectif et données différents ; utile surtout pour justifier une analyse de montée émotionnelle.

#### Design and Evaluation of an Agentic Workflow for Crisis-related Synthetic Tweet Datasets

- Papier : https://arxiv.org/abs/2603.13625

Apport :

- pipeline agentique appliqué à des tweets de crise ;
- génération de données synthétiques adaptées à des scénarios ;
- réponse au manque de données annotées.

Utilisation possible : générer des cas de test paraphrasés pour éprouver le classifieur, sans mélanger les données synthétiques avec l'analyse réelle.

## 3. Ce qu'il faut réellement reprendre

### Architecture recommandée

```text
data.xlsx
   │
   ├── Pipeline Python déterministe
   │     ├── nettoyage et déduplication
   │     ├── volumes et pics
   │     ├── cascades de retweets
   │     └── réseaux comptes–sources
   │
   ├── Module coordination
   │     ├── principes CooRTweet
   │     ├── co-retweet / co-URL / similarité textuelle
   │     ├── synchronie temporelle
   │     └── backbone + communautés
   │
   ├── Module narratifs
   │     ├── embeddings français/multilingues
   │     ├── clustering des textes distincts
   │     ├── résumé des exemples centraux par LLM
   │     └── classification multi-label
   │
   ├── Module timeline
   │     ├── sélection des nouveautés
   │     ├── événements ordonnés en Python
   │     └── résumé sourcé par LLM
   │
   └── Agent analyste
         ├── choisit les outils nécessaires
         ├── assemble les résultats
         ├── cite les publications sources
         └── demande validation humaine
```

### Ce qu'il ne faut pas reprendre

- trois agents qui échangent uniquement du texte sans outils ;
- un agent qui recalcule lui-même les statistiques ;
- une détection automatique de « désinformation » ;
- une accusation de coordination fondée uniquement sur des retweets identiques ;
- une génération automatique de communiqué publiée sans validation ;
- un résumé sans identifiants, URLs ou exemples vérifiables.

## 4. Classement pour le datathon

| Priorité | Projet ou papier | Usage |
|---:|---|---|
| 1 | Uncovering Latent Arguments | Découverte des narratifs |
| 2 | CooRTweet | Signaux de coordination |
| 3 | Coordinated Info Ops Framework | Réseau, backbone et anomalies |
| 4 | LLM-TLS | Résumé incrémental d'une crise |
| 5 | CrisisLTLSum | Timeline et évaluation |
| 6 | Narrlangen / Irapuarani | Classification multi-label |
| 7 | DiNaM | Clustering et nommage des narratifs |
| 8 | DISARM | Structuration des recommandations |
| 9 | SocialED | Détection d'événements avancée |
| 10 | MARO | Référence multi-agent, pas cœur du système |

## 5. Décision technique proposée

Pour une démonstration en trois jours :

1. adapter les principes de CooRTweet directement en Python ;
2. dédupliquer les retweets avant l'analyse sémantique ;
3. utiliser des embeddings puis HDBSCAN ou K-means pour les récits ;
4. faire nommer les clusters par un LLM à partir d'exemples centraux ;
5. entraîner ou configurer un classifieur multi-label sur une petite annotation humaine ;
6. produire une timeline avec calculs Python et résumé LLM sourcé ;
7. exposer ces outils à un seul agent analyste ;
8. garder la proposition de réponse comme étape supervisée.

Cette solution est plus proche de l'état de l'art observé qu'une architecture entièrement multi-agent.
