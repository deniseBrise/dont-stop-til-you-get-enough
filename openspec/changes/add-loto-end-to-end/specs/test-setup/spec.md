# Spec Delta

## Purpose

Permet de choisir les réglages à tester sans connaissance technique, en montrant avant le lancement ce qui sera calculé et combien de temps cela prendra.

## ADDED Requirements

### Requirement: Choix par cases à cocher
L'écran Tester SHALL présenter chaque option et paramètre du jeu et du modèle sur sa propre ligne, avec toutes ses valeurs cochables, et croiser les valeurs cochées. Chaque ligne SHALL permettre de tout cocher ou de tout décocher en une action.

#### Scenario: Croisement
- **WHEN** l'utilisateur coche 2 valeurs pour le 2nd tirage, 3 pour les grilles par tirage, « non » seul pour les grilles multiples et une seule valeur sur les autres lignes
- **THEN** l'appli annonce 6 réglages à tester

#### Scenario: Toutes les valeurs
- **WHEN** l'utilisateur choisit « Tout cocher » sur chaque ligne
- **THEN** toutes les combinaisons jouables du jeu sont comptées et peuvent être lancées

#### Scenario: Ligne vide
- **WHEN** une ligne n'a aucune valeur cochée
- **THEN** le lancement est impossible et l'appli demande de cocher au moins une valeur sur cette ligne

### Requirement: Options du jeu et paramètres du modèle séparés
L'écran SHALL présenter dans deux groupes distincts ce que le joueur choisit sur son bulletin et ce qui règle le modèle de prédiction, avec une phrase d'explication pour chaque paramètre du modèle.

#### Scenario: Paramètre du modèle
- **WHEN** l'utilisateur consulte « Numéros tirés par le modèle »
- **THEN** ce paramètre se trouve sous le modèle aléatoire
- **AND** l'écran précise que ce n'est pas une option de la FDJ

### Requirement: Grille à saisir
Quand un modèle attend une grille de l'utilisateur, comme la grille fixe, l'écran SHALL présenter les numéros du jeu à cocher, comme sur un bulletin. Chaque grille validée SHALL devenir une valeur cochable, gardée pour les tests suivants. L'utilisateur peut la retirer de la liste, sans effacer ses résultats.

#### Scenario: Deux grilles saisies
- **WHEN** l'utilisateur choisit la grille fixe, saisit deux grilles simples et garde une seule valeur cochée sur les autres lignes
- **THEN** l'appli annonce 2 réglages à tester
- **AND** ces deux grilles lui sont encore proposées à la prochaine ouverture

#### Scenario: Grille incomplète ou interdite
- **WHEN** il coche 4 numéros, ou 9 numéros et 2 numéros Chance
- **THEN** la grille ne peut pas être validée, et l'appli dit ce qu'il faut corriger

#### Scenario: Changement de modèle
- **WHEN** l'utilisateur passe du modèle aléatoire à la grille fixe
- **THEN** seuls les paramètres du modèle changent, et les options du jeu cochées le restent

### Requirement: Paramètres du Loto
Pour le Loto, l'écran SHALL proposer comme options du jeu le 2nd tirage, Numéro7, les grilles multiples, les numéros cochés par grille multiple, ses numéros Chance et les grilles par tirage.

#### Scenario: Valeurs proposées
- **WHEN** l'utilisateur ouvre l'écran Tester pour le Loto
- **THEN** il peut cocher sans ou avec 2nd tirage, chacune des 15 formules de Numéro7 dont « aucun jeu », grilles multiples « non », « oui » ou « uniquement », 5 à 9 numéros, 1 à 10 numéros Chance, et 1, 2, 5, 10, 30 ou 100 grilles

#### Scenario: Valeurs cochées au départ
- **WHEN** l'utilisateur ouvre cet écran sans avoir rien modifié
- **THEN** sont cochés : sans et avec 2nd tirage, « aucun jeu » et « 1 € avec +ou–1 » pour Numéro7, « non » pour les grilles multiples, 1 et 10 grilles, et le modèle aléatoire avec tous les numéros
- **AND** la mise va de 110 à 330 € par pas de 110 €, avec 100 passages : 8 réglages et 24 résultats à calculer
- **AND** si l'utilisateur ajoute « oui » ou « uniquement », il trouve 7 numéros et 1 numéro Chance déjà cochés

#### Scenario: Grilles simples seulement
- **WHEN** seule la valeur « non » est cochée pour les grilles multiples
- **THEN** les lignes des numéros cochés et des numéros Chance ne sont pas affichées, et n'empêchent pas le lancement

#### Scenario: Grilles simples et multiples
- **WHEN** l'utilisateur coche « non » et « oui », 7 numéros, 1 et 2 numéros Chance, et une seule valeur sur les autres lignes
- **THEN** l'appli annonce 3 réglages : la grille simple et les deux grilles multiples

#### Scenario: Aucune combinaison
- **WHEN** l'utilisateur ne coche que « uniquement » pour les grilles multiples, avec 5 numéros et 1 numéro Chance
- **THEN** l'appli annonce 0 réglage et le lancement est impossible
- **AND** elle explique que c'est une grille simple, à tester avec la valeur « non »

### Requirement: Liste de réglages préparée
Quand un test est préparé depuis la vue des réglages à compléter, l'écran SHALL afficher la liste exacte de ses réglages à la place des cases. La mise et le nombre de passages sont ceux de cette vue, et ne se modifient qu'en renonçant à la liste pour revenir aux cases.

#### Scenario: Réglages manquants
- **WHEN** l'utilisateur arrive avec 38 réglages manquants
- **THEN** l'écran indique « 38 réglages choisis », permet de consulter leur liste et affiche la durée estimée

### Requirement: Mise unique ou fourchette
L'écran SHALL permettre de saisir une mise, ou une fourchette avec un minimum, un maximum et un pas, et afficher la liste des mises obtenues.

#### Scenario: Fourchette
- **WHEN** l'utilisateur saisit de 110 € à 330 € par pas de 110 €
- **THEN** l'écran affiche 110, 220 et 330 €
- **AND** le nombre de résultats à calculer est la somme des réglages jouables à chacune des trois mises, sans les doublons

#### Scenario: Pas qui ne tombe pas juste
- **WHEN** l'utilisateur saisit de 100 € à 330 € par pas de 100 €
- **THEN** l'écran affiche 100, 200 et 300 €, et la mise de 330 € n'est pas testée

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

### Requirement: Résumé avant lancement
L'écran SHALL afficher en continu le nombre de réglages et de résultats à calculer, les combinaisons injouables avec leurs raisons et la durée estimée sur la machine, sans jouer aucun essai.

#### Scenario: Estimation de durée
- **WHEN** l'utilisateur modifie une case, la mise ou le nombre de passages
- **THEN** le nombre de réglages et la durée estimée sont mis à jour en moins d'une seconde
- **AND** la durée distingue le temps des premiers résultats et celui du test complet, marges comprises

#### Scenario: Première estimation
- **WHEN** aucun test n'a encore été lancé sur cette machine
- **THEN** la durée vient d'un ordre de grandeur déclaré par le modèle et porte la mention « approximative »

#### Scenario: Test trop court pour classer
- **WHEN** le modèle ne déclare pas sa loi et que le test prévu est trop court pour des marges fiables
- **THEN** l'écran prévient avant le lancement que les réglages ne seront pas classés

#### Scenario: Test très long
- **WHEN** la durée estimée dépasse 10 minutes
- **THEN** l'appli le signale et laisse l'utilisateur lancer le test

### Requirement: Suivi des tests
L'écran SHALL lister les tests en attente, en cours, en pause, arrêtés et terminés, avec leur avancement, un accès à leurs résultats et une action pour les rejouer. Les calculs longs demandés pour une prédiction y figurent aussi.

#### Scenario: Test terminé
- **WHEN** un test se termine
- **THEN** il apparaît comme terminé avec un lien vers la comparaison de ses réglages

#### Scenario: Rejouer un test
- **WHEN** l'utilisateur choisit de rejouer un test enregistré
- **THEN** l'écran affiche ses réglages, ses mises, ses passages, sa version de l'historique et la durée estimée
- **AND** un nouveau test démarre après confirmation, avec les mêmes passages
