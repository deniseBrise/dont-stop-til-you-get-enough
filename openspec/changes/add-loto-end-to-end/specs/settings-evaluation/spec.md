# Spec Delta

## Purpose

Garantit que tous les réglages sont joués sur l'historique dans des conditions identiques, pour que leurs différences viennent des réglages et non de la façon de les tester.

## ADDED Requirements

### Requirement: Traitement identique des réglages
Dans un même test, le système SHALL jouer tous les réglages avec la même mise demandée, le même nombre de passages, les mêmes tirages et les mêmes indicateurs.

#### Scenario: Option réputée peu rentable
- **WHEN** l'utilisateur coche toutes les options d'un jeu
- **THEN** chaque combinaison jouable est testée dans les mêmes conditions
- **AND** aucune n'est retirée au motif de son rendement supposé

### Requirement: Chaque tirage joué le même nombre de fois
Un passage SHALL comporter un essai commençant à chaque tirage de l'historique. Un essai qui atteint le dernier tirage continue au premier.

#### Scenario: Décompte des tirages joués
- **WHEN** un réglage de 110 tirages par essai est testé avec 100 passages sur 1 119 tirages
- **THEN** 111 900 essais sont joués
- **AND** chaque tirage est joué exactement 11 000 fois

### Requirement: Mise égale
Le système SHALL calculer le nombre de tirages d'un essai pour que la mise réelle soit la plus proche possible de la mise demandée, avec au moins 1 tirage, et afficher la mise réelle.

#### Scenario: Mise atteinte
- **WHEN** la mise demandée est 330 € et que le réglage coûte 3 € par tirage
- **THEN** chaque essai joue 110 tirages pour 330 €

#### Scenario: Mise différente
- **WHEN** la mise réelle s'écarte de plus de 5 % de la mise demandée
- **THEN** le réglage est testé et affiché avec la mention « mise différente » et sa mise réelle

### Requirement: Réglages injouables
Le système SHALL écarter une combinaison seulement si elle est interdite par le règlement, si un tirage coûte plus que la mise, ou si un essai demanderait plus de tirages que l'historique n'en compte. Il SHALL en donner le nombre et la raison.

#### Scenario: Combinaisons retirées
- **WHEN** des combinaisons cochées ne peuvent pas être jouées
- **THEN** l'appli affiche leur nombre pour chacune des trois raisons avant le lancement

### Requirement: Repère toujours calculé
Le système SHALL évaluer dans chaque test le repère, une grille simple de Loto jouée au hasard sans option, à la même mise réelle que les réglages auxquels il est comparé.

#### Scenario: Repère non coché
- **WHEN** l'utilisateur lance un test sans cocher la grille simple sans option
- **THEN** le repère est calculé et affiché comme tel

### Requirement: Retour exact quand il est calculable
Quand la probabilité de chaque grille d'un modèle est connue, le système SHALL calculer le retour par euro joué exactement, tirage par tirage, et non par simulation.

#### Scenario: Gros lot rare
- **WHEN** le modèle aléatoire est testé avec deux graines différentes
- **THEN** le retour par euro joué est le même
- **AND** il ne dépend pas du fait qu'un essai ait touché le gros lot

### Requirement: Justesse démontrable
Le système SHALL fournir un contrôle qui compare les résultats du moteur aux valeurs théoriques calculées par une autre méthode, pour chaque option du jeu.

#### Scenario: Contrôle réussi
- **WHEN** le contrôle est lancé sur l'historique du 6 novembre 2019 au 28 décembre 2026, hors codes
- **THEN** le retour d'une grille simple est 0,539 € par euro joué à 0,001 près
- **AND** celui d'une grille avec 2nd tirage est 0,562 € à 0,001 près
- **AND** la part de grilles simples gagnantes est 16,7 % à 0,1 point près

### Requirement: Vitesse de calcul
Le système SHALL terminer un test de 13 réglages, à 330 € et 100 passages, en moins de 60 secondes sur un ordinateur à 2 cœurs, avec le modèle aléatoire.

#### Scenario: Test de référence
- **WHEN** le test de référence est lancé sur une machine à 2 cœurs
- **THEN** il se termine en moins de 60 secondes

### Requirement: Test rejouable
Le système SHALL enregistrer avec chaque test ses réglages, sa mise, son nombre de passages, sa graine, la version de l'historique et celle de l'appli.

#### Scenario: Relance à l'identique
- **WHEN** l'utilisateur rejoue un test enregistré avec la même version de l'appli
- **THEN** tous les indicateurs, marges et notes sont identiques
