# Proposal

## Why

Le projet n'a plus de code : l'ancienne appli Vue générait des grilles sans dire si un réglage valait mieux qu'un autre, et les prototypes Python s'appuyaient sur des gains et des données supposés. Ce changement construit une première version utilisable sur un seul jeu, le Loto, et deux modèles simples, avec un calcul dont on peut prouver la justesse avant d'ajouter d'autres jeux.

Le but, les principes et le vocabulaire sont fixés dans `docs/cadrage.md`.

## What Changes

- Un catalogue de jeux et de modèles : déposer un fichier suffit pour en ajouter un.
- Le Loto complet : 2nd tirage, Numéro7, grilles multiples, codes Loto, prix et gains officiels.
- L'historique officiel de la FDJ, téléchargé à la demande de l'utilisateur ou importé à la main.
- Deux modèles : l'aléatoire, dont le résultat théorique se calcule exactement, et la grille fixe, qui joue à chaque tirage les grilles saisies par l'utilisateur.
- Une table où chaque modèle range ce qu'il veut, rattaché à l'UUID d'un test, d'un passage ou d'un tirage, sans pouvoir y lire l'avenir.
- Un moteur qui teste tous les réglages de la même façon, sur tout l'historique, à mise égale.
- Cinq indicateurs avec leur marge d'erreur, une note sur 100 par rapport à une loterie étalon, la même pour tous les jeux, et quatre objectifs.
- Des calculs en arrière-plan : progression, pause, arrêt et reprise après une fermeture ou un plantage.
- Trois écrans : Tester, Comparer et Prédire, pour le jeu choisi dans un volet à gauche. Comparer donne aussi accès à toutes les données et aux réglages pas encore testés.
- Des prédictions toutes enregistrées d'office, puis vérifiées quand les tirages sont publiés.
- Une aide qui définit le vocabulaire de l'appli.

Hors de ce changement : Super Loto, Grand Loto, Euromillions et la comparaison entre jeux (jalon 3), l'accueil, la visite de départ et l'installation simplifiée (jalon 4).

## Capabilities

### New Capabilities

- `game-catalog`: découverte des jeux et contrat que chaque jeu respecte.
- `loto-game`: règles, options, prix et gains du Loto.
- `draw-history`: récupération, contrôle, mise à jour et conservation des tirages.
- `prediction-models`: découverte des modèles, contrat commun, modèle aléatoire et grille fixe.
- `settings-evaluation`: façon dont les réglages sont joués sur l'historique, à égalité.
- `performance-indicators`: définition des indicateurs et de leur marge d'erreur.
- `settings-ranking`: note sur 100, objectifs, rangs et réglages battus.
- `evaluation-jobs`: exécution des tests en arrière-plan, pause, arrêt et reprise.
- `test-setup`: écran de choix des réglages à tester.
- `settings-comparison`: écran de comparaison des réglages d'un jeu.
- `results-explorer`: tableau de toutes les données, couverture des tests et calcul des réglages manquants.
- `draw-prediction`: prédiction des prochains tirages et vérification.
- `app-shell`: lancement local, navigation, messages et confidentialité.

### Modified Capabilities

Aucune : il n'existe pas encore de spec.

## Impact

- **Code** : tout est nouveau. Le dépôt ne contient que l'outillage et la documentation.
- **Dépendances** : Python 3.13, Dash, dash-ag-grid, NumPy, platformdirs et tzdata, nécessaire sous Windows pour l'heure de Paris. Pour le développement : pytest, ruff et Playwright pour les tests dans un navigateur. Toutes sont libres.
- **Réseau** : lecture du seul site de la FDJ, à la demande de l'utilisateur.
- **Machine de l'utilisateur** : un dossier de données local pour l'historique, les tests et les prédictions.
