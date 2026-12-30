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

### Requirement: Options du jeu et paramètres du modèle séparés
L'écran SHALL présenter dans deux groupes distincts ce que le joueur choisit sur son bulletin et ce qui règle le modèle de prédiction, avec une phrase d'explication pour chaque paramètre du modèle.

#### Scenario: Paramètre du modèle
- **WHEN** l'utilisateur consulte « Numéros tirés par le modèle »
- **THEN** ce paramètre se trouve sous le modèle aléatoire
- **AND** l'écran précise que ce n'est pas une option de la FDJ

### Requirement: Paramètres du Loto
Pour le Loto, l'écran SHALL proposer comme options du jeu le 2nd tirage, Numéro7, les numéros cochés par grille, les numéros Chance cochés et les grilles par tirage.

#### Scenario: Valeurs proposées
- **WHEN** l'utilisateur ouvre l'écran Tester pour le Loto
- **THEN** il peut cocher sans ou avec 2nd tirage, chacune des 15 formules de Numéro7 dont « aucun jeu », 5 à 9 numéros, 1 à 10 numéros Chance, et 1, 2, 5, 10, 30 ou 100 grilles

### Requirement: Liste de réglages préparée
Quand un test est préparé depuis la vue des réglages à compléter, l'écran SHALL afficher la liste exacte de ses réglages à la place des cases, et permettre d'y renoncer pour revenir aux cases.

#### Scenario: Réglages manquants
- **WHEN** l'utilisateur arrive avec 38 réglages manquants
- **THEN** l'écran indique « 38 réglages choisis », permet de consulter leur liste et affiche la durée estimée

### Requirement: Mise unique ou fourchette
L'écran SHALL permettre de saisir une mise, ou une fourchette avec un minimum, un maximum et un pas, et afficher la liste des mises obtenues.

#### Scenario: Fourchette
- **WHEN** l'utilisateur saisit de 110 € à 330 € par pas de 110 €
- **THEN** l'écran affiche 110, 220 et 330 €
- **AND** le nombre de résultats à calculer est multiplié par 3

#### Scenario: Mise unique
- **WHEN** le minimum et le maximum sont égaux
- **THEN** une seule mise est testée

#### Scenario: Pas trop petit
- **WHEN** l'utilisateur saisit de 10 € à 10 000 € par pas de 10 €
- **THEN** l'écran indique le nombre de mises obtenues, la limite de 50 et demande d'augmenter le pas

### Requirement: Nombre d'essais
L'écran SHALL permettre de choisir le nombre de passages parmi 1, 10, 100 et 1 000, en indiquant le nombre d'essais et la précision à en attendre.

#### Scenario: Choix de la précision
- **WHEN** l'utilisateur choisit 100 passages avec 1 119 tirages
- **THEN** l'écran indique 111 900 essais par réglage et une précision adaptée à la comparaison

### Requirement: Seuil de gros gain
L'écran SHALL permettre de choisir le seuil de gros gain du test, de 100 € à 10 000 000 €, à 1 000 € par défaut.

#### Scenario: Seuil hors bornes
- **WHEN** l'utilisateur saisit 0 €
- **THEN** l'écran refuse la valeur et rappelle les bornes

#### Scenario: Autre seuil
- **WHEN** l'utilisateur saisit 5 000 €
- **THEN** le test est lancé avec ce seuil
- **AND** l'écran rappelle que ses résultats ne pourront être réunis qu'avec des tests au même seuil

### Requirement: Résumé avant lancement
L'écran SHALL afficher en continu le nombre de réglages et de résultats à calculer, les combinaisons injouables avec leurs raisons et la durée estimée sur la machine.

#### Scenario: Estimation de durée
- **WHEN** l'utilisateur modifie une case, la mise ou le nombre de passages
- **THEN** le nombre de réglages et la durée estimée sont mis à jour en moins d'une seconde
- **AND** la durée distingue le temps des premiers résultats et celui du test complet, repère et marges compris

#### Scenario: Aucun calcul pour estimer
- **WHEN** aucun test n'a encore été lancé sur cette machine
- **THEN** la durée vient d'un ordre de grandeur déclaré par le modèle et porte la mention « approximative »
- **AND** aucun essai n'est joué avant le lancement

#### Scenario: Test trop court pour classer
- **WHEN** le modèle ne déclare pas sa loi et que le test prévu est trop court pour des marges fiables
- **THEN** l'écran prévient avant le lancement que les réglages ne seront pas classés

#### Scenario: Test très long
- **WHEN** la durée estimée dépasse 10 minutes
- **THEN** l'appli le signale et laisse l'utilisateur lancer le test

### Requirement: Suivi des tests
L'écran SHALL lister les tests en attente, en cours, en pause, arrêtés et terminés, avec leur avancement, un accès à leurs résultats et une action pour les rejouer.

#### Scenario: Test terminé
- **WHEN** un test se termine
- **THEN** il apparaît comme terminé avec un lien vers la comparaison de ses réglages

#### Scenario: Rejouer un test
- **WHEN** l'utilisateur choisit de rejouer un test enregistré
- **THEN** l'écran affiche ses réglages, ses mises, ses passages, son seuil, sa version de l'historique et la durée estimée
- **AND** un nouveau test démarre après confirmation, avec la même graine
