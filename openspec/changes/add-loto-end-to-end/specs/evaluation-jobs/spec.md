# Spec Delta

## Purpose

Exécute les tests longs en arrière-plan sans bloquer l'appli ni perdre de travail, quelle que soit la lenteur du modèle.

## ADDED Requirements

### Requirement: Calcul en arrière-plan
Le système SHALL exécuter les tests en arrière-plan. Pendant un calcul, l'interface MUST répondre à une action en moins d'une seconde, sauf pour le tri et le filtre des grands tableaux, dont les délais sont fixés par `settings-comparison` et `results-explorer`.

#### Scenario: Navigation pendant un test
- **WHEN** un test est en cours et que l'utilisateur change d'écran
- **THEN** l'écran s'affiche en moins d'une seconde et le test continue

### Requirement: Lancement volontaire
Le système MUST NOT lancer ni reprendre de test sans une action de l'utilisateur, y compris au premier lancement, au redémarrage et après une mise à jour de l'historique.

#### Scenario: Premier lancement
- **WHEN** l'appli démarre pour la première fois
- **THEN** aucun calcul n'est lancé

### Requirement: Progression et résultats partiels
Le système SHALL calculer d'abord tous les réglages d'un test, puis leurs marges, afficher l'avancement des deux étapes et rendre chaque résultat consultable dès qu'il est calculé.

#### Scenario: Test à moitié fait
- **WHEN** les 8 réglages d'un test sont calculés et que 5 ont leurs marges
- **THEN** l'appli affiche « 8 réglages calculés sur 8, 5 marges sur 8 »
- **AND** les 8 résultats sont consultables et les 5 premiers classés

### Requirement: File d'attente
Le système SHALL mettre en file les tests lancés pendant un calcul et les exécuter dans l'ordre. Un test en pause garde sa place et retient les suivants. Un test arrêté quitte la file, et la rejoint à la fin s'il est repris. Une prédiction MUST NOT attendre les tests ; seul le calcul long de sa chance de finir gagnant se met en file et se suit comme un test.

#### Scenario: Deuxième test
- **WHEN** l'utilisateur lance un test pendant qu'un autre tourne
- **THEN** le second est affiché « en attente » puis démarre à la fin du premier

#### Scenario: Test en pause devant d'autres
- **WHEN** l'utilisateur met en pause un test et que d'autres sont en attente
- **THEN** ils restent « en attente », et l'appli en donne la raison
- **AND** elle propose d'arrêter le test en pause, ce qui démarre le suivant

#### Scenario: Redémarrage avec des tests non terminés
- **WHEN** l'appli redémarre alors que la file n'était pas vide
- **THEN** aucun de ses tests ne démarre avant que l'utilisateur relance la file, ce que l'appli propose, même s'il en arrête un ou en ajoute un nouveau, qui prend la dernière place
- **AND** la relancer reprend d'abord le test interrompu, puis les suivants dans l'ordre
- **AND** dès qu'il ne reste aucun de ces tests dans la file, elle fonctionne normalement, et un nouveau test démarre sans attendre

#### Scenario: Prédiction demandée pendant un test
- **WHEN** l'utilisateur demande une prédiction alors qu'un long test est en cours ou en pause
- **THEN** ses grilles sont produites aussitôt, sans attendre la fin du test ni celle du calcul en cours
- **AND** la chance de finir gagnant n'attend pas non plus, si son calcul est estimé à moins de 10 secondes

### Requirement: Pause, arrêt et reprise
Un test SHALL pouvoir être mis en pause ou arrêté en moins de 5 secondes, quel que soit le modèle, en gardant ce qui est calculé, puis repris là où il en était. Dès qu'il a joué un essai, il MUST être repris avec la version de l'historique et la version de calcul enregistrées avec lui, jamais avec d'autres. Un test en cours quand l'appli se ferme ou plante est en pause au redémarrage.

#### Scenario: Arrêt
- **WHEN** l'utilisateur arrête un test
- **THEN** plus aucun cœur ne travaille pour ce test après 5 secondes
- **AND** les réglages calculés restent consultables et le test est marqué « arrêté »

#### Scenario: Pause avec un modèle lent
- **WHEN** l'utilisateur met en pause puis reprend un test dont un seul passage dure 20 minutes
- **THEN** au plus la réponse du modèle, ou le passage, en cours sur chaque cœur est à refaire

#### Scenario: Fermeture brutale
- **WHEN** l'appli est tuée pendant un test, alors que d'autres sont en attente, puis relancée
- **THEN** la file garde son ordre, et le test ne reprend que si l'utilisateur la relance
- **AND** aucun calcul n'a continué après la fin de l'appli
- **AND** le résultat final est identique à celui d'un test non interrompu, même s'il avait été mis en pause au milieu d'un réglage

#### Scenario: Enregistrement impossible
- **WHEN** un résultat ne peut plus être enregistré, par exemple parce que le disque est plein
- **THEN** le test se met en pause et l'appli en donne la cause, sans marquer de réglage « en échec »
- **AND** ce qui est déjà enregistré est conservé

#### Scenario: Changement pendant la pause ou l'attente
- **WHEN** l'historique est mis à jour ou que la version de calcul change, alors qu'un test ou un calcul n'est pas terminé
- **THEN** il suit cette table, et l'appli le dit :

| Pas encore terminé | Historique mis à jour | Version de calcul changée |
|--------------------|-----------------------|---------------------------|
| Test qui a joué au moins un essai | il garde le sien | il ne peut plus être repris et devient « arrêté », pour ne pas retenir les suivants ; ses résultats restent consultables, et l'appli propose un nouveau test avec les mêmes réglages, mises et passages |
| Test qui n'a joué aucun essai | il prend le dernier | il prend la version actuelle |
| Test rejoué qui n'a joué aucun essai | il garde celui du test d'origine | il prend la version actuelle, après un avertissement : les résultats peuvent différer |
| Chance d'une prédiction | elle garde celui de la prédiction | elle est abandonnée |

- **AND** si son jeu ou son modèle n'est plus proposé une fois tous les fichiers chargés, un test qui a joué au moins un essai devient aussi « arrêté », sans nouveau test proposé, et la chance d'une prédiction est abandonnée
- **AND** si un processus de calcul doit être remplacé alors que les fichiers de l'appli, hors modèles, ont été modifiés, le calcul se met en pause et l'appli demande à être relancée

### Requirement: Échec isolé
Si un modèle ou un jeu échoue, le système SHALL marquer « en échec » les seuls réglages qui en dépendent, avec la cause en une phrase qui nomme le fautif, et poursuivre les autres. Il MUST NOT les relancer de lui-même.

#### Scenario: Étendue d'un échec
- **WHEN** l'un de ces problèmes survient pendant un test
- **THEN** ces réglages sont « en échec », et les autres se terminent normalement :

| Problème | Réglages « en échec » |
|----------|-----------------------|
| Le modèle ou le jeu provoque une erreur ou rend une réponse invalide | tous ceux qui dépendent de cette réponse |
| Le modèle met plus de 5 minutes à répondre pour un seul tirage, ou par centaine de grilles s'il doit en donner plus de 100 | les mêmes, aussitôt, avec la mention « modèle trop lent ou bloqué » |
| Le jeu met plus de 5 minutes à répondre à un appel | les mêmes, aussitôt, avec la mention « jeu trop lent ou bloqué » |
| Le modèle ou le jeu fait planter son processus | tous ceux qui dépendent de ce calcul ; les autres cœurs continuent |
| Le même modèle, ou le jeu, s'est bloqué 3 fois dans le test, sans compter les étapes sautées du contrôle du modèle | tous ses réglages restants, sans être essayés, ce que l'appli indique |
| Le jeu ou le modèle n'est plus proposé, ou un réglage n'est plus accepté ou plus jouable, dans un test qui n'avait joué aucun essai | ceux qui en dépendent, sans être essayés |

#### Scenario: Étape commune à plusieurs réglages
- **WHEN** le modèle se bloque sur une étape commune à 180 réglages
- **THEN** les 180 sont marqués « en échec » sans attendre 5 minutes pour chacun

#### Scenario: Modèle lent à grosse mise
- **WHEN** un modèle répond en 0,5 seconde par tirage et qu'un essai compte 1 090 tirages
- **THEN** le réglage n'est pas considéré comme bloqué

### Requirement: Nombre de cœurs réglable
Le système SHALL utiliser par défaut tous les cœurs sauf un, au minimum un, et permettre de choisir un autre nombre au lancement de l'appli, de 1 au nombre de cœurs de la machine. Une prédiction peut occuper brièvement un cœur de plus.

#### Scenario: Résultat indépendant du nombre de cœurs
- **WHEN** le même test est exécuté avec 1 puis 2 cœurs
- **THEN** les résultats calculés sont identiques
- **AND** seuls les réglages abandonnés sans être essayés, après 3 blocages d'un modèle ou du jeu, peuvent différer
