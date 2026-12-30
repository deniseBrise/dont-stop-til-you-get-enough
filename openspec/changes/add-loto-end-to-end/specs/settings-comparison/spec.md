# Spec Delta

## Purpose

Aide à comprendre en quelques secondes quels réglages ressortent pour un objectif donné, et ce que les données ne permettent pas de trancher.

## ADDED Requirements

### Requirement: Tableau de comparaison
L'écran Comparer SHALL présenter un réglage par ligne avec son rang, sa note, ses quatre indicateurs et sa mise réelle, triés selon l'objectif choisi.

#### Scenario: Ouverture
- **WHEN** l'utilisateur ouvre la comparaison d'un test
- **THEN** les réglages sont triés par note décroissante pour l'objectif courant
- **AND** la mise, le nombre d'essais et la période de l'historique sont affichés

### Requirement: Marges visibles
Le tableau SHALL montrer la marge de la note et de chaque indicateur, et représenter le retour par euro joué sur une échelle commune avec le repère et la valeur de 1 €.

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
Quand les résultats portent sur plusieurs mises, l'écran SHALL permettre d'en afficher une seule ou toutes, avec un classement par mise.

#### Scenario: Effet de la mise
- **WHEN** l'utilisateur sélectionne un réglage testé avec plusieurs mises
- **THEN** l'écran montre comment chacun de ses indicateurs évolue avec la mise

#### Scenario: Complément variable
- **WHEN** l'utilisateur sélectionne un réglage « Oui » testé à 330 et 1 000 €, dont le complément est de 66 puis 34 grilles simples par essai
- **THEN** l'écran montre ses résultats aux deux mises, car les valeurs choisies sont les mêmes

#### Scenario: Choix réunis à une seule mise
- **WHEN** l'utilisateur sélectionne un résultat à 924 € qui réunit « Oui » et « Uniquement », alors que ces deux choix ont chacun leur résultat à 330 €
- **THEN** l'écran montre une évolution pour chaque choix, et les deux passent par le résultat à 924 €

### Requirement: Détail d'un réglage
La sélection d'un réglage SHALL afficher une explication en phrases simples : sa place pour l'objectif, son retour moyen avec sa marge, et une alerte si les données sont trop peu nombreuses.

#### Scenario: Peu de tirages
- **WHEN** l'historique du jeu compte moins de 100 tirages
- **THEN** l'explication le signale avec le nombre de tirages

#### Scenario: Passage à la prédiction
- **WHEN** l'utilisateur choisit « Prédire avec ce réglage »
- **THEN** l'écran Prédire s'ouvre avec ce réglage et la mise de ce résultat, quel que soit son rang

### Requirement: Réunir plusieurs tests
L'écran SHALL permettre de réunir des réglages de tests différents s'ils ont le même jeu, le même nombre de passages, la même version de l'historique et la même version de calcul du moteur et du jeu.

#### Scenario: Tests compatibles
- **WHEN** l'utilisateur ajoute un second test compatible
- **THEN** les réglages des deux tests sont classés ensemble

#### Scenario: Réglage présent dans deux tests
- **WHEN** les deux tests contiennent le même réglage à la même mise
- **THEN** il n'apparaît qu'une fois, avec son résultat le plus récent dont la marge est calculée ou, à défaut, avec le plus récent

#### Scenario: Modèle corrigé depuis
- **WHEN** un des tests réunis contient des réglages calculés avec une ancienne version de leur modèle
- **THEN** ces réglages sont signalés « à actualiser », sans rang, et un résultat à jour du même réglage est toujours préféré

#### Scenario: Tests incompatibles
- **WHEN** le nombre de passages, la version de l'historique, celle du moteur ou celle du jeu diffère
- **THEN** l'appli refuse la réunion et dit ce qui diffère

### Requirement: Grand nombre de réglages
L'écran SHALL rester utilisable avec 35 000 lignes, plus que tous les réglages du Loto à une mise, avec tri et filtre par option. Au-delà, il SHALL demander de choisir une mise.

#### Scenario: Tri d'un grand test
- **WHEN** 35 000 lignes sont affichées et que l'utilisateur trie une colonne
- **THEN** le tableau est à jour en moins de 2 secondes
