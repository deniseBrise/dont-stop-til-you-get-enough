# Spec Delta

## Purpose

Fournit des tirages officiels complets, contrôlés et datés, pour que chaque résultat repose sur des données fiables et retrouvables.

## ADDED Requirements

### Requirement: Téléchargement officiel à la demande
Le système SHALL télécharger l'historique depuis le site officiel de la FDJ, et MUST NOT accéder au réseau sans une action explicite de l'utilisateur.

#### Scenario: Première utilisation
- **WHEN** l'utilisateur ouvre un jeu sans historique
- **THEN** l'appli indique la source et la taille approximative, et propose de le télécharger
- **AND** aucune requête n'est envoyée tant qu'il n'a pas choisi de le faire

#### Scenario: Téléchargement réussi
- **WHEN** l'utilisateur lance le téléchargement et que le site répond
- **THEN** les tirages depuis novembre 2019 sont enregistrés, même si la FDJ les répartit dans plusieurs fichiers
- **AND** l'appli affiche leur nombre, la première et la dernière date

### Requirement: Échec de téléchargement
En cas d'échec, le système SHALL réessayer 3 fois avec une attente croissante, puis proposer l'import manuel, sans perdre l'historique déjà présent.

#### Scenario: Site indisponible
- **WHEN** les 3 nouvelles tentatives échouent
- **THEN** l'appli explique le problème en une phrase, donne l'adresse de la page officielle et propose d'importer le fichier
- **AND** l'historique précédent reste utilisable

#### Scenario: Un fichier sur deux refusé
- **WHEN** la FDJ publie l'historique en deux fichiers et que l'un d'eux échoue ou n'est pas conforme
- **THEN** les tirages valides de l'autre sont enregistrés
- **AND** l'appli nomme le fichier refusé et la période qui manque
- **AND** tant que cette période manque, elle le rappelle avec les résultats et propose la mise à jour

### Requirement: Import manuel
Le système SHALL accepter le fichier officiel de la FDJ choisi par l'utilisateur, sous sa forme compressée ou CSV, et lui appliquer les mêmes contrôles qu'au téléchargement.

#### Scenario: Import d'un fichier officiel
- **WHEN** l'utilisateur importe le fichier téléchargé depuis le site de la FDJ
- **THEN** le résultat est identique à celui d'un téléchargement par l'appli, sauf si un tirage déjà connu diffère à date égale : l'appli demande alors quelle valeur garder

### Requirement: Aucun tirage perdu
Le système SHALL compléter l'historique avec les tirages d'un nouveau fichier, sans jamais retirer un tirage connu sans l'accord de l'utilisateur.

#### Scenario: Fichier plus ancien
- **WHEN** un téléchargement ou un fichier importé s'arrête avant le dernier tirage connu
- **THEN** les tirages plus récents sont conservés, et seules les dates encore inconnues sont ajoutées
- **AND** en cas de différence sur un tirage connu, la valeur connue est gardée

#### Scenario: Fichier d'une autre période de règles
- **WHEN** l'utilisateur importe un fichier de tirages antérieurs à la première date retenue par le jeu, le 6 novembre 2019 pour le Loto
- **THEN** ces tirages sont ignorés et l'appli l'indique, même si le fichier n'a pas les mêmes colonnes que les fichiers récents

#### Scenario: Fichier d'une période suivante
- **WHEN** la FDJ publie de nouveaux tirages, dont le jeu connaît les règles, dans un fichier qui commence après ceux déjà connus
- **THEN** ils s'ajoutent à l'historique
- **AND** l'appli signale les dates de tirage manquantes entre les deux, s'il y en a

#### Scenario: Nouvelle formule du jeu
- **WHEN** un fichier contient des tirages postérieurs aux règles connues du jeu, à partir du 4 octobre 2027 pour le Loto
- **THEN** ces tirages sont ignorés et l'appli l'indique, même si le fichier a les mêmes colonnes que les précédents
- **AND** les tirages antérieurs sont enregistrés

#### Scenario: Tirage disparu
- **WHEN** un tirage connu est absent d'un fichier qui couvre sa date
- **THEN** l'appli montre la différence et demande s'il faut le garder ou suivre le fichier

#### Scenario: Tirage corrigé par la FDJ
- **WHEN** un téléchargement qui va au moins jusqu'au dernier tirage connu, ou un fichier importé plus récent que l'historique, donne un résultat différent pour un tirage déjà connu
- **THEN** il est accepté comme une nouvelle version et l'appli signale les tirages modifiés
- **AND** les résultats calculés sur l'ancienne version passent « à actualiser »

#### Scenario: Fichier importé de même date
- **WHEN** un fichier importé s'arrête au même tirage que l'historique mais diffère sur un tirage connu
- **THEN** l'appli montre la différence et demande quelle valeur garder

### Requirement: Contrôle des tirages
Le système SHALL vérifier chaque tirage avant de l'enregistrer : date valide et unique, numéros dans les bornes et sans doublon, gains présents pour chaque rang, ainsi que toute autre donnée dont le calcul du jeu a besoin. Un fichier non conforme MUST être refusé en entier.

#### Scenario: Ligne invalide
- **WHEN** un fichier contient un tirage avec un numéro 50 ou un gain manquant
- **THEN** le fichier est refusé et l'historique précédent est conservé
- **AND** le message indique la date du tirage et l'anomalie

#### Scenario: Nombre de gagnants manquant
- **WHEN** un tirage du Loto n'indique pas le nombre de codes gagnants ou de gagnants aux rangs 6, 8 et 9, qui servent à estimer la chance de gagner un code, ou n'a aucun gagnant à ces trois rangs
- **THEN** le fichier est refusé, comme pour un gain manquant

#### Scenario: Format modifié
- **WHEN** une colonne attendue est absente
- **THEN** le fichier est refusé et le message nomme la colonne

### Requirement: Mise à jour proposée, jeu par jeu
Le système SHALL proposer la mise à jour du jeu sélectionné quand son calendrier indique qu'un tirage a eu lieu depuis le dernier connu, et permettre de la lancer à tout moment. Il MUST NOT la lancer de lui-même, ni mettre à jour un autre jeu.

#### Scenario: Ouverture après un tirage
- **WHEN** l'utilisateur ouvre l'appli le 31 décembre 2026 sur le Loto, dont le dernier tirage connu est celui du 28 décembre
- **THEN** l'appli signale qu'un tirage a eu lieu depuis et propose la mise à jour du Loto
- **AND** aucune requête n'est envoyée

#### Scenario: Mise à jour lancée
- **WHEN** l'utilisateur choisit « Mettre à jour le Loto »
- **THEN** seul l'historique du Loto est mis à jour
- **AND** l'appli indique le nombre de tirages ajoutés et la date du dernier

#### Scenario: Calendrier irrégulier
- **WHEN** les dates de tirage du jeu ne sont pas régulières
- **THEN** l'appli affiche la date de la dernière mise à jour, sans affirmer qu'un tirage a eu lieu

### Requirement: Résultats à actualiser
Après l'ajout, la correction ou le retrait de tirages, le système SHALL garder les résultats existants et les signaler comme « à actualiser ». Il MUST NOT relancer de calcul sans demande de l'utilisateur.

#### Scenario: Nouveau tirage
- **WHEN** un tirage est ajouté alors que 11 réglages ont été testés
- **THEN** ces 11 résultats restent consultables avec la date de leur dernier tirage et la mention « à actualiser »

### Requirement: Versions conservées
Le système SHALL identifier chaque version de l'historique, et conserver celles utilisées par un test ou une prédiction enregistrés.

#### Scenario: Test ancien
- **WHEN** l'historique a été mis à jour après un test
- **THEN** le test indique la version et la dernière date utilisées
- **AND** il peut être rejoué sur cette version, à l'identique si la version de calcul est la même

#### Scenario: Version utilisée par une seule prédiction
- **WHEN** une prédiction est faite sur une version de l'historique qu'aucun test n'a utilisée, puis que l'historique est mis à jour
- **THEN** cette version est conservée
