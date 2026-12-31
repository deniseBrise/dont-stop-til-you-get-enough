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

### Requirement: Graine d'un passage
Chaque passage SHALL avoir sa graine, tirée au hasard la première fois qu'il sert, puis gardée sans jamais changer. Le passage n° 17 SHALL ainsi rester le même dans tous les tests, après une mise à jour de l'historique et pour les prédictions. Les grilles qu'un modèle lui donne pour un tirage MUST NOT dépendre de la mise, des options, ni de l'essai qui les joue.

#### Scenario: Mises et options différentes
- **WHEN** un modèle sans loi connue joue 1 grille simple par tirage à 110 et 330 €, sans et avec 2nd tirage
- **THEN** à un tirage donné, le passage n° 17 joue la même grille dans les quatre réglages et dans tous leurs essais

#### Scenario: Historique complété
- **WHEN** des tirages s'ajoutent à l'historique et que le test est refait
- **THEN** chaque passage garde ses grilles aux tirages déjà connus
- **AND** si le modèle ne se sert pas de l'historique, il joue aux nouveaux tirages les grilles qu'il avait prédites

#### Scenario: Plus de passages
- **WHEN** un réglage testé avec 10 passages l'est ensuite avec 100
- **THEN** les 10 premiers passages sont les mêmes

### Requirement: Mise égale
Un essai SHALL jouer autant de tirages que la mise demandée le permet sans la dépasser, avec au moins 1 tirage. L'argent qui reste SHALL acheter autant de grilles simples que possible, réparties également entre les tirages de l'essai, sauf si le réglage refuse ce complément. Le système SHALL afficher la mise réelle à côté de la mise demandée.

#### Scenario: Tirages et complément
- **WHEN** des réglages sont testés avec ces mises
- **THEN** chaque essai joue :

| Mise demandée | Réglage | Coût par tirage | Tirages | Complément par essai | Mise réelle |
|--------------:|---------|----------------:|--------:|---------------------|------------:|
| 330 € | sans reste | 3 € | 110 | aucun | 330 € |
| 110 € | sans reste | 2,20 € | 50, et non 49 | aucun | 110 € |
| 330 € | « Oui » | 184,80 € | 1 | 66 grilles simples | 330 € |
| 1 000 € | « Oui » | 184,80 € | 5 | 34 grilles simples : 7 aux 4 premiers tirages, 6 au dernier | 998,80 € |
| 330 € | « Uniquement » | 184,80 € | 1 | refusé | 184,80 € |

- **AND** à 1 000 €, chaque tirage de l'historique reçoit au total 34 grilles simples par passage

### Requirement: Réglages identiques
Quand des réglages cochés jouent exactement les mêmes grilles, avec les mêmes options, à une mise donnée, le système SHALL n'en faire qu'un seul : compté, calculé et classé une fois, et présenté avec toutes les valeurs qui donnent ce même jeu, cochées ou non.

#### Scenario: Rien à compléter
- **WHEN** un réglage à 184,80 € par tirage est testé avec une mise de 924 €, soit exactement 5 tirages
- **THEN** « Oui » et « Uniquement » forment un seul réglage

#### Scenario: Même total de grilles simples
- **WHEN** la mise est de 20 € et que des réglages « Non » jouent 1, 2 ou 5 grilles par tirage avec deux jeux Numéro7 à 2 € avec « +ou–1 »
- **THEN** ils forment un seul réglage, car le complément les amène tous à 1 tirage de 5 grilles simples pour 19 €

### Requirement: Plusieurs mises dans un test
Le système SHALL accepter de 1 à 50 mises par test, en euros entiers de 10 à 10 000 €, et jouer avec chacune les réglages qu'elle permet.

#### Scenario: Fourchette de mises
- **WHEN** un test porte sur 6 réglages, tous jouables à 110, 220 et 330 €
- **THEN** 18 résultats sont calculés, chacun avec sa mise

#### Scenario: Mise ou fourchette refusée
- **WHEN** l'utilisateur demande une mise de 5 € ou de 12 000 €, une fourchette de plus de 50 mises, un pas nul entre deux bornes différentes, ou un minimum supérieur au maximum
- **THEN** le lancement est impossible, et l'appli dit ce qu'il faut corriger

### Requirement: Changement de prix pendant l'historique
Le nombre de tirages d'un essai et son complément SHALL être fixés avec les prix les plus élevés de l'historique, pour ne jamais dépasser la mise. Chaque tirage est payé au prix de sa date, et la mise réelle affichée est la moyenne des essais.

#### Scenario: Prix passé de 3 € à 3,50 €
- **WHEN** le prix d'un réglage est passé de 3 € à 3,50 € et que la mise demandée est 350 €
- **THEN** chaque essai joue 100 tirages, et chaque tirage reste joué le même nombre de fois
- **AND** aucun essai ne coûte plus de 350 €
- **AND** « finir gagnant » compare les gains de chaque essai à ce qu'il a réellement coûté

### Requirement: Réglages injouables
Le système SHALL écarter une combinaison seulement si elle est interdite par le règlement, si un tirage coûte plus que la mise, ou si un essai demanderait plus de tirages que l'historique n'en compte. Un croisement de cases que le jeu ne définit pas comme un réglage n'est pas une combinaison : il n'est ni testé, ni compté comme injouable.

#### Scenario: Combinaisons retirées
- **WHEN** des combinaisons cochées ne peuvent pas être jouées
- **THEN** l'appli affiche leur nombre pour chacune des trois raisons avant le lancement

### Requirement: Justesse démontrable
Le système SHALL fournir un contrôle qui compare les résultats du moteur aux valeurs théoriques calculées par une autre méthode, pour chaque option du jeu.

#### Scenario: Contrôle réussi
- **WHEN** le contrôle est lancé sur l'historique du 6 novembre 2019 au 28 décembre 2026, hors codes
- **THEN** le retour d'une grille simple est 0,539 € par euro joué à 0,001 près
- **AND** celui d'une grille avec 2nd tirage est 0,562 € à 0,001 près
- **AND** la part de grilles simples gagnantes est 16,7 % à 0,1 point près
- **AND** le gros gain d'une grille simple par tirage, à 330 €, est 0,122 % à 0,001 point près, et sa chance de gros lot 1 sur 127 354
- **AND** une grille de 7 numéros et 1 numéro Chance par tirage, sans complément à 330 €, a le même retour et un gros gain de 0,494 % à 0,001 point près

#### Scenario: Codes et Numéro7
- **WHEN** le contrôle porte sur un réglage avec Numéro7, codes compris
- **THEN** le retour et le gros gain concordent avec les valeurs calculées à part

### Requirement: Vitesse de calcul
Le système SHALL terminer le test de référence du Loto en moins de 60 secondes sur un ordinateur à 2 cœurs, avec le nombre de cœurs par défaut, marges d'erreur comprises.

#### Scenario: Test de référence
- **WHEN** le modèle aléatoire est testé à 330 € et 100 passages avec ces 13 réglages : grille simple en 1 et 10 exemplaires ; grilles multiples de 6 et de 7 numéros avec complément ; numéros 1 à 31 et 32 à 49 ; 2nd tirage avec 1 et 10 grilles ; Numéro7 à 1 €, sans et avec « +ou–1 », chacun sans et avec 2nd tirage ; deux jeux Numéro7 à 1 €
- **THEN** le test se termine en moins de 60 secondes

### Requirement: Test rejouable
Le système SHALL enregistrer avec chaque test ses réglages, ses mises, son nombre de passages, la version de l'historique, celle de l'appli et la version de calcul, faite de celles du moteur, du jeu et du modèle.

#### Scenario: Relance à l'identique
- **WHEN** l'utilisateur rejoue un test enregistré avec la même version de calcul
- **THEN** tous les indicateurs, marges et notes sont identiques

#### Scenario: Relance après une correction
- **WHEN** la version de calcul a changé depuis le test
- **THEN** l'appli prévient avant le lancement que les résultats peuvent différer

### Requirement: Résultats à actualiser
Le système SHALL signaler « à actualiser » tout résultat qui n'utilise pas la dernière version de l'historique, du moteur et du jeu, y compris celui d'un test rejoué sur un ancien historique, et le garder consultable avec la date de son dernier tirage. Il MUST NOT relancer de calcul sans demande de l'utilisateur.

#### Scenario: Ce qui périme un résultat
- **WHEN** l'un de ces changements a lieu après un test
- **THEN** ces résultats deviennent « à actualiser », et eux seuls :

| Changement | Résultats concernés |
|------------|---------------------|
| Tirage ajouté, corrigé ou retiré | ceux du jeu |
| Correction du jeu, ou de la liste de ses indicateurs | ceux du jeu et des jeux qui en dérivent |
| Correction du moteur | tous |

- **AND** la modification d'un modèle n'en périme aucun, car elle crée une autre version de ce modèle
