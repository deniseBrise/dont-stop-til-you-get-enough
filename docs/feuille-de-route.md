# Feuille de route

Le travail avance sur la branche `flush/openspec`, fusionnée dans `master` à
chaque jalon. Chaque jalon correspond à un ou plusieurs changements OpenSpec.
Seul le prochain jalon est spécifié en détail : les suivants le seront avec ce que
le précédent aura appris.

| Jalon | Contenu | État |
|-------|---------|------|
| 1. Cadrage | Cadrage, feuille de route, spec détaillée du jalon 2 | Terminé |
| 2. Loto de bout en bout | Un jeu et deux modèles, des données à la prédiction | Développé, en relecture |
| 3. Plusieurs jeux | Super Loto, Grand Loto, Euromillions, comparaison entre jeux | À spécifier |
| 4. Accueil et installation | Accueil, visite de départ, installation simple, guide | À spécifier |

**Le MVP est atteint à la fin du jalon 4.**

## Jalon 2 : Loto de bout en bout

Changement `add-loto-end-to-end`. À la fin, on peut :

- récupérer l'historique officiel du Loto, ou l'importer à la main ;
- cocher des options et lancer un test, le mettre en pause, l'arrêter, le reprendre ;
- tester ses propres grilles avec le modèle à grille fixe ;
- comparer les réglages avec les cinq indicateurs, leurs marges et la note ;
- consulter toutes les données dans un tableau triable et filtrable ;
- voir les réglages peu testés et calculer ceux qui manquent ;
- prédire les N prochains tirages, puis vérifier ces prédictions.

**Terminé quand :** le moteur retrouve les valeurs théoriques calculées à part,
un test interrompu reprend sans perte, et le même test relancé donne le même
résultat.

## Jalon 3 : plusieurs jeux

- Ajouter Euromillions, puis Super Loto et Grand Loto, qui dérivent du Loto et
  réutilisent son code de mise à jour. Refuser alors l'import du fichier d'un autre
  jeu : celui du Loto contient toutes les colonnes utiles aux deux autres.
- Ajouter au moteur le calcul sans le premier rang de gain, repère compris : le
  jalon 2 n'enregistre que des résultats qui le comprennent.
- Ordre des jeux dans le volet : Loto, Super Loto, Grand Loto, Euromillions.
- Écran « Comparer les jeux », ouvert depuis ce volet, à mise égale et selon les
  règles « Entre deux jeux » du cadrage. Chaque jeu y est représenté par des grilles
  simples, plusieurs par tirage si son historique est trop court pour la mise, et par
  son meilleur réglage testé. L'alerte « peu de tirages » du jalon 2 y figure aussi.

**Terminé quand :** l'ajout de ces jeux n'a demandé aucun changement hors de leurs
propres fichiers, sauf le calcul sans le premier rang et le nouvel écran de
comparaison.

## Jalon 4 : accueil et installation

- Accueil avec, pour le jeu choisi, le meilleur réglage déjà testé selon l'objectif.
- Visite de départ facultative, sans calcul lancé d'office.
- Installation en quelques commandes sous Linux, macOS et Windows.
- Guide d'utilisation et guide « ajouter un jeu ou un modèle ».

**Terminé quand :** une personne qui ne connaît pas le projet installe l'appli et
obtient un premier résultat avec le seul guide.

## Ensuite

Sans ordre arrêté :

- autres modèles, comme les fréquences des numéros ;
- suppression d'un test, de ses résultats et des données que les modèles y ont
  rattachées, demandée par le propriétaire du projet. Les prédictions restent ;
- choix du passage qui fait les prédictions, demandé par le propriétaire du projet.
  L'écran dira que le meilleur passage du passé n'a pas plus de chances ensuite : sur
  l'historique réel du Loto, le meilleur de 100 sur la première moitié des tirages
  finit en moyenne 51e sur la seconde ;
- jeux à données générées, comme le video poker : le contrat d'un jeu les prévoit dès
  le départ ;
- section Paramètres de l'appli : nombre de cœurs et limite de mémoire, demandés par
  le propriétaire du projet, puis dossier de données et proposition de mise à jour ;
- carte de chaleur en 3D des résultats selon plusieurs paramètres ;
- anglais : les textes sont regroupés pour faciliter la traduction ;
- export des résultats.

## À chaque jalon

1. La spec est relue et acceptée avant d'écrire du code.
2. Le code est écrit avec ses tests.
3. La branche est relue avec la skill `until-review` jusqu'à ce qu'il n'y ait plus
   rien à corriger.
4. Le changement est vérifié puis, avec l'accord du propriétaire du projet, archivé
   dans OpenSpec, ce qui met à jour `openspec/specs/`. Une dernière passe relit cet
   archivage.
5. La branche est fusionnée dans `master` avec un commit de fusion.
