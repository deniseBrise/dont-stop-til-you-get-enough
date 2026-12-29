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

#### Scenario: Valeurs nulles
- **WHEN** un indicateur vaut zéro pour le réglage et pour le repère
- **THEN** sa note partielle est 50

### Requirement: Tous les indicateurs comptent
La note SHALL prendre en compte tous les indicateurs calculés pour le réglage, avec un poids d'au moins 5 % chacun.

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

### Requirement: Rangs et égalités
Le système SHALL classer un réglage derrière un autre seulement si l'écart de leurs notes dépasse leur marge d'erreur combinée. Les autres sont « ex æquo ».

#### Scenario: Écart trop faible
- **WHEN** deux réglages ont 55,7 et 55,2 avec une marge combinée de 0,8
- **THEN** ils portent le même rang avec la mention « ex æquo »

### Requirement: Réglage incertain
Le système SHALL afficher « incertain » à la place du rang quand la marge d'un réglage laisse possibles plus de 40 % des places, et au moins 3 places.

#### Scenario: Marge très large
- **WHEN** un réglage peut se trouver entre la 3e et la 11e place sur 13
- **THEN** son rang est « incertain » et sa note reste affichée avec sa marge

### Requirement: Réglage battu
Le système SHALL signaler comme « battu » un réglage dont tous les indicateurs sont inférieurs, au-delà des marges, à ceux d'un même autre réglage affiché à mise égale.

#### Scenario: Constat sans conséquence
- **WHEN** un réglage est signalé comme battu
- **THEN** il reste affiché par défaut, testable et utilisable pour prédire

#### Scenario: Mise différente
- **WHEN** un réglage porte la mention « mise différente »
- **THEN** il ne rend aucun autre réglage battu et n'est pas signalé comme battu
