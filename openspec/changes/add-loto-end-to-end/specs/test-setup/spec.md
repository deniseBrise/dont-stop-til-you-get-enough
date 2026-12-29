# Spec Delta

## Purpose

Permet de choisir les réglages à tester sans connaissance technique, en montrant avant le lancement ce qui sera calculé et combien de temps cela prendra.

## ADDED Requirements

### Requirement: Choix par cases à cocher
L'écran Tester SHALL présenter chaque option et paramètre du jeu et du modèle sur sa propre ligne, avec toutes ses valeurs cochables, et croiser les valeurs cochées.

#### Scenario: Croisement
- **WHEN** l'utilisateur coche 2 valeurs pour le 2nd tirage et 3 pour les grilles par tirage
- **THEN** l'appli annonce 6 réglages à tester

#### Scenario: Ligne vide
- **WHEN** une ligne n'a aucune valeur cochée
- **THEN** le lancement est impossible et l'appli demande de cocher au moins une valeur sur cette ligne

### Requirement: Tout cocher
L'écran SHALL proposer sur chaque ligne de tout cocher ou de tout décocher en une action.

#### Scenario: Toutes les valeurs
- **WHEN** l'utilisateur choisit « Tout cocher » sur chaque ligne
- **THEN** toutes les combinaisons jouables du jeu sont comptées et peuvent être lancées

### Requirement: Paramètres du Loto
Pour le Loto, l'écran SHALL proposer le 2nd tirage, Numéro7, les numéros cochés par grille, les numéros Chance cochés, les grilles par tirage et les numéros jouables.

#### Scenario: Valeurs proposées
- **WHEN** l'utilisateur ouvre l'écran Tester pour le Loto
- **THEN** il peut cocher sans ou avec 2nd tirage, sans Numéro7 ou avec chacune de ses formules, 5 à 9 numéros, 1 à 10 numéros Chance, 1, 2, 5, 10, 30 ou 100 grilles, et les trois plages de numéros

### Requirement: Mise et nombre d'essais
L'écran SHALL permettre de choisir la mise par essai et le nombre de passages parmi 1, 10, 100 et 1 000, en indiquant le nombre d'essais et la précision à en attendre.

#### Scenario: Choix de la précision
- **WHEN** l'utilisateur choisit 100 passages avec 1 119 tirages
- **THEN** l'écran indique 111 900 essais par réglage et une précision adaptée à la comparaison

### Requirement: Résumé avant lancement
L'écran SHALL afficher en continu le nombre de réglages, les combinaisons injouables avec leurs raisons et la durée estimée sur la machine.

#### Scenario: Estimation de durée
- **WHEN** l'utilisateur modifie une case, la mise ou le nombre de passages
- **THEN** le nombre de réglages et la durée estimée sont mis à jour en moins d'une seconde

#### Scenario: Test très long
- **WHEN** la durée estimée dépasse 10 minutes
- **THEN** l'appli le signale et laisse l'utilisateur lancer le test

### Requirement: Suivi des tests
L'écran SHALL lister les tests en attente, en cours, en pause, arrêtés et terminés, avec leur avancement et un accès à leurs résultats.

#### Scenario: Test terminé
- **WHEN** un test se termine
- **THEN** il apparaît comme terminé avec un lien vers la comparaison de ses réglages
