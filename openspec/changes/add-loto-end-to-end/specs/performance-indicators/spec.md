# Spec Delta

## Purpose

Définit les indicateurs calculés pour chaque réglage, avec leur marge d'erreur, pour décrire un résultat sous plusieurs angles et sans fausse précision.

## ADDED Requirements

### Requirement: Retour par euro joué
Le système SHALL calculer le total des gains divisé par le total des mises.

#### Scenario: Lecture du retour
- **WHEN** un réglage rend 0,56 € par euro joué
- **THEN** l'appli indique aussi la perte moyenne de 0,44 € par euro joué
- **AND** pour un réglage qui rend 1,04 €, elle indique un gain moyen de 0,04 € sur cet historique

### Requirement: Finir gagnant
Le système SHALL calculer la part des essais dont les gains dépassent strictement ce que l'essai a réellement coûté.

#### Scenario: Mise tout juste récupérée
- **WHEN** un essai rapporte exactement sa mise
- **THEN** il ne compte pas comme gagnant

### Requirement: Gros gain
Le système SHALL calculer la part des essais où au moins une grille, un jeu Numéro7 ou un code rapporte à lui seul au moins 1 000 €. Une grille multiple compte comme une seule grille, pour la somme de ses combinaisons. Ce seuil est le même pour toutes les mises et tous les jeux.

#### Scenario: Seuil atteint ou non
- **WHEN** un essai contient ces gains
- **THEN** il compte ou non comme un gros gain :

| Gains | Gros gain |
|-------|-----------|
| Une grille rapporte 600 € au tirage principal et 400 € au 2nd tirage | oui |
| Une grille de 7 numéros et 1 numéro Chance a 4 bons numéros, et ses combinaisons rapportent 3 fois 400 €, 12 fois 20 € et 6 fois 5 €, soit 1 470 € | oui |
| Deux grilles rapportent chacune 600 €, au même tirage ou non | non |

### Requirement: Gros lot
Le système SHALL calculer la chance qu'un essai touche au moins 1 000 000 € avec une seule combinaison simple ou un seul code. Elle SHALL venir des règles du jeu et des montants publiés, comme si aucun numéro n'était encore sorti, et ne dépendre des grilles que par leur nombre de combinaisons différentes et de codes à chaque tirage. L'appli l'affiche sous la forme « 1 chance sur N », ou « aucune », et précise qu'elle est calculée, et non mesurée.

#### Scenario: Mêmes chances pour tous les numéros
- **WHEN** deux réglages à 330 € jouent une grille simple par tirage, l'un sur tous les numéros et l'autre sur les numéros 32 à 49
- **THEN** leur chance de gros lot est la même : 1 sur 127 000 environ

#### Scenario: Prix d'une option
- **WHEN** le 2nd tirage est ajouté à ce réglage, à la même mise
- **THEN** l'essai compte 110 grilles au lieu de 150, et sa chance de gros lot tombe à 1 sur 172 000 environ

#### Scenario: Combinaisons comptées
- **WHEN** un réglage joue au même tirage 10 fois la même grille simple, ou une grille de 7 numéros et 1 numéro Chance
- **THEN** il a dans le premier cas les chances d'une seule grille simple, et dans le second celles de 21 grilles simples différentes

### Requirement: Part récupérée médiane
Le système SHALL calculer la médiane des gains rapportés à la mise réelle, et l'afficher aussi en euros.

#### Scenario: Affichage
- **WHEN** la médiane est de 33,6 % pour une mise de 330 €
- **THEN** l'appli affiche 111 €

### Requirement: Calcul exact quand il est possible
Quand la loi des grilles d'un modèle est connue, le système SHALL calculer le retour et le gros gain exactement, tirage par tirage, et simuler « finir gagnant » et la part récupérée avec de nouvelles grilles à chaque essai : le résultat vaut alors pour toutes les grilles possibles, pas pour les seules grilles de ses passages. Sinon, les quatre SHALL venir des grilles que jouent ses passages.

#### Scenario: Gros lot rare
- **WHEN** le modèle aléatoire est testé avec d'autres graines
- **THEN** le retour par euro joué est le même
- **AND** il ne dépend pas du fait qu'un essai ait touché le gros lot

#### Scenario: Petite mise
- **WHEN** le modèle aléatoire est testé à 10 € avec 1 puis 100 passages
- **THEN** le gros gain et sa marge sont les mêmes dans les deux tests

### Requirement: Marge d'erreur
Le système SHALL afficher chaque indicateur avec un intervalle à 95 % qui tient compte du hasard des essais et de celui des tirages de l'historique.

#### Scenario: Dix fois plus d'essais
- **WHEN** le nombre de passages est multiplié par 10
- **THEN** la part de la marge due aux essais diminue pour les indicateurs simulés, et la marge d'un indicateur exact ne change pas
- **AND** celle due à l'historique reste, ce que l'appli explique

#### Scenario: Un seul passage
- **WHEN** un test est lancé avec 1 passage
- **THEN** chaque indicateur a une marge, plus large qu'avec 10 passages pour ceux qui varient d'un passage à l'autre

#### Scenario: Contrôle de l'intervalle
- **WHEN** la méthode est appliquée à de nombreux historiques fictifs dont le résultat est connu
- **THEN** l'intervalle contient la vraie valeur dans au moins 90 % des cas
- **AND** cela vaut avec 1 et 100 passages, et pour des essais de 10 et de 110 tirages, pour les quatre indicateurs mesurés du modèle aléatoire, avec ou sans plage de numéros
- **AND** pour une grille toujours identique, cela vaut pour « finir gagnant » et la part récupérée

#### Scenario: Aucun cas observé
- **WHEN** la loi des grilles n'est pas connue et qu'aucun des 111 900 essais d'un réglage n'atteint 1 000 €
- **THEN** l'appli affiche 0 % avec la marge que donneraient 3 gros gains, et non une marge nulle : 3 essais sur 111 900 si un essai compte 1 tirage, et 330 s'il en compte 110, car un même gain fait réussir tous les essais qui jouent ce tirage
- **AND** la mention « marge non fiable » remplace cette marge si ces gains sont trop rares, selon l'exigence suivante

### Requirement: Marge non fiable
Le système SHALL afficher « marge non fiable » à la place de la marge du retour et du gros gain d'un réglage dont les numéros peuvent rapporter au moins 1 000 €, quand on attend moins de 5 de ces gains parmi ses couples différents d'une grille et d'un tirage. Il SHALL dire si ce sont les grilles qui manquent de variété, ou les passages qui sont trop peu nombreux.

#### Scenario: Grille toujours identique
- **WHEN** un modèle joue toujours la même grille simple, comme la grille fixe avec une seule grille saisie, qu'il déclare ou non sa loi, et même si elle doit un bon résultat à un seul gros gain de l'historique
- **THEN** l'appli indique que les gros gains sont trop rares pour mesurer ces deux indicateurs
- **AND** « finir gagnant », la part récupérée et le gros lot gardent leur marge

#### Scenario: Trop peu de passages
- **WHEN** un modèle sans loi connue joue des grilles toutes différentes, mais trop peu pour attendre 5 de ces gains
- **THEN** l'appli dit que les passages sont trop peu nombreux, et non que les grilles manquent de variété

### Requirement: Marge en attente
Le système SHALL rendre les indicateurs d'un réglage consultables avant que leurs marges soient calculées.

#### Scenario: Modèle lent
- **WHEN** les passages du test d'un réglage sont terminés et que ses marges restent à calculer
- **THEN** ses indicateurs et sa note sont affichés avec la mention « marge en attente »
- **AND** l'utilisateur peut arrêter le test sans perdre ces résultats

#### Scenario: Échec pendant les marges
- **WHEN** un modèle ou un jeu échoue ou se bloque pendant le calcul des marges d'un réglage déjà calculé
- **THEN** ses indicateurs et sa note restent affichés, avec la mention « marge impossible à calculer »

### Requirement: Indicateurs propres à un jeu
Le système SHALL accepter jusqu'à 5 indicateurs déclarés par un jeu, positifs et d'autant meilleurs qu'ils sont grands. Ils comptent dans la note entre réglages de ce jeu, jamais entre deux jeux. Le jeu SHALL fournir pour chacun une valeur de référence à une mise donnée, strictement positive, qui joue le rôle du repère.

#### Scenario: Jeu avec un indicateur propre
- **WHEN** un jeu de test déclare un sixième indicateur
- **THEN** il apparaît dans la comparaison de ses réglages avec sa marge
- **AND** il reçoit par défaut 10 % de la note, les autres poids s'ajustant comme quand l'utilisateur en change un

#### Scenario: Référence absente ou nulle
- **WHEN** un jeu de test déclare un indicateur propre sans valeur de référence, ou avec une référence nulle
- **THEN** le contrôle du contrat échoue et nomme cet indicateur

### Requirement: Indicateurs fixés d'avance
Le système SHALL fixer la liste des indicateurs avant le lancement d'un test, et l'enregistrer avec lui.

#### Scenario: Indicateur ajouté plus tard
- **WHEN** une nouvelle version d'un jeu déclare un indicateur de plus
- **THEN** les tests déjà enregistrés gardent leurs indicateurs d'origine
- **AND** leurs résultats ne sont pas classés avec les nouveaux, car leur note n'a pas la même composition
