# Design

## Context

Le dépôt ne contient que l'outillage (mise, uv, OpenSpec) et la documentation. Voir `proposal.md` pour la motivation et `docs/cadrage.md` pour les principes. Le comportement attendu est dans les specs : ce document ne dit que comment l'obtenir et pourquoi ainsi.

Contraintes qui orientent les choix :

- **Données.** L'historique du Loto depuis novembre 2019 tient dans un CSV de 440 Ko : 1 119 tirages, gains réels par rang, 2nd tirage compris. Les colonnes sont séparées par `;`, les décimales notées avec une virgule, l'encodage est Latin-1.
- **Vitesse.** Avec NumPy, un passage à 330 € se joue en 2 à 3 ms sur un cœur. Un réglage à 100 passages demande en moyenne 1,3 seconde, dont environ 1 pour ses marges d'erreur. Tester tous les réglages jouables à 330 € prendrait environ 1 h 25 sur 2 cœurs (estimation de l'appli, d'après les temps d'un vrai test).
- **Gros lot.** Il tombe une fois sur 19 millions de combinaisons. Une moyenne simulée est donc très instable : pour un même réglage dont la perte exacte est de 46 %, des simulations ont donné entre 57 et 67 % de perte.
- **Volume.** Le Loto compte 17 280 combinaisons de réglages, dont 7 608 jouables à 330 €, 11 070 à 1 000 € et 15 588 à 10 000 €, sans les doublons.

Les mesures de ce document viennent d'essais de faisabilité qui ne sont pas dans le dépôt. Les tâches 5.5, 6.2, 7.7, 8.4, 9.3 et 9.4 refont avec le vrai code celles dont dépend une règle ou un délai.

## Goals / Non-Goals

**Goals:**

- Un moteur sans dépendance à l'interface, testable seul.
- Des résultats exacts quand c'est possible, encadrés sinon.
- Un contrat de jeu et de modèle assez général pour les jalons suivants, vérifié par un jeu et un modèle fictifs dans les tests.

**Non-Goals:**

- Optimiser les modèles lents eux-mêmes.
- Charger des extensions depuis un dossier extérieur au projet : un fichier de jeu ou de modèle est du code exécuté, son ajout reste un acte de développeur.
- Prévoir un serveur partagé ou plusieurs utilisateurs.

## Decisions

### 1. Un paquet Python, deux couches

Le paquet `dontstop` sépare le moteur (`games`, `models`, `history`, `evaluation`, `ranking`, `jobs`, `storage`) de l'interface (`ui`). Le moteur n'importe jamais `ui`, et un test le vérifie.

*Écarté :* tout regrouper dans l'appli web, comme les prototypes. Le calcul n'y était pas testable sans l'interface.

### 2. Dash pour l'interface

Dash reste en Python, sert localement, gère les mises à jour partielles et accepte une feuille de style propre, nécessaire pour respecter la [maquette](https://claude.ai/artifact/KacPkD18JcVdhk7qnGou4C), dont l'accès est réservé au propriétaire du projet. Ses valeurs principales :

| Élément | Valeurs |
|---------|---------|
| Logo de l'appli | Une pile de six lingots d'or, un par mot du nom : 1, 2, puis 3. En petit, dans l'en-tête et l'icône de l'onglet, les lingots n'ont plus de mots, et le nom est écrit à côté. |
| Polices | Textes en Schibsted Grotesk, 16 px ; nom et titres en Barlow Condensed, graisse 800. Libres (licence OFL), elles sont fournies avec l'appli, qui ne les demande à aucun site. |
| Couleurs | Encre `#1d1a22` sur blanc, bandeaux roses `#fde9ed` ; rouge de bulletin `#d92b52` pour les cases et les filets ; bleu de stylo `#2547c9` pour les croix, les liens et les boutons. |
| Mise en page | Coins de 8 px, contenu large de 1 200 px au plus, une seule colonne sur téléphone. |
| Volet des jeux | 204 px de large, à gauche ; au-dessus de la page sous 900 px. Un logo de jeu est affiché comme une image, pour qu'aucun code ne s'y exécute. |

Les mises se choisissent avec `dcc.RangeSlider`, à deux poignées, et `dcc.Slider`, sans leur zone de saisie (`allow_direct_input`, présent dans Dash 4.5.2). Leur valeur est le rang d'un cran, car les crans ne sont pas réguliers. Les tableaux utilisent AG Grid Community, qui n'affiche que les lignes visibles et tient donc 35 000 réglages.

Les espaces insécables du français (« : », « ? », guillemets) sont posées en un seul endroit, sur tous les textes affichés.

**Requêtes acceptées.** Dash répond à une requête adressée à n'importe quel nom d'hôte (vérifié) : une page piégée pourrait piloter l'appli depuis le navigateur de l'utilisateur. Le serveur exige donc :

- un en-tête `Host` égal à `127.0.0.1` ou `localhost`, avec son port ;
- un en-tête `Origin` égal à `http://` suivi de ce même `Host`, s'il est présent ;
- un en-tête `Sec-Fetch-Site` égal à `same-origin` ou `none`, s'il est présent, car un cadre ou une image d'une autre page n'envoie pas d'`Origin`.

Pour les navigateurs qui n'envoient pas ce dernier, l'appli interdit aussi d'être affichée dans un cadre (`Content-Security-Policy: frame-ancestors 'none'`). Enfin, une requête GET, que rien ne protège dans ces navigateurs, ne lance jamais de calcul, de téléchargement ni d'écriture : Dash passe déjà par des POST pour toutes ses actions. Essayé sur une appli Dash minimale : l'usage normal passe, les autres cas sont refusés.

*Écartés :* Streamlit, qui réexécute la page à chaque action et se prête mal aux calculs longs. Une API avec une interface JavaScript séparée, qui imposerait un second langage et une seconde chaîne d'outils.

### 3. Contrats et découverte

Un jeu et un modèle sont des classes qui dérivent d'une base abstraite, `Game` ou `Model`. Au démarrage, `pkgutil` parcourt `dontstop/games` et `dontstop/models`, importe chaque module et contrôle la structure de son contrat : méthodes présentes, identité et paramètres bien formés. Aucune grille ni aucune loi n'est demandée à ce stade. Une erreur d'import ou de contrat est isolée et signalée.

Ce premier import se fait en parallèle, chaque fichier dans son propre processus, et l'appli s'ouvre sans l'attendre. Elle ne touche à aucun test avant que tous les fichiers soient chargés ou qu'une minute soit passée : sinon, un modèle encore en train de charger passerait pour un modèle disparu, ce qui arrêterait ses tests, et un doublon serait découvert trop tard.

Une classe peut dériver d'un jeu existant. `SuperLoto` et `GrandLoto` dériveront de `Loto` au jalon 3 et ne déclareront que leurs différences : identité, version, prix, options, calendrier, nom et première date de l'historique, règles du gros lot, et limite de 5 grilles par bulletin au lieu de 6. `Loto` expose donc ces éléments comme attributs ou méthodes à redéfinir, y compris la présence du 2nd tirage.

**Contrat d'un jeu.**

| Élément | Rôle |
|---------|------|
| Identité, `logo`, `version` | Nom du jeu, place dans la liste, adresse de son logo officiel s'il en a un, et numéro de sa version. Celle d'un jeu dérivé comprend celle de son jeu parent, pour qu'une correction du parent périme aussi ses résultats. |
| `parameters()` | Options, valeurs, ce que chacune ajoute au nom court d'un réglage (« 2nd tirage », ou rien pour « sans »), valeurs cochées au départ, raison si une valeur n'est pas évaluable, et valeurs des autres options avec lesquelles un paramètre s'applique. L'écran Tester masque une ligne qui ne s'applique à aucune valeur cochée. |
| `settings(choices)` | Réglages que donnent des valeurs cochées. Par défaut, leur croisement, sans les paramètres qui ne s'appliquent pas. Le jeu peut en retirer, avec une raison : le Loto retire « Oui » avec 5 numéros et 1 numéro Chance. |
| `is_allowed(setting)`, `is_valid(ticket, form)` | Ce que le règlement permet pour un réglage, et si une grille rendue par un modèle le respecte et a bien la forme demandée. Le moteur contrôle leur nombre. |
| `form(setting)` | Forme des grilles du réglage, la même pour toutes, leur nombre par tirage, sans le complément, ce que vaut une grille en combinaisons simples, et les options jouées en plus des grilles. Le moteur y ajoute le complément avant de demander les grilles au modèle. |
| `largest_form` | Groupes de numéros du jeu, avec le plus de numéros qu'une grille puisse cocher dans chacun. Un modèle en déduit ses paramètres. |
| `cost(setting, date)`, `price_dates` | Prix d'un tirage à cette date, séparé entre les grilles et les jeux à part, comme Numéro7, et premier jour de chaque période sans changement de prix : le moteur ne demande ainsi un prix qu'une fois par période. |
| `filler(setting)` | Prix à chaque date d'une grille de complément, de la même forme que les autres, ou rien si le réglage n'en a pas, comme « Oui » au Loto. |
| `outcome_law(setting, ticket_law, draw)` | Probabilité et montant de chaque issue possible des grilles pour un tirage, avec la part du premier rang de gain, que le jalon 3 devra retirer. |
| `payout(setting, tickets, draw)` | Gain de chacune de ces grilles, 2nd tirage compris, avec la même part à part. |
| `win_probability(setting, ticket_law, draw, amount)` | Probabilité qu'une grille rapporte au moins un montant, une grille multiple comptant pour la somme de ses combinaisons. Par défaut, elle se déduit de `outcome_law`. |
| `jackpot_probability(setting, tickets, draw)` | Probabilité, avant de connaître les numéros sortis, qu'une combinaison simple de ces grilles rapporte au moins 1 000 000 €, 2nd tirage compris. `tickets` est une liste de grilles, ou leur loi et leur nombre ; une combinaison jouée deux fois ne compte qu'une fois. |
| `side_law(setting, combinations, draw)` | Lois des gains qui ne dépendent pas des numéros choisis : probabilité et montant de chaque gain, à part pour chaque jeu Numéro7 et pour un code, avec le nombre de codes, un par combinaison simple achetée, complément compris. Ces gains s'ajoutent, car ils sont indépendants. Les deux chemins de calcul l'utilisent, avec la graine du passage. |
| `matches(setting, ticket, draw)` | Numéros sortis et bons numéros d'une grille, à part pour chaque tirage du jour, pour les mettre en évidence. |
| `unpredictable(setting)` | Ce qu'il faut dire d'une option dont les numéros sont attribués au moment de jouer, comme Numéro7. |
| `entry_limits` | Limites que le règlement fixe à un bulletin : 6 grilles et 4 000 € au Loto. |
| `notes()` | Mentions propres au jeu, avec leur explication : gains estimés, comme ceux des codes, promotions passées et façons de jouer non proposées. |
| Indicateurs propres | Pour chacun : ce qu'il faut compter, sous une forme qui s'additionne, et sa valeur de référence à une mise donnée. |
| `data_source`, `redraw(history, count, rng)` | Origine des données, et historique refait au hasard selon la loi du jeu, de la longueur demandée. |
| `generate(rng)` | Données générées seulement : crée les tirages de l'historique, dont le jeu fixe le nombre et l'ordre : leur rang tient lieu de date. La graine est enregistrée avec la version de l'historique. |
| `first_date`, `source_page`, `source_hosts`, `source_size` | Historique réel seulement : première date retenue, adresse de la page officielle, sites où les fichiers et le logo peuvent être lus, et taille approximative du téléchargement. Le client réseau refuse tout autre site, même après une redirection. |
| `fetch_history(client)`, `read_history(file)` | Historique réel seulement : la première cherche et télécharge les fichiers, la seconde lit et contrôle un fichier, téléchargé ou importé. |
| `next_draws(after, count)`, `rules_end` | Historique réel seulement : date et heure limite de prise de jeu des prochains tirages, à l'heure de Paris, et fin des dernières règles connues, s'il y en a une. Au-delà, `next_draws` ne donne plus de date. |

**Réponses du jeu.** Le moteur les contrôle comme les grilles d'un modèle : une probabilité est comprise entre 0 et 1, celles d'une même loi ne dépassent pas 1 au total, à l'arrondi près, et un montant est un nombre entier de centimes, jamais négatif. Sinon, la réponse est invalide.

**Contrat d'un modèle.**

| Élément | Rôle |
|---------|------|
| Identité, `version` | Nom du modèle et numéro de sa version. |
| `supports(game)` | S'il sait remplir les grilles de ce jeu, sinon pourquoi. |
| `parameters(game)` | Ses paramètres, dont les valeurs s'adaptent aux numéros du jeu. |
| `tickets(form, parameters, context, count, rng)` | Ses grilles. `form` est la forme d'une grille pour ce jeu : combien de numéros choisir, et parmi lesquels. |
| `cost_hint()` | Ordre de grandeur de son temps de réponse (point 12). |
| `ticket_law(form, parameters, context)`, `law_depends_on_history` | Facultatif : la loi de ses grilles, et si elle dépend de l'historique. C'est une seule loi pour toutes, par exemple « uniforme sur les numéros 32 à 49 », ou une par grille saisie, qui ne laisse alors qu'une grille possible. |
| `typed_tickets` | Facultatif : il joue des grilles saisies, comme la grille fixe. |

Les deux modèles du MVP déclarent leur loi et partagent donc le même calcul exact. Ni `tickets` ni `ticket_law` ne reçoit les options du jeu : deux réglages de même forme et de mêmes paramètres ont donc forcément la même loi, et un seul contrôle vaut pour les deux.

Les grilles saisies que joue un réglage comptent comme un de ses paramètres. Elles n'ont pas de complément, car il faudrait sinon en saisir de plus, dont le nombre changerait avec chaque mise.

**Version d'un modèle.** Elle réunit le numéro que le modèle déclare, qui sert à l'affichage, et l'empreinte SHA-256 du texte de son fichier, avec des fins de ligne uniformes, qui fait foi. Un changement de commentaire crée donc aussi une version, ce qui coûte un nouveau test mais ne laisse passer aucun oubli. Les empreintes des deux modèles d'origine sont inscrites dans le code et vérifiées par un test : ce sont les seules versions dispensées du contrôle.

L'appli lit ce texte une seule fois, au démarrage, et les processus de calcul chargent le modèle à partir de lui : comme chacun d'eux recharge le modèle à sa création, un fichier modifié pendant un test donnerait sinon un mélange de deux versions. Pour la même raison, un processus vérifie à sa création que les autres fichiers de l'appli ont toujours l'empreinte lue au démarrage. Ceux qui tournent déjà gardent le code chargé, et ne mélangent rien.

**Ce que voit un modèle.** Le contexte donne les UUID du test, du passage et des tirages, l'accès aux données du modèle, et une copie de l'historique, coupée avant le tirage joué. C'est le même pour `ticket_law`, sans le passage, car une loi vaut pour tous. C'est le jeu qui déduit du tirage joué la probabilité des issues.

Une simple vue NumPy ne suffirait pas : elle donne accès au tableau complet par son attribut `base`, et un modèle qui la trierait modifierait l'historique des essais suivants. Mesuré : de 5 à 9 microsecondes par copie, donc environ 0,01 seconde par passage, où chaque tirage n'en demande qu'une. Un modèle dont la loi ne dépend pas de l'historique, comme le modèle aléatoire, n'en demande aucune.

**Données d'un modèle.** La table `model_data` est réservée aux modèles. `put(element, name, value)` y range n'importe quelle valeur sous l'UUID d'un élément, et `get(element, name)` rend la plus récente. Le même historique étant rejoué à chaque passage, un modèle pourrait y retrouver un tirage qu'il ne doit pas encore connaître. L'appli ajoute donc elle-même à chaque valeur le tirage joué au moment du rangement et l'empreinte des tirages connus alors. Elle ne la rend qu'au même modèle, dans la même version, pour ce tirage ou un tirage suivant du même historique.

Les valeurs rangées pendant un appel sont enregistrées avec les grilles rendues, dans la même transaction. Pendant un test, un passage n'est confié qu'à un processus à la fois, qui demande ses tirages dans l'ordre des dates : un modèle y retrouve ainsi ce qu'il a rangé au tirage précédent. S'il ne retrouve pas une valeur, il doit pouvoir la refaire et donner les mêmes grilles, sinon le résultat dépendrait de l'ordre des calculs. Le contrôle ci-dessous le vérifie.

Deux données ne peuvent pas se refaire. La graine du passage est donc fournie au modèle. Les grilles saisies, elles, sont rangées dans ses données à la création du test, sous l'UUID de celui-ci : rangées avant tout tirage, elles restent lisibles à tous, et par toutes les versions du modèle.

*Écarté :* laisser chaque modèle tirer et ranger sa propre graine. Un passage ne serait plus le même joueur d'un modèle à l'autre, ni après une modification du modèle.

**Contrôle du modèle.** Le moteur fait jouer le modèle sur un historique fictif aussi long que le vrai, et d'au moins 1 000 tirages : un historique court laisserait passer un modèle qui n'utilise sa mémoire qu'après 100 tirages, et le résultat ne vaudrait plus quand il s'allonge. Il vérifie les deux points ci-dessous, dans un processus de calcul, avec la limite de 5 minutes par appel, une fois par version de calcul, paramètres et forme de grille. Il n'a pas lieu au démarrage, où rien n'arrêterait un modèle bloqué.

*Ses grilles ne dépendent pas de ses appels précédents.* Un essai repart au premier tirage après le dernier, et un même processus joue plusieurs essais : un modèle qui retiendrait l'historique reçu plus tôt connaîtrait le tirage qu'il joue. De même, une valeur rangée pour un cas et relue pour un autre fausserait ses grilles. Pour chacun de 10 tirages répartis sur tout l'historique, dont le premier :

1. un premier processus appelle le modèle en changeant une seule chose à la fois, quand une autre valeur existe : le tirage (le dernier, puis le précédent), l'historique (un autre, de même longueur, dont les tirages gardent leurs UUID, comme après une correction), la forme de grille, les paramètres, le nombre de grilles, puis le passage ;
2. ce même processus joue enfin le tirage choisi ;
3. un processus neuf ne joue que ce tirage, sans aucune valeur rangée et pour un autre test. Les deux doivent donner les mêmes grilles et la même loi.

Les grilles saisies, qui sont un paramètre du réglage contrôlé, sont rangées d'avance pour les deux tests, comme à la création d'un vrai test.

Si le modèle échoue ou se bloque avec une autre forme ou d'autres paramètres, cette étape est sautée pour tout le contrôle, sans compter contre la forme contrôlée ni dans la limite de 3 blocages, et ces valeurs ne servent plus à contrôler les autres. Les bornes des numéros, elles, ne changent que d'un jeu à l'autre : un processus de calcul ne sert donc jamais à deux jeux.

Essayé sur 21 modèles fictifs, qui gardent leurs calculs en mémoire ou dans la table. Les 15 fautifs sont refusés : ils oublient l'une de ces informations, tirent leur propre graine, utilisent l'UUID du test ou ne savent pas refaire une valeur. Les 6 autres sont acceptés, dont un espion qui range tous les tirages qu'il voit, car la table ne lui en rend aucun à temps.

*Sa loi est juste*, s'il en déclare une. Le moteur demande 20 grilles, ou toutes les grilles saisies s'il y en a moins, pour chacun de 50 tirages, quelle que soit la mise du test, et compare à la loi déclarée la fréquence des numéros, des paires de numéros, des numéros communs à deux grilles d'un même tirage et des grilles répétées. Un écart compte dans les deux sens : des grilles qui se ressemblent trop, ou qui s'évitent, sont liées entre elles. Il ne refuse que si l'écart avait moins d'une chance sur un million de venir du hasard : un modèle juste passe ainsi des centaines de contrôles sans être refusé par malchance. Le contrôle détecte les écarts nets, pas une loi presque juste.

### 4. Essais et passages

Pour un coût `c`, calculé avec le prix le plus élevé de l'historique, et une mise `m`, un essai joue `n = m // c` tirages consécutifs, l'historique étant refermé en boucle : `n` reste constant même si le prix change en cours d'historique. Sauf pour des grilles saisies, l'argent qui reste, `r = m − n × c`, achète `k = r // s` grilles simples, `s` étant lui aussi le prix le plus élevé d'une grille : c'est le **complément**. Quand le partage entre les `n` tirages ne tombe pas juste, les premiers reçoivent une grille de plus. Le modèle les choisit comme les autres, avec les mêmes paramètres.

Tous les montants sont des **entiers en centimes**, et la division est entière. Avec des nombres à virgule, 110 / 2,20 donnerait 49 tirages au lieu de 50, une erreur qui toucherait 511 des mises entières de 10 à 10 000 €.

Un passage lance un essai depuis chacun des `D` tirages. Chaque tirage est donc joué exactement `n` fois par passage et y reçoit au total `k` grilles de complément. À grosse mise, il faut jouer plusieurs grilles par tirage, car un essai ne peut pas dépasser `D` tirages.

Pour le Loto, l'option « Grilles multiples » décide du complément. À 330 €, 540 réglages « Non » et 7 068 réglages « Oui » sont jouables. Grâce au complément, aucun « Non » à grilles choisies par le modèle ne s'écarte de plus de 5 % de cette mise. C'est en revanche le cas de 4 830 « Oui », soit deux sur trois : leur mise réelle, toujours affichée, dit ce qu'ils jouent vraiment.

**Identité d'un réglage.** Deux choix de valeurs peuvent jouer exactement la même chose : sous 100 €, le complément amène des réglages « Non » au même nombre de grilles (à 10 €, 153 n'en font que 114). Un réglage est donc identifié par ce qu'il joue : jeu, options, forme et nombre des grilles à chaque tirage de l'essai, modèle, version et paramètres, grilles saisies comprises, triées pour que l'ordre de saisie ne compte pas. Cette identité sert aux résultats enregistrés et, pour un seul tirage, aux prédictions, où le complément compte avec les autres grilles. Compter ainsi tous les réglages du Loto pour 50 mises prend 0,2 seconde (mesuré) : les prix sont demandés au jeu une seule fois, puis chaque mise se traite en une opération NumPy.

Elle change avec la mise dès que le complément change, et avec le prix. Chaque résultat enregistre donc aussi toutes les valeurs choisies qui le donnent, aux prix de son historique et de sa version du jeu. L'écran Comparer s'en sert pour suivre un réglage d'une mise à l'autre, les filtres et la couverture pour retrouver ses résultats, même après un changement de prix ou si le fichier du jeu a disparu.

*Écartés :* compléter une grille multiple avec des grilles simples, car le propriétaire du projet a préféré une option à deux valeurs, où « Oui » ne joue que des grilles multiples. Ne rien compléter, car 100 grilles simples ne joueraient que 220 € sur 330. Des points de départ tirés au hasard, car les tirages ne seraient joués le même nombre de fois qu'en moyenne. Un arrondi au plus proche, qui ferait dépasser la mise choisie.

### 5. Deux chemins de calcul, un seul résultat

- **Issues tirées selon leur loi.** Si le modèle fournit `ticket_law`, le moteur tire directement l'issue de chaque grille (nombre de bons numéros, Chance) au lieu de générer la grille, avec un nouveau tirage au sort à chaque essai. Le retour est la somme exacte des probabilités multipliées par les gains.
- **Grilles réelles.** Sinon, le moteur demande les grilles au modèle, une seule fois par passage, par tirage et par nombre de grilles, les contrôle et appelle `payout`. Tous les essais du passage qui en jouent autant, à toutes les mises et avec toutes les options, partagent ces grilles : leurs gains sont des sommes glissantes.

Les deux modèles du MVP suivent le premier chemin. Un test les oblige aussi à suivre le second, et vérifie que les deux concordent.

**Un passage est un joueur.** Sa graine lui donne ses grilles à chaque tirage, passé ou à venir, ce qui relie les tests, les mises à jour et les prédictions. Un modèle lent y gagne beaucoup : à 330 €, avec une grille simple par tirage, un passage lui demande 1 119 réponses au lieu de 167 850. En échange, les essais d'un même passage se ressemblent, et un passage est moins précis. Mesuré sur l'historique réel à 330 €, marge due aux essais de « finir gagnant » avec 100 passages :

| Grilles simples | Mêmes grilles pour tous les essais du passage | Nouvelles grilles à chaque essai |
|-----------------|---------------------------------------------:|--------------------------------:|
| 1 par tirage, 150 tirages | 0,90 point | 0,07 point |
| 10 par tirage, 15 tirages | 0,28 point | 0,08 point |
| 150 par tirage, 1 tirage | 0,07 point | 0,07 point |

À nombre de réponses égal, la précision est la même : 100 fois plus de passages donnent une marge 10 fois plus petite. Quand la loi est connue, rien n'oblige à s'en tenir aux grilles des passages, et le premier chemin garde donc la meilleure précision.

*Écarté :* rejouer la même suite de grilles à partir de chaque tirage de départ. Un passage y serait aussi précis, mais la grille prédite pour une date changerait à chaque mise à jour, et un modèle lent n'y gagnerait rien.

Les deux tirages du Loto ne sont pas indépendants pour une même grille : la loi des issues est calculée conjointement, selon le nombre de numéros communs aux deux tirages du jour.

**Gros gain exact.** Le jeu donne la probabilité `p` qu'une grille atteigne 1 000 € à un tirage. Un essai l'atteint avec la probabilité `1 − ∏(1 − p)` sur toutes ses grilles, tous ses codes, tous ses jeux Numéro7 et tous ses tirages. C'est ce qui a fait choisir un seuil par grille, et non par tirage. Mesuré sur le vrai historique, à 10 € : il vaut 0,0032 % sans les codes et environ 0,004 % avec. Sa marge est de 4 % de sa valeur, sans les codes, alors qu'une simulation de 100 passages donnait une marge de plus de 8 fois la valeur. Le calcul prend 0,1 seconde pour les 60 historiques refaits.

**Gros lot.** Il est trop rare pour être mesuré : sur 111 900 essais à 330 €, on en attend moins d'un. Avant le tirage, toutes les combinaisons ont la même chance. Le calcul tient donc en quatre règles :

- **Combinaisons différentes.** Elles seules comptent. Pour `n` grilles tirées au hasard, qui réunissent chacune `c` combinaisons parmi les `M` que le modèle peut tirer, leur nombre vaut en moyenne `M × (1 − (1 − c/M)^n)`. Celles des grilles saisies se comptent une à une.
- **Chance.** Ce nombre est divisé par celui des combinaisons du jeu, 19 068 840 au Loto, puis les tirages d'un essai sont réunis comme pour le gros gain.
- **Montants publiés.** Un tirage dont le premier rang, partagé entre plusieurs gagnants, a rapporté moins d'un million ne compte pas : c'est le cas de 2 tirages sur 1 119. À l'inverse, le 2nd tirage compte le 30 mai 2026, seul jour où il a payé un million.
- **Codes.** Ceux d'au moins un million, absents du Loto, s'ajoutent par `side_law` : un par combinaison simple achetée, même en double.

Vérifié sur l'historique réel à 330 € : 1 chance sur 127 354 pour une grille simple par tirage, et 1 sur 172 123 avec le 2nd tirage. Sa marge, 0,3 % de sa valeur sans option, ne vient que des montants publiés.

### 6. Numéro7 et codes

- **Numéro7** : le numéro est attribué au hasard, donc la table du règlement suffit. Elle est enregistrée avec sa source et contrôlée par son retour théorique.
- **Codes Loto** : le nombre de combinaisons en jeu est estimé par le total des gagnants des rangs 6, 8 et 9, divisé par la probabilité de ces rangs. La chance de gagner un code est le nombre de codes gagnants divisé par cette estimation. Cela représente environ 0,05 € par combinaison simple.

### 7. Marges d'erreur

La marge répond à la question : de combien ce résultat aurait-il varié si d'autres numéros étaient sortis ?

1. Le jeu refait des historiques fictifs : numéros tirés au hasard selon sa loi, gains repris de tirages réels. Il y en a toujours 60, communs à tous les réglages.
2. Le réglage est rejoué sur chacun avec 10 passages si la loi des grilles est connue, ce qui est rapide, et 2 sinon. Le modèle y voit les tirages fictifs antérieurs, comme il verrait les vrais.
3. La demi-largeur est le plus grand des deux écarts entre la moyenne de ces résultats et leurs quantiles à 2,5 % et 97,5 %. Elle s'applique de part et d'autre du résultat observé, borné aux valeurs possibles.

Essai de faisabilité avec 60 historiques refaits de 1 119 tirages, pour l'indicateur « finir gagnant », dont l'intervalle devrait contenir la vraie valeur dans 95 % des cas :

| Réglage | Essais de 10 tirages | Essais de 110 tirages |
|---------|---------------------:|----------------------:|
| Grille toujours identique | 93 % | 96 % |
| Numéros limités à une plage | 90 % | 94 % |

**Indicateurs simulés.** Les historiques refaits n'utilisent que 2 ou 10 passages, et leur dispersion contient donc un hasard d'essais qui n'est pas celui du test. La demi-largeur est corrigée en la multipliant par `√((max(0, s² − e²/p) + e²/P) / s²)`, où `s` est l'écart type entre les historiques refaits, `e` l'écart type entre les passages d'un même historique, `p` et `P` les nombres de passages des historiques refaits et du test. `e` est donc connu même quand le test n'a qu'un passage. Si `s` est nul, le facteur vaut 1 : tous les historiques donnent la même valeur, comme une médiane nulle sur 3 tirages. Pour un indicateur exact, `e` est nul et la marge ne dépend pas du nombre de passages.

Essai avec des essais de 10 tirages :

| Réglage | Marge à 1 passage | Marge à 40 passages | Fiabilité |
|---------|------------------:|--------------------:|----------:|
| Grilles aléatoires | 0,024 | 0,006 | 93 et 97 % |
| Numéros limités à une plage | 0,026 | 0,014 | 94 et 94 % |

Sans cette correction, la marge ne diminuait pas quand on multipliait les essais, et elle était trop étroite avec un seul passage (83 et 87 %).

**Médiane.** Les gains montent par marches : la médiane saute de l'une à l'autre, et la dispersion de quelques médianes ne dit rien de sa marge. Celle-ci se mesure donc sur la part des essais situés sous la médiane du test, qui est une moyenne, et se lit ensuite sur la répartition des gains du test (méthode de Woodruff) : jusqu'où l'essai du milieu peut-il se déplacer ?

Ces deux choix ont été faits avec le propriétaire du projet, après une mesure sur le vrai moteur (`tools/margin_coverage.py`, 100 historiques fictifs). Part des intervalles qui contiennent la vraie valeur, pour un test de 100 passages, selon les cas :

| | « Finir gagnant » | Médiane |
|---|------------------:|--------:|
| 2 passages par historique refait, marge calculée sur les médianes | 82 à 97 % | 80 à 96 % |
| 10 passages par historique refait, marge calculée sur la part des essais | 88 à 98 % | 96 à 100 % |

**Modèles sans loi connue.** Leur gros gain est simulé, et les historiques refaits peuvent n'en contenir aucun. Sa demi-largeur vaut donc au moins `n (2√(k + 1) + 1) / E`, où `k` est le nombre de gros gains obtenus par les passages, `E` le nombre d'essais et `n` le nombre de tirages de chacun, car un même gain fait réussir les `n` essais qui jouent ce tirage.

Pour les autres indicateurs, la méthode reste juste malgré ces grilles partagées. Essayée avec 1, 10 et 100 passages, et des essais de 10 et 110 tirages, elle contient la vraie valeur de « finir gagnant » et de la part récupérée dans 91 à 98 % des cas. À 100 passages, la marge est plus de deux fois trop large, car 2 passages par historique refait la mesurent mal.

**Grilles trop peu variées.** Il faut environ 600 000 couples différents d'une grille et d'un tirage pour espérer 5 gains de 1 000 €. Une grille toujours identique n'en donne que 1 119, et 100 grilles simples saisies 111 900 : leur retour et leur gros gain dépendent d'un coup de chance que l'historique ne permet pas de mesurer. Les gains des codes et de Numéro7 ne comptent pas, car ils ne dépendent pas des grilles. Le nombre de couples se trouve ainsi :

- **Loi connue** : le nombre de tirages, multiplié par celui des grilles possibles. Ce dernier est l'inverse de la probabilité de la grille la plus jouée ou, pour des grilles saisies, leur nombre.
- **Sinon** : une estimation des couples différents joués. S'ils le sont presque tous, ce sont les passages qui manquent, car il en faut environ 540 avec une grille simple par tirage.

**Modèles lents.** Les marges leur demandent 120 passages, bien plus qu'un test court. Elles sont donc calculées après les passages du test, et leur absence ne bloque rien.

*Écartés :* un intervalle binomial simple, qui ignore le hasard de l'historique. Le rééchantillonnage par blocs des tirages réels : au même essai, il ne contenait la vraie valeur que dans 14 % des cas pour une grille fixe sur 110 tirages, car il ne peut pas imaginer les gros gains absents de l'historique.

### 8. Note, rangs et réglages battus

Les notes sont calculées à l'affichage à partir des indicateurs enregistrés. La forme `v / (v + repère)` a été retenue parce qu'elle reste sous 100, ne dépend pas des réglages comparés et donne 50 au repère.

**Marge de la note.** Les notes partielles de tous les indicateurs, y compris ceux propres au jeu, sont résumées ensemble : leur moyenne sur chaque historique refait, et la façon dont elles varient ensemble d'un passage à l'autre d'un même historique (covariances). Ce résumé de 1,3 Ko suffit pour calculer la marge de la note avec n'importe quels poids, comme si chaque passage était noté, puis la correction du point 7 s'applique. Le repère y reste fixe. La marge de la note vaut au moins le poids du gros gain multiplié par la hausse de sa note partielle quand il augmente de sa marge, pour qu'un gros gain jamais observé ne passe pas pour une certitude.

**Marge combinée de deux réglages.** Elle dépend de leur modèle :

- **Même version d'un modèle et mêmes paramètres** : racine de la somme des carrés. Les gains des tirages les font varier dans le même sens, cette formule est donc prudente.
- **Sinon** : somme des deux marges. Deux plages de numéros peuvent varier en sens contraire, car un tirage riche en petits numéros aide l'une et dessert l'autre. Mesuré sur 400 historiques refaits, entre 1 à 31 et 32 à 49 : corrélation de −0,47 pour le retour hors 5 bons numéros et de −0,86 pour la part de grilles gagnantes. La racine des carrés serait alors 17 % trop étroite pour ce retour, la somme reste suffisante dans tous les cas.

Ces formules peuvent déclarer ex æquo deux réglages qu'une comparaison directe départagerait. Elles permettent en revanche de reclasser tous les réglages aussitôt qu'un poids change : ils sont réunis par marges voisines, et seules les paires que ce regroupement ne départage pas sont comparées une à une. Mesuré sur un cœur, avec 34 020 réglages fictifs dont les marges vont de 0,1 à 6 points :

- 0,3 seconde pour des rangs identiques à ceux d'une comparaison de toutes les paires, qui en demande 19 ;
- 0,1 seconde pour les notes et leurs marges, avec les résumés gardés en mémoire.

La marge de la note est aussi enregistrée avec chaque résultat pour les quatre objectifs : les résumés ne sont lus que si l'utilisateur change un poids. Lire et classer 35 000 réglages demande ainsi 0,6 à 1,2 seconde selon la charge de la machine. L'appli le fait en arrière-plan dès qu'un test se termine, pour que l'écran Comparer s'ouvre en moins d'une seconde.

**Réglages battus.** Toute option coûte des chances de gros lot. S'il comptait toujours, presque aucun réglage ne serait battu : essayé sur 13 réglages du Loto à 330 €, 6 le sont sur les quatre indicateurs mesurés, et aucun si l'on ajoute le gros lot. Il n'entre donc dans ce constat que si son poids dépasse 5 %, comme avec « Viser le gros lot », où la meilleure grille pourrait sinon être dite battue. C'est aussi pourquoi un poids au minimum y reste quand un autre change : un simple ajustement en proportion ferait passer le gros lot de 5 à 5,3 %, et toutes les mentions « battu » disparaîtraient.

Les poids ne changent ces mentions que par là : elles sont donc calculées une seule fois, juste après l'affichage de l'écran, avec et sans le gros lot, en 1,5 seconde pour 34 020 réglages fictifs.

**Loterie étalon.** Comme elle ne dépend d'aucun jeu ni d'aucun historique, les notes de deux jeux ont la même échelle, et un nouveau tirage ne déplace pas le repère. Avec moins de 4 tickets, plus d'un essai sur deux ne gagnerait rien et la médiane serait nulle.

Ses tickets sont indépendants. Ses cinq indicateurs se calculent donc exactement, en ajoutant les tickets un par un à la répartition des gains, sans simulation. Mesuré : 1,3 seconde pour toutes les mises de 8 à 10 000 €. La chance sur N tirages peut porter sur une somme plus élevée, jusqu'à 10 fois : le nombre de tickets est alors doublé à chaque étape au lieu d'avancer d'un en un, en 0,6 seconde au plus. Sa table ne change qu'avec le numéro de version du moteur. La valeur du repère, pour chaque indicateur, est enregistrée avec chaque résultat : après une mise à jour, un ancien résultat garde ainsi sa note.

Ses lots sont inventés, mais choisis pour qu'une grille simple de Loto reste proche de 50. Vérifié sur l'historique réel, hors codes, à neuf mises de 10 à 10 000 € et pour les quatre objectifs : la note va de 47 à 57.

*Écartés :* une note relative au meilleur réglage affiché, qui changerait à chaque ajout. Un indice à base 100 sans plafond, refusé par le propriétaire du projet. Une grille simple de Loto comme repère, qui obligeait à avoir l'historique du Loto pour noter un autre jeu et à refaire le repère à chaque tirage. Un jeu équitable, qui rend toute la mise en moyenne : une grille simple y aurait environ 35 pour le retour et moins de 1 pour le gros gain, ce qui écraserait les écarts.

### 9. Tâches de fond

Un superviseur unique, dans le processus de l'appli, distribue des unités de travail à des processus qu'il crée et surveille lui-même avec `multiprocessing` (démarrage `spawn`, identique sur les trois systèmes). Leur nombre se choisit par une option de la commande de lancement, en attendant la section Paramètres, qui réglera aussi la mémoire (voir la feuille de route). Chacun surveille aussi l'appli et s'arrête dès qu'elle disparaît : essayé, un processus bloqué dans un calcul continuait sinon d'occuper un cœur après que l'appli a été tuée.

**Une seule appli à la fois.** L'appli verrouille un fichier de son dossier de données, et le système libère ce verrou si elle plante. Elle écrit son adresse dans un second fichier, vidé dès que le verrou est pris : une seconde commande attend de l'y lire, puis ouvre l'interface. Un seul fichier ne suffirait pas, car Windows interdit de lire ce qui est verrouillé.

**Port et options de la commande.** Le port par défaut est 7777 : l'adresse reste la même d'un lancement à l'autre, ce qui permet de la garder en favori ou de la rediriger depuis une autre machine par un tunnel SSH. `--port 0` demande un port libre, comme le font les tests. L'appli réserve le port elle-même avant de le confier au serveur web : Werkzeug quitterait sinon le programme avec un message en anglais et, sous Windows, pourrait partager le port avec un autre programme. Un port connu d'avance n'affaiblit pas la protection, qui repose sur le contrôle des en-têtes (voir « Requêtes acceptées »). Les noms des options sont en anglais (`--cores`, `--port`, `--no-browser`), comme le code ; leur aide est en français, comme l'interface.

*Écarté :* passer à un port libre quand 7777 est pris, car un favori ou un tunnel mènerait alors à un autre programme sans que rien ne le dise.

**Grains.** Le grain est le plus petit travail indivisible, avec sa propre graine. Il ne dépend jamais de la vitesse de la machine, sinon les résultats en dépendraient :

- une réponse du modèle, soit les grilles d'un passage pour un tirage, s'il ne déclare pas leur loi ;
- un passage, pour ce que le moteur calcule lui-même, en quelques millisecondes ;
- pour le contrôle du modèle, un des 10 tirages comparés, soit au plus 9 appels, 16 avec une loi, ou un des 50 tirages dont on vérifie la loi.

Une loi est demandée une seule fois par forme de grille si elle ne dépend pas de l'historique, comme pour le modèle aléatoire, et une fois par tirage sinon. Une loi déclarée indépendante de l'historique est demandée avec un historique vide : le modèle ne peut donc pas s'en servir sans le dire.

**Unités.** Une unité est une suite de grains d'une même nature, dont la taille vise 2 secondes. Il y a sept natures :

| Nature | Repérée par | Résultat conservé |
|--------|-------------|-------------------|
| Contrôle du modèle | jeu, modèle et ses paramètres, forme de grille, grains | grilles et loi identiques ou non, puis grilles obtenues pour vérifier la loi, au plus 1 000 |
| Loi des grilles | jeu, modèle et ses paramètres, forme de grille, et si elle en dépend : historique et tirage | la loi déclarée par le modèle |
| Grilles d'un passage | jeu, modèle et ses paramètres, forme et nombre de grilles, passage, tirage, empreinte des tirages antérieurs, réels ou refaits | les grilles : 6 octets par grille simple, soit 0,7 Mo pour 100 passages d'une grille par tirage, et ce que le modèle a rangé en les préparant |
| Test | test, réglage, mise, grains | les répartitions décrites ci-dessous |
| Historique refait | test, réglage, mise, grains, chacun avec le numéro de l'historique et le passage | les mêmes répartitions, réduites à la valeur de chaque indicateur une fois le passage complet |
| Prédiction | réglage, complément compris, date du tirage, version de l'historique | les grilles à jouer |
| Chance sur N tirages | réglage, complément compris, N, version de l'historique, numéro de l'historique refait s'il y en a un, grains | les mêmes répartitions que pour un test |

Chaque clé comprend aussi la **version de calcul** : le numéro du moteur, celui du jeu et la version du modèle (point 3). Seule celle des grilles d'un passage laisse de côté le numéro du jeu, car corriger des gains ne change pas les grilles. Les deux numéros augmentent quand une correction change les résultats, et celui du jeu aussi quand la liste de ses indicateurs change. NumPy ne garantit pas les mêmes tirages aléatoires d'une version à l'autre : un test sur des tirages de référence échoue tant que le numéro du moteur n'a pas suivi.

**Répartitions.** Elles s'additionnent sans perte, ce qui permet de reprendre n'importe quel calcul interrompu :

- le nombre d'essais par tranche de gain de 0,1 % de la mise réelle, jusqu'à 300 %, plus une tranche pour le reste, pour la médiane ;
- le nombre d'essais dont les gains dépassent leur coût réel, pour « finir gagnant » : le gain total ne suffit pas, car il ne dit pas ce que l'essai a coûté quand le prix a changé ;
- le nombre d'essais où un seul gain atteint le seuil, et le nombre de ces gains, pour le gros gain des modèles sans loi connue : le gain total ne dit pas s'il vient d'une seule grille ;
- la somme des chances de gros lot des essais, chacune arrondie à un nombre entier de 10⁻¹², pour que l'ordre des additions ne change rien ;
- les totaux des gains et des mises, séparés entre les grilles, Numéro7 et les codes, car le retour affiché à côté des prédictions vérifiées ne porte que sur les grilles ;
- pour les modèles sans loi connue, une estimation du nombre de couples grille-tirage différents (HyperLogLog, 4 Ko, erreur d'environ 2 %), qui se réunit elle aussi sans perte. Un simple compteur ne suffirait pas : une grille toujours identique, jouée 20 fois à chaque tirage, y compterait 22 380 couples au lieu de 1 119 ;
- ce que le jeu déclare pour ses indicateurs propres.

Les tranches sont enregistrées dans un seul bloc compressé par unité, puis par réglage une fois les unités réunies : quelques kilooctets, là où le détail des montants donnerait des milliers de lignes par réglage. La médiane est ainsi connue à 0,1 % de la mise près, de la même façon pour tous les réglages.

**Ordre.** Le contrôle des modèles encore jamais contrôlés, puis les passages de tous les réglages, puis leurs marges. Un réglage est « calculé » après ses passages, et « terminé » après ses marges.

**Enregistrement.** Chaque unité est écrite dans SQLite avec la liste exacte de ses grains, dans la même transaction que son résultat. Un processus transmet chaque grain dès qu'il est fini : s'il est tué, le superviseur enregistre les grains déjà reçus, comme une unité plus courte. Une reprise calcule les grains absents de la base, et eux seuls.

**Interruptions.**

- **Pause et arrêt** : plus aucune unité n'est distribuée, et celles en cours s'arrêtent après leur grain. Un processus encore occupé après 3 secondes est tué et remplacé, pour tenir les 5 secondes de la spec. Seul son grain en cours est perdu, et les autres processus ne sont pas touchés.
- **Modèle ou jeu bloqué** : un appel au modèle qui dépasse 5 minutes, ou 5 minutes par centaine de grilles au-delà de 100, fait tuer son processus. Un appel au jeu aussi, au-delà de 5 minutes. Le temps de veille de l'ordinateur ne compte pas. La limite porte sur un appel, donc sur un seul tirage. Un appel bloqué touche tous les réglages qui partagent ces grilles, cette loi ou cette réponse du jeu.
- **Fautif** : avant chaque appel, le processus note en mémoire partagée s'il passe la main au modèle ou au jeu, pour que l'appli sache lequel nommer. Un échec du jeu pendant le contrôle d'un modèle ne fait donc pas refuser ce modèle. Essayé avec un jeu et un modèle fictifs qui se bloquent, et un jeu qui plante : le fautif est désigné, les autres processus continuent, et ce suivi coûte 0,4 microseconde par appel.
- **Version changée** : un test dont un réglage a une autre version de calcul n'est pas repris, car ses résultats mélangeraient deux calculs.

**Graines.** Chaque passage a un UUID et une graine de 128 bits, les mêmes pour tous les jeux et tous les modèles. Ils sont tirés au hasard et enregistrés la première fois qu'il sert, et propres à chaque installation : deux utilisateurs ne reçoivent donc pas les mêmes prédictions, et n'auraient pas à partager un même gros lot. `numpy.random.SeedSequence` en tire une graine pour chaque usage :

| Usage | Ce qui s'ajoute à la graine du passage |
|-------|----------------------------------------|
| Appel au modèle | le jeu, la date du tirage, ou son rang s'il est généré, et la forme des grilles, et rien d'autre |
| Calcul du moteur | le jeu, la nature du calcul, le réglage, la mise ou le nombre N de tirages, et le numéro de l'historique refait s'il y en a un |

Les essais suivent l'ordre des dates : un nouveau tirage ne change pas le hasard des essais précédents. Les historiques refaits partent d'une graine tirée de la version de l'historique, pour être communs à tous les tests. Le résultat ne dépend ni de l'ordre ni du nombre de cœurs.

*Écartés :* `ProcessPoolExecutor`, car l'arrêt d'un seul processus rend tout le groupe inutilisable. Des fils d'exécution, limités pour un modèle écrit en Python pur. Une file externe comme Celery ou Redis, trop lourde à installer pour une appli locale.

### 10. Stockage

Une base SQLite en mode WAL et un dossier de fichiers officiels, rangés par empreinte SHA-256. L'emplacement suit les usages du système (`platformdirs`) et peut être changé par la variable `DONTSTOP_DATA_DIR`.

**Clés.** Chaque ligne a pour clé un UUID. Ceux des tests, des résultats, des passages et des prédictions sont tirés au hasard. Ceux des réglages, des tirages et des essais se calculent à partir de ce qui les définit (UUID version 5), en commençant par leur nature, pour que deux éléments différents n'aient jamais le même. Un tirage réel a pour définition le jeu et la date. Un tirage fait au hasard, dans un historique généré, refait ou fictif, a le jeu, la graine de cet historique, son numéro s'il est refait, et son propre rang : deux tirages sans date, ou de même date dans deux historiques, restent ainsi distincts. Le second historique fictif du contrôle d'un modèle est une version corrigée du premier : ses tirages gardent donc leurs UUID. Un essai n'a pas de ligne en base : tous les réglages du Loto en représentent 850 millions à 330 €. Mesuré sur 760 000 résultats fictifs, des UUID au lieu de nombres entiers ajoutent 75 octets par résultat, soit 1 % de sa taille, et laissent les tris dans leurs délais.

Tables : `history_versions`, `draws`, `draw_answers` (réponses sur les tirages modifiés ou disparus), `passes` (numéro et graine de chaque passage), `tests`, `settings`, `work_units`, `model_tickets` (grilles gardées), `model_data` (données des modèles, dont les grilles saisies), `results` (une ligne courte par résultat, pour trier vite), `result_details` (répartitions et résumé des marges), `choice_sets` et `variants` (choix et paramètres qui donnent un réglage, pour filtrer), `timings`, `predictions`, `prediction_times` (chaque fois que des grilles ont été données), `prediction_checks` (gain de la dernière vérification) et `preferences` (jeu choisi, colonnes, objectif et poids). Le schéma porte un numéro de version, avec migrations appliquées au démarrage après copie de sauvegarde, dont seule la dernière est gardée. Une migration publiée ne change plus : un test compare son empreinte, et toute évolution passe par une migration de plus. Si la copie ou la conversion échoue, la base d'origine reste intacte et l'appli l'explique.

### 11. Récupération des fichiers FDJ

La mise à jour appartient au jeu : `Loto.fetch_history` connaît la page et le nom du fichier, `Loto.read_history` ses colonnes. Un fichier importé passe seulement par la seconde. La FDJ publie un fichier distinct pour le Loto, le Super Loto et le Grand Loto : chaque jeu dérivé désigne le sien et réutilise ce code.

Le moteur fournit au jeu un client réseau commun, qui gère les délais et les nouvelles tentatives. Ce client n'est créé que pour une action de l'utilisateur et n'est valable que pour elle : un jeu ne peut donc rien télécharger de lui-même. La proposition de mise à jour vient du calendrier du jeu, sans requête.

La mise à jour lit la page officielle des historiques et y cherche les liens de tous les fichiers couvrant la période retenue, au lieu de figer une adresse. Il n'y en a qu'un aujourd'hui, mais la nouvelle formule du Loto en ouvrira sans doute un autre. Les fichiers sont réunis après contrôle, et la période est vérifiée avant les colonnes, puisque celles d'une autre période peuvent différer. L'adresse connue sert de secours, puis l'import manuel.

La page officielle pèse 760 Ko : elle est demandée compressée, car une connexion lente dépassait sinon le délai. Délai maximal de 30 secondes par requête, 3 nouvelles tentatives après 1, 2 et 4 secondes. L'archive est ouverte en mémoire, avec une taille maximale de 20 Mo. Un refus (code 403) n'est pas réessayé : le 1er janvier 2027, le site a répondu ainsi sur deux pages, avec un contrôle anti-robot, alors que la page et le fichier du Loto passaient.

**Logos.** Ils sont récupérés avec l'historique, car les copier dans le dépôt public reviendrait à redistribuer des marques de la FDJ. Adresses relevées le 1er janvier 2027, sous `https://cdn-media.fdj.fr/static/contrib/images/` : `2025-02/Sous_Menu_Logo_loto.svg` pour le Loto et, pour le jalon 3, `2026-12/LOGO_Cent_pour_Cent_Super_Loto.png`, `2026-12/LOGO_Cent_pour_Cent_Grand_Loto.png` et `2026-12/LOGO_Cent_pour_Cent_Euromillions.png`. Si l'une ne répond plus, le nom du jeu s'affiche.

### 12. Durée estimée

L'estimation compte séparément :

- les appels au modèle qui restent à faire, au temps unitaire du modèle, un par passage, par tirage et par nombre de grilles différent, sans les multiplier par les mises ni par les options, et ceux de son contrôle s'il n'a pas encore eu lieu : par forme de grille et jeu de paramètres, 90 sans loi, 210 avec une loi, 260 si cette loi dépend de l'historique ;
- les passages calculés par le moteur, au temps unitaire du moteur ;
- le démarrage des processus neufs du contrôle, un par tirage comparé, au temps mesuré sur la machine.

Ces temps sont ceux des tests précédents sur la machine, sinon l'ordre de grandeur `cost_hint()` déclaré par le modèle et une valeur par défaut pour le moteur, présentés comme approximatifs. L'estimation s'affine dès les premières unités d'un test lancé.

### 13. Toutes les données et couverture

Les deux vues lisent les résultats enregistrés, sans calcul.

**Tableau.** Il peut dépasser le million de lignes en quelques tests : avec tout coché et 50 mises, un seul donne environ 310 000 résultats de 10 à 500 €, et 720 000 au plus. SQLite se charge donc du tri, des filtres et de la note, et le navigateur ne reçoit que les lignes proches de celles affichées, grâce au mode de défilement « infinite » d'AG Grid Community. Le tri ne porte que sur les identifiants, dont l'ordre est gardé le temps de la consultation : refaire le tri à chaque page prendrait 6 secondes en fin de tableau. Mesuré sur des lignes fictives lues dans un fichier, pour trier par note : 1,3 à 2,4 secondes pour 760 000 lignes, et 3,5 à 5,6 pour 1 520 000.

**Filtres.** Ceux de l'édition gratuite conviennent aux nombres, mais le filtre par liste de valeurs appartient à l'édition payante. Les filtres des paramètres sont donc des cases à cocher de l'appli, au-dessus du tableau, qui filtrent les données avant l'affichage.

**Couverture.** Elle ne concerne pas un modèle à grilles saisies. Elle compare les réglages jouables, énumérés par le jeu, aux réglages présents en base. Ses conditions sont plus strictes que pour réunir des tests dans l'écran Comparer, qui accepte deux tests faits sur une même version plus ancienne. « Calculer les manquants » transmet à l'écran Tester la liste exacte des réglages concernés.

### 14. Prédictions

Les grilles sont produites en arrière-plan, par le même mécanisme que les tests, dans un processus réservé en plus de ceux des tests. Sans lui, la demande attendrait la réponse en cours d'un modèle lent, jusqu'à 5 minutes.

L'heure limite de prise de jeu se lit à l'heure de Paris, quel que soit le réglage de la machine. Le paquet `tzdata` fournit les fuseaux horaires là où le système n'en a pas, comme sous Windows.

**Demande.** Seul le bouton « Prédire » produit et enregistre des grilles. Ouvrir l'écran ou y choisir un réglage n'enregistre rien : une prédiction ne s'efface pas, et une page d'un autre site pourrait sinon en créer en ouvrant cette adresse.

**Identité.** Une prédiction est repérée par ce qui se joue à un tirage : options, forme et nombre de grilles, modèle, version et paramètres. Deux mises qui donnent les mêmes grilles ont donc la même prédiction. La base refuse elle-même toute modification et tout effacement. Si un modèle redonne d'anciennes grilles après d'autres, elles redeviennent les dernières produites, sans être enregistrées deux fois. Le gain de la dernière vérification est gardé à part, pour signaler une correction.

**Graine.** C'est celle du passage n° 1, employée comme dans un test : quand le tirage sera connu, le modèle redonnera donc à ce passage les grilles prédites. La même demande redonne la même grille, sans doublon. Après une mise à jour, elle n'en change que si le modèle se sert de l'historique : la nouvelle prédiction s'ajoute alors à la première. Le modèle aléatoire tire ses grilles une à une, pour qu'en demander plus ne change pas les premières. Le complément est arrondi par tirage, pour qu'une grille ne dépende que de la date, pas du nombre de tirages demandés.

**Chance de finir gagnant et retour attendu.** Le moteur joue directement des essais de `N` tirages au lieu de passer par une mise, dont les bornes ne s'appliquent donc pas. Le calcul utilise les 100 premiers passages. Le retour est exact si la loi des grilles est connue, sinon il vient des mêmes essais.

Un calcul estimé à moins de 10 secondes, ce qui est le cas du modèle aléatoire, est lancé d'office dans le processus réservé, après les grilles. Une nouvelle demande de grilles l'interrompt, et il reprend ensuite aux grains déjà enregistrés. Plus long, il est lancé à la demande et passe par la file d'attente comme un test. En attendant, le retour du résultat testé n'est qu'une estimation, car l'arrondi du complément change un peu la part des grilles simples.

**Affichage.** Un tirage du Loto demande au plus 201 grilles. L'écran n'en reçoit qu'une page de 100 à la fois, pour un seul tirage.

### 15. Tests

- Moteur : tests unitaires avec données fictives nommées comme telles.
- Justesse : comparaison à des valeurs énumérées par un code indépendant du moteur.
- Données réelles : tests marqués `history`, lancés seulement si l'historique est présent. Les fichiers de la FDJ ne sont pas commités.
- Interface : tests de bout en bout dans un navigateur, marqués `e2e`, sur les parcours principaux.

## Risks / Trade-offs

- [Trois nouveaux tirages par semaine rendent les résultats « à actualiser » en permanence] → les résultats restent consultables, un tirage de plus sur 1 119 les change peu, et l'utilisateur choisit quand recalculer.
- [La FDJ change la page, l'adresse ou le format, ou refuse les requêtes automatiques] → contrôle strict du fichier, message précis et import manuel. L'historique déjà présent reste utilisable.
- [Avec une fourchette de mises, le nombre de résultats se multiplie vite] → nombre de résultats et durée affichés en continu, calcul des seuls manquants.
- [Un très grand test occupe de la place sur le disque] → taille des données et espace libre affichés en bas de chaque page, en rouge quand ils se rejoignent, et test en pause si le disque est plein. Compter environ 7 Ko par résultat (mesuré), soit 50 Mo pour tous les réglages à 330 €. Il faut 50 mises de 10 à 500 €, donc environ 2 jours de calcul sur 2 cœurs, pour atteindre 2 Go. Le plus grand test possible, 5 Go, durerait deux mois et demi. Ce que les modèles rangent s'y ajoute, sans limite fixée.
- [Un modèle qui joue peu de grilles différentes dépend de gros gains trop rares pour être mesurés] → « marge non fiable » et pas de rang. Pour le retour, le modèle aléatoire n'est pas concerné : même limité à 18 numéros, il répartit ses choix sur 85 680 grilles, soit 95,9 millions de couples.
- [La méthode des marges n'a été essayée que sur deux indicateurs, avec des gains fictifs] → contrôle sur les quatre indicateurs mesurés dès le groupe 5, avant de bâtir le classement. Sous 90 %, la méthode est revue avec le propriétaire avant de continuer.
- [Refaire des historiques multiplie le temps de calcul, surtout pour les modèles lents] → 60 historiques seulement, résultats consultables avant leurs marges, durée des deux étapes estimée avant le lancement, pause et reprise.
- [Les gains repris au hasard perdent le lien entre numéros populaires et petits gains] → effet limité à la marge, le résultat affiché vient toujours du vrai historique.
- [Les prix ou les gains fixes ont changé depuis 2019] → règles datées dans le contrat. Les gains du Loto viennent de l'historique, seuls les prix et la table de Numéro7 sont supposés constants. À vérifier sur les anciens règlements à la tâche 2.3.
- [L'estimation des codes est biaisée par les numéros populaires] → la part des codes est petite et signalée comme estimée.
- [Un réglage paraît bon parce qu'on en compare des milliers] → marges, rangs ex æquo et vérification des prédictions sur les tirages futurs. Le guide du jalon 4 l'expliquera.
- [L'auteur d'un jeu, ou d'un module importé par un modèle, le modifie sans augmenter de numéro de version] → anciens et nouveaux résultats se mélangent sans avertissement, car seul le fichier du modèle a une empreinte. Le guide du jalon 4 le rappellera.
- [Un jeu ou un modèle se bloque hors d'un calcul, par exemple en donnant ses prix ou ses paramètres] → ces appels ont lieu dans l'appli elle-même, et aucun délai ne les arrête : l'écran qui attend la réponse reste bloqué. Il faut fermer l'appli, puis corriger ou retirer le fichier.

## Migration Plan

Aucune donnée existante à migrer. Le retour en arrière consiste à revenir au commit de fusion précédent. Le dossier de données local n'est jamais supprimé par l'appli.
