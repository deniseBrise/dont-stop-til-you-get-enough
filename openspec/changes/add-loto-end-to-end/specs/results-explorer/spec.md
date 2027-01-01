# Spec Delta

## Purpose

Donne accès à tous les résultats calculés, au-delà du classement, et montre ce qui n'a pas encore été testé pour éviter de conclure sur une exploration partielle.

## ADDED Requirements

### Requirement: Tableau de toutes les données
L'écran Comparer SHALL donner accès à « Toutes les données » : tous les résultats enregistrés du jeu choisi dans un seul tableau, un résultat par ligne, avec une colonne par paramètre, par indicateur et par marge, ainsi que la note pour l'objectif courant, la mise demandée et la mise réelle, le nombre d'essais, le test, sa date, la version du modèle et celle de l'historique.

#### Scenario: Résultats de plusieurs tests
- **WHEN** l'utilisateur ouvre « Toutes les données » après plusieurs tests
- **THEN** leurs résultats figurent dans le même tableau et chaque ligne indique son test

#### Scenario: Jeu ou modèle retiré
- **WHEN** le fichier d'un jeu ou d'un modèle testé a été retiré, ou ne se charge plus
- **THEN** ses résultats restent affichés, triables et filtrables, avec une mention qui le dit

#### Scenario: Détail des essais
- **WHEN** l'utilisateur cherche le résultat de chaque essai
- **THEN** l'écran indique que les essais sont regroupés par tranche de gain, et affiche cette répartition pour le réglage choisi

### Requirement: Tri et filtres
Chaque colonne SHALL être triable et filtrable, par valeurs pour un paramètre et par intervalle pour un nombre. Les filtres SHALL se combiner.

#### Scenario: Filtres combinés
- **WHEN** l'utilisateur filtre « 2nd tirage : avec » et « retour supérieur à 0,58 € »
- **THEN** seules les lignes remplissant les deux conditions restent, avec leur nombre
- **AND** une action retire tous les filtres

#### Scenario: Résultat commun à plusieurs choix
- **WHEN** un résultat à 20 € vaut à la fois pour 1, 2 et 5 grilles par tirage, et que l'utilisateur filtre l'une de ces trois valeurs
- **THEN** il reste affiché, même si cette valeur n'était pas cochée dans son test
- **AND** la couverture le compte comme testé pour chacune des trois

#### Scenario: Colonnes choisies
- **WHEN** l'utilisateur masque ou déplace une colonne
- **THEN** son choix est conservé à la prochaine ouverture

### Requirement: Grand nombre de résultats
Le tableau SHALL rester utilisable avec 1 500 000 résultats, le double du plus grand test possible au Loto : tous les réglages avec 50 mises.

#### Scenario: Tri d'un très grand tableau
- **WHEN** l'utilisateur trie ou filtre une colonne, note comprise
- **THEN** les lignes affichées sont à jour en moins de 3 secondes avec 700 000 résultats, et en moins de 10 secondes avec 1 500 000
- **AND** l'écran indique que le tri est en cours

### Requirement: Couverture des tests
L'écran Comparer SHALL aussi donner accès aux « Réglages à compléter ». Pour un jeu, la version installée d'un modèle, une mise et un nombre de passages, cette vue SHALL montrer pour chaque valeur de chaque paramètre combien de réglages jouables ont été testés, en commençant par les valeurs les moins représentées. Un modèle à grilles saisies n'y figure pas, car ses réglages dépendent des grilles de l'utilisateur.

#### Scenario: Valeur peu testée
- **WHEN** 2 réglages sur 40 ont été testés avec 7 numéros cochés, et 30 sur 40 avec 5
- **THEN** la valeur « 7 numéros » apparaît avant « 5 numéros », avec « 2 sur 40 »

#### Scenario: État d'un réglage
- **WHEN** la couverture compte un réglage, où « à jour » veut dire sur la dernière version de l'historique, avec les versions actuelles du moteur et du jeu
- **THEN** elle lui donne le premier état qui convient, de haut en bas :

| État | Quand | « Calculer les manquants » |
|------|-------|----------------------------|
| Testé | Son résultat et ses marges sont à jour | non |
| Déjà prévu | Un test en cours, en pause ou en attente doit encore calculer ce résultat ou ses marges, à jour | non |
| En échec | Un test à jour l'a marqué « en échec », ou n'a pas pu calculer ses marges | non, mais l'appli permet de le réessayer à part, sauf si le contrôle a refusé le modèle |
| À actualiser | Il a un résultat, mais pas à jour | oui |
| Manquant | Tous les autres cas : jamais testé avec cette version du modèle, testé avec un autre nombre de passages, ou test arrêté avant ses marges | oui |

- **AND** un changement de prix, qui modifie le nombre de tirages d'un essai, laisse le réglage « à actualiser », et non « manquant »
- **AND** si un test à jour, qui peut encore être repris, a été arrêté avant les marges d'un réglage, l'appli propose de le reprendre, sans rejouer ce qui a déjà été calculé

### Requirement: Calculer les réglages manquants
Depuis la couverture, le système SHALL permettre de préparer un test des réglages manquants ou à actualiser, pour une valeur ou tout le jeu, sur la dernière version de l'historique, avec leur nombre et la durée estimée.

#### Scenario: Compléter une valeur
- **WHEN** l'utilisateur choisit « Calculer les manquants » sur « 7 numéros »
- **THEN** l'appli annonce 38 réglages et une durée estimée
- **AND** le test ne contient que ces 38 réglages, même s'ils ne correspondent pas à un croisement complet de cases
- **AND** le calcul démarre seulement après confirmation

#### Scenario: Après une mise à jour
- **WHEN** 11 réglages sont à actualiser et 7 597 n'ont jamais été testés
- **THEN** l'appli annonce 7 608 réglages, dont 11 à actualiser

#### Scenario: Rien à calculer
- **WHEN** aucun réglage jouable n'est manquant ni à actualiser
- **THEN** l'écran l'indique et n'affiche pas l'action
