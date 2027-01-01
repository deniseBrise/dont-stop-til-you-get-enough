# Spec Delta

## Purpose

Aide à comprendre en quelques secondes quels réglages ressortent pour un objectif donné, et ce que les données ne permettent pas de trancher.

## ADDED Requirements

### Requirement: Tableau de comparaison
L'écran Comparer SHALL présenter les réglages du jeu choisi, un par ligne, avec son rang, sa note, ses indicateurs et sa mise réelle. Il SHALL montrer la marge de la note et de chaque indicateur, et représenter le retour par euro joué sur une échelle commune avec le repère et la valeur de 1 €.

#### Scenario: Ouverture
- **WHEN** l'utilisateur ouvre la comparaison d'un test
- **THEN** les réglages sont triés par note décroissante pour l'objectif courant
- **AND** la mise, le nombre d'essais et la période de l'historique sont affichés

#### Scenario: Lecture d'une marge
- **WHEN** un réglage a une marge large sur son retour
- **THEN** cette marge est visible sur l'échelle sans action de l'utilisateur
- **AND** ses bornes sont lisibles en texte

### Requirement: Objectif et poids
L'écran SHALL permettre de changer d'objectif et de modifier le poids de chaque indicateur, avec mise à jour immédiate des notes et des rangs.

#### Scenario: Poids modifiés
- **WHEN** l'utilisateur déplace un curseur
- **THEN** les notes et les rangs changent en moins d'une seconde
- **AND** une action permet de revenir aux poids de l'objectif

### Requirement: Filtre des réglages battus
L'écran SHALL afficher par défaut tous les réglages, signaler les réglages battus sans se fier à la seule couleur, et proposer de les masquer.

#### Scenario: Masquage
- **WHEN** l'utilisateur masque les réglages battus
- **THEN** l'appli indique combien sont masqués et permet de les réafficher

### Requirement: Comparaison par mise
Quand les résultats portent sur plusieurs mises, l'écran SHALL permettre d'en afficher une seule ou toutes, avec un classement par mise. Il SHALL suivre un réglage d'une mise à l'autre par les valeurs choisies, même si son complément change.

#### Scenario: Effet de la mise
- **WHEN** l'utilisateur sélectionne un réglage de 100 grilles simples testé à 330 et 1 000 €, dont le complément est de 50 puis 54 grilles par essai
- **THEN** l'écran montre comment chacun de ses indicateurs évolue entre ces deux mises

#### Scenario: Choix réunis à une seule mise
- **WHEN** l'utilisateur sélectionne un résultat à 20 € qui réunit 1, 2 et 5 grilles par tirage, alors que ces trois choix ont chacun leur résultat à 330 €
- **THEN** l'écran montre une évolution pour chaque choix, et les trois passent par le résultat à 20 €

### Requirement: Détail d'un réglage
La sélection d'un réglage SHALL afficher une explication en phrases simples : sa place pour l'objectif, son retour moyen avec sa marge, et une alerte si les données sont trop peu nombreuses.

#### Scenario: Peu de tirages
- **WHEN** l'historique du jeu compte moins de 100 tirages
- **THEN** l'explication le signale avec le nombre de tirages

#### Scenario: Grilles saisies
- **WHEN** le réglage joue des grilles saisies par l'utilisateur
- **THEN** le détail les montre toutes

#### Scenario: Passage à la prédiction
- **WHEN** l'utilisateur choisit « Prédire avec ce réglage »
- **THEN** l'écran Prédire s'ouvre avec ce réglage et la mise de ce résultat, quel que soit son rang

### Requirement: Réunir plusieurs tests
L'écran SHALL permettre de réunir et de classer ensemble des réglages de tests différents s'ils ont le même jeu, le même nombre de passages, la même version de l'historique et les mêmes versions du moteur et du jeu.

#### Scenario: Tests incompatibles
- **WHEN** l'une de ces conditions n'est pas remplie
- **THEN** l'appli refuse la réunion et dit ce qui diffère

#### Scenario: Réglage présent dans deux tests
- **WHEN** les deux tests contiennent le même réglage à la même mise
- **THEN** il n'apparaît qu'une fois, avec de préférence un résultat dont la marge est calculée, puis le plus récent

#### Scenario: Deux versions d'un modèle
- **WHEN** les deux tests contiennent les mêmes choix, joués avec deux versions d'un même modèle
- **THEN** les deux résultats sont affichés et classés ensemble, chacun avec sa version, pour voir si la modification a changé quelque chose

### Requirement: Grand nombre de réglages
L'écran SHALL rester utilisable avec 35 000 lignes, deux fois plus que tous les réglages du Loto à une mise, avec tri et filtre par option. Au-delà, il SHALL demander de limiter la comparaison à une mise, un modèle ou une valeur d'option : le classement porte alors sur ces seuls réglages.

#### Scenario: Tri d'un grand test
- **WHEN** 35 000 lignes sont affichées et que l'utilisateur trie une colonne
- **THEN** le tableau est à jour en moins de 2 secondes

#### Scenario: Ouverture d'un grand test
- **WHEN** l'utilisateur ouvre une comparaison de 35 000 réglages
- **THEN** les réglages, leurs notes et leurs rangs s'affichent en moins d'une seconde, et les mentions « battu » en moins de 3 secondes
