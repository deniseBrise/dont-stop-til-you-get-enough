# Spec Delta

## Purpose

Garantit que tous les réglages sont joués sur l'historique dans des conditions identiques, pour que leurs différences viennent des réglages et non de la façon de les tester.

## ADDED Requirements

### Requirement: Traitement identique des réglages
Dans un même test, le système SHALL jouer tous les réglages avec les mêmes mises demandées, le même nombre de passages, les mêmes tirages et les mêmes indicateurs.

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
Un essai SHALL jouer autant de tirages que la mise demandée le permet sans la dépasser, avec au moins 1 tirage. L'argent qui reste SHALL acheter autant de grilles simples que possible, réparties également entre les tirages de l'essai, sauf si le réglage refuse ce complément. Le système SHALL afficher la mise réelle.

#### Scenario: Mise atteinte
- **WHEN** la mise demandée est 330 € et que le réglage coûte 3 € par tirage
- **THEN** chaque essai joue 110 tirages pour 330 €

#### Scenario: Calcul au centime
- **WHEN** la mise demandée est 110 € et que le réglage coûte 2,20 € par tirage
- **THEN** chaque essai joue exactement 50 tirages, et non 49

#### Scenario: Mise complétée
- **WHEN** la mise demandée est 330 € et qu'un réglage « Oui » coûte 184,80 € par tirage
- **THEN** chaque essai joue 1 tirage, avec la grille multiple et 66 grilles simples, pour 330 €

#### Scenario: Complément réparti
- **WHEN** le même réglage est joué avec une mise de 1 000 €
- **THEN** chaque essai joue 5 tirages, les 4 premiers avec 7 grilles simples et le dernier avec 6, pour 998,80 €
- **AND** sur un passage, chaque tirage de l'historique reçoit au total 34 grilles simples

#### Scenario: Mise non atteinte
- **WHEN** la mise demandée est 330 € et qu'un réglage « Uniquement » coûte 184,80 € par tirage
- **THEN** chaque essai joue 1 tirage pour 184,80 €
- **AND** le réglage est affiché avec la mention « mise différente », car l'écart dépasse 5 %

### Requirement: Réglages identiques
Quand des réglages cochés jouent exactement les mêmes grilles, avec les mêmes options, à une mise donnée, le système SHALL n'en faire qu'un seul : compté, calculé et classé une fois, et présenté avec toutes les valeurs qui donnent ce même jeu, cochées ou non.

#### Scenario: Rien à compléter
- **WHEN** un réglage à 184,80 € par tirage est testé avec une mise de 924 €, soit exactement 5 tirages
- **THEN** « Oui » et « Uniquement » forment un seul réglage

#### Scenario: Même total de grilles simples
- **WHEN** la mise est de 20 € et que des réglages « Non » jouent 1, 2 ou 5 grilles par tirage avec deux jeux Numéro7 à 2 € avec « +ou–1 »
- **THEN** ils forment un seul réglage, car le complément les amène tous à 1 tirage de 5 grilles simples pour 19 €

### Requirement: Plusieurs mises dans un test
Le système SHALL accepter de 1 à 50 mises par test, entre 10 € et 10 000 €, et jouer chaque réglage avec chacune.

#### Scenario: Fourchette de mises
- **WHEN** un test porte sur 6 réglages et les mises 110, 220 et 330 €
- **THEN** 18 résultats sont calculés, chacun avec sa mise

#### Scenario: Mise hors bornes
- **WHEN** l'utilisateur demande une mise de 5 € ou de 12 000 €
- **THEN** l'appli la refuse et rappelle les bornes

#### Scenario: Trop de mises
- **WHEN** la fourchette donne plus de 50 mises
- **THEN** le lancement est impossible et l'appli demande d'augmenter le pas

### Requirement: Changement de prix pendant l'historique
Le nombre de tirages d'un essai SHALL être fixé avec le prix le plus élevé de l'historique, pour ne jamais dépasser la mise. Chaque tirage est payé au prix de sa date, et la mise réelle affichée est la moyenne des essais.

#### Scenario: Prix passé de 3 € à 3,50 €
- **WHEN** le prix d'un réglage est passé de 3 € à 3,50 € et que la mise demandée est 350 €
- **THEN** chaque essai joue 100 tirages, et chaque tirage reste joué le même nombre de fois
- **AND** aucun essai ne coûte plus de 350 €
- **AND** « finir gagnant » compare les gains de chaque essai à ce qu'il a réellement coûté
- **AND** le réglage ne porte pas la mention « mise différente », car l'écart à la mise demandée se mesure au prix le plus élevé

### Requirement: Réglages injouables
Le système SHALL écarter une combinaison seulement si elle est interdite par le règlement, si un tirage coûte plus que la mise, ou si un essai demanderait plus de tirages que l'historique n'en compte. Il SHALL en donner le nombre et la raison. Un croisement de cases que le jeu ne définit pas comme un réglage n'est pas une combinaison : il n'est ni testé, ni compté comme injouable.

#### Scenario: Combinaisons retirées
- **WHEN** des combinaisons cochées ne peuvent pas être jouées
- **THEN** l'appli affiche leur nombre pour chacune des trois raisons avant le lancement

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
- **AND** le gros gain d'une grille simple par tirage, à 330 €, est 0,122 % à 0,001 point près

#### Scenario: Codes et Numéro7
- **WHEN** le contrôle porte sur un réglage avec Numéro7, codes compris
- **THEN** le retour et le gros gain concordent avec les valeurs calculées à part

### Requirement: Vitesse de calcul
Le système SHALL terminer le test de référence du Loto en moins de 60 secondes sur un ordinateur à 2 cœurs, marges d'erreur comprises.

#### Scenario: Test de référence
- **WHEN** le modèle aléatoire est testé à 330 € et 100 passages avec 13 réglages : grille simple en 1 et 10 exemplaires, grilles de 6 et 7 numéros avec complément, numéros 32 à 49, numéros 1 à 31, 2nd tirage avec 1 et 10 grilles, Numéro7 à 1 € sans puis avec « +ou–1 », ces deux derniers avec 2nd tirage, et deux jeux Numéro7 à 1 €
- **THEN** le test se termine en moins de 60 secondes

### Requirement: Test rejouable
Le système SHALL enregistrer avec chaque test ses réglages, ses mises, son nombre de passages, sa graine, la version de l'historique, celle du calcul et celle de l'appli.

#### Scenario: Relance à l'identique
- **WHEN** l'utilisateur rejoue un test enregistré avec la même version de calcul
- **THEN** tous les indicateurs, marges et notes sont identiques

#### Scenario: Relance après une correction
- **WHEN** la version de calcul a changé depuis le test
- **THEN** l'appli prévient avant le lancement que les résultats peuvent différer
