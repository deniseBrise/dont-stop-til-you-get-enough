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

#### Scenario: Repère nul
- **WHEN** un seuil de gros gain très élevé donne un repère égal à zéro
- **THEN** cet indicateur est retiré de la note de tous les réglages, avec une mention visible
- **AND** l'appli propose de baisser le seuil ou d'augmenter la mise

### Requirement: Tous les indicateurs comptent
La note SHALL prendre en compte tous les indicateurs calculés pour le réglage, avec un poids d'au moins 5 % chacun, sauf un indicateur dont le repère est nul.

#### Scenario: Curseur au minimum
- **WHEN** l'utilisateur baisse un poids au minimum
- **THEN** l'indicateur garde 5 % de la note et les autres poids sont ajustés pour totaliser 100 %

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

#### Scenario: Poids modifiés
- **WHEN** l'utilisateur change un poids
- **THEN** la marge de la note est mise à jour sans relancer de calcul

### Requirement: Rangs et égalités
Le rang d'un réglage SHALL être 1 plus le nombre de réglages nettement meilleurs, c'est-à-dire dont la note le dépasse de plus que leur marge combinée. Les réglages de même rang sont « ex æquo ».

#### Scenario: Écart trop faible
- **WHEN** deux réglages ont 55,7 et 55,2 avec une marge combinée de 0,8
- **THEN** ils portent le même rang avec la mention « ex æquo »

#### Scenario: Trois réglages proches
- **WHEN** trois réglages ont 56,0, 55,5 et 55,0 avec une marge combinée de 0,8 pour chaque paire
- **THEN** les deux premiers sont 1ers ex æquo et le troisième est 2e

### Requirement: Réglage incertain
Le système SHALL afficher « incertain » à la place du rang quand la marge d'un réglage laisse possibles plus de 40 % des places, et au moins 3 places.

#### Scenario: Marge très large
- **WHEN** un réglage peut se trouver entre la 3e et la 11e place sur 13
- **THEN** son rang est « incertain » et sa note reste affichée avec sa marge

### Requirement: Réglage battu
Le système SHALL signaler comme « battu » un réglage dont tous les indicateurs sont inférieurs, au-delà des marges, à ceux d'un même autre réglage affiché à mise égale.

#### Scenario: Signification affichée
- **WHEN** l'écran signale des réglages battus
- **THEN** une phrase explique ce que « battu » signifie, à côté du filtre qui permet de les masquer

#### Scenario: Constat sans conséquence
- **WHEN** un réglage est signalé comme battu
- **THEN** il reste affiché par défaut, testable et utilisable pour prédire

#### Scenario: Mise différente
- **WHEN** un réglage porte la mention « mise différente »
- **THEN** il ne rend aucun autre réglage battu et n'est pas signalé comme battu
