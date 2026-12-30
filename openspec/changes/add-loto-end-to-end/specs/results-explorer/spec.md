# Spec Delta

## Purpose

Donne accès à tous les résultats calculés, au-delà du classement, et montre ce qui n'a pas encore été testé pour éviter de conclure sur une exploration partielle.

## ADDED Requirements

### Requirement: Tableau de toutes les données
Le système SHALL présenter tous les résultats enregistrés dans un seul tableau, un résultat par ligne, avec une colonne par paramètre, par indicateur et par marge, ainsi que la note pour l'objectif courant, la mise réelle, le nombre d'essais, la date et la version de l'historique.

#### Scenario: Résultats de plusieurs tests
- **WHEN** l'utilisateur ouvre « Toutes les données » après plusieurs tests
- **THEN** leurs résultats figurent dans le même tableau et chaque ligne indique son test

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
- **WHEN** un résultat à 330 € vaut à la fois pour « Oui » et « Uniquement », et que l'utilisateur filtre l'une de ces deux valeurs
- **THEN** il reste affiché, même si cette valeur n'était pas cochée dans son test
- **AND** la couverture le compte comme testé pour chacune des deux

#### Scenario: Colonnes choisies
- **WHEN** l'utilisateur masque ou déplace une colonne
- **THEN** son choix est conservé à la prochaine ouverture

### Requirement: Grand nombre de résultats
Le tableau SHALL rester utilisable avec 1 500 000 résultats, l'ordre de grandeur du plus grand test possible au Loto : tous les réglages avec 50 mises proches de 10 000 €.

#### Scenario: Tri d'un très grand tableau
- **WHEN** 700 000 résultats sont enregistrés et que l'utilisateur trie ou filtre une colonne, note comprise
- **THEN** les lignes affichées sont à jour en moins de 3 secondes

#### Scenario: Plus grand test possible
- **WHEN** 1 500 000 résultats sont enregistrés et que l'utilisateur trie ou filtre une colonne, note comprise
- **THEN** l'écran indique que le tri est en cours, et les lignes affichées sont à jour en moins de 10 secondes

### Requirement: Couverture des tests
Pour un jeu, un modèle, une mise et un nombre de passages, le système SHALL montrer pour chaque valeur de chaque paramètre combien de réglages jouables ont été testés, en commençant par les valeurs les moins représentées.

#### Scenario: Valeur peu testée
- **WHEN** 2 réglages sur 40 ont été testés avec 7 numéros cochés, et 30 sur 40 avec 5
- **THEN** la valeur « 7 numéros » apparaît avant « 5 numéros », avec « 2 sur 40 »

#### Scenario: Nouveaux tirages
- **WHEN** des tirages ont été ajoutés ou corrigés depuis un test
- **THEN** ses réglages sont comptés « à actualiser », à part des réglages jamais testés

#### Scenario: Calcul corrigé
- **WHEN** une mise à jour de l'appli ou d'un modèle change la version de calcul
- **THEN** les résultats antérieurs concernés sont comptés « à actualiser »
- **AND** la correction d'un modèle ne concerne que les réglages de ce modèle

#### Scenario: Marge en attente
- **WHEN** un test fait sur la dernière version de l'historique et avec la version de calcul actuelle a été arrêté avant les marges d'un réglage
- **THEN** ce réglage compte comme manquant, car il ne peut pas être classé
- **AND** l'appli propose de reprendre ce test, sans rejouer ce qui a déjà été calculé
- **AND** si l'une de ces versions a changé depuis, le réglage est « à actualiser » et la reprise n'est pas proposée ici

#### Scenario: Calcul déjà prévu
- **WHEN** un test en cours, en pause ou en attente doit encore calculer des réglages ou leurs marges, sur la dernière version de l'historique et avec la version de calcul actuelle
- **THEN** ces réglages sont comptés à part, « déjà prévus », et ne sont pas repris par « Calculer les manquants »

#### Scenario: Réglage en échec
- **WHEN** le calcul d'un réglage ou de ses marges a échoué
- **THEN** ce réglage est compté à part, « en échec », et n'est pas repris par « Calculer les manquants »
- **AND** l'appli permet de le réessayer séparément
- **AND** après une correction du calcul ou un changement de l'historique, il devient « à actualiser » si ses indicateurs avaient été calculés, et redevient « manquant » sinon

#### Scenario: Conditions différentes
- **WHEN** un réglage n'a été testé qu'avec un autre nombre de passages que celui choisi dans cette vue
- **THEN** il compte comme manquant, car ses résultats ne pourraient pas être réunis avec les autres dans l'écran Comparer

### Requirement: Calculer les réglages manquants
Depuis la couverture, le système SHALL permettre de préparer un test des réglages manquants ou à actualiser, pour une valeur ou tout le jeu, sur la dernière version de l'historique, avec leur nombre et la durée estimée.

#### Scenario: Compléter une valeur
- **WHEN** l'utilisateur choisit « Calculer les manquants » sur « 7 numéros »
- **THEN** l'appli annonce 38 réglages et une durée estimée
- **AND** le test ne contient que ces 38 réglages, même s'ils ne correspondent pas à un croisement complet de cases
- **AND** le calcul démarre seulement après confirmation

#### Scenario: Après une mise à jour
- **WHEN** 11 réglages sont à actualiser et 14 236 n'ont jamais été testés
- **THEN** l'appli annonce 14 247 réglages, dont 11 à actualiser

#### Scenario: Rien à calculer
- **WHEN** tous les réglages jouables, hors ceux en échec ou déjà prévus, ont été testés sur la dernière version de l'historique et avec la version de calcul actuelle
- **THEN** l'écran l'indique et n'affiche pas l'action
