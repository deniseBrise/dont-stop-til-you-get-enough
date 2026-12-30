# Spec Delta

## Purpose

Exécute les tests longs en arrière-plan sans bloquer l'appli ni perdre de travail, quelle que soit la lenteur du modèle.

## ADDED Requirements

### Requirement: Calcul en arrière-plan
Le système SHALL exécuter les tests en arrière-plan. Pendant un calcul, l'interface MUST répondre à une action en moins d'une seconde.

#### Scenario: Navigation pendant un test
- **WHEN** un test est en cours et que l'utilisateur change d'écran
- **THEN** l'écran s'affiche en moins d'une seconde et le test continue

### Requirement: Lancement volontaire
Le système MUST NOT lancer de test sans une action de l'utilisateur, y compris au premier lancement et après une mise à jour de l'historique.

#### Scenario: Premier lancement
- **WHEN** l'appli démarre pour la première fois
- **THEN** aucun calcul n'est lancé

### Requirement: Progression et résultats partiels
Le système SHALL afficher l'avancement de chaque test et rendre consultables les réglages terminés avant la fin du test.

#### Scenario: Test à moitié fait
- **WHEN** 5 réglages sur 8 sont terminés
- **THEN** l'appli affiche « 5 réglages sur 8 » et ces 5 résultats sont comparables

### Requirement: File d'attente
Le système SHALL mettre en file les tests lancés pendant un calcul et les exécuter dans l'ordre.

#### Scenario: Deuxième test
- **WHEN** l'utilisateur lance un test pendant qu'un autre tourne
- **THEN** le second est affiché « en attente » puis démarre à la fin du premier

### Requirement: Pause, reprise et arrêt
Le système SHALL permettre de mettre un test en pause, de le reprendre et de l'arrêter, en gardant les réglages terminés.

#### Scenario: Arrêt
- **WHEN** l'utilisateur arrête un test
- **THEN** le calcul s'interrompt en moins de 5 secondes, quel que soit le modèle
- **AND** les réglages terminés restent consultables et le test est marqué « arrêté »

#### Scenario: Pause avec un modèle lent
- **WHEN** l'utilisateur met en pause puis reprend un test dont un seul passage dure 20 minutes
- **THEN** au plus l'essai en cours sur chaque cœur est à refaire

### Requirement: Reprise après une fermeture ou un plantage
Le système SHALL proposer au démarrage de reprendre un test interrompu, à partir du travail déjà enregistré.

#### Scenario: Fermeture brutale
- **WHEN** l'appli est tuée pendant un test puis relancée
- **THEN** elle propose de reprendre le test sans le lancer d'office
- **AND** le résultat final est identique à celui d'un test non interrompu, même s'il avait été mis en pause au milieu d'un réglage

### Requirement: Modèle bloqué
Le système SHALL interrompre un réglage dont le modèle met plus de 5 minutes à répondre pour un seul tirage, le marquer « en échec » et poursuivre les autres. Il MUST NOT le relancer de lui-même.

#### Scenario: Boucle sans fin
- **WHEN** un modèle ne rend jamais ses grilles
- **THEN** le réglage est marqué « en échec » avec la mention « modèle trop lent ou bloqué »
- **AND** le test se termine avec les autres réglages

#### Scenario: Modèle lent à grosse mise
- **WHEN** un modèle répond en 0,5 seconde par tirage et qu'un essai compte 1 090 tirages
- **THEN** le réglage n'est pas considéré comme bloqué

### Requirement: Échec isolé
Si un réglage échoue, le système SHALL poursuivre les autres et afficher la cause de l'échec.

#### Scenario: Modèle en erreur
- **WHEN** un modèle provoque une erreur sur un réglage
- **THEN** ce réglage est marqué « en échec » avec une phrase d'explication
- **AND** les autres réglages se terminent normalement

#### Scenario: Processus interrompu
- **WHEN** un modèle fait planter le processus qui le calcule
- **THEN** seul le réglage concerné est en échec et les calculs des autres cœurs continuent

### Requirement: Nombre de cœurs réglable
Le système SHALL utiliser par défaut tous les cœurs sauf un, au minimum un, et permettre de changer ce nombre pour les calculs suivants.

#### Scenario: Résultat indépendant du nombre de cœurs
- **WHEN** le même test est exécuté avec 1 puis 2 cœurs
- **THEN** les résultats sont identiques
