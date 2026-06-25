# Analyse de cadrage — Datathon CNC × Ultia

## 1. Résumé exécutif

Le datathon porte sur la gestion d'une crise virale sur X impliquant le Centre national du cinéma (CNC) et la streameuse Ultia en mars-avril 2026.

L'objectif n'est pas de déterminer quel camp a raison, ni de traiter le corpus comme un simple problème de désinformation. Les faits déclencheurs sont présentés comme vérifiables. Le travail attendu consiste à comprendre la transformation de ces faits en récits concurrents, puis leur amplification sur X :

- qui a lancé et amplifié la séquence ;
- quels récits ont circulé ;
- comment et à quelle vitesse ils se sont propagés ;
- si certains comportements suggèrent une coordination ;
- comment le ton et le vocabulaire ont évolué.

Cette analyse doit ensuite alimenter la conception de **2 ou 3 agents IA spécialisés**, orchestrés dans un pipeline et démontrés sur le corpus.

Le corpus contient **35 396 publications**, émises par environ **10 432 comptes distincts**, entre le **19 mars 2026 à 23:13** et le **1er mai 2026 à 21:43**.

Sa caractéristique principale est la prépondérance de l'amplification :

- 85,80 % de retweets ;
- 10,24 % de réponses ;
- 2,07 % de citations ;
- 1,90 % de publications originales.

Les 35 396 lignes ne correspondent qu'à **6 282 textes distincts** : 82,25 % des lignes répètent donc un contenu déjà présent. Il faudra systématiquement distinguer :

1. le nombre de publications, qui mesure l'amplification ;
2. le nombre de textes ou messages sources distincts, qui mesure la diversité du discours ;
3. le nombre d'auteurs distincts, qui mesure la largeur de la mobilisation.

## 2. Lecture détaillée du brief

### 2.1 Scénario

Le CNC finance notamment le cinéma et la création destinée aux plateformes sociales. Ultia, nouvellement nommée dans une commission d'aide, tient en direct des propos présentés comme contraires à l'obligation de neutralité : elle évoque le rejet de projets d'extrême droite et le soutien possible à des proches.

La séquence décrite dans le brief suit quatre temps :

1. **Étincelle** : diffusion des extraits du live.
2. **Réaction institutionnelle** : communiqué du CNC et fin immédiate des fonctions d'Ultia.
3. **Emballement** : opposition de camps, citations en cascade, reprises médiatiques et accusations de cyberharcèlement.
4. **Capitulation institutionnelle** : suspension du fonds d'aide de 3 millions d'euros sous la pression et face aux menaces.

### 2.2 Positionnement méthodologique imposé

Le brief distingue trois niveaux :

- **le fait** : propos en live, communiqué du CNC, décisions datées ;
- **le narratif** : interprétation des faits par les différents camps ;
- **la dynamique** : acteurs, relais, vitesse, volume et mécanismes d'amplification.

Le cœur de l'étude est le troisième niveau. Le ton attendu est neutre : **décrire avant de juger**.

Une bonne restitution devra donc séparer clairement :

- les éléments observables dans les données ;
- les interprétations ou récits exprimés par les auteurs ;
- les hypothèses analytiques, notamment en matière de coordination.

### 2.3 Les cinq axes proposés

#### Acteurs

Identifier les comptes qui lancent, structurent ou relaient la crise :

- institution ;
- créateurs et influenceurs ;
- personnalités politiques ;
- médias ;
- comptes militants ;
- comptes ordinaires ou anonymes ;
- comptes potentiellement suspects.

#### Narratifs

Détecter les récits concurrents et leurs variantes :

- partialité politique ;
- copinage ou conflit d'intérêts ;
- mauvaise utilisation de l'argent public ;
- censure politique ;
- défense d'Ultia ;
- cyberharcèlement ;
- critique plus générale des subventions du CNC.

#### Propagation

Reconstruire :

- les messages sources ;
- les premiers relais ;
- les pics de volume ;
- la vitesse de diffusion ;
- la persistance et les résurgences.

#### Coordination

Rechercher sans surinterpréter :

- les copier-coller ;
- les synchronies temporelles ;
- les groupes de comptes relayant les mêmes sources ;
- les volumes anormaux par compte ;
- les réseaux très denses de mentions ou de retweets.

Ces signaux permettent de formuler des hypothèses. Ils ne prouvent pas, à eux seuls, une orchestration.

#### Sémantique

Étudier :

- le sentiment ;
- l'agressivité ;
- les champs lexicaux ;
- les changements de vocabulaire ;
- le passage du cas Ultia à une critique générale du CNC.

### 2.4 Livrables attendus

#### Jour 1

- lecture et compréhension du corpus ;
- timeline ;
- premiers chiffres ;
- grille des cinq axes ;
- premières idées d'agents.

Livrable : slides avec timeline et 2 ou 3 chiffres clés.

#### Jour 2

- analyse descriptive finalisée ;
- visualisations ;
- conception de 2 ou 3 agents ;
- tests sur un échantillon ;
- documentation de l'architecture, des limites et de la scalabilité.

#### Jour 3

- orchestration des agents ;
- test de bout en bout ;
- démonstration ;
- restitution et pitch.

Le fil directeur imposé est : **analyse → idées → agents → orchestration**.

## 3. Structure des données

### 3.1 Dimensions

- Fichier principal : `data.xlsx`
- Feuille : `Sheet1`
- Observations : 35 396
- Variables : 30
- Dictionnaire : `dictionnaire_bdd.xlsx`, 30 entrées
- Identifiants de publication uniques : 35 396
- URLs de publication uniques : 35 396

### 3.2 Variables temporelles et identifiants

- `Date` : horodatage complet, actuellement stocké comme texte.
- `postDate` : date sans heure.
- `postID` : identifiant interne séquentiel de la ligne, et non identifiant natif du tweet.
- `Url` : URL unique de la publication.
- `X Author ID` : identifiant du compte.

`Date` devra être convertie en véritable type datetime. L'identifiant natif de la publication peut être extrait de `Url`.

### 3.3 Contenu et sémantique

- `Full Text` : texte complet.
- `message_normalizer` : version normalisée pour l'analyse textuelle.
- `Sentiment` : positif, neutre ou négatif.
- `Language` : toujours `fr`.
- `Hashtags` : hashtags détectés.
- `Expanded URLs` : liens inclus dans la publication.
- `Mentioned Authors` : comptes mentionnés.

`message_normalizer` est utile pour les regroupements, les mots-clés et les modèles NLP, mais `Full Text` doit rester la source de référence pour les citations et l'interprétation.

### 3.4 Relations entre publications

- `Engagement Type` : `RETWEET`, `REPLY`, `QUOTE` ou vide.
- `X Repost of` : URL de la publication retweetée.
- `X Reply to` : URL de la publication à laquelle le message répond.

Ces trois variables sont centrales pour reconstruire le réseau de propagation.

Les valeurs vides de `Engagement Type` correspondent aux publications originales. Cette absence doit être recodée explicitement en `ORIGINAL`.

### 3.5 Mesures de performance

- `Likes`
- `Comments`
- `Shares`
- `Impressions`
- `Reach`

Ces mesures sont très asymétriques et comportent beaucoup de zéros :

| Variable | Part de zéros | Maximum |
|---|---:|---:|
| Likes | 92,99 % | 19 503 |
| Comments | 94,26 % | 1 768 |
| Shares | 97,70 % | 2 678 |
| Impressions | 93,27 % | 7 841 879 |
| Reach | 60,12 % | 2 855 797 |

La moyenne serait trompeuse. Il faut privilégier les médianes, quantiles, distributions logarithmiques et classements.

`Reach` est très fortement corrélé au nombre d'abonnés du compte. Cette métrique semble donc être au moins partiellement estimée à partir de l'audience potentielle, et ne doit pas être interprétée comme une mesure pure d'exposition réelle.

### 3.6 Caractéristiques des auteurs

- `Author`
- `X Followers`
- `X Following`
- `X Posts`
- `X Verified`
- `Gender`
- `Country`
- `City`
- `City Code`

Limites :

- `Gender` est supposé et vaut `unknown` dans 62,22 % des cas ; il est peu pertinent pour la mission.
- `City` et `City Code` manquent dans 50,58 % des cas et reposent sur du déclaratif.
- `Country`, `Language` et `Domain` sont constants dans le corpus et n'apportent aucun pouvoir discriminant.
- la certification X ne garantit ni l'authenticité, ni la fiabilité, ni l'importance dans la propagation.

## 4. Premiers constats quantitatifs

### 4.1 Chronologie générale

La base couvre 44 jours, mais le volume est extrêmement concentré.

| Phase | Volume | Part du corpus |
|---|---:|---:|
| 19–25 mars, bruit de fond | 189 | 0,53 % |
| 26 mars–1er avril, vague principale | 27 524 | 77,76 % |
| 2–7 avril, décrue | 1 366 | 3,86 % |
| 8–11 avril, seconde vague | 2 956 | 8,35 % |
| 12 avril–1er mai, longue traîne | 3 361 | 9,50 % |

Principaux jours :

| Date | Publications |
|---|---:|
| 27 mars | 7 303 |
| 26 mars | 6 775 |
| 29 mars | 4 932 |
| 28 mars | 3 988 |
| 30 mars | 2 012 |

Le 26 mars, le premier message directement lié à la crise apparaît à **08:25**. Le volume accélère progressivement, puis dépasse 700 publications par heure entre 15 h et 18 h. Le communiqué du CNC est publié à **14:08**, au moment où la séquence change d'échelle.

### 4.2 Nature de la propagation

| Type | Nombre | Part |
|---|---:|---:|
| Retweet | 30 368 | 85,80 % |
| Réponse | 3 623 | 10,24 % |
| Citation | 734 | 2,07 % |
| Original | 671 | 1,90 % |

Le corpus est donc un corpus de **diffusion** bien plus que de production originale.

La concentration est réelle, sans être absolue :

- le premier message source représente 2,15 % des retweets ;
- les 10 premières sources représentent 17,57 % des retweets ;
- les 50 premières sources représentent 49,34 % des retweets ;
- les 100 premières sources représentent 66,57 % des retweets.

La crise est structurée par un nombre limité de contenus pivots, relayés par une population beaucoup plus large.

### 4.3 Messages pivots visibles dans la base

Parmi les publications originales les plus engagées :

- extrait du live diffusé par `TwitchGauchiste`, le 26 mars à 08:25 ;
- réactions et cadrages précoces de `Sardoche_Lol`, `GuilhemCarayon` et plusieurs comptes d'actualité ;
- communiqué de `LeCNC`, le 26 mars à 14:08, publication la plus engagée du corpus ;
- cadrages centrés sur le copinage, la partialité et l'argent public ;
- élargissement rapide vers le fonctionnement général de CNC Talent et les bénéficiaires de subventions ;
- seconde séquence autour de la suspension du fonds, notamment le 8 avril ;
- résurgences ultérieures sur d'autres controverses liées au CNC.

Le tweet du CNC a généré au moins 509 retweets présents dans la base et 90 réponses directes identifiables. Sa portée réelle apparaît surtout dans ses citations, commentaires et reprises indirectes.

### 4.4 Acteurs

Le corpus contient :

- 10 437 noms d'auteurs ;
- 10 432 identifiants d'auteurs ;
- 3 234 lignes provenant de comptes certifiés.

Les auteurs publiant le plus dans le corpus ne sont pas nécessairement ceux ayant le plus d'audience. Beaucoup de gros comptes médiatiques n'apparaissent qu'une seule fois, mais peuvent jouer un rôle de bascule en donnant une portée nationale à la séquence.

Il faudra distinguer au minimum :

- **initiateurs** : publient les contenus sources ;
- **amplificateurs intensifs** : publient souvent ;
- **amplificateurs de portée** : publient peu, mais disposent d'une grande audience ;
- **ponts intercommunautaires** : font passer un récit d'un groupe à un autre ;
- **institution et cibles** : CNC, Ultia et personnes directement impliquées.

### 4.5 Sentiment

| Sentiment | Nombre | Part |
|---|---:|---:|
| Neutre | 23 476 | 66,32 % |
| Négatif | 10 861 | 30,68 % |
| Positif | 1 059 | 2,99 % |

La distribution brute est fortement influencée par les retweets. Sur les textes distincts :

- neutre : 55,83 % ;
- négatif : 40,65 % ;
- positif : 3,52 %.

Les citations sont les messages les plus souvent classés négatifs : 53,7 %, contre 24,3 % pour les publications originales. Cela suggère que le quote tweet joue un rôle important dans l'ajout de jugement, de critique ou de conflictualité.

Le sentiment fourni doit néanmoins être considéré comme une variable indicative :

- le modèle ayant produit le label n'est pas documenté ;
- l'ironie et le sarcasme sont fréquents ;
- un message peut être négatif envers Ultia, envers le CNC, envers ses critiques ou envers plusieurs cibles ;
- le sentiment global ne donne pas la cible de l'opinion.

Une analyse utile devra ajouter au minimum la **cible** et la **posture**.

### 4.6 Narratifs préliminaires

Comptages bruts dans l'ensemble des publications :

| Expression ou thème | Publications |
|---|---:|
| Ultia | 6 896 |
| subvention | 7 516 |
| fonds | 5 844 |
| extrême gauche | 3 690 |
| argent public | 3 288 |
| Twitch | 3 081 |
| extrême droite | 2 844 |
| copinage | 1 592 |
| partialité | 1 261 |
| neutralité | 1 212 |
| harcèlement | 447 |
| suspension | 402 |
| menace | 190 |
| censure | 23 |

Ces chiffres ne sont pas des mesures de personnes partageant une opinion : ils sont fortement amplifiés par les retweets.

Ils indiquent néanmoins que le cadrage dominant du corpus porte davantage sur :

- les subventions ;
- l'argent public ;
- la partialité ;
- le copinage ;
- l'opposition gauche/droite ;

que sur la censure ou le cyberharcèlement.

La faible occurrence littérale de certains mots ne signifie pas que le narratif est absent : il peut être exprimé par synonymes, périphrases, images ou sarcasmes. Une taxonomie sémantique est donc préférable à une simple liste de mots-clés.

### 4.7 Élargissement et dérive du sujet

Seulement 19,48 % des publications citent directement Ultia, alors que 95,54 % mentionnent le CNC.

Le corpus dépasse donc largement l'incident initial. Il documente :

1. la crise Ultia ;
2. son élargissement vers CNC Talent ;
3. la critique générale des subventions culturelles ;
4. des controverses ultérieures rattachées au CNC ;
5. des résurgences opportunistes utilisant la crise comme cadre de référence.

Cette dérive thématique est un résultat analytique important. Elle montre comment une crise centrée sur une personne devient une crise de légitimité institutionnelle.

## 5. Qualité et limites de la base

### 5.1 Valeurs manquantes

| Variable | Valeurs manquantes |
|---|---:|
| Hashtags | 95,72 % |
| X Reply to | 89,80 % |
| City / City Code | 50,58 % |
| Expanded URLs | 20,04 % |
| X Repost of | 14,20 % |
| Mentioned Authors | 3,53 % |
| Engagement Type | 1,90 % |

Pour `X Reply to`, `X Repost of` et `Engagement Type`, une grande partie des absences est structurelle et non problématique.

### 5.2 Cohérence

La structure est globalement propre :

- aucune URL de publication dupliquée ;
- chaque retweet possède une URL source ;
- aucune URL de retweet n'est présente sur un autre type de message ;
- seulement 11 réponses n'ont pas d'URL de message parent ;
- 5 identités nominales de plus que d'identifiants, probablement dues à des changements de pseudo ou variations de nom.

### 5.3 Biais d'échantillonnage

La méthode de collecte n'est pas décrite. Il est donc impossible de savoir :

- quelle requête a servi à constituer le corpus ;
- si tous les tweets correspondants ont été collectés ;
- si des publications supprimées ou des comptes privés sont absents ;
- si les métriques ont été mesurées au même moment ;
- si le corpus est exhaustif ou seulement représentatif.

Il faudra parler du **corpus observé** et non de “tout X”.

### 5.4 Risques d'interprétation

- Un retweet n'implique pas toujours une approbation.
- Une fréquence élevée peut provenir d'un seul texte viral.
- Un compte très actif n'est pas forcément influent.
- Un compte à forte audience n'est pas forcément central dans la propagation.
- Une synchronie ne prouve pas une coordination.
- Un score négatif ne renseigne pas sur la cible de la négativité.
- Les métriques d'engagement et de portée ne semblent pas uniformément disponibles.

## 6. Conséquences pour l'analyse

L'unité d'analyse devra changer selon la question :

| Question | Unité adaptée |
|---|---|
| Combien de fois le récit a-t-il circulé ? | Publication |
| Combien de récits différents existe-t-il ? | Texte distinct ou cluster sémantique |
| Combien de personnes ont participé ? | Auteur distinct |
| Quels messages ont structuré la crise ? | Publication source |
| Comment le contenu s'est-il diffusé ? | Arête de retweet, réponse ou citation |
| Quelle audience potentielle a été touchée ? | Auteur pondéré par audience, avec prudence |

Il faut produire au moins deux versions de plusieurs indicateurs :

- version brute, pondérée par le volume de publications ;
- version dédupliquée, pondérée par les contenus ou auteurs distincts.

## 7. Plan d'analyse recommandé

### Étape 1 — Préparation

- convertir `Date` ;
- recoder les publications originales ;
- extraire les identifiants natifs depuis les URLs ;
- normaliser les auteurs et les URLs ;
- créer les variables heure, jour et phase ;
- distinguer texte original et préfixe de retweet ;
- produire une table des publications sources.

### Étape 2 — Timeline

- volume par heure et par jour ;
- volume par type de publication ;
- auteurs distincts par période ;
- sentiment et agressivité par période ;
- annotation des événements connus.

### Étape 3 — Propagation

- classement des publications sources ;
- courbe cumulée des retweets ;
- temps entre source et premiers relais ;
- durée de vie des principaux messages ;
- réseau auteurs → sources ;
- concentration des relais.

### Étape 4 — Acteurs

- score d'activité ;
- score de portée potentielle ;
- score d'engagement obtenu ;
- centralité dans le réseau ;
- rôle fonctionnel ;
- catégorisation prudente et documentée.

### Étape 5 — Narratifs

- échantillonnage stratifié ;
- taxonomie manuelle initiale ;
- classification multi-label ;
- clustering des textes distincts ;
- évolution des récits dans le temps ;
- comparaison textes sources / retweets / citations / réponses.

### Étape 6 — Coordination

- textes identiques ou quasi identiques hors retweets natifs ;
- rafales de publication ;
- groupes relayant les mêmes sources ;
- comptes partageant des séquences très proches ;
- analyse des anomalies de fréquence.

Les résultats doivent être présentés comme des **signaux de coordination potentielle**, jamais comme une preuve automatique.

### Étape 7 — Sémantique

- cible de l'opinion ;
- posture vis-à-vis du CNC et d'Ultia ;
- agressivité et toxicité ;
- lexiques dominants ;
- glissements du cas individuel vers la critique institutionnelle.

## 8. Agents IA cohérents avec le brief

### Agent 1 — Analyste de crise

Entrées :

- fenêtre temporelle ;
- statistiques du corpus ;
- messages sources ;
- échantillon représentatif.

Sorties :

- résumé du pic ;
- acteurs moteurs ;
- narratifs ;
- signaux émergents ;
- niveau de confiance ;
- preuves sous forme d'identifiants et d'extraits courts.

### Agent 2 — Vigie des narratifs

Fonctions :

- classer les messages dans une taxonomie multi-label ;
- détecter un nouveau narratif ;
- suivre sa vitesse de croissance ;
- identifier ses principaux relais ;
- alerter en cas de bascule.

### Agent 3 — Conseiller de réponse

Fonctions :

- prendre en entrée les résultats des deux premiers agents ;
- proposer plusieurs options : silence, clarification, fact sheet, réponse ciblée, communiqué ;
- préciser bénéfices, risques et public visé ;
- générer un brouillon neutre ;
- interdire toute publication automatique sans validation humaine.

### Orchestration

Pipeline conseillé :

1. calculs déterministes en Python ;
2. sélection des éléments probants ;
3. analyse par l'agent Analyste ;
4. qualification par la Vigie des narratifs ;
5. proposition du Conseiller de réponse ;
6. contrôle humain et traçabilité des sources.

Le LLM ne doit pas recalculer les volumes ni inventer les preuves. Les chiffres doivent provenir d'outils déterministes.

## 9. Chiffres clés exploitables dans les premières slides

1. **77,8 % du corpus est publié entre le 26 mars et le 1er avril.**
2. **85,8 % des publications sont des retweets : la crise est avant tout une dynamique d'amplification.**
3. **35 396 publications correspondent à seulement 6 282 textes distincts.**
4. **Les 50 principales publications sources concentrent 49,3 % des retweets.**
5. **Le communiqué du CNC du 26 mars à 14:08 est la publication la plus engagée du corpus.**
6. **Le sujet s'élargit rapidement : 95,5 % du corpus mentionne le CNC, mais seulement 19,5 % mentionne Ultia.**
7. **Les citations sont plus négatives que les autres formats : 53,7 % sont classées négatives.**

## 10. Conclusion

Le sujet est moins une polémique isolée qu'un cas d'école de transformation d'un incident individuel en crise institutionnelle.

Le corpus permet particulièrement bien d'étudier :

- le passage d'un extrait vidéo à une réaction institutionnelle ;
- le rôle du communiqué dans l'accélération de la conversation ;
- la domination des retweets ;
- l'influence d'un petit nombre de messages sources ;
- l'élargissement des récits vers l'argent public et la légitimité du CNC ;
- les résurgences qui prolongent la crise au-delà de l'événement initial.

La meilleure approche combinera des calculs déterministes, une analyse de réseau, une taxonomie narrative et des agents IA qui synthétisent des preuves traçables. La neutralité, la distinction entre faits et récits, et la prudence face aux hypothèses de coordination seront déterminantes.
