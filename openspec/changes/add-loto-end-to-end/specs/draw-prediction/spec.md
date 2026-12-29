# Spec Delta

## Purpose

Applique un réglage testé aux prochains tirages, puis confronte ces prédictions aux vrais résultats, sans laisser croire que des numéros seraient plus probables.

## ADDED Requirements

### Requirement: Prédire les prochains tirages
Le système SHALL produire les grilles des N prochains tirages du jeu, N allant de 1 à 30 et valant 3 par défaut, avec leur date et le réglage choisi.

#### Scenario: Trois tirages de Loto
- **WHEN** l'utilisateur demande 3 tirages après celui du 28 décembre 2026
- **THEN** l'appli affiche les grilles des 30 décembre 2026, 2 janvier 2027 et 4 janvier 2027

#### Scenario: Tirage déjà passé
- **WHEN** l'historique n'est pas à jour et qu'un tirage a déjà eu lieu
- **THEN** l'appli le signale et propose de mettre à jour l'historique avant de prédire

### Requirement: Tout réglage testé est utilisable
Le système SHALL permettre de prédire avec n'importe quel réglage testé, même battu, incertain ou mal classé.

#### Scenario: Réglage battu
- **WHEN** l'utilisateur choisit un réglage battu
- **THEN** les grilles sont produites et le rang du réglage est rappelé

### Requirement: Présentation honnête
L'écran SHALL afficher le coût total, le retour moyen attendu et la chance de finir gagnant sur ces N tirages, et préciser que la prédiction ne rend aucun numéro plus probable.

#### Scenario: Chiffres affichés
- **WHEN** 3 tirages sont prédits avec un réglage à 3 € qui rend 0,56 € par euro joué
- **THEN** l'appli affiche 9 € à miser et environ 5 € de retour moyen

### Requirement: Éléments non prédictibles
Quand une option attribue ses numéros au hasard au moment de jouer, le système SHALL le dire au lieu de proposer des numéros.

#### Scenario: Numéro7
- **WHEN** le réglage comprend Numéro7
- **THEN** l'appli indique que son numéro est attribué par la FDJ et ne peut pas être prédit

### Requirement: Enregistrement des prédictions
Le système SHALL permettre d'enregistrer une prédiction avec son réglage, sa graine et la dernière date connue de l'historique. Une prédiction enregistrée MUST NOT être modifiable.

#### Scenario: Enregistrement
- **WHEN** l'utilisateur enregistre une prédiction
- **THEN** elle apparaît dans la liste des prédictions en attente de résultat
- **AND** elle peut être supprimée après confirmation

### Requirement: Vérification
Quand les résultats d'un tirage prédit sont connus, le système SHALL afficher les bons numéros et le gain réel, et totaliser les mises et les gains des prédictions vérifiées, pertes comprises.

#### Scenario: Tirage publié
- **WHEN** l'historique est mis à jour avec un tirage prédit
- **THEN** la prédiction passe dans les prédictions vérifiées avec ses bons numéros et son gain
- **AND** le total des mises et des gains est mis à jour

#### Scenario: Gains inconnus
- **WHEN** le gain dépend d'un code ou d'un numéro attribué par la FDJ
- **THEN** il est exclu du total et l'appli le précise
