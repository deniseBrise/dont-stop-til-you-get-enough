# Spec Delta

## Purpose

Résume les indicateurs en une note comparable et honnête, selon l'objectif du joueur, sans départager des réglages que les données ne départagent pas.

## ADDED Requirements

### Requirement: Note sur 100
Le système SHALL donner à chaque réglage une note de 0 à 100 : la moyenne pondérée des notes partielles `100 × valeur / (valeur + repère)` de tous les indicateurs calculés pour lui, avec un poids d'au moins 5 % chacun. À mise, historique et poids égaux, elle MUST NOT dépendre des autres réglages affichés.

#### Scenario: Résultat du repère
- **WHEN** un réglage a les mêmes indicateurs que le repère
- **THEN** sa note est 50

#### Scenario: Résultat exceptionnel
- **WHEN** un indicateur vaut 15 fois celui du repère
- **THEN** sa note partielle est 94
- **AND** aucune note ne dépasse 100

#### Scenario: Poids modifié
- **WHEN** l'utilisateur change un poids
- **THEN** les poids totalisent toujours 100 % : ceux qui sont à 5 %, le minimum, y restent, et les autres s'ajustent en proportion de ce qu'ils ont au-dessus
- **AND** si tous les autres sont à 5 %, ce poids ne peut pas baisser

#### Scenario: Ajout d'un réglage
- **WHEN** un nouveau réglage est testé et ajouté à la comparaison
- **THEN** les notes déjà affichées ne changent pas

### Requirement: Loterie étalon
Le repère SHALL être une loterie étalon : un ticket fictif à 2 €, le même pour tous les jeux et indépendant de tout historique. Ses lots et leurs chances MUST NOT changer d'un test à l'autre. L'appli SHALL préciser que cette loterie est fictive.

#### Scenario: Table des lots
- **WHEN** un ticket de la loterie étalon est joué
- **THEN** il gagne au plus un lot, selon cette table :

| Lot | Une chance sur |
|----:|---------------:|
| 5 000 000 € | 20 000 000 |
| 100 000 € | 2 000 000 |
| 10 000 € | 1 000 000 |
| 3 000 € | 300 000 |
| 1 000 € | 300 000 |
| 500 € | 10 000 |
| 50 € | 2 000 |
| 20 € | 200 |
| 10 € | 150 |
| 5 € | 20 |
| 2 € | 10 |

#### Scenario: Valeurs exactes
- **WHEN** le repère est calculé pour une mise de 330 €
- **THEN** il joue 165 tickets et rend 0,5075 € par euro joué
- **AND** sa part d'essais gagnants est 1,77 %, sa part récupérée médiane 31,2 %, son gros gain 0,135 % et sa chance de gros lot 1 sur 121 213

#### Scenario: Nombre de tickets
- **WHEN** la mise réelle d'un réglage est de 184,80 €, puis de 6 €
- **THEN** le repère joue 92 tickets, le plus grand nombre que cette somme permet, puis 4, son minimum, afin que sa médiane ne soit pas nulle

#### Scenario: Grille simple de Loto
- **WHEN** une grille simple de Loto est testée sur l'historique réel à 10, 330 et 1 000 €
- **THEN** sa note est comprise entre 45 et 60 pour chacun des quatre objectifs

### Requirement: Objectifs
Le système SHALL proposer quatre objectifs, qui fixent les poids des indicateurs selon le tableau « Objectifs » de `docs/cadrage.md`, et permettre de modifier ces poids puis d'y revenir. « Perdre le moins possible » est choisi au départ, puis le dernier choix est conservé.

#### Scenario: Changement d'objectif ou de poids
- **WHEN** l'utilisateur change d'objectif ou modifie un poids
- **THEN** les notes, leurs marges, les rangs et les mentions « battu » sont mis à jour sans relancer de calcul
- **AND** les indicateurs restent identiques

### Requirement: Marge de la note
Le système SHALL calculer la marge de la note à partir des mêmes historiques refaits que celle des indicateurs, en gardant leurs variations communes. Quand la marge du retour et du gros gain n'est pas fiable, celle de la note ne l'est pas non plus.

#### Scenario: Indicateurs liés
- **WHEN** un historique favorable fait monter ensemble le retour, « finir gagnant » et le gros gain
- **THEN** la marge de la note reflète cette hausse commune

#### Scenario: Plus d'essais
- **WHEN** le nombre de passages est multiplié par 10
- **THEN** la part de la marge de la note due aux essais diminue, comme pour les indicateurs

#### Scenario: Gros gain jamais observé
- **WHEN** la loi des grilles n'est pas connue, que la marge reste fiable, qu'aucun des 111 900 essais à 330 €, d'un seul tirage chacun, ne touche un gros gain et que l'objectif est « Viser un gros gain »
- **THEN** la marge de la note est d'au moins 1,16 point : la marge de 3 essais donne 1,94 sur 100 à cet indicateur, qui compte pour 60 %

### Requirement: Marge combinée
La marge combinée de deux réglages SHALL être la racine carrée de la somme des carrés de leurs marges s'ils ont la même version d'un modèle avec les mêmes paramètres du modèle, et la somme de leurs marges sinon.

#### Scenario: Deux marges de 0,6
- **WHEN** deux réglages du modèle aléatoire ont chacun une marge de 0,6
- **THEN** leur marge combinée est 0,85 s'ils jouent tous les numéros, et 1,2 si l'un joue les numéros 1 à 31 et l'autre 32 à 49

### Requirement: Réglages classés
Le système SHALL classer séparément les réglages de chaque mise demandée. Seul un réglage classé, selon la table ci-dessous, reçoit un rang, peut être dit « battu » et compte dans le rang ou la mention « battu » des autres. Masquer des lignes par un filtre MUST NOT changer un rang ni une mention.

#### Scenario: Qui est classé
- **WHEN** un réglage réuni dans la comparaison se trouve dans une ou plusieurs de ces situations
- **THEN** il en porte les mentions, et il est classé si aucune ne l'exclut :

| Situation | Mention | Classé |
|-----------|---------|--------|
| Marges calculées et fiables | aucune | oui |
| Historique, moteur ou jeu plus ancien que l'actuel | à actualiser | oui |
| Modèle modifié depuis son test | ancienne version du modèle | oui |
| Marges pas encore calculées | marge en attente | non |
| Marges qui ne le seront jamais, car le test ne peut plus être repris | marge non calculée | non |
| Échec pendant le calcul des marges | marge impossible à calculer | non |
| Gros gains trop rares pour être mesurés | marge non fiable | non |

#### Scenario: Meilleure note non classée
- **WHEN** un réglage non classé a la meilleure note
- **THEN** il est affiché sans rang, et le meilleur réglage classé est 1er

#### Scenario: Lignes masquées
- **WHEN** l'utilisateur masque les réglages battus ou filtre une option
- **THEN** les rangs et les mentions « ex æquo », « incertain » et « battu » des lignes restantes ne changent pas

#### Scenario: Plusieurs mises
- **WHEN** des réglages à 110, 220 et 330 € sont affichés ensemble
- **THEN** chaque mise a son propre classement

### Requirement: Rangs et égalités
Le rang d'un réglage SHALL être 1 plus le nombre de réglages nettement meilleurs, c'est-à-dire dont la note le dépasse de plus que leur marge combinée. Il MUST NOT être meilleur que celui d'un réglage mieux noté. Les réglages de même rang sont « ex æquo ».

#### Scenario: Rangs attendus
- **WHEN** des réglages ont ces notes et ces marges combinées
- **THEN** leurs rangs sont :

| Notes | Marge combinée | Rangs |
|-------|----------------|-------|
| 56,0 et 55,2 | 0,85 | 1er ex æquo, 1er ex æquo |
| 56,0 et 55,0 | 0,85 | 1er, 2e |
| 56,0, 55,5 et 55,0 | 0,8 pour chaque paire | 1er ex æquo, 1er ex æquo, 2e |
| A 56,0 et B 55,1 sur tous les numéros, X 55,0 sur les numéros 1 à 31 | 0,85 entre A et B, 1,2 avec X | A 1er, B et X 2es ex æquo, bien que X ne soit pas nettement derrière A |

### Requirement: Classement provisoire
Tant que des réglages de la comparaison attendent leur marge, même masqués par un filtre, le système SHALL présenter les rangs comme provisoires et indiquer combien de réglages ne sont pas encore classés.

#### Scenario: Test arrêté avant les marges
- **WHEN** 5 réglages sur 8 ont leur marge et que le test est arrêté, mais peut encore être repris
- **THEN** le classement porte la mention « provisoire, 3 réglages non classés »

#### Scenario: Réglages qui n'auront pas de marge
- **WHEN** il ne reste rien à calculer, ou que le test ne peut plus être repris, et que des réglages ont échoué ou n'ont pas de marge
- **THEN** le classement n'est pas provisoire, et l'appli indique combien de réglages n'ont pas pu être classés, avec la cause

### Requirement: Réglage incertain
Le système SHALL afficher « incertain » à la place du rang quand plus de 40 % des places, et au moins 5, restent possibles pour un réglage. Les places possibles vont de son rang à la dernière place, moins le nombre de réglages nettement moins bons que lui.

#### Scenario: Marge très large
- **WHEN** un réglage peut se trouver entre la 3e et la 11e place sur 13
- **THEN** son rang est « incertain » et sa note reste affichée avec sa marge

### Requirement: Réglage battu
Le système SHALL signaler comme « battu » un réglage classé, même « incertain », quand un même autre réglage classé, à mise égale, est meilleur au-delà de leur marge combinée sur tous les indicateurs de la note, gros lot à part. La mise est égale si la mise demandée est la même et que les mises réelles, au prix le plus élevé, s'écartent au plus de 5 % de la plus grande. Si le poids du gros lot dépasse 5 %, cet autre réglage SHALL aussi ne pas y être moins bon au-delà de cette marge.

#### Scenario: Mise égale ou non
- **WHEN** un autre réglage remplit les conditions sur les indicateurs
- **THEN** le premier est « battu » si la mise demandée est 10 € et qu'ils jouent chacun 8,80 €
- **AND** il ne l'est pas si la mise demandée est 330 € et qu'ils jouent 184,80 € et 330 €

#### Scenario: Rôle du gros lot
- **WHEN** une grille simple sans option est nettement moins bonne que la même avec 2nd tirage et Numéro7 sur les quatre indicateurs mesurés, à 330 €, mais garde la meilleure chance de gros lot
- **THEN** elle est « battue » tant que le gros lot pèse 5 %, le minimum, ce que ne change pas le réglage des autres poids
- **AND** elle ne l'est pas avec l'objectif « Viser le gros lot »

#### Scenario: Constat sans conséquence
- **WHEN** un réglage est signalé comme battu
- **THEN** il reste affiché par défaut, testable et utilisable pour prédire
- **AND** une phrase explique ce que « battu » signifie, à côté du filtre qui permet de masquer ces réglages
