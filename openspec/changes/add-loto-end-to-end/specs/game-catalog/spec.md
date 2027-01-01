# Spec Delta

## Purpose

Permet d'ajouter un jeu de hasard à l'appli en déposant un fichier, et garantit que tous les jeux se décrivent, se testent et se comparent de la même façon.

## ADDED Requirements

### Requirement: Découverte automatique des jeux
Le système SHALL proposer tout jeu valide présent dans le dossier des jeux au démarrage, sans modification d'un autre fichier.

#### Scenario: Ajout d'un jeu
- **WHEN** un fichier de jeu valide est déposé dans le dossier des jeux et que l'appli redémarre
- **THEN** le jeu apparaît dans la liste des jeux
- **AND** ses options sont cochables dans l'écran Tester

#### Scenario: Jeu invalide
- **WHEN** un fichier de jeu ne respecte pas le contrat ou ne finit pas de se charger, ou que deux fichiers déclarent le même jeu
- **THEN** l'appli démarre avec les autres jeux
- **AND** un message nomme le ou les fichiers et l'élément manquant, faux ou en double

#### Scenario: Jeu en échec après le démarrage
- **WHEN** un jeu provoque une erreur hors d'un calcul, par exemple en lisant un fichier ou en vérifiant une prédiction
- **THEN** l'appli nomme ce jeu et la cause, garde ce qui est déjà enregistré et laisse utiliser les autres jeux
- **AND** pendant un test ou une prédiction, il est traité comme un modèle, selon la table « Étendue d'un échec » de `evaluation-jobs`

### Requirement: Contrat d'un jeu
Chaque jeu SHALL déclarer tous les éléments qui le concernent dans la table ci-dessous. Le système MUST NOT avoir besoin de code propre à un jeu hors de son fichier.

#### Scenario: Contrôle du contrat
- **WHEN** les contrôles de contrat sont exécutés sur un jeu du catalogue
- **THEN** ces éléments sont présents :

| Élément | Jeux concernés |
|---------|----------------|
| Identité, place dans la liste des jeux et numéro de version | tous |
| Options et paramètres, leurs valeurs cochées au départ et les cas où ils s'appliquent | tous |
| Combinaisons et grilles autorisées, grilles que joue un réglage et son complément, bons numéros d'une grille | tous |
| Coût d'un tirage, calcul des gains et de la chance de gros lot, loi des tirages | tous |
| Source des données | tous |
| Première date retenue, calendrier, adresse et taille approximative de la source, recherche et lecture de l'historique | ceux à historique réel |
| Création des tirages | ceux à données générées |
| Logo, indicateurs propres, mentions à afficher et limites d'une prise de jeu | ceux qui en ont |

- **AND** le coût, le gain et la chance de gros lot sont calculables pour chaque combinaison autorisée et évaluable

#### Scenario: Mentions d'un jeu
- **WHEN** un jeu de test déclare un gain estimé et une façon de jouer qu'il ne propose pas, avec leur explication
- **THEN** l'appli affiche ces mentions sans code propre à ce jeu hors de son fichier

#### Scenario: Paramètre qui dépend d'une option
- **WHEN** un jeu de test déclare un paramètre à 3 valeurs qui ne s'applique qu'avec la valeur « oui » d'une option, et que toutes les cases sont cochées
- **THEN** l'appli annonce 4 réglages, un pour « non » et trois pour « oui », sans code propre à ce jeu hors de son fichier

### Requirement: Mise à jour des données portée par le jeu
Chaque jeu garde son historique et SHALL se mettre à jour séparément. Un jeu dérivé d'un autre SHALL pouvoir réutiliser son code de mise à jour, en ne déclarant que ce qui le distingue.

#### Scenario: Jeu dérivé
- **WHEN** un jeu de test dérive du Loto et ne déclare que son identité, sa version, son prix, ses options, le nom de son historique et sa première date
- **THEN** il se met à jour, se teste et se compare sans autre code
- **AND** sa mise à jour ne modifie pas l'historique du Loto

#### Scenario: Mise à jour non demandée
- **WHEN** le code d'un jeu tente de se mettre à jour sans action de l'utilisateur
- **THEN** aucune requête n'est envoyée

### Requirement: Règles datées
Un jeu SHALL associer ses prix et ses gains fixes à une période de validité, avec une date de fin si une nouvelle formule est annoncée. Le système MUST appliquer à chaque tirage les règles en vigueur à sa date, et MUST NOT jouer un tirage dont le jeu ne connaît pas les règles.

#### Scenario: Changement de prix
- **WHEN** un jeu déclare un nouveau prix à partir d'une date
- **THEN** les tirages antérieurs sont joués à l'ancien prix
- **AND** les tirages à partir de cette date sont joués au nouveau prix

#### Scenario: Règles pas encore connues
- **WHEN** un tirage a lieu après la fin des dernières règles déclarées par le jeu
- **THEN** il est ignoré, au téléchargement comme à l'import, et l'appli invite à installer une version qui connaît les nouvelles règles
- **AND** la mise à jour de l'historique n'est plus proposée pour ces tirages, et aucun n'est prédit

### Requirement: Source de données réelle ou générée
Un jeu SHALL déclarer si ses données viennent d'un historique réel ou d'une génération, et le système SHALL afficher cette origine partout où des résultats du jeu sont montrés. Un jeu à données générées SHALL créer lui-même ses tirages, à partir d'une graine enregistrée avec l'historique. Leur rang y tient lieu de date.

#### Scenario: Jeu à données générées
- **WHEN** un jeu déclare des données générées
- **THEN** l'appli propose de créer ses tirages, comme elle propose un téléchargement pour un jeu à historique réel
- **AND** ses résultats sont calculés comme ceux des autres jeux, avec la mention « données générées »
- **AND** l'appli ne propose ni mise à jour de son historique, ni prédiction, car il n'a pas de tirage à venir

### Requirement: Option non évaluable expliquée
Quand une option d'un jeu ne peut pas être évaluée, le système SHALL la garder visible avec la raison, et MUST NOT la masquer.

#### Scenario: Gains inconnus
- **WHEN** le jeu ne connaît pas les gains d'une option sur la période
- **THEN** l'option est affichée comme « non évaluable pour l'instant » avec sa raison
- **AND** elle ne peut pas être cochée
