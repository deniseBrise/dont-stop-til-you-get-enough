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
- **THEN** les tirages depuis la première date retenue par le jeu sont enregistrés, même si la FDJ les répartit dans plusieurs fichiers
- **AND** l'appli affiche leur nombre, la première et la dernière date

#### Scenario: Logo officiel
- **WHEN** l'utilisateur télécharge ou met à jour l'historique d'un jeu dont le logo manque
- **THEN** le logo est récupéré en même temps sur le site de la FDJ, et gardé avec les données
- **AND** s'il est introuvable, les tirages sont quand même enregistrés

### Requirement: Échec de téléchargement
En cas d'échec, le système SHALL réessayer 3 fois avec une attente croissante, sauf si le site refuse la requête, puis proposer l'import manuel, sans perdre l'historique déjà présent.

#### Scenario: Site indisponible
- **WHEN** les 3 nouvelles tentatives échouent
- **THEN** l'appli explique le problème en une phrase, donne l'adresse de la page officielle et propose d'importer le fichier
- **AND** l'historique précédent reste utilisable

#### Scenario: Requête refusée
- **WHEN** le site refuse la requête, par exemple avec une page anti-robot
- **THEN** l'appli ne réessaie pas, ne cherche pas à contourner ce refus et propose aussitôt l'import manuel

#### Scenario: Un fichier sur deux refusé
- **WHEN** la FDJ publie l'historique en deux fichiers et que l'un d'eux échoue ou n'est pas conforme
- **THEN** les tirages valides de l'autre sont enregistrés
- **AND** l'appli nomme le fichier refusé et la période qui manque
- **AND** tant que cette période manque, elle le rappelle avec les résultats et propose la mise à jour

### Requirement: Import manuel
Le système SHALL accepter le fichier officiel de la FDJ choisi par l'utilisateur, sous sa forme compressée ou CSV, et le traiter comme un fichier téléchargé, aux seules différences indiquées par « Rapprochement des tirages » et « Mise à jour proposée, jeu par jeu ».

#### Scenario: Import d'un fichier officiel
- **WHEN** l'utilisateur importe, en ZIP puis en CSV, le fichier que l'appli vient de télécharger
- **THEN** l'historique et sa version sont les mêmes dans les trois cas

### Requirement: Contrôle des tirages
Le système SHALL vérifier chaque tirage avant de l'enregistrer : date valide, unique et qui n'est pas dans le futur, numéros dans les bornes et sans doublon, gains présents pour chaque rang, sauf ceux que le jeu déclare absents de son fichier, et toute autre donnée dont le calcul du jeu a besoin. Un fichier non conforme MUST être refusé en entier.

#### Scenario: Ligne invalide
- **WHEN** un fichier contient un tirage avec un numéro 50 ou un gain manquant
- **THEN** le fichier est refusé et l'historique précédent est conservé
- **AND** le message indique la date du tirage et l'anomalie

#### Scenario: Format modifié
- **WHEN** une colonne attendue est absente
- **THEN** le fichier est refusé et le message nomme la colonne

#### Scenario: Tirages hors des règles connues
- **WHEN** un fichier contient des tirages antérieurs à la première date retenue par le jeu, ou postérieurs à la fin des règles qu'il connaît
- **THEN** ces tirages sont ignorés et l'appli l'indique, que les colonnes du fichier soient les mêmes ou non
- **AND** les autres tirages sont enregistrés

### Requirement: Rapprochement des tirages
Le système SHALL compléter l'historique avec les tirages d'un nouveau fichier, sans jamais retirer un tirage connu sans l'accord de l'utilisateur, et signaler tout tirage connu qui diffère.

#### Scenario: Tirage nouveau, différent ou disparu
- **WHEN** un fichier conforme est importé, ou téléchargé, ceux d'un même téléchargement étant d'abord réunis
- **THEN** ses tirages encore inconnus sont ajoutés, et les autres traités selon cette table :

| Le fichier s'arrête | Tirage connu qui diffère |
|---------------------|--------------------------|
| après le dernier tirage connu | la valeur du fichier est acceptée |
| au dernier tirage connu, s'il est téléchargé | la valeur du fichier est acceptée |
| au dernier tirage connu, s'il est importé | l'appli demande quelle valeur garder |
| avant le dernier tirage connu | la valeur connue est gardée |

- **AND** si un tirage connu est absent d'un fichier qui couvre sa date, l'appli demande s'il faut le garder ou suivre le fichier

#### Scenario: Question sans réponse
- **WHEN** l'utilisateur ne répond pas à une de ces questions
- **THEN** la valeur connue est gardée et les nouveaux tirages sont enregistrés
- **AND** la question revient quand un fichier suivant la pose encore, alors qu'une réponse donnée n'est plus redemandée pour la même différence
- **AND** si un fichier suivant fait accepter sa valeur selon la table, elle l'emporte sur la valeur gardée, qu'il y ait eu une réponse ou non, et l'appli le signale

#### Scenario: Fichier d'une période suivante
- **WHEN** la FDJ publie de nouveaux tirages, dont le jeu connaît les règles, dans un fichier qui commence après ceux déjà connus
- **THEN** ils s'ajoutent à l'historique
- **AND** l'appli signale les dates de tirage manquantes entre les deux, s'il y en a

### Requirement: Mise à jour proposée, jeu par jeu
Le système SHALL proposer la mise à jour du jeu sélectionné dès le lendemain d'un tirage postérieur au dernier connu, d'après son calendrier, jusqu'à un téléchargement réussi ce jour-là ou plus tard, et permettre de la lancer à tout moment. Il MUST NOT la lancer de lui-même, ni mettre à jour un autre jeu.

#### Scenario: Ouverture après un tirage
- **WHEN** l'utilisateur ouvre l'appli le 31 décembre 2026 sur le Loto, dont le dernier tirage connu est celui du 28 décembre
- **THEN** l'appli signale qu'un tirage a eu lieu depuis et propose la mise à jour du Loto
- **AND** aucune requête n'est envoyée
- **AND** il en va de même s'il a déjà mis à jour le 30 au soir, avant la publication du tirage, ou s'il importe le 31 un fichier qui s'arrête au 28
- **AND** si un tirage annulé ou retiré manque encore après un téléchargement réussi le 31, elle n'est plus proposée pour lui

#### Scenario: Mise à jour lancée
- **WHEN** l'utilisateur choisit « Mettre à jour le Loto »
- **THEN** seul l'historique du Loto est mis à jour
- **AND** l'appli indique le nombre de tirages ajoutés et la date du dernier

#### Scenario: Calendrier irrégulier
- **WHEN** les dates de tirage du jeu ne sont pas régulières
- **THEN** l'appli affiche la date de la dernière mise à jour, sans affirmer qu'un tirage a eu lieu

### Requirement: Versions conservées
Tout ajout, correction ou retrait de tirage SHALL créer une nouvelle version de l'historique. Le système SHALL conserver chaque version utilisée par un test ou une prédiction enregistrés, même si aucun autre ne l'utilise.

#### Scenario: Test ancien
- **WHEN** l'historique a été mis à jour après un test
- **THEN** le test indique la version et la dernière date utilisées
- **AND** il peut être rejoué sur cette version

#### Scenario: Version utilisée par une seule prédiction
- **WHEN** une prédiction est faite sur une version de l'historique qu'aucun test n'a utilisée, puis que l'historique est mis à jour
- **THEN** cette version est conservée
