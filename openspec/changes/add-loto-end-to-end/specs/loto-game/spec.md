# Spec Delta

## Purpose

Décrit le Loto de la FDJ tel qu'il se joue réellement : combinaisons, options, prix et gains officiels, pour que les tests portent sur le vrai jeu.

## ADDED Requirements

### Requirement: Grille simple
Le système SHALL modéliser une grille simple comme 5 numéros différents de 1 à 49 et 1 numéro Chance de 1 à 10, au prix de 2,20 € par tirage.

#### Scenario: Coût d'une grille simple
- **WHEN** un réglage joue 1 grille simple sans option
- **THEN** chaque tirage coûte 2,20 €

### Requirement: Grilles multiples
Le système SHALL accepter les grilles multiples admises par le règlement, et les décomposer en combinaisons simples pour leur coût comme pour leurs gains.

#### Scenario: Limites du règlement
- **WHEN** les combinaisons autorisées sont listées
- **THEN** ce sont la grille simple, et des grilles multiples de 5 ou 6 numéros avec 1 à 10 numéros Chance, 7 numéros avec 1 à 8, 8 numéros avec 1 à 3, ou 9 numéros avec 1 seul

#### Scenario: Coût d'une grille de 7 numéros
- **WHEN** un réglage joue 1 grille de 7 numéros et 2 numéros Chance
- **THEN** elle vaut 42 combinaisons simples et coûte 92,40 € par tirage

#### Scenario: Cumul des gains
- **WHEN** 4 des 6 numéros d'une grille multiple sont tirés, sans le numéro Chance
- **THEN** le gain est la somme de 2 combinaisons à 4 bons numéros et de 4 combinaisons à 3 bons numéros

### Requirement: Option Grilles multiples
Le système SHALL proposer une option « Grilles multiples » à trois valeurs. « Non » joue des grilles simples. « Oui » joue des grilles multiples, puis des grilles simples en complément avec l'argent qui reste. « Uniquement » joue des grilles multiples sans complément. Une grille de 5 numéros et 1 numéro Chance est une grille simple, jamais une grille multiple : avec « Oui » ou « Uniquement », ce croisement n'est pas un réglage.

#### Scenario: Complément avec options
- **WHEN** un réglage « Oui » comprend le 2nd tirage et un jeu Numéro7
- **THEN** chaque grille du complément a aussi le 2nd tirage et coûte 3 €
- **AND** aucun jeu Numéro7 n'est ajouté

#### Scenario: Explication de l'option
- **WHEN** l'utilisateur consulte l'aide de cette option
- **THEN** il lit qu'une grille de 7 numéros et 1 numéro Chance équivaut à 21 grilles simples, qui ont toujours au moins 3 numéros en commun
- **AND** qu'elles gagnent ou perdent donc souvent ensemble : le retour moyen est le même, mais les résultats sont plus extrêmes

### Requirement: Gains du tirage principal
Le système SHALL payer chaque combinaison simple au plus haut rang atteint, avec le montant publié pour ce rang à ce tirage.

#### Scenario: Rangs de gain
- **WHEN** une combinaison est comparée à un tirage
- **THEN** les rangs 1 à 9 correspondent à 5+Chance, 5, 4+Chance, 4, 3+Chance, 3, 2+Chance, 2, puis 0 ou 1 numéro avec Chance

#### Scenario: Aucun gain
- **WHEN** une combinaison a 0 ou 1 bon numéro sans le numéro Chance
- **THEN** elle ne rapporte rien au tirage principal

### Requirement: Option 2nd tirage
Le système SHALL évaluer l'option 2nd tirage au prix de 0,80 € par combinaison de 5 numéros, sans tenir compte des numéros Chance, avec les gains publiés de ce tirage.

#### Scenario: Grille multiple avec 2nd tirage
- **WHEN** un réglage joue 6 numéros et 3 numéros Chance avec 2nd tirage
- **THEN** le tirage principal coûte 39,60 € et le 2nd tirage 4,80 €

#### Scenario: Gains du 2nd tirage
- **WHEN** une combinaison a 2, 3, 4 ou 5 bons numéros au 2nd tirage
- **THEN** le gain publié du rang correspondant s'ajoute à celui du tirage principal

### Requirement: Option Numéro7
Le système SHALL évaluer 1 ou 2 jeux Numéro7 par tirage, chacun à 1 € ou 2 €, avec ou sans l'option « +ou–1 » qui double sa mise, selon les gains et probabilités du règlement.

#### Scenario: Coût de Numéro7
- **WHEN** un réglage ajoute 1 jeu Numéro7 à 2 € avec « +ou–1 »
- **THEN** chaque tirage coûte 4 € de plus

#### Scenario: Deux jeux différents
- **WHEN** les formules de Numéro7 sont listées
- **THEN** elles sont 15 : aucun jeu, 4 formules à un jeu et 10 à deux jeux, identiques ou non

#### Scenario: Retour théorique
- **WHEN** le retour de Numéro7 est calculé sur la table du règlement
- **THEN** un jeu à 1 € sans « +ou–1 », payé 1 €, rend 0,566 € en moyenne
- **AND** un jeu à 1 € avec « +ou–1 », payé 2 €, rend 1,230 € en moyenne
- **AND** les jeux à 2 € rendent le double pour une mise double

### Requirement: Codes Loto
Le système SHALL inclure le tirage au sort des codes dans les gains de chaque combinaison simple, et SHALL signaler que la chance de gagner est estimée.

#### Scenario: Estimation affichée
- **WHEN** un résultat du Loto comprend les gains des codes
- **THEN** l'appli indique que le nombre de codes en jeu est estimé à partir du nombre de gagnants

### Requirement: Calendrier du Loto
Le système SHALL connaître les jours de tirage du Loto, lundi, mercredi et samedi, et l'heure limite de prise de jeu, 20 h 15 à l'heure de Paris.

#### Scenario: Prochains tirages
- **WHEN** le dernier tirage connu est celui du lundi 28 décembre 2026
- **THEN** les trois suivants sont ceux des 30 décembre 2026, 2 janvier 2027 et 4 janvier 2027

#### Scenario: Soir de tirage
- **WHEN** il est 23 h à Paris un lundi de tirage
- **THEN** le prochain tirage est celui du mercredi, quel que soit le fuseau horaire de la machine

### Requirement: Façons de jouer non modélisées
Le système SHALL indiquer les façons de jouer qui ne sont pas proposées, et pourquoi : « Jeu en groupe », « Packs MultiChances », et mélange de grilles multiples de formes différentes sur un même tirage.

#### Scenario: Consultation des options
- **WHEN** l'utilisateur ouvre l'aide des options du Loto
- **THEN** il lit que les deux premières partagent entre joueurs des combinaisons déjà couvertes par les grilles simples et multiples
- **AND** que les grilles multiples d'un réglage ont toutes la même forme, chaque forme pouvant être testée séparément
