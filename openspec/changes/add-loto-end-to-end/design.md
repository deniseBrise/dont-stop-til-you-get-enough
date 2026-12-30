# Design

## Context

Le dépôt ne contient que l'outillage (mise, uv, OpenSpec) et la documentation. Voir `proposal.md` pour la motivation et `docs/cadrage.md` pour les principes.

Contraintes et mesures qui orientent les choix :

- **Données.** L'historique du Loto depuis novembre 2019 tient dans un CSV de 440 Ko : 1 119 tirages, gains réels par rang, 2nd tirage compris. Les colonnes sont séparées par `;`, les décimales notées avec une virgule, l'encodage est Latin-1.
- **Vitesse.** Un essai de faisabilité avec NumPy a évalué 18 réglages à 100 000 essais en 16 secondes sur 2 cœurs. Les modèles simples ne sont pas le goulot d'étranglement, les modèles lents le seront.
- **Gros lot.** Un gros lot tombe une fois sur 19 millions de combinaisons. Une moyenne simulée est donc très instable : pour un même réglage dont la perte exacte est de 46 %, des simulations ont donné entre 57 et 67 % de perte.
- **Volume.** Le Loto compte 10 368 combinaisons de réglages, dont 4 566 jouables à 330 €.

## Goals / Non-Goals

**Goals:**

- Un moteur sans dépendance à l'interface, testable seul.
- Des résultats exacts quand c'est possible, encadrés sinon.
- Un contrat de jeu et de modèle assez général pour les jalons suivants, vérifié par un jeu et un modèle fictifs dans les tests.

**Non-Goals:**

- Optimiser les modèles lents eux-mêmes.
- Charger des extensions depuis un dossier extérieur au projet : un fichier de jeu ou de modèle est du code exécuté, son ajout reste un acte de développeur.
- Prévoir un serveur partagé ou plusieurs utilisateurs.

## Decisions

### 1. Un paquet Python, deux couches

Le paquet `dontstop` sépare le moteur (`games`, `models`, `history`, `evaluation`, `ranking`, `jobs`, `storage`) de l'interface (`ui`). Le moteur n'importe jamais `ui`, et un test le vérifie.

*Écarté :* tout regrouper dans l'appli web, comme les prototypes. Le calcul n'y était pas testable sans l'interface.

### 2. Dash pour l'interface

Dash reste en Python, sert localement, gère les mises à jour partielles et accepte une feuille de style propre, nécessaire pour respecter la maquette. Le tableau de comparaison utilise AG Grid Community, qui n'affiche que les lignes visibles et tient donc 10 000 réglages.

*Écartés :* Streamlit, qui réexécute la page à chaque action et se prête mal aux calculs longs. Une API avec une interface JavaScript séparée, qui imposerait un second langage et une seconde chaîne d'outils.

### 3. Contrat et découverte

Un jeu et un modèle sont des classes qui dérivent d'une base abstraite, `Game` ou `Model`. Au démarrage, `pkgutil` parcourt `dontstop/games` et `dontstop/models`, importe chaque module et contrôle son contrat. Une erreur d'import ou de contrat est isolée et signalée.

Une classe peut dériver d'un jeu existant. `SuperLoto` et `GrandLoto` dériveront de `Loto` au jalon 3 et ne déclareront que leurs différences : prix, options, calendrier, nom de l'historique et règles du gros lot. `Loto` expose donc ces éléments comme attributs ou méthodes à redéfinir, y compris la présence du 2nd tirage.

Un jeu fournit notamment :

- `parameters()` : options, valeurs, et raison si une valeur n'est pas évaluable ;
- `is_allowed(setting)` et `cost(setting, date)` ;
- `outcome_law(setting, ticket_law, draw)` : probabilité et montant de chaque issue possible pour un tirage ;
- `payout(setting, tickets, draw)` : gain de grilles précises, options comprises ;
- `update_history(client, store)`, qui cherche, lit et contrôle ses tirages ;
- `data_source`, `next_draw_dates(after, count)` et `redraw(history, rng)`, qui refait un historique au hasard selon la loi du jeu.

Un modèle fournit `parameters()`, `supports(game)`, `cost_hint()` et `tickets(setting, context, count, rng)`. Il peut aussi fournir `ticket_law(setting, context)`, qui décrit la loi de ses grilles, par exemple « uniforme sur les numéros 32 à 49 ». Le modèle ne reçoit jamais le tirage joué : c'est le jeu qui en déduit la probabilité des issues.

Le contexte reçu par un modèle est une vue de l'historique coupée avant le tirage joué. Le tirage joué et les suivants n'y figurent pas, ni pour `tickets`, ni pour `ticket_law`.

### 4. Essais et passages

Pour un coût `c` au prix du dernier tirage de l'historique et une mise `m`, un essai joue `n = max(1, partie entière(m / c))` tirages consécutifs, l'historique étant refermé en boucle. La mise n'est donc jamais dépassée, et `n` reste constant même si le prix change en cours d'historique. Un passage lance un essai depuis chacun des `D` tirages. Chaque tirage est donc joué exactement `n` fois par passage, ce qui applique le principe « tous les tirages, de la même façon ».

Conséquence : à 330 €, 3 015 des 4 566 réglages jouables s'écartent de plus de 5 % de la mise, surtout les grilles multiples coûteuses. Leur note reste comparable, car leur repère est calculé à leur mise réelle.

La mise va de 10 à 10 000 €, ce qui demande deux règles pour le repère :

- **Au moins 4 tirages.** Avec 3 grilles simples, plus d'un essai sur deux ne gagne rien et la médiane est nulle. Avec 4, elle vaut 2,20 €.
- **Plusieurs grilles par tirage au-delà de 2 461,80 €**, car il faudrait plus de tirages que l'historique n'en compte. Le résultat n'en dépend presque pas : à 2 200 €, la part d'essais gagnants est de 0,75, 0,76 et 0,75 % avec 1, 2 et 5 grilles par tirage, et le gros gain de 1,05, 1,06 et 1,02 %.

Les réglages testés, eux, gardent leur nombre de grilles. Ceux qui demanderaient trop de tirages à grosse mise sont signalés comme injouables.

*Écartés :* des points de départ tirés au hasard, car les tirages ne seraient joués le même nombre de fois qu'en moyenne. Un arrondi au plus proche, qui ferait dépasser la mise choisie.

### 5. Deux chemins de calcul, un seul résultat

- **Issues tirées selon leur loi.** Si le modèle fournit `ticket_law`, le moteur tire directement l'issue de chaque grille (nombre de bons numéros, Chance) au lieu de générer la grille. Le retour par euro joué est calculé exactement, par somme des probabilités et des gains.
- **Grilles réelles.** Sinon, le moteur demande les grilles au modèle et appelle `payout`.

Le modèle aléatoire suit le premier chemin. Un test l'oblige aussi à suivre le second, et vérifie que les deux concordent.

Les deux tirages du Loto ne sont pas indépendants pour une même grille : la loi des issues est calculée conjointement, selon le nombre de numéros communs aux deux tirages du jour.

### 6. Numéro7 et codes

- **Numéro7** : le numéro est attribué au hasard, donc la table du règlement suffit. Elle est enregistrée avec sa source et contrôlée par son retour théorique.
- **Codes Loto** : le nombre de combinaisons en jeu est estimé par le total des gagnants des rangs 6, 8 et 9, divisé par la probabilité de ces rangs. La chance de gagner un code est le nombre de codes gagnants divisé par cette estimation. Cela représente environ 0,05 € par grille.

### 7. Marges d'erreur

La marge répond à la question : de combien ce résultat aurait-il varié si d'autres numéros étaient sortis ?

1. Le jeu refait 200 historiques fictifs : numéros tirés au hasard selon sa loi, gains repris de tirages réels.
2. Le réglage est rejoué sur chacun, avec moins de passages.
3. La demi-largeur est le plus grand des deux écarts entre la moyenne de ces résultats et leurs quantiles à 2,5 % et 97,5 %. Elle s'applique de part et d'autre du résultat observé, borné aux valeurs possibles.

Essai de faisabilité sur des historiques fictifs de 1 119 tirages, pour l'indicateur « finir gagnant », dont l'intervalle devrait contenir la vraie valeur dans 95 % des cas :

| Réglage | Essais de 10 tirages | Essais de 110 tirages |
|---------|---------------------:|----------------------:|
| Grille toujours identique | 97 % | 95 % |
| Numéros limités à une plage | 90 % | 94 % |

Coût mesuré : environ 0,1 seconde par réglage dans le cas le plus lourd, avec 60 historiques refaits.

Les historiques refaits utilisent peu de passages, et leur dispersion contient donc un hasard d'essais qui n'est pas celui du test. La marge est corrigée en deux parts : `√(max(0, w² − t²/p) + t²/P)`, où `w` est la demi-largeur brute, `t` le hasard d'un passage mesuré sur le vrai test, `p` et `P` les nombres de passages des historiques refaits et du test. Essai sur des essais de 10 tirages :

| Réglage | Marge à 4 passages | Marge à 40 passages | Fiabilité |
|---------|-------------------:|--------------------:|----------:|
| Grilles aléatoires | 0,015 | 0,006 | 97 à 99 % |
| Numéros limités à une plage | 0,018 | 0,014 | 94 à 97 % |

Sans cette correction, la marge ne diminuait pas quand on multipliait les essais.

*Écartés :* un intervalle binomial simple, qui ignore le hasard de l'historique. Le rééchantillonnage par blocs des tirages réels : au même essai, il ne contenait la vraie valeur que dans 14 % des cas pour une grille fixe sur 110 tirages, car il ne peut pas imaginer les gros gains absents de l'historique.

### 8. Note, rangs et réglages battus

La formule et les poids sont dans `settings-ranking`. Les notes sont calculées à l'affichage à partir des indicateurs enregistrés : changer d'objectif ne relance rien. Les résultats des quatre indicateurs sur chaque historique refait sont enregistrés ensemble : la marge de la note se calcule en notant chacun de ces historiques avec les poids choisis, ce qui conserve leurs variations communes. Le repère y reste fixe.

Le repère est calculé une fois par version d'historique, mise réelle et seuil, avec au moins 1 000 passages et une graine propre. Il est donc commun à tous les tests.

La forme `v / (v + repère)` a été retenue parce qu'elle reste sous 100, ne dépend pas des réglages comparés et donne 50 au repère.

*Écartés :* une note relative au meilleur réglage affiché, qui changerait à chaque ajout. Un indice à base 100 sans plafond, refusé par le propriétaire du projet.

### 9. Tâches de fond

Un superviseur unique, dans le processus de l'appli, distribue des unités de travail à des processus qu'il crée et surveille lui-même avec `multiprocessing` (démarrage `spawn`, identique sur les trois systèmes). Une unité est un réglage, une mise et un groupe de passages.

Son résultat est écrit dans SQLite dès qu'elle se termine, sous forme de répartition exacte : nombre d'essais par montant de gain, en centimes. Ces répartitions s'additionnent sans perte, ce qui permet de recalculer la médiane quel que soit le découpage.

- **Pause et arrêt** : plus aucune unité n'est distribuée, les unités en cours se terminent. Leur taille vise moins de 2 secondes. Une unité trop lente est interrompue avec son processus, qui est remplacé, puis refaite. Les autres processus ne sont pas touchés.
- **Reprise** : les unités absentes de la base sont recalculées.
- **Nombre de cœurs** : choisi par une option de la commande de lancement, en attendant une section Paramètres.
- **Graines** : `numpy.random.SeedSequence` dérive une graine par test, réglage et passage. Le résultat ne dépend ni de l'ordre ni du nombre de cœurs.

*Écartés :* `ProcessPoolExecutor`, car l'arrêt d'un seul processus rend tout le groupe inutilisable. Des fils d'exécution, limités pour un modèle écrit en Python pur. Une file externe comme Celery ou Redis, trop lourde à installer pour une appli locale.

### 10. Stockage

Une base SQLite en mode WAL et un dossier de fichiers officiels, rangés par empreinte SHA-256. L'emplacement suit les usages du système (`platformdirs`) et peut être changé par la variable `DONTSTOP_DATA_DIR`.

Tables : `history_versions`, `draws`, `tests`, `settings`, `work_units`, `results`, `references`, `timings`, `predictions`. Le schéma porte un numéro de version, avec migrations appliquées au démarrage après copie de sauvegarde.

### 11. Récupération des fichiers FDJ

La mise à jour appartient au jeu : `Loto.update_history` connaît la page, le nom du fichier et ses colonnes, et ses jeux dérivés réutilisent ce code. La FDJ publie un fichier distinct pour le Loto, le Super Loto et le Grand Loto : chaque jeu désigne le sien et se met à jour séparément.

Le moteur fournit au jeu un client réseau commun, qui gère les délais et les nouvelles tentatives. Ce client n'est créé que pour une action de l'utilisateur et n'est valable que pour elle : un jeu ne peut donc rien télécharger de lui-même. La proposition de mise à jour vient du calendrier du jeu, sans requête.

La mise à jour lit la page officielle des historiques et y cherche le lien du fichier couvrant la période, au lieu de figer une adresse. L'adresse connue sert de secours, puis l'import manuel. Délai maximal de 30 secondes par requête, 3 nouvelles tentatives après 1, 2 et 4 secondes. L'archive est ouverte en mémoire, avec une taille maximale de 20 Mo.

### 12. Durée estimée

Aucun calcul n'est lancé pour estimer une durée. L'estimation multiplie le nombre de tirages à jouer par le temps unitaire du modèle : celui mesuré lors des tests précédents sur la machine, sinon l'ordre de grandeur `cost_hint()` déclaré par le modèle, présenté comme approximatif. Elle s'affine dès les premières unités d'un test lancé.

### 13. Toutes les données et couverture

Les deux vues lisent les résultats enregistrés, sans calcul. Le tableau utilise AG Grid Community, dont les filtres de base suffisent. La couverture compare les réglages jouables, énumérés par le jeu, aux réglages présents en base pour la mise, le nombre de passages et la dernière version de l'historique. Un résultat obtenu sur une version plus ancienne est « à actualiser ». « Calculer les manquants » ouvre un test prérempli, soumis à la même confirmation que les autres.

### 14. Tests

- Moteur : tests unitaires avec données fictives nommées comme telles.
- Justesse : comparaison à des valeurs énumérées par un code indépendant du moteur.
- Données réelles : tests marqués `history`, lancés seulement si l'historique est présent. Les fichiers de la FDJ ne sont pas commités.
- Interface : tests de bout en bout dans un navigateur sur les parcours principaux.

## Risks / Trade-offs

- [Trois nouveaux tirages par semaine rendent les résultats « à actualiser » en permanence] → les résultats restent consultables, un tirage de plus sur 1 119 les change peu, et l'utilisateur choisit quand recalculer.
- [La FDJ change la page, l'adresse ou le format] → contrôle strict du fichier, message précis et import manuel. L'historique déjà présent reste utilisable.
- [Avec une fourchette de mises, le nombre de résultats se multiplie vite] → nombre de résultats et durée affichés en continu, calcul des seuls manquants.
- [La méthode des marges n'a été essayée que sur un indicateur et des gains fictifs] → contrôle sur les quatre indicateurs dès le groupe 5, avant de bâtir le classement. Sous 90 %, la méthode est revue avec le propriétaire avant de continuer.
- [Refaire des historiques multiplie le temps de calcul des modèles lents] → nombre d'historiques refaits réduit pour ces modèles, marge élargie en conséquence, et coût compris dans la durée estimée.
- [Les gains repris au hasard perdent le lien entre numéros populaires et petits gains] → effet limité à la marge, le résultat affiché vient toujours du vrai historique.
- [Les prix ou les gains fixes ont changé depuis 2019] → règles datées dans le contrat. Les gains du Loto viennent de l'historique, seuls les prix et la table de Numéro7 sont supposés constants. À vérifier sur les anciens règlements au groupe 2.
- [L'estimation des codes est biaisée par les numéros populaires] → la part des codes est petite et signalée comme estimée.
- [Un réglage paraît bon parce qu'on en compare des milliers] → marges, rangs ex æquo et vérification des prédictions sur les tirages futurs. Le guide du jalon 4 l'expliquera.
- [Un modèle lent rend les tests interminables] → durée estimée avant lancement sans calcul, pause et reprise.

## Migration Plan

Aucune donnée existante à migrer. Le retour en arrière consiste à revenir au commit de fusion précédent. Le dossier de données local n'est jamais supprimé par l'appli.
