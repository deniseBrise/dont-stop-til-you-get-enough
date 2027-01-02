# Tasks

« Scénarios de `X` » veut dire un test par scénario et par ligne de table de cette spec. Chaque tâche ne liste ensuite que les contrôles qui s'y ajoutent.

## 1. Socle du projet

- [x] 1.1 Créer le paquet `dontstop` avec `pyproject.toml`, `uv.lock`, licence MIT et la structure du design ; vérifier que `uv sync` puis `uv run python -c "import dontstop"` réussissent
- [x] 1.2 Configurer ruff et pytest avec les marqueurs `history` et `e2e`, et un premier test d'import ; vérifier que `uv run ruff check .` et `uv run pytest` passent
- [x] 1.3 Ajouter une vérification automatique sur GitHub (lint, tests, `openspec validate --all --strict`) ; vérifier qu'elle passe sur la branche
- [x] 1.4 Ajouter le test qui interdit au moteur d'importer `ui` ; vérifier qu'il échoue sur un import ajouté exprès

## 2. Jeux et règles du Loto

- [x] 2.1 Écrire le contrat de jeu, la découverte et ses erreurs isolées ; vérifier les scénarios de `game-catalog` sur la découverte et le contrat, avec des jeux fictifs, sauf « Jeu en échec après le démarrage », vérifié en 9.6
- [x] 2.2 Écrire les règles datées ; vérifier avec un jeu fictif dont le prix monte, un autre dont il baisse et un dont les règles prennent fin
- [x] 2.3 Comparer les prix du Loto, du 2nd tirage et de Joker+/Numéro7 aux règlements publiés depuis 2019 ; consigner les sources dans `docs/sources-loto.md` et dater les règles en conséquence
- [x] 2.4 Implémenter combinaisons autorisées, coûts du Loto, option « Grilles multiples » et complément des grilles simples ; vérifier les scénarios de `loto-game` sur les grilles et les prix
- [x] 2.5 Implémenter les gains du tirage principal, des grilles multiples et du 2nd tirage ; vérifier par énumération complète sur un petit jeu fictif et par les scénarios de `loto-game` sur les gains
- [x] 2.6 Enregistrer la table de Numéro7 et ses gains ; vérifier la table « Prix et retour théorique »
- [x] 2.7 Implémenter l'estimation des codes Loto ; vérifier sur un tirage fictif dont le nombre de combinaisons est connu
- [x] 2.8 Implémenter le calendrier du Loto et la loi de ses tirages ; vérifier ses scénarios, l'absence de date à partir du 4 octobre 2027 et l'équité des historiques refaits

## 3. Historique et stockage

- [x] 3.1 Créer la base SQLite, avec un UUID pour clé de chaque élément, les migrations et le dossier de données ; vérifier la création, la montée de version et la lecture après une coupure simulée pendant une écriture
- [x] 3.2 Lire, contrôler et rapprocher le fichier officiel, téléchargé ou importé en ZIP et en CSV ; vérifier les scénarios de `draw-history` avec des fichiers fictifs, plus une date en double
- [x] 3.3 Écrire le client réseau commun, valable pour une seule action de l'utilisateur, puis la mise à jour dans le code du Loto : recherche du lien, téléchargement, lecture, logo ; vérifier avec un serveur de test (succès, échecs répétés, requête refusée, logo introuvable, page modifiée, deux fichiers dont un refusé), l'absence de toute requête sans action de l'utilisateur et la réutilisation telle quelle par un jeu fictif dérivé
- [x] 3.4 Implémenter les versions d'historique, y compris celui qu'un jeu à données générées crée lui-même, et la proposition de mise à jour d'après le calendrier ; vérifier qu'elle ne concerne que le jeu sélectionné, n'envoie aucune requête, et qu'un jeu fictif à données générées retrouve ses tirages à partir de la graine enregistrée, avec les mêmes UUID, tous différents
- [x] 3.5 Télécharger le vrai fichier et lancer les tests `history` ; vérifier au moins 1 119 tirages depuis le 6 novembre 2019

## 4. Modèles

- [x] 4.1 Écrire le contrat de modèle, la découverte et la compatibilité avec un jeu ; vérifier les scénarios de `prediction-models` correspondants, dont un modèle qui ne répond jamais, un fichier lent, un autre qui ne finit pas de se charger, et deux fichiers du même modèle dont un lent
- [x] 4.2 Fournir l'historique coupé avant le tirage joué ; vérifier avec un modèle espion qui essaie par ses grilles, par la description de leur loi et en déclarant à tort qu'elle ne dépend pas de l'historique, et avec un modèle qui modifie l'historique reçu, sans effet sur les autres essais
- [x] 4.3 Implémenter le modèle aléatoire, ses plages de numéros et ses probabilités d'issue ; vérifier l'équité, les bornes et la concordance avec les grilles réellement générées, dont les premières ne changent pas quand on en demande plus
- [x] 4.4 Implémenter la version d'un modèle, numéro et empreinte, et son chargement à partir du texte lu au démarrage ; vérifier que deux fichiers de même numéro donnent deux versions, et que les fins de ligne ne changent pas l'empreinte
- [x] 4.5 Implémenter la table où les modèles rangent leurs données ; vérifier les scénarios « Données d'un modèle » avec des modèles fictifs, dont un espion qui range tous les tirages qu'il voit et un modèle qui reprend son calcul du tirage précédent
- [x] 4.6 Implémenter le modèle à grille fixe et ses grilles saisies ; vérifier ses scénarios, et qu'il s'ajoute en déposant son seul fichier

## 5. Moteur d'évaluation

- [x] 5.1 Implémenter mises en centimes, essais, passages, leurs UUID et leurs graines, complément, réglages identiques et changement de prix ; vérifier les scénarios de `settings-evaluation` correspondants, les bornes de 10 € et 10 000 €, et des tirages aléatoires de référence qui signalent un changement de NumPy
- [x] 5.2 Implémenter le calcul par issues, le retour et le gros gain exacts, et la chance de gros lot ; vérifier les valeurs du scénario « Contrôle réussi » sur l'historique réel
- [x] 5.3 Implémenter le calcul par grilles réelles, avec une seule réponse du modèle par passage, par tirage et par nombre de grilles, et le contrôle de chaque grille ; vérifier les scénarios « Grilles gardées », et qu'il concorde avec le précédent sur les deux modèles, Numéro7 et codes compris
- [x] 5.4 Implémenter les quatre indicateurs mesurés, les indicateurs propres à un jeu et la loterie étalon ; vérifier les scénarios de `performance-indicators` hors marges, les valeurs exactes de l'étalon à 330 € par un calcul indépendant et son nombre de tickets à 6, 184,80 et 10 000 €
- [x] 5.5 Implémenter les marges d'erreur ; vérifier les scénarios de `performance-indicators` sur les marges, sauf l'arrêt et le blocage vérifiés en 7.5, sur des historiques fictifs, et « marge non fiable » quand une grille identique est jouée plus de 600 000 fois ; s'arrêter pour en parler si la couverture de 90 % n'est pas atteinte
- [x] 5.6 Ajouter la commande de contrôle de justesse et son code indépendant du moteur ; vérifier qu'elle réussit et qu'elle échoue si un gain est faussé exprès

## 6. Note et classement

- [x] 6.1 Implémenter la note, sa marge, les objectifs et les poids ; vérifier les scénarios de `settings-ranking` correspondants, dont la note d'une grille simple sur l'historique réel, et l'indicateur propre d'un jeu fictif
- [x] 6.2 Implémenter marge combinée, rangs provisoires ou définitifs, ex æquo, « incertain » et « battu » ; vérifier les scénarios de `settings-ranking` correspondants, des rangs identiques à ceux d'une comparaison de toutes les paires, et mesurer de nouveau la corrélation entre plages de numéros et le nombre de réglages battus avec et sans le gros lot

## 7. Tâches de fond

- [x] 7.1 Implémenter le superviseur, les unités de travail et la file ; vérifier l'ordre, la progression, un test en pause qui retient les suivants et des indicateurs identiques avec 1 et 2 cœurs et des découpages différents
- [x] 7.2 Implémenter pause, reprise et arrêt ; vérifier avec un modèle fictif lent un arrêt en moins de 5 secondes et la perte d'une réponse du modèle au plus par cœur
- [x] 7.3 Implémenter le contrôle du modèle, au premier test et séparé de la découverte ; vérifier les scénarios « Modèles contrôlés » et « Contrôle refusé ou interrompu », avec une mémoire utilisée dans les grilles ou seulement dans leur loi, des données relues pour un autre cas que le leur, un modèle utilisé par deux jeux fictifs aux bornes différentes, et le scénario « Modèle modifié », y compris pour le modèle aléatoire
- [x] 7.4 Implémenter la reprise après plantage et le rejeu d'un test enregistré ; vérifier les scénarios de `evaluation-jobs` sur la reprise, chaque ligne des tables « Changement pendant la pause ou l'attente », sauf la chance d'une prédiction, et « Ce qui périme un résultat », dont la correction du parent d'un jeu fictif dérivé, avec une coupure au milieu d'une unité, pendant le contrôle d'un modèle, le test ou les marges, le rejeu identique sur une ancienne version de l'historique, un fichier de modèle modifié pendant un test alors qu'un processus de calcul est remplacé, et l'arrêt des processus de calcul quand l'appli est tuée, même pendant un appel bloqué
- [x] 7.5 Isoler les échecs et les blocages d'un modèle ou d'un jeu ; vérifier la table « Étendue d'un échec » avec des modèles et un jeu fictifs, y compris pendant les marges et le contrôle d'un modèle, un arrêt avant les marges, un modèle à 0,5 seconde par tirage à grosse mise, un disque plein et une mise en veille simulés
- [x] 7.6 Estimer la durée d'un test à partir des temps enregistrés ou déclarés ; vérifier qu'aucun essai n'est joué avant le lancement et que l'écart reste inférieur à un facteur 2 après un premier test
- [x] 7.7 Mesurer le test de référence décrit dans la spec `settings-evaluation`, marges comprises ; vérifier qu'il dure moins de 60 secondes sur un ordinateur à 2 cœurs, avec le nombre de cœurs par défaut

## 8. Interface : socle et écran Tester

- [x] 8.1 Créer l'appli locale, sa commande et son option pour le nombre de cœurs, « Quitter », la navigation, le volet des jeux, les messages d'erreur, les écrans vides, et le pied de page avec la taille des données et l'espace libre ; vérifier les scénarios de `app-shell` correspondants, dont l'ouverture en moins de 10 secondes, le nombre de cœurs utilisés et le refus d'une requête avec un en-tête `Host`, `Origin` ou `Sec-Fetch-Site` étranger et de l'affichage dans un cadre, et l'absence d'effet de toute requête GET
- [x] 8.2 Créer la feuille de style de la maquette, dont le lien et les valeurs principales sont dans le design, le logo, l'icône de l'onglet et les deux polices fournies avec l'appli ; vérifier qu'aucune police n'est demandée à un autre site, les contrastes et l'affichage à 1280 et 390 pixels de large
- [x] 8.3 Créer la proposition de téléchargement ou de mise à jour et l'import manuel ; vérifier dans un navigateur qu'aucune requête ne part au démarrage ni au changement de jeu
- [x] 8.4 Créer l'écran Tester avec options du jeu et paramètres du modèle séparés, choix du modèle, grilles à saisir, curseurs de mise, résumé et durée ; vérifier dans un navigateur les scénarios de `test-setup`, un résumé à jour en moins d'une seconde avec tout coché et 50 mises, et avec un jeu fictif une option « non évaluable pour l'instant » et la mention « données générées »
- [x] 8.5 Créer l'aide, sa recherche, l'emplacement des données, l'accès à Joueurs Info Service, les définitions affichées sur place et l'explication des façons de jouer non proposées ; vérifier que chaque terme du cadrage y est défini
- [x] 8.6 Créer le suivi des tests ; vérifier dans un navigateur la progression, la pause, la reprise, l'arrêt, la relance de la file après un redémarrage, le rejeu avec son avertissement quand la version de calcul a changé, et un changement d'écran en moins d'une seconde pendant un test

## 9. Interface : écrans Comparer et Prédire

- [x] 9.1 Créer l'écran Comparer avec tableau, marges, objectifs, poids, filtre et détail ; vérifier dans un navigateur les scénarios de `settings-comparison`, et l'affichage des mentions déclarées par le jeu, dont les codes estimés et les promotions passées du 2nd tirage
- [x] 9.2 Permettre de réunir des tests compatibles ; vérifier le refus motivé des tests incompatibles, le réglage présent dans deux tests et deux versions d'un même modèle
- [x] 9.3 Vérifier l'écran Comparer avec 35 000 réglages fictifs ; l'ouverture et un changement de poids doivent prendre moins d'une seconde, les mentions « battu » moins de 3 et le tri moins de 2
- [x] 9.4 Créer la vue « Toutes les données », avec des filtres par cases pour les paramètres et la répartition des essais par tranche de gain ; vérifier dans un navigateur les scénarios de `results-explorer` correspondants, et l'affichage de la fin du tableau dans les mêmes délais que le tri
- [x] 9.5 Créer la vue de couverture, « Calculer les manquants », le nouvel essai séparé des réglages en échec et la liste de réglages préparée dans l'écran Tester ; vérifier chaque ligne de la table « État d'un réglage » sur un petit jeu fictif, avant et après l'ajout d'un tirage puis un changement de prix, dont un réglage en échec pendant ses marges, et qu'aucun calcul ne part sans confirmation
- [x] 9.6 Implémenter les prédictions, leur enregistrement, leur vérification et la chance de finir gagnant sur N tirages ; vérifier les scénarios de `draw-prediction`, « Jeu en échec après le démarrage » de `game-catalog` et la ligne « Chance d'une prédiction » de la table « Changement pendant la pause ou l'attente », avec un tirage fictif publié après coup, une demande faite pendant un très long essai et une autre derrière un test en pause
- [x] 9.7 Créer l'écran Prédire ; vérifier dans un navigateur les dates, dont moins de tirages que demandé à la fin des règles connues, les coûts, les scénarios de « Grilles lisibles », la légende des bons numéros, la mention de Numéro7 et le total des prédictions vérifiées
- [x] 9.8 Mettre à jour le README avec l'installation et l'utilisation ; vérifier les commandes dans un clone neuf

## 10. Vérification d'ensemble

- [x] 10.1 Dérouler le parcours complet avec le vrai historique, du téléchargement à une prédiction enregistrée ; vérifier chaque spec et consigner les écarts
- [x] 10.2 Dérouler ce parcours au clavier seul ; vérifier qu'aucune étape ne demande la souris
- [x] 10.3 Lancer ensemble lint, tests, tests `history` et `e2e` et le contrôle de justesse ; vérifier que tout passe

### Écarts consignés

Parcours déroulé le 1er janvier 2027 dans un clone neuf, avec le vrai site : 1 120 tirages, 24 résultats, 3 prédictions enregistrées, 7 608 réglages jouables à 330 €. Trois défauts ont été trouvés et corrigés en chemin :

- la page officielle, lue sans compression, dépassait le délai sur une connexion lente, et l'appli recommençait tout ;
- la mention « battu » n'apparaissait pas toujours d'elle-même dans le classement ;
- la perte moyenne manquait à côté du retour dans les tableaux.

Un délai dépend de la machine : classer 35 000 réglages en moins d'une seconde suppose que l'appli ait eu environ une seconde pour les préparer après la fin du test.

## 11. Commande de lancement

- [x] 11.1 Ouvrir l'appli sur le port 7777 par défaut, et expliquer en français un port déjà pris ; vérifier les scénarios « Adresse stable » et « Port déjà pris » de `app-shell`
- [x] 11.2 Nommer les options en anglais (`--cores`, `--no-browser`) avec une aide en français, renommer le repère `calculs` de l'écran Tester, et mettre le README à jour ; vérifier dans un navigateur que le suivi du calcul en cours mène à la liste des calculs, et que les autres liens emploient le même repère

## Workflow follow-up

- Suivre la section « À chaque jalon » de `docs/feuille-de-route.md`, et y mettre à jour l'état du jalon.
