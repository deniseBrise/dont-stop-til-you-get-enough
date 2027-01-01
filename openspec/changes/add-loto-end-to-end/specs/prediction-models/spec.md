# Spec Delta

## Purpose

Définit ce qu'est un modèle de prédiction, ce qu'il a le droit de voir et comment on en ajoute un, en commençant par le modèle aléatoire et la grille fixe.

## ADDED Requirements

### Requirement: Découverte automatique des modèles
Le système SHALL proposer tout modèle valide présent dans le dossier des modèles au démarrage, et ne permettre de l'utiliser qu'avec les jeux dont il sait remplir les grilles. Il MUST NOT demander de grille à un modèle au démarrage.

#### Scenario: Ajout d'un modèle
- **WHEN** un fichier de modèle valide est déposé et que l'appli redémarre
- **THEN** le modèle est proposé dans l'écran Tester avec ses paramètres

#### Scenario: Modèle invalide ou en double
- **WHEN** un fichier de modèle ne respecte pas le contrat, ou que deux fichiers déclarent le même modèle
- **THEN** aucun d'eux n'est proposé, et un message nomme le ou les fichiers et ce qui ne va pas
- **AND** l'appli démarre avec les autres modèles

#### Scenario: Modèle incompatible
- **WHEN** un modèle ne sait pas remplir les grilles du jeu choisi
- **THEN** il est affiché comme incompatible avec ce jeu, avec la raison

#### Scenario: Fichier lent ou bloqué au démarrage
- **WHEN** un fichier de modèle met 20 secondes à se charger, ou ne finit jamais
- **THEN** l'appli s'ouvre normalement et laisse consulter les résultats enregistrés
- **AND** les jeux et les modèles ne sont proposés, et les calculs possibles, qu'une fois tous les fichiers chargés, ou au bout d'une minute : ceux qui chargent encore sont alors signalés comme invalides
- **AND** un modèle qui ne rend jamais ses grilles ni leur loi ne gêne pas le démarrage

### Requirement: Contrat d'un modèle
Un modèle SHALL rendre le nombre de grilles demandé, chacune de la forme demandée et autorisée par le jeu, tirer tout hasard de la graine qu'il reçoit et pouvoir jouer le premier tirage de l'historique, sans aucun tirage antérieur. Il peut déclarer la loi de ses grilles, seulement si elles sont choisies indépendamment les unes des autres.

#### Scenario: Grille invalide
- **WHEN** un modèle rend une grille avec deux fois le même numéro, une grille de 7 numéros au lieu de 5, ou une grille de moins que demandé
- **THEN** les réglages qui la jouent sont marqués « en échec » avec le nom du modèle et la cause
- **AND** les autres réglages du test continuent

### Requirement: Grilles gardées
Quand un modèle ne déclare pas sa loi, le système SHALL garder les grilles qu'il donne à chaque passage pour chaque tirage, et les réutiliser pour les autres mises, les autres options et les tests suivants qui en demandent le même nombre, tant que les tirages antérieurs n'ont pas changé.

#### Scenario: Modèle lent, plusieurs mises et options
- **WHEN** un modèle répond en 0,5 seconde, et que 1 grille simple par tirage est testée avec 1 passage, à 110 et 330 €, sans et avec 2nd tirage
- **THEN** il donne ses grilles une seule fois pour ces quatre résultats, soit 1 119 réponses et environ 9 minutes sur un cœur, marges à part

#### Scenario: Historique complété ou corrigé
- **WHEN** 3 tirages plus récents s'ajoutent à l'historique et que le même test est refait
- **THEN** seuls ces 3 tirages demandent de nouvelles grilles, marges à part
- **AND** si un ancien tirage est corrigé, tous ceux qui le suivent en demandent aussi

### Requirement: Données d'un modèle
Un modèle SHALL pouvoir ranger ce qu'il veut dans une table réservée aux modèles, chaque objet étant rattaché à l'UUID d'un test, d'un passage ou d'un tirage, et le relire plus tard. Il MUST NOT y retrouver un objet rangé en jouant un tirage plus récent ou sur un historique différent, ni un objet d'un autre modèle ou d'une autre version du sien, sauf les grilles saisies par l'utilisateur.

#### Scenario: Calcul réutilisé
- **WHEN** un modèle lent range son calcul avec l'UUID du tirage qu'il joue, puis rejoue ce tirage pour un autre passage, même après un redémarrage
- **THEN** il relit ce calcul au lieu de le refaire

#### Scenario: Aucun indice sur l'avenir
- **WHEN** un modèle range tous les tirages qu'il voit en jouant celui du 28 décembre 2026, puis joue celui du 1er janvier 2024
- **THEN** il ne retrouve rien de ce qu'il a rangé à ce moment-là
- **AND** il ne retrouve pas non plus, sur le vrai historique, ce qu'il a rangé sur un historique refait

#### Scenario: Ancien tirage corrigé
- **WHEN** la FDJ corrige un ancien tirage
- **THEN** les objets rangés en jouant les tirages suivants ne sont plus rendus, et ceux d'avant le restent

#### Scenario: Appel interrompu
- **WHEN** un modèle échoue ou est arrêté avant d'avoir rendu ses grilles
- **THEN** rien de ce qu'il a rangé pendant cet appel n'est gardé

### Requirement: Aucun accès au futur
Pour jouer un tirage, le système SHALL ne fournir au modèle que les tirages strictement antérieurs à celui-ci.

#### Scenario: Modèle espion
- **WHEN** un modèle de test tente d'utiliser le tirage qu'il joue ou un tirage postérieur, en produisant des grilles ou en décrivant leur loi
- **THEN** ces données lui sont inaccessibles dans les deux cas

### Requirement: Version d'un modèle
Le système SHALL identifier chaque version d'un modèle par son numéro et par l'empreinte de son fichier, lus au démarrage, et la traiter comme un modèle à part. Modifier un modèle, même sans changer son numéro, MUST NOT rien changer aux résultats de ses versions précédentes : ils restent consultables et classés, avec la mention « ancienne version du modèle ».

#### Scenario: Modèle modifié
- **WHEN** le fichier d'un modèle déjà testé est modifié sans changer son numéro, puis que l'appli redémarre
- **THEN** la nouvelle version est contrôlée avant son premier calcul, et ses réglages sont à tester
- **AND** même si elle est refusée, les résultats de l'ancienne restent classés
- **AND** l'appli distingue les deux versions par le début de leur empreinte

#### Scenario: Modification pendant un test
- **WHEN** le fichier d'un modèle est modifié pendant que l'appli le teste
- **THEN** le test se termine avec la version lue au démarrage
- **AND** la nouvelle version n'est proposée qu'au redémarrage suivant

### Requirement: Contrôle du modèle
Avant le premier calcul qui rejoue l'historique d'un jeu avec une version d'un modèle, test ou chance de finir gagnant, le système SHALL refuser ce modèle si ses grilles ou leur loi dépendent du test, grilles saisies à part, ou de ce qu'il a reçu ou rangé lors d'appels précédents, ou si ses grilles contredisent nettement la loi qu'il déclare. Seuls les modèles fournis avec l'appli, non modifiés, en sont dispensés, car les tests du projet les contrôlent.

#### Scenario: Modèles contrôlés
- **WHEN** le premier test d'un modèle est lancé
- **THEN** le contrôle donne ce résultat :

| Modèle de test | Résultat |
|----------------|----------|
| Il retient les tirages reçus et s'en sert pour jouer un tirage plus ancien, même seulement à partir de 100 tirages connus | refusé |
| Il réutilise un calcul fait pour un autre tirage, un autre historique, une autre forme de grille, d'autres paramètres, un autre nombre de grilles ou une autre graine, qu'il l'ait gardé en mémoire ou rangé dans ses données | refusé |
| Il range une graine tirée au hasard, au lieu de partir de celle du passage | refusé |
| Il range un calcul avec tout ce dont il dépend, et le refait s'il ne le retrouve pas | accepté |
| Il joue les grilles saisies, comme une grille fixe dont seul un commentaire a changé, même avec une seule grille | accepté |
| Il déclare une loi uniforme mais garde la même grille pendant tout un essai, même si le test ne joue qu'un tirage par essai | refusé |
| Il déclare une loi uniforme mais ne joue que des grilles toutes paires ou toutes impaires, où chaque numéro sort aussi souvent que prévu | refusé |
| Il déclare une loi uniforme mais répartit les numéros entre les grilles d'un même tirage, pour qu'elles en aient le moins possible en commun | refusé |
| Sa loi est juste, pour toutes les formes de grille du Loto et trois valeurs de paramètre | accepté |

#### Scenario: Contrôle refusé ou interrompu
- **WHEN** le contrôle refuse le modèle, ou que celui-ci se bloque ou plante pendant le contrôle, pour une forme de grille et des paramètres du modèle
- **THEN** seuls les réglages qui jouent cette forme avec ces paramètres sont « en échec », avec la cause
- **AND** les autres sont calculés, et les résultats obtenus après un contrôle réussi restent valables

### Requirement: Modèle aléatoire
Le système SHALL fournir un modèle qui choisit chaque grille au hasard, de façon indépendante et avec la même probabilité pour toutes les grilles permises. Il SHALL permettre de limiter ses numéros à une plage : tous, 1 à 31, ou 32 au dernier numéro du jeu. Ce paramètre appartient au modèle, pas au jeu.

#### Scenario: Tirage équitable
- **WHEN** le modèle produit un grand nombre de grilles
- **THEN** la fréquence de chaque numéro ne s'écarte de la valeur attendue que dans la limite du hasard

#### Scenario: Plage limitée
- **WHEN** le réglage utilise les numéros 32 à 49
- **THEN** aucune grille ne contient un numéro inférieur à 32
- **AND** le numéro Chance reste choisi parmi tous les numéros Chance

#### Scenario: Jeu avec peu de numéros
- **WHEN** un jeu n'a que 20 numéros
- **THEN** seule la valeur « tous » est proposée, car les autres plages seraient vides ou identiques

### Requirement: Modèle à grille fixe
Le système SHALL fournir un modèle qui joue à chaque tirage les grilles saisies par l'utilisateur, et aucune autre. Un réglage de N grilles par tirage SHALL jouer les N premières grilles saisies de la forme qu'il demande, toutes différentes. Ces grilles SHALL être gardées dans les données du modèle, rattachées à l'UUID du test.

#### Scenario: Une puis dix grilles
- **WHEN** l'utilisateur saisit 10 grilles simples et les teste à 330 €, avec 1 puis 10 grilles par tirage
- **THEN** la première est jouée seule à chacun des 150 tirages d'un essai, puis les 10 ensemble à chacun de ses 15 tirages

#### Scenario: Grilles relues
- **WHEN** un test à grilles saisies est repris, rejoué ou sert à prédire, même après une modification du modèle
- **THEN** les grilles jouées sont celles de ce test

#### Scenario: Mêmes grilles dans deux tests
- **WHEN** deux tests jouent les mêmes grilles saisies, même dans un autre ordre, avec les mêmes options et la même mise
- **THEN** ils portent sur le même réglage

#### Scenario: Grilles simples non classées
- **WHEN** un test joue de 1 à 100 grilles simples saisies par tirage
- **THEN** ses indicateurs sont affichés, sans rang : un seul gros gain de l'historique peut changer leur retour, qui a donc la mention « marge non fiable »
