# Spec Delta

## Purpose

Résume les indicateurs en une note comparable et honnête, selon l'objectif du joueur, sans départager des réglages que les données ne départagent pas.

## ADDED Requirements

### Requirement: Note sur 100
Le système SHALL donner à chaque réglage une note de 0 à 100, moyenne pondérée des notes partielles `100 × valeur / (valeur + repère)` de tous ses indicateurs.

#### Scenario: Résultat du repère
- **WHEN** un réglage a les mêmes indicateurs que le repère
- **THEN** sa note est 50

#### Scenario: Résultat exceptionnel
- **WHEN** un indicateur vaut 15 fois celui du repère
- **THEN** sa note partielle est 94
- **AND** aucune note ne dépasse 100

### Requirement: Tous les indicateurs comptent
La note SHALL prendre en compte tous les indicateurs calculés pour le réglage, avec un poids d'au moins 5 % chacun.

#### Scenario: Curseur au minimum
- **WHEN** l'utilisateur baisse un poids au minimum
- **THEN** l'indicateur garde 5 % de la note et les autres poids sont ajustés pour totaliser 100 %

### Requirement: Loterie étalon
Le repère SHALL être une loterie étalon : un ticket fictif à 2 €, le même pour tous les jeux et indépendant de tout historique. Ses lots et leurs chances MUST NOT changer d'un test à l'autre. L'appli SHALL préciser que cette loterie est fictive.

#### Scenario: Table des lots
- **WHEN** un ticket de la loterie étalon est joué
- **THEN** il gagne au plus un lot, selon cette table :

| Lot | Une chance sur |
|----:|---------------:|
| 5 000 000 € | 20 000 000 |
| 100 000 € | 2 000 000 |
| 10 000 € | 1 000 000 |
| 3 000 € | 300 000 |
| 1 000 € | 300 000 |
| 500 € | 10 000 |
| 50 € | 2 000 |
| 20 € | 200 |
| 10 € | 150 |
| 5 € | 20 |
| 2 € | 10 |

#### Scenario: Valeurs exactes
- **WHEN** le repère est calculé pour une mise de 330 €
- **THEN** il joue 165 tickets et rend 0,5075 € par euro joué
- **AND** sa part d'essais gagnants est 1,77 %, sa part récupérée médiane 31,2 % et son gros gain 0,135 %

#### Scenario: Mise réelle d'un réglage
- **WHEN** un réglage joue réellement 184,80 €
- **THEN** sa note utilise le repère de 92 tickets, le plus grand nombre que cette somme permet

#### Scenario: Petite mise
- **WHEN** la mise réelle d'un réglage est de 6 €
- **THEN** le repère joue quand même 4 tickets, afin que sa médiane ne soit pas nulle

#### Scenario: Grille simple de Loto
- **WHEN** une grille simple de Loto est testée sur l'historique réel à 10, 330 et 1 000 €
- **THEN** sa note est comprise entre 45 et 60 pour chacun des trois objectifs

### Requirement: Référence d'un indicateur propre
La loterie étalon ne connaît que les quatre indicateurs communs. Un jeu SHALL fournir pour chacun de ses indicateurs propres une valeur de référence à une mise donnée, strictement positive, qui joue le rôle du repère.

#### Scenario: Référence absente ou nulle
- **WHEN** un jeu de test déclare un indicateur propre sans valeur de référence, ou avec une référence nulle
- **THEN** le contrôle du contrat échoue et nomme cet indicateur

### Requirement: Objectifs
Le système SHALL proposer trois objectifs, qui fixent les poids des indicateurs, et permettre de modifier ces poids puis d'y revenir.

#### Scenario: Poids par défaut
- **WHEN** l'utilisateur choisit un objectif
- **THEN** les poids du retour, de la part récupérée, de « finir gagnant » et du gros gain sont 50, 30, 10 et 10 % pour « Perdre le moins possible »
- **AND** 20, 10, 60 et 10 % pour « Finir gagnant »
- **AND** 20, 10, 10 et 60 % pour « Viser un gros lot »

#### Scenario: Changement d'objectif
- **WHEN** l'utilisateur change d'objectif
- **THEN** les notes et les rangs changent sans relancer de calcul
- **AND** les indicateurs restent identiques

### Requirement: Note stable
Pour une même mise, une même version de l'historique et les mêmes poids, la note d'un réglage MUST NOT dépendre des autres réglages affichés.

#### Scenario: Ajout d'un réglage
- **WHEN** un nouveau réglage est testé et ajouté à la comparaison
- **THEN** les notes déjà affichées ne changent pas

### Requirement: Marge de la note
Le système SHALL calculer la marge de la note à partir des mêmes historiques refaits que celle des indicateurs, en gardant leurs variations communes.

#### Scenario: Indicateurs liés
- **WHEN** un historique favorable fait monter ensemble le retour, « finir gagnant » et le gros gain
- **THEN** la marge de la note reflète cette hausse commune

#### Scenario: Plus d'essais
- **WHEN** le nombre de passages est multiplié par 10
- **THEN** la part de la marge de la note due aux essais diminue, comme pour les indicateurs

#### Scenario: Gros gain jamais observé
- **WHEN** la loi des grilles n'est pas connue, qu'aucun des 111 900 essais à 330 € ne touche un gros gain et que l'objectif est « Viser un gros lot »
- **THEN** la marge de la note est d'au moins 1,16 point : la marge de 3 essais donne 1,95 sur 100 à cet indicateur, qui compte pour 60 %

#### Scenario: Poids modifiés
- **WHEN** l'utilisateur change un poids
- **THEN** la marge de la note est mise à jour sans relancer de calcul

### Requirement: Marge combinée
La marge combinée de deux réglages SHALL être la racine carrée de la somme des carrés de leurs marges s'ils ont le même modèle avec les mêmes paramètres du modèle, et la somme de leurs marges sinon.

#### Scenario: Même modèle
- **WHEN** deux réglages du modèle aléatoire sur tous les numéros ont chacun une marge de 0,6
- **THEN** leur marge combinée est 0,85

#### Scenario: Plages de numéros différentes
- **WHEN** un réglage joue les numéros 1 à 31 et l'autre 32 à 49, chacun avec une marge de 0,6
- **THEN** leur marge combinée est 1,2

### Requirement: Réglages classés
Le système SHALL classer séparément les réglages de chaque mise demandée. Seuls ceux dont les marges sont calculées et fiables reçoivent un rang et comptent dans le rang ou la mention « battu » des autres. Dans une réunion de tests, ceux calculés avec une ancienne version de leur modèle n'en reçoivent pas et ne comptent pas non plus. Un réglage « affiché » est un réglage réuni dans la comparaison, même masqué par un filtre : masquer des lignes MUST NOT changer un rang ni une mention.

#### Scenario: Grille chanceuse non fiable
- **WHEN** un réglage à « marge non fiable » a la meilleure note
- **THEN** il est affiché sans rang et le meilleur réglage fiable est 1er

#### Scenario: Ancienne version d'un modèle
- **WHEN** une réunion de tests contient un réglage calculé avec une ancienne version de son modèle, et qu'il a la meilleure note
- **THEN** il est affiché sans rang et le meilleur réglage à jour est 1er

#### Scenario: Lignes masquées
- **WHEN** l'utilisateur masque les réglages battus ou filtre une option
- **THEN** les rangs et les mentions « ex æquo », « incertain » et « battu » des lignes restantes ne changent pas

#### Scenario: Plusieurs mises
- **WHEN** des réglages à 110, 220 et 330 € sont affichés ensemble
- **THEN** chaque mise a son propre classement

#### Scenario: Mise différente
- **WHEN** la mise demandée est 330 € et qu'un réglage « Uniquement » ne joue que 184,80 €
- **THEN** il est classé avec les autres, avec la mention « mise différente » et une note calculée par rapport au repère à 184,80 €

### Requirement: Rangs et égalités
Le rang d'un réglage SHALL être 1 plus le nombre de réglages nettement meilleurs, c'est-à-dire dont la note le dépasse de plus que leur marge combinée. Il MUST NOT être meilleur que celui d'un réglage mieux noté. Les réglages de même rang sont « ex æquo ».

#### Scenario: Écart trop faible
- **WHEN** deux réglages ont 56,0 et 55,2 avec une marge combinée de 0,85
- **THEN** ils portent le même rang avec la mention « ex æquo »

#### Scenario: Écart suffisant
- **WHEN** deux réglages ont 56,0 et 55,0 avec une marge combinée de 0,85
- **THEN** le second est classé derrière le premier

#### Scenario: Trois réglages proches
- **WHEN** trois réglages ont 56,0, 55,5 et 55,0 avec une marge combinée de 0,8 pour chaque paire
- **THEN** les deux premiers sont 1ers ex æquo et le troisième est 2e

#### Scenario: Marges combinées différentes
- **WHEN** A et B, sur tous les numéros, ont 56,0 et 55,1, que X, sur les numéros 1 à 31, a 55,0, et que toutes les marges valent 0,6
- **THEN** A est 1er, et B et X sont 2es ex æquo, bien que X ne soit pas nettement derrière A

### Requirement: Classement provisoire
Tant que des réglages affichés attendent leur marge, le système SHALL présenter les rangs comme provisoires et indiquer combien de réglages ne sont pas encore classés.

#### Scenario: Test arrêté avant les marges
- **WHEN** 5 réglages sur 8 ont leur marge et que le test est arrêté
- **THEN** le classement porte la mention « provisoire, 3 réglages non classés »

#### Scenario: Marge impossible à calculer
- **WHEN** le test est terminé et que la marge d'un réglage n'a pas pu être calculée
- **THEN** le classement n'est pas provisoire, et l'appli indique qu'un réglage n'a pas pu être classé

### Requirement: Réglage incertain
Le système SHALL afficher « incertain » à la place du rang quand plus de 40 % des places, et au moins 5, restent possibles pour un réglage. Les places possibles vont de son rang à la dernière place, moins le nombre de réglages nettement moins bons que lui.

#### Scenario: Marge très large
- **WHEN** un réglage peut se trouver entre la 3e et la 11e place sur 13
- **THEN** son rang est « incertain » et sa note reste affichée avec sa marge

### Requirement: Réglage battu
Le système SHALL signaler comme « battu » un réglage dont tous les indicateurs retenus dans la note sont inférieurs, au-delà de leur marge combinée, à ceux d'un même autre réglage affiché, à mise égale : la mise demandée est la même, et les mises réelles, au prix le plus élevé, s'écartent au plus de 5 % de la plus grande. Seul un réglage classé, même « incertain », peut être signalé ainsi.

#### Scenario: Signification affichée
- **WHEN** l'écran signale des réglages battus
- **THEN** une phrase explique ce que « battu » signifie, à côté du filtre qui permet de les masquer

#### Scenario: Constat sans conséquence
- **WHEN** un réglage est signalé comme battu
- **THEN** il reste affiché par défaut, testable et utilisable pour prédire

#### Scenario: Marge non fiable
- **WHEN** un réglage à « marge non fiable » a tous ses indicateurs inférieurs à ceux d'un réglage classé
- **THEN** il est affiché sans rang et n'est pas signalé comme battu, car ses marges ne permettent pas de conclure

#### Scenario: Mises réelles éloignées
- **WHEN** la mise demandée est 330 €, qu'un réglage « Uniquement » joue 184,80 € et qu'un autre réglage joue 330 €
- **THEN** aucun des deux ne rend l'autre battu

#### Scenario: Mises réelles égales
- **WHEN** la mise demandée est 10 € et que deux réglages jouent chacun 8,80 €, donc avec la mention « mise différente »
- **THEN** l'un est signalé comme battu si tous ses indicateurs sont inférieurs à ceux de l'autre au-delà des marges combinées
