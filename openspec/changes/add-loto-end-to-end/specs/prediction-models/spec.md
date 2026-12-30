# Spec Delta

## Purpose

Définit ce qu'est un modèle de prédiction, ce qu'il a le droit de voir et comment on en ajoute un, en commençant par le modèle aléatoire.

## ADDED Requirements

### Requirement: Découverte automatique des modèles
Le système SHALL proposer tout modèle valide présent dans le dossier des modèles au démarrage, et ne permettre de l'utiliser qu'avec les jeux dont il sait remplir les grilles.

#### Scenario: Ajout d'un modèle
- **WHEN** un fichier de modèle valide est déposé et que l'appli redémarre
- **THEN** le modèle est proposé dans l'écran Tester avec ses paramètres

#### Scenario: Modèle incompatible
- **WHEN** un modèle ne sait pas remplir les grilles du jeu choisi
- **THEN** il est affiché comme incompatible avec ce jeu, avec la raison

### Requirement: Aucun accès au futur
Pour jouer un tirage, le système SHALL ne fournir au modèle que les tirages strictement antérieurs à celui-ci. Il SHALL refuser un modèle dont les grilles ou leur loi dépendent de ce qu'il a reçu lors d'appels précédents.

#### Scenario: Modèle espion
- **WHEN** un modèle de test tente d'utiliser le tirage qu'il joue ou un tirage postérieur, en produisant des grilles ou en décrivant leur loi
- **THEN** ces données lui sont inaccessibles dans les deux cas

#### Scenario: Modèle qui garde l'historique en mémoire
- **WHEN** un modèle de test retient les tirages reçus, puis s'en sert pour jouer un tirage plus ancien, même s'il ne le fait qu'à partir de 100 tirages connus
- **THEN** le contrôle échoue au premier test lancé avec ce modèle, et ses réglages sont marqués « en échec » avec la cause

### Requirement: Loi des grilles
Un modèle SHALL pouvoir déclarer la loi de ses grilles seulement si elles sont choisies indépendamment les unes des autres. Le système SHALL refuser une loi nettement contredite par les grilles réellement produites : fréquence des numéros, des paires de numéros ou des grilles répétées. Ce contrôle MUST NOT avoir lieu au démarrage : il est fait avant le premier calcul demandé par l'utilisateur qui rejoue l'historique de ce jeu avec cette version du modèle, test ou chance de finir gagnant.

#### Scenario: Grilles liées
- **WHEN** un modèle de test déclare une loi uniforme mais garde la même grille pendant tout un essai, et que le premier test ne joue qu'un tirage par essai
- **THEN** le contrôle échoue au premier test lancé avec ce modèle, et ses réglages sont marqués « en échec » avec la cause
- **AND** le modèle est signalé comme invalide jusqu'à sa prochaine version

#### Scenario: Numéros liés dans une grille
- **WHEN** un modèle de test déclare une loi uniforme mais ne joue que des grilles toutes paires ou toutes impaires
- **THEN** le contrôle échoue, même si chaque numéro sort aussi souvent que prévu

#### Scenario: Contrôle interrompu
- **WHEN** le modèle se bloque ou plante pendant ce contrôle pour une forme de grille et des paramètres du modèle
- **THEN** seuls les réglages qui jouent cette forme avec ces paramètres, même en complément, sont en échec, les autres sont calculés et le modèle n'est pas signalé comme invalide

#### Scenario: Loi juste
- **WHEN** un modèle dont la loi est juste est contrôlé pour toutes les formes de grille du Loto et trois valeurs de paramètre
- **THEN** aucun de ces contrôles ne le refuse

#### Scenario: Modèle bloqué au démarrage
- **WHEN** un modèle présent dans le dossier ne rend jamais ses grilles ni leur loi
- **THEN** l'appli démarre normalement, car elle ne demande rien au modèle avant un test

### Requirement: Grilles valides
Le système SHALL vérifier que chaque grille produite par un modèle est autorisée par le jeu, et MUST arrêter le réglage concerné dans le cas contraire.

#### Scenario: Grille invalide
- **WHEN** un modèle produit une grille avec deux fois le même numéro
- **THEN** le réglage est marqué en échec avec le nom du modèle et la cause
- **AND** les autres réglages du test continuent

### Requirement: Modèle aléatoire
Le système SHALL fournir un modèle qui choisit chaque grille au hasard, de façon indépendante et avec la même probabilité pour toutes les grilles permises.

#### Scenario: Tirage équitable
- **WHEN** le modèle produit un grand nombre de grilles
- **THEN** la fréquence de chaque numéro ne s'écarte de la valeur attendue que dans la limite du hasard

### Requirement: Numéros tirés par le modèle
Le modèle aléatoire SHALL permettre de limiter les numéros qu'il tire à une plage : tous, 1 à 31, ou 32 au dernier numéro du jeu. Ce paramètre appartient au modèle, pas au jeu.

#### Scenario: Plage limitée
- **WHEN** le réglage utilise les numéros 32 à 49
- **THEN** aucune grille ne contient un numéro inférieur à 32
- **AND** le numéro Chance reste choisi parmi tous les numéros Chance

### Requirement: Résultats reproductibles
Un modèle qui utilise le hasard SHALL tirer ses choix d'une graine enregistrée avec le test.

#### Scenario: Même graine
- **WHEN** deux tests identiques utilisent la même graine et la même version de l'historique
- **THEN** leurs résultats sont identiques
