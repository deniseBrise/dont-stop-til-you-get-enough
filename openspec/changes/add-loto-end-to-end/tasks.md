# Tasks

## 1. Socle du projet

- [ ] 1.1 Créer le paquet `dontstop` avec `pyproject.toml`, `uv.lock`, licence MIT et la structure du design ; vérifier que `uv sync` puis `uv run python -c "import dontstop"` réussissent
- [ ] 1.2 Configurer ruff et pytest avec les marqueurs `history` et `e2e` ; vérifier que `uv run ruff check .` et `uv run pytest` passent
- [ ] 1.3 Ajouter une vérification automatique sur GitHub (lint, tests, `openspec validate --all --strict`) ; vérifier qu'elle passe sur la branche
- [ ] 1.4 Ajouter le test qui interdit au moteur d'importer `ui` ; vérifier qu'il échoue sur un import ajouté exprès

## 2. Jeux et règles du Loto

- [ ] 2.1 Écrire le contrat de jeu, la découverte et ses erreurs isolées ; vérifier par des tests avec un jeu fictif valide, un invalide, un dérivé d'un autre jeu et un dont un paramètre dépend d'une option
- [ ] 2.2 Écrire les règles datées ; vérifier avec un jeu fictif dont le prix monte, un autre dont il baisse et un dont les règles prennent fin
- [ ] 2.3 Comparer les prix du Loto, du 2nd tirage et de Joker+/Numéro7 aux règlements publiés depuis 2019 ; consigner les sources dans `docs/sources-loto.md` et dater les règles en conséquence
- [ ] 2.4 Implémenter combinaisons autorisées, coûts du Loto et option « Grilles multiples » avec son complément ; vérifier avec les exemples de la spec `loto-game`, dont 92,40 €, 39,60 € + 4,80 € et les 15 formules de Numéro7
- [ ] 2.5 Implémenter les gains du tirage principal, des grilles multiples et du 2nd tirage ; vérifier par énumération complète sur un petit jeu fictif et par les scénarios de la spec, dont une grille de 7 numéros à 4 bons numéros
- [ ] 2.6 Enregistrer la table de Numéro7 et ses gains ; vérifier qu'un jeu à 1 € rend 0,566 € sans « +ou–1 » (payé 1 €) et 1,230 € avec (payé 2 €), et le double pour un jeu à 2 €
- [ ] 2.7 Implémenter l'estimation des codes Loto ; vérifier sur un tirage fictif dont le nombre de combinaisons est connu
- [ ] 2.8 Implémenter le calendrier du Loto et la loi de ses tirages ; vérifier les trois dates qui suivent le 28 décembre 2026, le passage de l'heure limite de 20 h 15 avec une machine sur un autre fuseau, l'absence de date à partir du 4 octobre 2027 et l'équité des historiques refaits

## 3. Historique et stockage

- [ ] 3.1 Créer la base SQLite, les migrations et le dossier de données ; vérifier la création, la montée de version et la lecture après une coupure simulée pendant une écriture
- [ ] 3.2 Lire et contrôler le fichier officiel ; vérifier avec des fichiers fictifs valides, un numéro 50, un gain manquant, un nombre de gagnants manquant ou nul, une date en double, une colonne absente, un fichier plus ancien importé puis téléchargé, un fichier d'avant novembre 2019, un fichier de la période suivante, un tirage de la nouvelle formule, un tirage disparu, un tirage corrigé et un fichier importé de même date
- [ ] 3.3 Implémenter l'import manuel en ZIP et en CSV ; vérifier que les deux donnent la même version d'historique
- [ ] 3.4 Écrire le client réseau commun, valable pour une seule action de l'utilisateur, puis la mise à jour dans le code du Loto : recherche du lien, téléchargement, lecture ; vérifier qu'un jeu fictif dérivé la réutilise telle quelle ; vérifier avec un serveur de test (succès, échecs répétés, page modifiée, deux fichiers dont un refusé) et l'absence de toute requête sans action de l'utilisateur
- [ ] 3.5 Implémenter les versions d'historique et la proposition de mise à jour d'après le calendrier ; vérifier qu'elle ne concerne que le jeu sélectionné, n'envoie aucune requête, et qu'un ancien test retrouve sa version et devient « à actualiser »
- [ ] 3.6 Télécharger le vrai fichier et lancer les tests `history` ; vérifier au moins 1 119 tirages depuis le 6 novembre 2019

## 4. Modèles

- [ ] 4.1 Écrire le contrat de modèle, la découverte, la compatibilité avec un jeu et le contrôle du modèle, séparé de la découverte ; vérifier avec un modèle fictif compatible, un incompatible, un dont la loi déclarée est fausse, un dont les grilles sont liées, un dont les numéros d'une grille sont liés, un qui se bloque pour une seule forme de grille, un dont la loi est juste sur toutes les formes de grille, un utilisé par deux jeux fictifs aux bornes différentes, et un qui ne répond jamais, sans effet sur la découverte
- [ ] 4.2 Fournir l'historique coupé avant le tirage joué ; vérifier avec un modèle espion qui essaie par ses grilles, par la description de leur loi, en déclarant à tort qu'elle ne dépend pas de l'historique, et en gardant en mémoire l'historique des appels précédents, dans ses grilles ou seulement dans leur loi ; vérifier aussi qu'un modèle qui modifie l'historique reçu ne change rien aux autres essais
- [ ] 4.3 Implémenter le modèle aléatoire, ses plages de numéros et ses probabilités d'issue ; vérifier l'équité, les bornes et la concordance avec les grilles réellement générées

## 5. Moteur d'évaluation

- [ ] 5.1 Implémenter mises en centimes, essais, passages et changement de prix ; vérifier 50 tirages pour 110 € à 2,20 €, que chaque tirage est joué exactement le même nombre de fois, que la mise n'est jamais dépassée, le complément à 330 et 1 000 € et sa répartition égale entre les tirages, les réglages identiques à 20 et 924 €, les bornes de 10 € et 10 000 €, la limite de 50 mises et les mentions « mise différente » et « injouable »
- [ ] 5.2 Implémenter le calcul par issues et le retour exact ; vérifier sur l'historique réel 0,539 € et 0,562 € hors codes, 16,7 % de grilles gagnantes et 0,122 % de gros gain à 330 €
- [ ] 5.3 Implémenter le calcul par grilles réelles ; vérifier qu'il concorde avec le précédent sur le modèle aléatoire, Numéro7 et codes compris
- [ ] 5.4 Implémenter les quatre indicateurs, les indicateurs propres à un jeu et la loterie étalon ; vérifier les cas limites de la spec `performance-indicators`, les valeurs exactes de l'étalon à 330 € par un calcul indépendant, ses mises de 6, 184,80 et 10 000 €, et la note d'une grille simple sur l'historique réel
- [ ] 5.5 Implémenter les marges d'erreur ; vérifier sur des historiques fictifs la couverture d'au moins 90 % décrite dans la spec `performance-indicators`, la mention « marge non fiable » avec et sans loi déclarée, y compris quand une grille identique est jouée plus de 600 000 fois, une marge non nulle quand aucun gros gain n'est observé, un gros gain identique à 1 et 100 passages pour le modèle aléatoire, et une marge qui diminue quand les passages sont multipliés par 10, sauf pour les indicateurs exacts ; s'arrêter pour en parler si elle n'est pas atteinte
- [ ] 5.6 Ajouter la commande de contrôle de justesse et son code indépendant du moteur ; vérifier qu'elle réussit et qu'elle échoue si un gain est faussé exprès
- [ ] 5.7 Mesurer le test de référence décrit dans la spec `settings-evaluation`, marges comprises ; vérifier qu'il dure moins de 60 secondes sur 2 cœurs

## 6. Note et classement

- [ ] 6.1 Implémenter la note, sa marge, les objectifs et les poids ; vérifier les valeurs 50 et 94 de la spec, le plafond, l'indicateur propre et sa référence, une marge qui diminue avec les passages, son minimum quand aucun gros gain n'est observé et la stabilité à l'ajout d'un réglage
- [ ] 6.2 Implémenter marge combinée, rangs provisoires ou définitifs, ex æquo, « incertain » et « battu » ; vérifier par des tests couvrant chaque scénario de la spec `settings-ranking`

## 7. Tâches de fond

- [ ] 7.1 Implémenter le superviseur, les unités de travail et la file ; vérifier l'ordre, la progression, un test en pause qui retient les suivants, le contrôle au premier test d'un modèle et les quatre indicateurs identiques avec 1 et 2 cœurs et des découpages différents
- [ ] 7.2 Implémenter pause, reprise et arrêt ; vérifier avec un modèle fictif lent un arrêt en moins de 5 secondes et la perte d'un essai au plus par cœur
- [ ] 7.3 Implémenter la reprise après plantage et le rejeu d'un test enregistré ; vérifier qu'un test rejoué sur une ancienne version de l'historique donne les mêmes résultats, que le résultat final est identique après avoir tué le processus, et après une pause au milieu d'une unité, pendant le contrôle d'un modèle, le test ou les marges, que l'ajout d'un tirage n'y change rien, que rien ne démarre seul après un redémarrage et qu'un test n'est pas repris si la version de calcul a changé
- [ ] 7.4 Isoler les échecs et les modèles trop lents ; vérifier avec trois modèles fictifs, l'un en erreur, l'un bloqué et l'un qui fait planter son processus, que leur réglage est en échec sans être relancé, comme tous ceux qui partagent l'étape bloquée, que le modèle est abandonné après 3 blocages, que les autres calculs continuent, et qu'un modèle à 0,5 seconde par tirage n'est pas jugé bloqué à grosse mise
- [ ] 7.5 Estimer la durée d'un test à partir des temps enregistrés ou déclarés ; vérifier qu'aucun essai n'est joué avant le lancement et que l'écart reste inférieur à un facteur 2 après un premier test

## 8. Interface : socle et écran Tester

- [ ] 8.1 Créer l'appli locale, sa commande et son option pour le nombre de cœurs, la navigation, les messages d'erreur, les écrans vides et le lien Joueurs Info Service ; vérifier l'écoute sur la seule machine locale, le refus d'une requête avec un en-tête `Host`, `Origin` ou `Sec-Fetch-Site` étranger et de l'affichage dans un cadre, le double lancement et le nombre de cœurs utilisés
- [ ] 8.2 Créer la feuille de style de la maquette ; vérifier les contrastes et l'affichage à 1280 et 390 pixels de large
- [ ] 8.3 Créer la proposition de téléchargement ou de mise à jour et l'import manuel ; vérifier dans un navigateur qu'aucune requête ne part au démarrage ni au changement de jeu
- [ ] 8.4 Créer l'écran Tester avec options du jeu et paramètres du modèle séparés, fourchette de mises, résumé et durée ; vérifier dans un navigateur le comptage à une et à plusieurs mises, dont les 15 formules de Numéro7, les trois valeurs de « Grilles multiples », « Tout cocher » et le lancement, et avec un jeu fictif une option « non évaluable pour l'instant » et la mention « données générées »
- [ ] 8.5 Créer l'aide, sa recherche, les définitions affichées sur place et l'explication des façons de jouer non proposées ; vérifier que chaque terme du cadrage y est défini
- [ ] 8.6 Créer le suivi des tests ; vérifier dans un navigateur la progression, la pause, la reprise, l'arrêt et le rejeu, avec son avertissement quand la version de calcul a changé

## 9. Interface : écrans Comparer et Prédire

- [ ] 9.1 Créer l'écran Comparer avec tableau, marges, objectifs, poids, filtre et détail ; vérifier dans un navigateur les scénarios de `settings-comparison`
- [ ] 9.2 Permettre de réunir des tests compatibles ; vérifier le refus motivé des tests incompatibles et le réglage présent dans deux tests
- [ ] 9.3 Vérifier l'écran Comparer avec 35 000 réglages fictifs ; le tri doit prendre moins de 2 secondes et un changement de poids moins d'une seconde
- [ ] 9.4 Créer la vue « Toutes les données », avec des filtres par cases pour les paramètres et la répartition des essais par tranche de gain ; vérifier dans un navigateur le tri, des filtres combinés, la conservation des colonnes choisies, et le temps pour trier ou filtrer des résultats fictifs, et pour afficher la fin du tableau : moins de 3 secondes pour 700 000, moins de 10 pour 1 500 000
- [ ] 9.5 Créer la vue de couverture, « Calculer les manquants », le nouvel essai séparé des réglages en échec et la liste de réglages préparée dans l'écran Tester ; vérifier les décomptes sur un petit jeu fictif, avant et après l'ajout d'un tirage, dont un réglage en échec pendant ses marges, un réglage déjà prévu par un test en pause et un résultat commun à deux valeurs, et qu'aucun calcul ne part sans confirmation
- [ ] 9.6 Implémenter les prédictions, leur enregistrement systématique et sans doublon, leur vérification et la chance de finir gagnant sur N tirages ; vérifier par des tests avec un tirage fictif publié après coup, dont une demande avec un historique en retard de plusieurs tirages, un réglage avec Numéro7, un réglage avec deux compléments différents, « Oui » et « Uniquement » sans complément, une prédiction remplacée, un tirage corrigé, des codes exclus du total, un modèle bloqué, une demande faite pendant un très long essai et une autre derrière un test en pause, chance de finir gagnant comprise, un calcul estimé à plus de 10 secondes et son retour signalé comme une estimation, et un modèle corrigé depuis le test
- [ ] 9.7 Créer l'écran Prédire ; vérifier dans un navigateur les dates, dont moins de tirages que demandé à la fin des règles connues, les coûts, la légende des bons numéros, la mention de Numéro7 et le total des prédictions vérifiées
- [ ] 9.8 Mettre à jour le README avec l'installation et l'utilisation ; vérifier les commandes dans un clone neuf

## 10. Vérification d'ensemble

- [ ] 10.1 Dérouler le parcours complet avec le vrai historique, du téléchargement à une prédiction enregistrée ; vérifier chaque spec et consigner les écarts
- [ ] 10.2 Dérouler ce parcours au clavier seul ; vérifier qu'aucune étape ne demande la souris
- [ ] 10.3 Lancer ensemble lint, tests, tests `history` et `e2e` et le contrôle de justesse ; vérifier que tout passe

## Workflow follow-up

- Archiver le changement après l'accord du propriétaire du projet.
- Mettre à jour `docs/feuille-de-route.md`.
- Lancer la skill `until-review`, puis fusionner la branche dans `master`.
