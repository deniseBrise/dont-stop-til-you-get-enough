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
Le système MUST NOT lancer de test sans une action de l'utilisateur, y compris au premier lancement et après une mise à jour de l'historique.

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
Le système SHALL mettre en file les tests lancés pendant un calcul et les exécuter dans l'ordre. Un test en pause garde sa place et retient les suivants.

#### Scenario: Deuxième test
- **WHEN** l'utilisateur lance un test pendant qu'un autre tourne
- **THEN** le second est affiché « en attente » puis démarre à la fin du premier

#### Scenario: Test en pause devant d'autres
- **WHEN** l'utilisateur met en pause un test et que d'autres sont en attente
- **THEN** ils restent « en attente », et l'appli en donne la raison
- **AND** elle propose d'arrêter le test en pause, ce qui démarre le suivant

#### Scenario: File après un redémarrage
- **WHEN** l'appli redémarre alors que des tests étaient en cours, en pause ou en attente
- **THEN** la file garde son ordre et rien ne démarre sans action de l'utilisateur

#### Scenario: Prédiction demandée pendant un test
- **WHEN** l'utilisateur demande une prédiction alors qu'un long test est en cours
- **THEN** ses grilles sont produites aussitôt, sans attendre la fin du test ni celle de l'essai en cours
- **AND** la chance de finir gagnant, si son calcul est estimé à moins de 10 secondes, n'attend pas non plus, même derrière un test en pause

### Requirement: Pause, reprise et arrêt
Le système SHALL permettre de mettre un test en pause, de le reprendre et de l'arrêter, en gardant les réglages déjà calculés. La pause et l'arrêt MUST prendre effet en moins de 5 secondes, quel que soit le modèle.

#### Scenario: Arrêt
- **WHEN** l'utilisateur arrête un test
- **THEN** plus aucun cœur ne travaille pour ce test après 5 secondes
- **AND** les réglages calculés restent consultables et le test est marqué « arrêté »
- **AND** il quitte la file, et peut être repris plus tard là où il s'est arrêté

#### Scenario: Pause avec un modèle lent
- **WHEN** l'utilisateur met en pause puis reprend un test dont un seul passage dure 20 minutes
- **THEN** au plus l'essai en cours sur chaque cœur est à refaire

### Requirement: Reprise après une fermeture ou un plantage
Le système SHALL proposer au démarrage de reprendre un test interrompu, à partir du travail déjà enregistré. Un test MUST être repris avec la version de l'historique et la version de calcul enregistrées avec lui, jamais avec d'autres.

#### Scenario: Fermeture brutale
- **WHEN** l'appli est tuée pendant un test puis relancée
- **THEN** elle propose de reprendre le test sans le lancer d'office
- **AND** le résultat final est identique à celui d'un test non interrompu, même s'il avait été mis en pause au milieu d'un réglage

#### Scenario: Historique mis à jour entre-temps
- **WHEN** l'utilisateur reprend un test après l'ajout de tirages
- **THEN** le test se termine sur la version de l'historique avec laquelle il a commencé

#### Scenario: Calcul corrigé entre-temps
- **WHEN** la version de calcul a changé depuis le début d'un test en pause, arrêté ou interrompu
- **THEN** l'appli ne le reprend pas et en donne la raison, et les résultats déjà calculés restent consultables
- **AND** ceux que la correction concerne sont « à actualiser »
- **AND** elle propose un nouveau test avec les mêmes réglages, mises et passages

### Requirement: Modèle bloqué
Le système SHALL interrompre un réglage dont le modèle met plus de 5 minutes à répondre pour un seul tirage, le marquer « en échec » et poursuivre les autres. Il MUST NOT le relancer de lui-même.

#### Scenario: Boucle sans fin
- **WHEN** un modèle ne rend jamais ses grilles
- **THEN** le réglage est marqué « en échec » avec la mention « modèle trop lent ou bloqué »
- **AND** le test se termine avec les autres réglages

#### Scenario: Modèle lent à grosse mise
- **WHEN** un modèle répond en 0,5 seconde par tirage et qu'un essai compte 1 090 tirages
- **THEN** le réglage n'est pas considéré comme bloqué

#### Scenario: Modèle bloqué pour plusieurs réglages
- **WHEN** le modèle se bloque sur une étape commune à 180 réglages
- **THEN** les 180 réglages sont marqués « en échec » aussitôt, sans attendre 5 minutes pour chacun

#### Scenario: Modèle bloqué à répétition
- **WHEN** le même modèle s'est bloqué 3 fois dans un test
- **THEN** ses réglages restants sont marqués « en échec » sans être essayés, et l'appli l'indique

### Requirement: Échec isolé
Si un réglage échoue, le système SHALL poursuivre les autres et afficher la cause de l'échec.

#### Scenario: Modèle en erreur
- **WHEN** un modèle provoque une erreur sur un réglage
- **THEN** ce réglage est marqué « en échec » avec une phrase d'explication
- **AND** les autres réglages se terminent normalement

#### Scenario: Processus interrompu
- **WHEN** un modèle fait planter le processus qui le calcule
- **THEN** seuls les réglages qui dépendent de ce calcul sont en échec et les calculs des autres cœurs continuent

### Requirement: Nombre de cœurs réglable
Le système SHALL utiliser par défaut tous les cœurs sauf un, au minimum un, et permettre de changer ce nombre pour les calculs suivants.

#### Scenario: Résultat indépendant du nombre de cœurs
- **WHEN** le même test est exécuté avec 1 puis 2 cœurs
- **THEN** les résultats sont identiques
