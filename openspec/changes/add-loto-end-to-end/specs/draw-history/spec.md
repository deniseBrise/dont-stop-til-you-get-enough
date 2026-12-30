# Spec Delta

## Purpose

Fournit des tirages officiels complets, contrôlés et datés, pour que chaque résultat repose sur des données fiables et retrouvables.

## ADDED Requirements

### Requirement: Téléchargement officiel avec accord
Le système SHALL télécharger l'historique depuis le site officiel de la FDJ, et MUST NOT accéder au réseau avant l'accord de l'utilisateur.

#### Scenario: Première utilisation
- **WHEN** l'utilisateur ouvre l'appli sans historique
- **THEN** l'appli indique la source et la taille approximative, puis demande son accord
- **AND** aucune requête n'est envoyée avant cet accord

#### Scenario: Téléchargement réussi
- **WHEN** l'utilisateur accepte et que le site répond
- **THEN** les tirages depuis novembre 2019 sont enregistrés
- **AND** l'appli affiche leur nombre, la première et la dernière date

### Requirement: Échec de téléchargement
En cas d'échec, le système SHALL réessayer 3 fois avec une attente croissante, puis proposer l'import manuel, sans perdre l'historique déjà présent.

#### Scenario: Site indisponible
- **WHEN** les 3 nouvelles tentatives échouent
- **THEN** l'appli explique le problème en une phrase, donne l'adresse de la page officielle et propose d'importer le fichier
- **AND** l'historique précédent reste utilisable

### Requirement: Import manuel
Le système SHALL accepter le fichier officiel de la FDJ choisi par l'utilisateur, sous sa forme compressée ou CSV, et lui appliquer les mêmes contrôles qu'au téléchargement.

#### Scenario: Import d'un fichier officiel
- **WHEN** l'utilisateur importe le fichier téléchargé depuis le site de la FDJ
- **THEN** le résultat est identique à celui d'un téléchargement par l'appli

### Requirement: Contrôle des tirages
Le système SHALL vérifier chaque tirage avant de l'enregistrer : date, numéros dans les bornes et sans doublon, gains présents pour chaque rang. Un fichier non conforme MUST être refusé en entier.

#### Scenario: Ligne invalide
- **WHEN** un fichier contient un tirage avec un numéro 50 ou un gain manquant
- **THEN** le fichier est refusé et l'historique précédent est conservé
- **AND** le message indique la date du tirage et l'anomalie

#### Scenario: Format modifié
- **WHEN** une colonne attendue est absente
- **THEN** le fichier est refusé et le message nomme la colonne

### Requirement: Mise à jour
Quand l'utilisateur a accepté les téléchargements, le système SHALL chercher de nouveaux tirages à l'ouverture, au plus une fois par jour, et à tout moment avec un bouton. La recherche automatique SHALL pouvoir être désactivée.

#### Scenario: Mise à jour automatique
- **WHEN** l'appli s'ouvre pour la première fois de la journée et que la FDJ a publié de nouveaux tirages
- **THEN** ils sont ajoutés et l'appli indique combien

#### Scenario: Mise à jour à la demande
- **WHEN** l'utilisateur choisit « Mettre à jour maintenant »
- **THEN** la recherche est lancée aussitôt et l'appli affiche la date du dernier tirage connu

### Requirement: Résultats à actualiser
Après l'ajout de tirages, le système SHALL garder les résultats existants et les signaler comme « à actualiser ». Il MUST NOT relancer de calcul sans demande de l'utilisateur.

#### Scenario: Nouveau tirage
- **WHEN** un tirage est ajouté alors que 11 réglages ont été testés
- **THEN** ces 11 résultats restent consultables avec la date de leur dernier tirage et la mention « à actualiser »

### Requirement: Versions conservées
Le système SHALL identifier chaque version de l'historique, et conserver celles utilisées par un test enregistré.

#### Scenario: Test ancien
- **WHEN** l'historique a été mis à jour après un test
- **THEN** le test indique la version et la dernière date utilisées
- **AND** il peut être rejoué à l'identique sur cette version
