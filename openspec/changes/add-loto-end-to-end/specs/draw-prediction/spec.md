# Spec Delta

## Purpose

Applique un réglage testé aux prochains tirages, puis confronte ces prédictions aux vrais résultats, sans laisser croire que des numéros seraient plus probables.

## ADDED Requirements

### Requirement: Prédire les prochains tirages
Le système SHALL produire les grilles des N prochains tirages du jeu, N allant de 1 à 30 et valant 3 par défaut, avec leur date et le réglage choisi, dans la limite des tirages dont le jeu connaît les règles. Un réglage avec complément SHALL être prédit avec la mise d'un de ses résultats : chaque tirage reçoit son nombre moyen de grilles simples par tirage, arrondi à l'entier inférieur.

#### Scenario: Trois tirages de Loto
- **WHEN** l'utilisateur demande 3 tirages après celui du 28 décembre 2026
- **THEN** l'appli affiche les grilles des 30 décembre 2026, 2 janvier 2027 et 4 janvier 2027

#### Scenario: Réglage avec complément
- **WHEN** l'utilisateur prédit 3 tirages avec un réglage « Oui » à 184,80 €, testé à 330 €
- **THEN** chaque tirage a sa grille multiple et 66 grilles simples, soit 330 € par tirage
- **AND** le coût, le retour attendu et la chance de finir gagnant comprennent ces grilles simples

#### Scenario: Tirage déjà passé
- **WHEN** l'historique n'est pas à jour et que l'heure limite d'un tirage est passée
- **THEN** l'appli le signale et propose de mettre à jour l'historique avant de prédire
- **AND** si l'utilisateur continue sans mise à jour, les N tirages sont comptés à partir du prochain à venir : le 5 janvier 2027, 3 tirages sont ceux des 6, 9 et 11 janvier, même si le dernier connu est celui du 28 décembre

#### Scenario: Fin des règles connues
- **WHEN** l'utilisateur demande 3 tirages le 1er octobre 2027, alors que la nouvelle formule du Loto commence le 4
- **THEN** seul celui du 2 octobre est prédit, et l'appli en donne la raison
- **AND** le coût, le retour attendu et la chance de finir gagnant portent sur ce seul tirage

#### Scenario: Modèle lent ou bloqué
- **WHEN** le modèle met du temps à produire les grilles
- **THEN** l'appli reste utilisable, permet d'arrêter la demande, et l'abandonne après 5 minutes sans réponse pour un tirage
- **AND** une grille produite après l'heure limite du tirage n'est pas enregistrée

### Requirement: Tout réglage testé est utilisable
Le système SHALL permettre de prédire avec n'importe quel réglage testé, même battu, incertain ou mal classé.

#### Scenario: Réglage battu
- **WHEN** l'utilisateur choisit un réglage battu
- **THEN** les grilles sont produites et le rang du réglage est rappelé

### Requirement: Présentation honnête
L'écran SHALL afficher le coût total, le retour moyen attendu et la chance de finir gagnant sur ces N tirages, et préciser que la prédiction ne rend aucun numéro plus probable. Ces trois chiffres SHALL porter sur le réglage entier, Numéro7 et codes compris.

#### Scenario: Chance de finir gagnant
- **WHEN** l'utilisateur demande une prédiction pour N tirages
- **THEN** cette chance est calculée pour des essais de N tirages sur tout l'historique, et non reprise du test
- **AND** elle est affichée avec sa marge, ou la mention « marge en attente »
- **AND** les grilles s'affichent sans attendre ce calcul

#### Scenario: Modèle corrigé depuis le test
- **WHEN** le modèle du réglage a changé de version depuis son dernier contrôle
- **THEN** il est contrôlé avant ce calcul, et la chance n'est pas affichée s'il est refusé

#### Scenario: Calcul long
- **WHEN** le calcul de cette chance est estimé à plus de 10 secondes
- **THEN** il n'est pas lancé, et l'appli propose de le lancer en indiquant sa durée
- **AND** en attendant, si la loi des grilles n'est pas connue, le retour moyen est celui du résultat testé, avec la mention « estimation »

#### Scenario: Chiffres affichés
- **WHEN** 3 tirages sont prédits avec un réglage à 3 € qui rend 0,56 € par euro joué
- **THEN** l'appli affiche 9 € à miser et environ 5 € de retour moyen, avec sa marge

#### Scenario: Chiffres avec Numéro7
- **WHEN** 3 tirages sont prédits avec une grille simple et un jeu Numéro7 à 2 € avec « +ou–1 »
- **THEN** l'appli affiche 18,60 € à miser et environ 11 € de retour moyen, Numéro7 compris

### Requirement: Éléments non prédictibles
Quand une option attribue ses numéros au hasard au moment de jouer, le système SHALL le dire au lieu de proposer des numéros.

#### Scenario: Numéro7
- **WHEN** le réglage comprend Numéro7
- **THEN** l'appli indique que son numéro est attribué par la FDJ et ne peut pas être prédit

### Requirement: Enregistrement systématique
Le système SHALL enregistrer toute prédiction dès qu'elle est produite, avec son réglage, son nombre de grilles de complément, sa graine, la version de l'historique et sa dernière date, et la version de calcul. Une prédiction enregistrée MUST NOT être modifiée ni supprimée.

#### Scenario: Prédiction produite
- **WHEN** l'utilisateur demande 3 tirages
- **THEN** les 3 prédictions sont enregistrées sans autre action et apparaissent en attente de résultat

#### Scenario: Demande répétée
- **WHEN** l'utilisateur passe de 3 à 5 tirages avec le même réglage, le même complément et le même historique
- **THEN** les 3 premières prédictions sont inchangées et 2 nouvelles sont enregistrées, sans doublon

### Requirement: Vérification
Quand un tirage prédit est publié, le système SHALL signaler les bons numéros, avec une légende, et le gain réel, puis totaliser les mises et les gains des prédictions vérifiées, pertes comprises.

#### Scenario: Tirage publié
- **WHEN** l'historique est mis à jour avec un tirage prédit
- **THEN** la prédiction passe dans les prédictions vérifiées avec ses bons numéros et son gain
- **AND** le total des mises et des gains est mis à jour

#### Scenario: Plusieurs prédictions pour un tirage
- **WHEN** le même réglage, avec le même complément, a servi à prédire un tirage plusieurs fois, avec des historiques différents ou après une correction du modèle
- **THEN** toutes ces prédictions sont conservées, et seule la dernière produite avant l'heure limite de prise de jeu compte dans le total
- **AND** les autres portent la mention « remplacée »

#### Scenario: Compléments différents
- **WHEN** un tirage est prédit avec un réglage « Oui » d'abord testé à 330 €, puis avec le même réglage testé à 1 000 €
- **THEN** ce sont deux prédictions distinctes, avec 66 et 6 grilles simples, et toutes deux comptent dans le total

#### Scenario: Prédictions identiques
- **WHEN** un tirage est prédit avec « Oui » puis avec « Uniquement », et que le complément moyen, inférieur à une grille par tirage, est arrondi à 0
- **THEN** ces deux demandes donnent une seule prédiction, comptée une fois dans le total

#### Scenario: Tirage corrigé
- **WHEN** la FDJ corrige un tirage déjà vérifié
- **THEN** la vérification et le total sont recalculés, et l'appli signale la correction
- **AND** si le tirage est retiré, la prédiction repasse en attente et sort du total

#### Scenario: Lecture des bons numéros
- **WHEN** un numéro prédit est sorti
- **THEN** il est mis en évidence dans la grille et dans le tirage, et une légende explique cette mise en évidence

#### Scenario: Gains inconnus
- **WHEN** le réglage comprend Numéro7, dont le numéro est attribué par la FDJ
- **THEN** la mise et le gain de Numéro7 sont tous deux exclus du total, et l'appli le précise

#### Scenario: Codes Loto
- **WHEN** une prédiction du Loto est vérifiée
- **THEN** aucun gain au tirage au sort des codes n'est compté, car aucun code n'a été attribué, et l'appli le précise
- **AND** le retour attendu affiché à côté du total est calculé sans les codes ni Numéro7
