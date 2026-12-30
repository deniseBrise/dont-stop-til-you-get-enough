# Spec Delta

## Purpose

Définit les indicateurs calculés pour chaque réglage, avec leur marge d'erreur, pour décrire un résultat sous plusieurs angles et sans fausse précision.

## ADDED Requirements

### Requirement: Retour par euro joué
Le système SHALL calculer le total des gains divisé par le total des mises, exactement quand la loi des grilles est connue, sinon sur tous les essais joués.

#### Scenario: Lecture du retour
- **WHEN** un réglage rend 0,56 € par euro joué
- **THEN** l'appli indique aussi la perte moyenne de 0,44 € par euro joué

### Requirement: Finir gagnant
Le système SHALL calculer la part des essais dont les gains dépassent strictement ce que l'essai a réellement coûté.

#### Scenario: Mise tout juste récupérée
- **WHEN** un essai rapporte exactement sa mise
- **THEN** il ne compte pas comme gagnant

### Requirement: Gros gain
Le système SHALL calculer la part des essais où au moins une grille, un jeu Numéro7 ou un code rapporte à lui seul au moins 1 000 €. Une grille multiple compte comme une seule grille, pour la somme de ses combinaisons. Ce seuil est le même pour toutes les mises et tous les jeux. Elle est calculée exactement quand la loi des grilles est connue, sinon sur les essais joués.

#### Scenario: Gains d'une même grille
- **WHEN** une grille rapporte 600 € au tirage principal et 400 € au 2nd tirage
- **THEN** l'essai atteint le seuil de 1 000 €

#### Scenario: Gains d'une grille multiple
- **WHEN** une grille de 7 numéros a 4 bons numéros et que ses combinaisons rapportent 3 fois 400 €, 12 fois 20 € et 6 fois 5 €
- **THEN** elle rapporte 1 470 € et l'essai atteint le seuil, même si aucune combinaison ne l'atteint seule

#### Scenario: Gains de deux grilles
- **WHEN** deux grilles rapportent chacune 600 €, au même tirage ou non
- **THEN** l'essai n'atteint pas le seuil

#### Scenario: Petite mise
- **WHEN** le modèle aléatoire est testé à 10 € avec 1 puis 100 passages
- **THEN** le gros gain et sa marge sont les mêmes dans les deux tests

### Requirement: Part récupérée médiane
Le système SHALL calculer la médiane des gains rapportés à la mise réelle, et l'afficher aussi en euros.

#### Scenario: Affichage
- **WHEN** la médiane est de 33,6 % pour une mise de 330 €
- **THEN** l'appli affiche 111 €

### Requirement: Marge d'erreur
Le système SHALL afficher chaque indicateur avec un intervalle à 95 % qui tient compte du hasard des essais et de celui des tirages de l'historique.

#### Scenario: Beaucoup d'essais, peu de gros lots
- **WHEN** le nombre de passages est multiplié par 10
- **THEN** la part de la marge due aux essais diminue pour les indicateurs simulés
- **AND** la marge d'un retour ou d'un gros gain calculé exactement ne change pas
- **AND** celle due à l'historique reste, ce que l'appli explique

#### Scenario: Un seul passage
- **WHEN** un test est lancé avec 1 passage
- **THEN** chaque indicateur a une marge, plus large qu'avec 10 passages pour les indicateurs simulés

#### Scenario: Contrôle de l'intervalle
- **WHEN** la méthode est appliquée à de nombreux historiques fictifs dont le résultat est connu
- **THEN** l'intervalle contient la vraie valeur dans au moins 90 % des cas
- **AND** cela vaut avec 1 et 100 passages, et pour des essais de 10 et de 110 tirages, pour les quatre indicateurs du modèle aléatoire, avec ou sans plage de numéros
- **AND** pour une grille toujours identique, cela vaut pour « finir gagnant » et la part récupérée

#### Scenario: Aucun cas observé
- **WHEN** la loi des grilles n'est pas connue et qu'aucun des 111 900 essais d'un réglage n'atteint 1 000 €
- **THEN** l'appli affiche 0 % avec une marge d'au moins 3 essais sur 111 900, et non une marge nulle

### Requirement: Marge non fiable
Le système SHALL afficher « marge non fiable » pour le retour et le gros gain d'un modèle dont les grilles sont trop peu variées : parmi ses couples différents d'une grille et d'un tirage, on attend moins de 5 gains d'au moins 1 000 € venant des numéros.

#### Scenario: Grille toujours identique
- **WHEN** un modèle joue toujours la même grille simple, qu'il déclare ou non sa loi
- **THEN** l'appli indique que les gros gains sont trop rares pour mesurer ces deux indicateurs
- **AND** « finir gagnant » et la part récupérée gardent leur marge
- **AND** le réglage ne reçoit pas de rang

#### Scenario: Grille chanceuse
- **WHEN** cette grille doit son bon résultat à un seul gros gain de l'historique
- **THEN** son retour et son gros gain portent la même mention, car leur marge ne suffit pas à écarter un coup de chance

#### Scenario: Trop peu d'essais
- **WHEN** un modèle sans loi connue joue des grilles toutes différentes, mais trop peu pour attendre 5 de ces gains
- **THEN** l'appli dit que les essais sont trop peu nombreux, et non que les grilles manquent de variété

### Requirement: Marge en attente
Le système SHALL rendre les indicateurs d'un réglage consultables avant que leurs marges soient calculées, avec la mention « marge en attente ». Un réglage sans marge MUST NOT recevoir de rang ni être signalé comme battu.

#### Scenario: Modèle lent
- **WHEN** les passages du test d'un réglage sont terminés et que ses marges restent à calculer
- **THEN** ses indicateurs et sa note sont affichés avec « marge en attente »
- **AND** l'utilisateur peut arrêter le test sans perdre ces résultats

#### Scenario: Échec pendant les marges
- **WHEN** un modèle échoue ou se bloque pendant le calcul des marges d'un réglage déjà calculé
- **THEN** ses indicateurs et sa note restent affichés, avec la mention « marge impossible à calculer »

### Requirement: Indicateurs propres à un jeu
Le système SHALL accepter des indicateurs déclarés par un jeu, positifs et d'autant meilleurs qu'ils sont grands. Ils comptent dans la note entre réglages de ce jeu, jamais entre deux jeux.

#### Scenario: Jeu avec un indicateur propre
- **WHEN** un jeu de test déclare un cinquième indicateur
- **THEN** il apparaît dans la comparaison de ses réglages avec sa marge
- **AND** il reçoit par défaut 10 % de la note, les autres poids étant réduits en proportion

### Requirement: Indicateurs fixés d'avance
Le système SHALL fixer la liste des indicateurs avant le lancement d'un test, et l'enregistrer avec lui.

#### Scenario: Indicateur ajouté plus tard
- **WHEN** une nouvelle version d'un jeu déclare un indicateur de plus
- **THEN** les tests déjà enregistrés gardent leurs indicateurs d'origine
- **AND** leurs résultats sont « à actualiser » et ne sont pas classés avec les nouveaux, car leur note n'a pas la même composition
