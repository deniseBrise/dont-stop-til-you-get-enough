# Spec Delta

## Purpose

Applique un réglage testé aux prochains tirages, puis confronte ces prédictions aux vrais résultats, sans laisser croire que des numéros seraient plus probables.

## ADDED Requirements

### Requirement: Prédire les prochains tirages
Le système SHALL produire les grilles des N prochains tirages du jeu, N allant de 1 à 10 et valant 1 par défaut, avec leur date et le réglage choisi, dans la limite des tirages dont le jeu connaît les règles. Un réglage avec complément SHALL être prédit avec la mise d'un de ses résultats : chaque tirage reçoit en plus le nombre moyen de grilles de complément par tirage, arrondi à l'entier inférieur. Les grilles SHALL être celles du passage n° 1.

#### Scenario: Réglage avec complément
- **WHEN** l'utilisateur prédit 3 tirages avec un réglage de 100 grilles simples, testé à 330 €
- **THEN** chaque tirage a 150 grilles simples, soit 330 € par tirage

#### Scenario: Tirage déjà passé
- **WHEN** l'utilisateur prédit alors qu'une mise à jour de l'historique lui est proposée
- **THEN** l'appli le rappelle avant de prédire
- **AND** s'il continue sans mise à jour, ou prédit le soir même d'un tirage, les N tirages sont comptés à partir du prochain à venir : le 5 janvier 2027, 3 tirages sont ceux des 6, 9 et 11 janvier, même si le dernier connu est celui du 28 décembre

#### Scenario: Fin des règles connues
- **WHEN** l'utilisateur demande 3 tirages de Loto le 1er octobre 2027, alors que la nouvelle formule commence le 4
- **THEN** seul celui du 2 octobre est prédit, et l'appli en donne la raison
- **AND** les chiffres affichés portent sur ce seul tirage

#### Scenario: Modèle lent, bloqué ou en échec
- **WHEN** le modèle met du temps à produire les grilles
- **THEN** l'appli reste utilisable, permet d'arrêter la demande, et l'abandonne dans le même délai qu'un test (table « Étendue d'un échec » de `evaluation-jobs`)
- **AND** si le modèle ou le jeu échoue, ou si une grille est invalide ou arrive après l'heure limite, la demande s'arrête et l'appli en donne la cause : rien n'est enregistré pour ce tirage, et les chiffres affichés portent sur les tirages déjà produits, qui sont gardés

### Requirement: Grilles lisibles
L'écran Prédire SHALL montrer les grilles d'un seul tirage à la fois, après un résumé en une phrase de ce qu'il faut jouer et de son prix. Avant le tirage, les grilles SHALL être numérotées dans l'ordre où le modèle les donne. Au-delà de 100 grilles, la liste SHALL être découpée en pages, avec le nombre total de grilles toujours visible.

#### Scenario: Beaucoup de grilles simples
- **WHEN** l'utilisateur prédit le prochain tirage avec un réglage de 100 grilles simples, testé à 330 €
- **THEN** l'écran résume : 150 grilles simples, pour 330 €, sur au moins 25 bulletins
- **AND** il les montre en liste compacte, par pages de 100, et une page s'affiche en moins d'une seconde

#### Scenario: Grille multiple
- **WHEN** il prédit ce tirage avec une grille multiple de 9 numéros et 1 numéro Chance
- **THEN** l'écran la montre avec ses numéros cochés, son prix de 277,20 € et les 126 grilles simples qu'elle vaut

#### Scenario: Plusieurs tirages
- **WHEN** l'utilisateur prédit 3 tirages
- **THEN** l'écran montre les grilles du premier, et donne accès aux autres par leur date

### Requirement: Tout réglage testé est utilisable
Le système SHALL permettre de prédire avec n'importe quel réglage testé d'un jeu à historique réel, si les versions installées du jeu et du modèle l'acceptent encore, même battu, incertain ou mal classé.

#### Scenario: Réglage battu
- **WHEN** l'utilisateur choisit un réglage battu
- **THEN** les grilles sont produites et le rang du réglage est rappelé

#### Scenario: Ancienne version du modèle
- **WHEN** l'utilisateur choisit un résultat obtenu avec une ancienne version du modèle
- **THEN** les grilles sont produites avec la version installée, et l'appli le précise
- **AND** si le jeu ou le modèle n'est plus proposé, ou n'accepte plus ce réglage, l'appli l'explique et ne produit aucune grille

### Requirement: Présentation honnête
L'écran SHALL afficher le coût total, le retour moyen attendu et la chance de finir gagnant sur ces N tirages, et préciser que la prédiction ne rend aucun numéro plus probable. Ces trois chiffres SHALL porter sur le réglage entier : complément, Numéro7 et codes compris.

#### Scenario: Chiffres affichés
- **WHEN** 3 tirages sont prédits avec un réglage à 3 € qui rend 0,56 € par euro joué, puis avec une grille simple et un jeu Numéro7 à 2 € avec « +ou–1 »
- **THEN** l'appli affiche, avec leur marge, 9 € à miser et environ 5 € de retour moyen, puis 18,60 € à miser et environ 11 €

#### Scenario: Chance de finir gagnant
- **WHEN** l'utilisateur demande une prédiction pour N tirages, ce qui vaut accord pour ce calcul s'il est court
- **THEN** cette chance est calculée pour des essais de N tirages sur tout l'historique, et non reprise du test
- **AND** elle est affichée avec sa marge, ou la mention « marge en attente »
- **AND** les grilles s'affichent sans attendre ce calcul
- **AND** si l'historique compte moins de N tirages, elle n'est pas affichée, et l'appli dit pourquoi
- **AND** si l'appli se ferme avant la fin du calcul, la prédiction le signale et propose de le reprendre
- **AND** si le modèle ou le jeu échoue pendant ce calcul, l'appli en donne la cause à la place des chiffres qui manquent, ou la mention « marge impossible à calculer » s'il ne manque que la marge

#### Scenario: Calcul long
- **WHEN** le calcul de cette chance est estimé à plus de 10 secondes
- **THEN** il n'est pas lancé, et l'appli propose de le lancer en indiquant sa durée
- **AND** en attendant, si la loi des grilles n'est pas connue ou pas encore contrôlée, le retour moyen est celui du résultat testé, avec la mention « estimation », ou n'est pas affiché si ce résultat vient d'une autre version du modèle, du jeu ou du moteur

#### Scenario: Version du modèle pas encore contrôlée
- **WHEN** la version installée du modèle n'a pas encore été contrôlée pour ces grilles
- **THEN** elle l'est avant ce calcul, et avant d'afficher un retour moyen tiré de sa loi
- **AND** si elle est refusée, ni la chance ni ce retour ne sont affichés

#### Scenario: Numéro7
- **WHEN** le réglage comprend une option dont les numéros sont attribués au hasard au moment de jouer, comme Numéro7
- **THEN** l'appli indique que son numéro est attribué par la FDJ et ne peut pas être prédit

### Requirement: Enregistrement systématique
Le système SHALL enregistrer toute prédiction valide dès qu'elle est produite, avant l'heure limite du tirage, avec son réglage, son nombre de grilles de complément, son passage, la version de l'historique et sa dernière date, et la version de calcul. Une prédiction enregistrée MUST NOT être modifiée ni supprimée.

#### Scenario: Prédiction produite
- **WHEN** l'utilisateur demande 3 tirages
- **THEN** les 3 prédictions sont enregistrées sans autre action et apparaissent en attente de résultat
- **AND** une prédiction qui ne peut pas être enregistrée, par exemple parce que le disque est plein, n'est pas affichée, et l'appli en donne la cause

#### Scenario: Demande répétée
- **WHEN** l'utilisateur passe de 3 à 5 tirages avec le même réglage, le même complément et le même historique
- **THEN** les 3 premières prédictions sont inchangées et 2 nouvelles sont enregistrées, sans doublon
- **AND** après une mise à jour de l'historique, un modèle qui ne s'en sert pas, comme l'aléatoire, redonne les mêmes grilles aux mêmes dates : rien n'est ajouté

### Requirement: Vérification
Quand un tirage prédit est publié, le système SHALL signaler les bons numéros et le gain réel, puis totaliser les mises et les gains des prédictions vérifiées, pertes comprises.

#### Scenario: Tirage publié
- **WHEN** l'historique est mis à jour avec un tirage prédit
- **THEN** la prédiction passe dans les prédictions vérifiées avec son gain, et le total est mis à jour
- **AND** chaque bon numéro est mis en évidence dans la grille et dans le tirage, à part pour le tirage principal et le 2nd tirage, et une légende l'explique

#### Scenario: Beaucoup de grilles à vérifier
- **WHEN** une prédiction de 150 grilles est vérifiée
- **THEN** l'écran donne le nombre de grilles gagnantes et le gain total, puis les grilles avec leur numéro, de la plus gagnante à la moins gagnante

#### Scenario: Tirage corrigé
- **WHEN** la FDJ corrige un tirage déjà vérifié, ou qu'une nouvelle version du jeu corrige ses gains
- **THEN** la vérification et le total sont recalculés, et l'appli signale la correction
- **AND** si le tirage est retiré, la prédiction repasse en attente et sort du total

#### Scenario: Numéro7 et codes exclus
- **WHEN** une prédiction du Loto est vérifiée
- **THEN** le total exclut la mise et le gain de Numéro7, dont le numéro est attribué par la FDJ, et tout gain aux codes, car aucun code n'a été attribué
- **AND** l'appli le précise, et calcule sur la même base le retour attendu affiché à côté du total

### Requirement: Une prédiction comptée par réglage et par tirage
Le total SHALL compter une seule prédiction par tirage et par réglage, complément compris : à options égales, seul compte le nombre total de grilles du tirage. Toutes les prédictions sont conservées.

#### Scenario: Plusieurs prédictions pour un tirage
- **WHEN** un tirage est prédit plusieurs fois
- **THEN** le total les compte ainsi :

| Prédictions du même tirage | Compté dans le total |
|----------------------------|----------------------|
| Même réglage et même complément, mais des grilles différentes, car l'historique, le jeu ou le moteur a changé | la dernière produite avant l'heure limite de prise de jeu ; les autres portent la mention « remplacée » |
| Mêmes choix, avec deux versions du modèle | les deux, car une version modifiée est un autre modèle |
| 100 grilles simples testées à 330 €, puis à 1 000 € : 50 et 13 grilles de complément par tirage | les deux, qui sont distinctes |
| 1 grille simple et un jeu Numéro7 à 2 €, testés à 110 €, puis à 330 € : le complément moyen, inférieur à une grille par tirage, est arrondi à 0 | une seule, car c'est la même prédiction |
| Deux jeux Numéro7 à 2 € avec « +ou–1 », et 1 grille simple testée à 20 € ou 5 testées à 330 € : avec un complément de 4 ou de 0, c'est toujours 5 grilles par tirage | une seule, car c'est la même prédiction |
