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

Un jeu et un modèle sont des classes qui respectent un `Protocol` typé. Au démarrage, `pkgutil` parcourt `dontstop/games` et `dontstop/models`, importe chaque module et contrôle son contrat. Une erreur d'import ou de contrat est isolée et signalée.

Un jeu fournit notamment :

- `parameters()` : options, valeurs, et raison si une valeur n'est pas évaluable ;
- `is_allowed(setting)` et `cost(setting, date)` ;
- `outcome_table(setting, draw)` : montant de chaque issue possible pour un tirage ;
- `payout(ticket, draw)` : gain d'une grille précise ;
- `data_source`, `next_draw_dates(after, count)` et `redraw(history, rng)`, qui refait un historique au hasard selon la loi du jeu.

Un modèle fournit `parameters()`, `supports(game)` et `tickets(context, count, rng)`. Il peut aussi fournir `outcome_probabilities(setting, draw)` quand la loi de ses grilles est connue.

Le contexte reçu par un modèle est une vue de l'historique coupée avant le tirage joué. Les tirages suivants n'y figurent pas, un modèle ne peut donc pas les lire par erreur.

### 4. Essais et passages

Pour un coût `c` et une mise `m`, un essai joue `n = max(1, arrondi(m / c))` tirages consécutifs, l'historique étant refermé en boucle. Un passage lance un essai depuis chacun des `D` tirages. Chaque tirage est donc joué exactement `n` fois par passage, ce qui applique le principe « tous les tirages, de la même façon ».

*Écarté :* des points de départ tirés au hasard. Les tirages ne seraient joués le même nombre de fois qu'en moyenne.

### 5. Deux chemins de calcul, un seul résultat

- **Issues tirées selon leur loi.** Si le modèle fournit `outcome_probabilities`, le moteur tire directement l'issue de chaque grille (nombre de bons numéros, Chance) au lieu de générer la grille. Le retour par euro joué est calculé exactement, par somme des probabilités et des gains.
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

*Écartés :* un intervalle binomial simple, qui ignore le hasard de l'historique. Le rééchantillonnage par blocs des tirages réels : au même essai, il ne contenait la vraie valeur que dans 14 % des cas pour une grille fixe sur 110 tirages, car il ne peut pas imaginer les gros gains absents de l'historique.

### 8. Note, rangs et réglages battus

La formule et les poids sont dans `settings-ranking`. Les notes sont calculées à l'affichage à partir des indicateurs enregistrés : changer d'objectif ne relance rien. La marge de la note est propagée depuis celles des indicateurs, traités comme indépendants.

La forme `v / (v + repère)` a été retenue parce qu'elle reste sous 100, ne dépend pas des réglages comparés et donne 50 au repère.

*Écartés :* une note relative au meilleur réglage affiché, qui changerait à chaque ajout. Un indice à base 100 sans plafond, refusé par le propriétaire du projet.

### 9. Tâches de fond

Un superviseur unique, dans le processus de l'appli, distribue des unités de travail à un `ProcessPoolExecutor` (démarrage `spawn`, identique sur les trois systèmes). Une unité est un réglage et un groupe de passages. Son résultat agrégé est écrit dans SQLite dès qu'elle se termine.

- **Pause et arrêt** : plus aucune unité n'est distribuée, les unités en cours se terminent. Leur taille vise moins de 2 secondes. Une unité trop lente est interrompue avec son processus, puis refaite.
- **Reprise** : les unités absentes de la base sont recalculées.
- **Graines** : `numpy.random.SeedSequence` dérive une graine par test, réglage et passage. Le résultat ne dépend ni de l'ordre ni du nombre de cœurs.

*Écartés :* des fils d'exécution, limités pour un modèle écrit en Python pur. Une file externe comme Celery ou Redis, trop lourde à installer pour une appli locale.

### 10. Stockage

Une base SQLite en mode WAL et un dossier de fichiers officiels, rangés par empreinte SHA-256. L'emplacement suit les usages du système (`platformdirs`) et peut être changé par la variable `DONTSTOP_DATA_DIR`.

Tables : `history_versions`, `draws`, `tests`, `settings`, `work_units`, `results`, `predictions`. Le schéma porte un numéro de version, avec migrations appliquées au démarrage après copie de sauvegarde.

### 11. Récupération des fichiers FDJ

L'appli lit la page officielle des historiques et y cherche le lien du fichier couvrant la période, au lieu de figer une adresse. L'adresse connue sert de secours, puis l'import manuel. Délai maximal de 30 secondes par requête, 3 nouvelles tentatives après 1, 2 et 4 secondes. L'archive est ouverte en mémoire, avec une taille maximale de 20 Mo.

### 12. Tests

- Moteur : tests unitaires avec données fictives nommées comme telles.
- Justesse : comparaison à des valeurs énumérées par un code indépendant du moteur.
- Données réelles : tests marqués `history`, lancés seulement si l'historique est présent. Les fichiers de la FDJ ne sont pas commités.
- Interface : tests de bout en bout dans un navigateur sur les parcours principaux.

## Risks / Trade-offs

- [La FDJ change la page, l'adresse ou le format] → contrôle strict du fichier, message précis et import manuel. L'historique déjà présent reste utilisable.
- [La méthode des marges n'a été essayée que sur un indicateur et des gains fictifs] → contrôle sur les quatre indicateurs dès le groupe 5, avant de bâtir le classement. Sous 90 %, la méthode est revue avec le propriétaire avant de continuer.
- [Refaire des historiques multiplie le temps de calcul des modèles lents] → nombre d'historiques refaits réduit pour ces modèles, marge élargie en conséquence, et coût compris dans la durée estimée.
- [Les gains repris au hasard perdent le lien entre numéros populaires et petits gains] → effet limité à la marge, le résultat affiché vient toujours du vrai historique.
- [Les prix ou les gains fixes ont changé depuis 2019] → règles datées dans le contrat. Les gains du Loto viennent de l'historique, seuls les prix et la table de Numéro7 sont supposés constants. À vérifier sur les anciens règlements au groupe 2.
- [L'estimation des codes est biaisée par les numéros populaires] → la part des codes est petite et signalée comme estimée.
- [Un réglage paraît bon parce qu'on en compare des milliers] → marges, rangs ex æquo et vérification des prédictions sur les tirages futurs. Le guide du jalon 4 l'expliquera.
- [Un modèle lent rend les tests interminables] → durée estimée avant lancement par un court essai, pause et reprise.

## Migration Plan

Aucune donnée existante à migrer. Le retour en arrière consiste à revenir au commit de fusion précédent. Le dossier de données local n'est jamais supprimé par l'appli.
