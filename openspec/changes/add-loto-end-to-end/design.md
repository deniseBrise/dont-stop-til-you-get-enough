# Design

## Context

Le dépôt ne contient que l'outillage (mise, uv, OpenSpec) et la documentation. Voir `proposal.md` pour la motivation et `docs/cadrage.md` pour les principes.

Contraintes et mesures qui orientent les choix :

- **Données.** L'historique du Loto depuis novembre 2019 tient dans un CSV de 440 Ko : 1 119 tirages, gains réels par rang, 2nd tirage compris. Les colonnes sont séparées par `;`, les décimales notées avec une virgule, l'encodage est Latin-1.
- **Vitesse.** Un essai de faisabilité avec NumPy joue un passage à 330 € en 5 ms sur un cœur. Un réglage à 100 passages demande environ 1,1 seconde, dont 0,6 pour ses marges d'erreur. Tester tous les réglages jouables à 330 € prendrait environ 2 h 10 sur 2 cœurs (estimation).
- **Gros lot.** Un gros lot tombe une fois sur 19 millions de combinaisons. Une moyenne simulée est donc très instable : pour un même réglage dont la perte exacte est de 46 %, des simulations ont donné entre 57 et 67 % de perte.
- **Volume.** Le Loto compte 34 020 combinaisons de réglages, dont 14 247 jouables à 330 €, 20 994 à 1 000 € et 30 453 à 10 000 €, sans les doublons.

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

Dash reste en Python, sert localement, gère les mises à jour partielles et accepte une feuille de style propre, nécessaire pour respecter la maquette. Le tableau de comparaison utilise AG Grid Community, qui n'affiche que les lignes visibles et tient donc 35 000 réglages.

Dash répond à une requête adressée à n'importe quel nom d'hôte (vérifié). Une page piégée pourrait donc piloter l'appli depuis le navigateur de l'utilisateur. Le serveur n'accepte une requête que si son en-tête `Host` est `127.0.0.1` ou `localhost` avec son port, si `Origin`, quand il est présent, est l'adresse de l'appli, et si `Sec-Fetch-Site`, quand il est présent, vaut `same-origin` ou `none`. Ce dernier en-tête est nécessaire, car un cadre ou une image d'une autre page n'envoie pas d'`Origin`. L'appli interdit aussi d'être affichée dans un cadre (`Content-Security-Policy: frame-ancestors 'none'`), pour les navigateurs qui ne l'envoient pas. Essayé sur une appli Dash minimale : l'usage normal passe, les autres cas sont refusés.

*Écartés :* Streamlit, qui réexécute la page à chaque action et se prête mal aux calculs longs. Une API avec une interface JavaScript séparée, qui imposerait un second langage et une seconde chaîne d'outils.

### 3. Contrat et découverte

Un jeu et un modèle sont des classes qui dérivent d'une base abstraite, `Game` ou `Model`. Au démarrage, `pkgutil` parcourt `dontstop/games` et `dontstop/models`, importe chaque module et contrôle la structure de son contrat : méthodes présentes, identité et paramètres bien formés. Aucune grille ni aucune loi n'est demandée à ce stade. Une erreur d'import ou de contrat est isolée et signalée.

Une classe peut dériver d'un jeu existant. `SuperLoto` et `GrandLoto` dériveront de `Loto` au jalon 3 et ne déclareront que leurs différences : prix, options, calendrier, nom et première date de l'historique, et règles du gros lot. `Loto` expose donc ces éléments comme attributs ou méthodes à redéfinir, y compris la présence du 2nd tirage.

Un jeu fournit notamment :

- `parameters()` : options, valeurs, raison si une valeur n'est pas évaluable, et valeurs des autres options avec lesquelles un paramètre s'applique. L'écran Tester masque une ligne qui ne s'applique à aucune valeur cochée ;
- `settings(choices)` : les réglages que donnent des valeurs cochées. Par défaut, c'est leur croisement, sans les paramètres qui ne s'appliquent pas. Le jeu peut en retirer, avec une raison : le Loto retire « Oui » et « Uniquement » avec 5 numéros et 1 numéro Chance ;
- `is_allowed(setting)`, selon le règlement, et `cost(setting, date)` ;
- `filler(setting)`, la grille simple qui sert de complément à un réglage, ou rien s'il n'en veut pas ;
- pour chaque indicateur propre, sa valeur de référence à une mise donnée, strictement positive ;
- `outcome_law(setting, ticket_law, draw)` : probabilité et montant de chaque issue possible des grilles pour un tirage ;
- `payout(setting, tickets, draw)` : gain de grilles précises, 2nd tirage compris ;
- `win_probability(setting, ticket_law, draw, amount)` : probabilité qu'une grille rapporte au moins un montant, une grille multiple comptant pour la somme de ses combinaisons ;
- `side_law(setting, draw)` : probabilité et montant des gains qui ne dépendent pas des grilles, comme Numéro7 et les codes. Les deux chemins de calcul l'utilisent, avec la graine du moteur ;
- `update_history(client, store)`, qui cherche, lit et contrôle ses tirages ;
- `data_source`, `next_draws(after, count)`, qui donne la date et l'heure limite de prise de jeu à l'heure de Paris, et `redraw(history, rng)`, qui refait un historique au hasard selon la loi du jeu ;
- `rules_end`, la date de fin des dernières règles connues, s'il y en a une. Pour le Loto, c'est le 3 octobre 2027, veille de la nouvelle formule annoncée. Au-delà, les tirages lus sont ignorés et `next_draws` ne donne plus de date.

Un modèle fournit `parameters()`, `supports(game)`, `cost_hint()` et `tickets(setting, context, count, rng)`. Il peut aussi fournir `ticket_law(form, parameters, context)`, où `form` est la forme d'une grille pour ce jeu : combien de numéros choisir, et parmi lesquels. Cette méthode décrit la loi de ses grilles, par exemple « uniforme sur les numéros 32 à 49 », et indique si elle dépend de l'historique. Un modèle ne peut déclarer une loi que si ses grilles sont choisies indépendamment les unes des autres, d'une grille à l'autre comme d'un tirage à l'autre. Elle ne reçoit rien d'autre : deux réglages de même forme et de mêmes paramètres ont donc forcément la même loi. Le modèle ne reçoit jamais le tirage joué : c'est le jeu qui en déduit la probabilité des issues.

**Contrôle du modèle.** Avant le premier calcul qui rejoue l'historique avec un modèle, test ou chance de finir gagnant, le moteur le fait jouer sur un historique fictif aussi long que le vrai et vérifie deux choses :

- **Il ne garde rien en mémoire.** Un essai repart au premier tirage après le dernier, et un même processus joue plusieurs essais : un modèle qui retiendrait l'historique reçu plus tôt connaîtrait le tirage qu'il joue. Le contrat demande donc les mêmes grilles et la même loi pour un même réglage, un même contexte et une même graine, quels que soient les appels précédents. Le moteur choisit 10 tirages répartis sur tout l'historique. Pour chacun, un processus joue le dernier tirage puis celui-là, un processus neuf ne joue que celui-là, et les deux doivent donner les mêmes grilles et la même loi. Un historique court ne suffirait pas : un modèle fictif qui n'utilise sa mémoire qu'après 100 tirages y échappait.
- **Sa loi est juste**, s'il en déclare une. Le moteur demande 20 grilles pour chacun de 50 tirages, quelle que soit la mise du test. Il compare à la loi déclarée la fréquence des numéros, celle des paires de numéros et celle des grilles répétées, qui trahit des grilles liées entre elles. Il ne refuse que si l'écart avait moins d'une chance sur un million de venir du hasard : un modèle juste passe ainsi des centaines de contrôles sans être refusé par malchance. Le contrôle détecte les écarts nets, pas une loi presque juste.

Ce contrôle n'a pas lieu au démarrage, où rien ne doit être calculé et où rien n'arrêterait un modèle bloqué. Il est fait dans un processus de calcul, avec la limite de 5 minutes par appel, une fois par jeu, version du modèle, paramètres et forme de grille : un modèle contrôlé sur les 9 tirages du Grand Loto ne l'est pas pour le Loto. S'il échoue, les réglages du modèle sont « en échec » et le modèle est signalé comme invalide. Un appel bloqué ou un plantage n'est pas un échec du contrôle : il suit les règles du modèle bloqué (décision 9), et seuls les réglages qui jouent cette forme avec ces paramètres, même en complément, sont « en échec ». Le modèle aléatoire en est dispensé, car les tests du projet le contrôlent.

Le contexte reçu par un modèle est une copie de l'historique, coupée avant le tirage joué. Le tirage joué et les suivants n'y figurent pas, ni pour `tickets`, ni pour `ticket_law`. Une simple vue NumPy ne suffirait pas : elle donne accès au tableau complet par son attribut `base`, et un modèle qui la trierait modifierait l'historique des essais suivants. Mesuré : 5 ms pour les 1 119 copies d'un passage.

### 4. Essais et passages

Pour un coût `c`, calculé avec le prix le plus élevé de l'historique, et une mise `m`, un essai joue `n = m // c` tirages consécutifs, l'historique étant refermé en boucle. Un réglage dont le coût dépasse la mise est injouable. La mise n'est donc jamais dépassée, et `n` reste constant même si le prix change en cours d'historique.

Tous les montants sont des **entiers en centimes**, et la division est entière. Avec des nombres à virgule, 110 / 2,20 donnerait 49 tirages au lieu de 50, une erreur qui toucherait 511 des mises entières de 10 à 10 000 €. 

L'argent qui reste, `r = m − n × c`, achète `k = r // s` grilles simples, au prix `s` d'une grille : c'est le **complément**. Les `k` grilles sont réparties également entre les `n` tirages de l'essai, les premiers en recevant une de plus si le partage ne tombe pas juste. Le modèle les choisit comme les autres, avec les mêmes paramètres.

Un passage lance un essai depuis chacun des `D` tirages. Chaque tirage est donc joué exactement `n` fois par passage et y reçoit au total `k` grilles de complément, ce qui applique le principe « tous les tirages, de la même façon ».

Pour le Loto, l'option « Grilles multiples » décide du complément :

| Valeur | Grilles du réglage | Complément | Réglages jouables à 330 € |
|--------|--------------------|------------|--------------------------:|
| Non | simples | oui | 540 |
| Oui | multiples | oui | 6 639 |
| Uniquement | multiples | non | 7 068 |

Deux réglages peuvent jouer exactement la même chose. C'est le cas de « Oui » et « Uniquement » quand le reste ne suffit pas pour une grille simple, soit 429 réglages à 330 €. C'est aussi le cas, sous 100 €, de réglages « Non » que le complément amène au même nombre de grilles : à 10 €, 153 n'en font que 114. Un réglage est donc identifié par ce qu'il joue : options, forme des grilles, nombre de grilles de cette forme et de grilles simples à chaque tirage de l'essai, modèle et paramètres. Cette identité sert aux graines, aux résultats enregistrés, à la couverture et, pour un seul tirage, aux prédictions. Elle change avec la mise dès que le complément change. Pour suivre un réglage d'une mise à l'autre, l'écran Comparer part donc des valeurs choisies : à chaque mise, il calcule ce qu'elles font jouer et prend, parmi les résultats affichés, celui de même identité, même si ces valeurs n'étaient pas cochées dans son test. Un résultat qui réunit plusieurs choix donne une évolution par choix, et répond aux filtres et à la couverture de chacun. Avec le complément, aucun réglage ne s'écarte de plus de 5 % d'une mise de 330 €. Sans lui, c'est le cas de 4 830 réglages « Uniquement » : ils portent la mention « mise différente », et leur note se rapporte au repère à leur mise réelle.

Un réglage qui demanderait plus de tirages que l'historique n'en compte est injouable. À grosse mise, il faut donc jouer plusieurs grilles par tirage.

*Écartés :* toujours compléter, car on ne verrait plus ce que vaut une grille multiple seule. Ne jamais compléter, car l'appli ne dirait pas quoi faire d'une mise donnée. Des points de départ tirés au hasard, car les tirages ne seraient joués le même nombre de fois qu'en moyenne. Un arrondi au plus proche, qui ferait dépasser la mise choisie.

### 5. Deux chemins de calcul, un seul résultat

- **Issues tirées selon leur loi.** Si le modèle fournit `ticket_law`, le moteur tire directement l'issue de chaque grille (nombre de bons numéros, Chance) au lieu de générer la grille. Le retour par euro joué est calculé exactement, par somme des probabilités et des gains.
- **Grilles réelles.** Sinon, le moteur demande les grilles au modèle et appelle `payout`.

Le modèle aléatoire suit le premier chemin. Un test l'oblige aussi à suivre le second, et vérifie que les deux concordent.

Les deux tirages du Loto ne sont pas indépendants pour une même grille : la loi des issues est calculée conjointement, selon le nombre de numéros communs aux deux tirages du jour.

### 6. Numéro7 et codes

- **Numéro7** : le numéro est attribué au hasard, donc la table du règlement suffit. Elle est enregistrée avec sa source et contrôlée par son retour théorique.
- **Codes Loto** : le nombre de combinaisons en jeu est estimé par le total des gagnants des rangs 6, 8 et 9, divisé par la probabilité de ces rangs. La chance de gagner un code est le nombre de codes gagnants divisé par cette estimation. Cela représente environ 0,05 € par grille.

### 7. Marges d'erreur

La marge répond à la question : de combien ce résultat aurait-il varié si d'autres numéros étaient sortis ?

1. Le jeu refait des historiques fictifs : numéros tirés au hasard selon sa loi, gains repris de tirages réels. Il y en a toujours 60, communs à tous les réglages.
2. Le réglage est rejoué sur chacun avec 2 passages. Le modèle y voit les tirages fictifs antérieurs, comme il verrait les vrais.
3. La demi-largeur est le plus grand des deux écarts entre la moyenne de ces résultats et leurs quantiles à 2,5 % et 97,5 %. Elle s'applique de part et d'autre du résultat observé, borné aux valeurs possibles.

Essai de faisabilité avec 60 historiques refaits de 1 119 tirages, pour l'indicateur « finir gagnant », dont l'intervalle devrait contenir la vraie valeur dans 95 % des cas :

| Réglage | Essais de 10 tirages | Essais de 110 tirages |
|---------|---------------------:|----------------------:|
| Grille toujours identique | 93 % | 96 % |
| Numéros limités à une plage | 90 % | 94 % |

**Indicateurs calculés exactement.** Quand la loi des grilles est connue, le retour et le gros gain se calculent sans simulation, sur le vrai historique comme sur les historiques refaits. Pour le gros gain, le jeu donne la probabilité `p` qu'une grille atteigne le seuil à un tirage. Un essai l'atteint avec la probabilité `1 − ∏(1 − p)` sur toutes ses grilles, tous ses codes, tous ses jeux Numéro7 et tous ses tirages. C'est ce qui a fait choisir un seuil par grille, et non par tirage. Mesuré sur le vrai historique, au seuil de 1 000 € : à 10 €, le gros gain vaut 0,0032 % sans les codes et environ 0,004 % avec. Sa marge est de 4 % de sa valeur, sans les codes. Une simulation de 100 passages donnait une marge de plus de 8 fois la valeur. Le calcul prend 0,1 seconde pour les 60 historiques.

**Indicateurs simulés.** Les historiques refaits n'utilisent que 2 passages, et leur dispersion contient donc un hasard d'essais qui n'est pas celui du test. La demi-largeur est corrigée en la multipliant par `√((max(0, s² − e²/p) + e²/P) / s²)`, où `s` est l'écart type entre les historiques refaits, `e` l'écart type entre les passages d'un même historique, `p` et `P` les nombres de passages des historiques refaits et du test. `e` est donc connu même quand le test n'a qu'un passage. Si `s` est nul, le facteur vaut 1 : tous les historiques donnent la même valeur, comme une médiane nulle sur 3 tirages. Pour un indicateur exact, `e` est nul et la marge ne dépend pas du nombre de passages.

Essai avec des essais de 10 tirages :

| Réglage | Marge à 1 passage | Marge à 40 passages | Fiabilité |
|---------|------------------:|--------------------:|----------:|
| Grilles aléatoires | 0,024 | 0,006 | 93 et 97 % |
| Numéros limités à une plage | 0,026 | 0,014 | 94 et 94 % |

Sans cette correction, la marge ne diminuait pas quand on multipliait les essais, et elle était trop étroite avec un seul passage (83 et 87 %).

**Modèles sans loi connue.** Leur gros gain est simulé, et les historiques refaits peuvent n'en contenir aucun. Sa demi-largeur vaut donc au moins `(2√(k + 1) + 1) / E`, où `k` est le nombre d'essais qui réussissent sur `E` : 3 essais quand aucun ne réussit.

**Grilles trop peu variées.** Une grille toujours identique ne donne que 1 119 couples grille-tirage, alors qu'il en faut environ 600 000 pour espérer 5 gains de 1 000 €. Son retour et son gros gain dépendent alors d'un coup de chance que l'historique ne permet pas de mesurer, d'où la mention « marge non fiable ». Quand la loi est connue, le nombre de couples possibles est le nombre de tirages divisé par la probabilité de la grille la plus jouée. Sinon, on estime le nombre de couples différents joués : s'ils sont presque tous différents, ce sont les essais qui manquent, et l'appli le dit. Les gains des codes et de Numéro7 ne comptent pas, car ils ne dépendent pas des grilles.

**Modèles lents.** Les marges demandent 120 passages, bien plus qu'un test court. Elles sont donc calculées après les passages du test, et leur absence ne bloque rien : le réglage est consultable aussitôt, avec la mention « marge en attente » et sans rang. L'utilisateur peut s'en contenter, ou laisser le calcul se poursuivre. La durée estimée distingue les deux étapes.

*Écartés :* un intervalle binomial simple, qui ignore le hasard de l'historique. Le rééchantillonnage par blocs des tirages réels : au même essai, il ne contenait la vraie valeur que dans 14 % des cas pour une grille fixe sur 110 tirages, car il ne peut pas imaginer les gros gains absents de l'historique.

### 8. Note, rangs et réglages battus

La formule et les poids sont dans `settings-ranking`. Les notes sont calculées à l'affichage à partir des indicateurs enregistrés : changer d'objectif ne relance rien. Les résultats des quatre indicateurs sur chaque historique refait sont enregistrés ensemble : la marge de la note se calcule en notant chaque passage de ces historiques avec les poids choisis, ce qui conserve leurs variations communes. La correction du point 7 pour les indicateurs simulés s'applique ensuite à ces notes. La marge de la note vaut au moins le poids du gros gain multiplié par la hausse de sa note partielle quand il augmente de sa marge, pour qu'un gros gain jamais observé ne passe pas pour une certitude. Le repère y reste fixe.

La marge combinée de deux réglages dépend de leur modèle :

- **Même modèle et mêmes paramètres du modèle** : racine de la somme des carrés de leurs marges. Les gains des tirages les font varier dans le même sens, cette formule est donc prudente.
- **Sinon** : somme des deux marges. Deux plages de numéros peuvent varier en sens contraire, car un tirage riche en petits numéros aide l'une et dessert l'autre. Mesuré sur 400 historiques refaits, entre 1 à 31 et 32 à 49 : corrélation de −0,47 pour le retour hors 5 bons numéros et de −0,86 pour la part de grilles gagnantes. La racine des carrés serait alors 17 % trop étroite pour ce retour, la somme reste suffisante dans tous les cas.

Ces formules peuvent déclarer ex æquo deux réglages qu'une comparaison directe départagerait. Elles permettent en revanche de reclasser tous les réglages aussitôt qu'un poids change : une fois les notes triées, seules les paires de notes proches sont comparées une à une. Mesuré sur 34 020 réglages fictifs : 0,6 seconde sur un cœur.

**Loterie étalon.** Le repère est un ticket fictif à 2 €, dont les lots sont fixés dans `settings-ranking`. Il ne dépend d'aucun jeu ni d'aucun historique : les notes de deux jeux ont donc la même échelle, et un nouveau tirage ne déplace pas le repère. Pour une mise réelle, l'étalon joue autant de tickets que possible, et au moins 4, sinon plus d'un essai sur deux ne gagnerait rien et la médiane serait nulle.

Ses tickets sont indépendants. Ses quatre indicateurs se calculent donc exactement, en ajoutant les tickets un par un à la répartition des gains, sans simulation. Mesuré : 1,3 seconde pour toutes les mises de 8 à 10 000 €. Rien n'est à enregistrer, et sa table ne change qu'avec le numéro de version du moteur.

Ses lots sont inventés, mais choisis pour qu'une grille simple de Loto reste proche de 50. Vérifié sur l'historique réel, hors codes, à neuf mises de 10 à 10 000 € et pour les trois objectifs : la note va de 47 à 57.

La forme `v / (v + repère)` a été retenue parce qu'elle reste sous 100, ne dépend pas des réglages comparés et donne 50 au repère.

*Écartés :* une note relative au meilleur réglage affiché, qui changerait à chaque ajout. Un indice à base 100 sans plafond, refusé par le propriétaire du projet. Une grille simple de Loto comme repère, qui obligeait à avoir l'historique du Loto pour noter un autre jeu et à refaire le repère à chaque tirage. Un jeu équitable, qui rend toute la mise en moyenne : une grille simple y aurait environ 35 pour le retour et moins de 1 pour le gros gain, ce qui écraserait les écarts.

### 9. Tâches de fond

Un superviseur unique, dans le processus de l'appli, distribue des unités de travail à des processus qu'il crée et surveille lui-même avec `multiprocessing` (démarrage `spawn`, identique sur les trois systèmes).

**Grains.** Le grain est le plus petit travail indivisible, avec sa propre graine. Il ne dépend jamais de la vitesse de la machine, sinon les résultats en dépendraient :

- un essai, si le modèle fournit ses grilles ;
- pour le contrôle du modèle, un des 10 tirages comparés, soit 3 appels, 6 avec une loi, ou un des 50 tirages dont on vérifie la loi ;
- un passage, si le modèle déclare la loi de ses grilles. Cette loi est demandée au modèle une seule fois par forme de grille si elle ne dépend pas de l'historique, comme pour le modèle aléatoire, et une fois par tirage sinon. Une loi déclarée indépendante de l'historique est demandée avec un historique vide : le modèle ne peut donc pas s'en servir sans le dire. Le passage lui-même est alors un calcul du moteur, en quelques millisecondes.

**Unités.** Une unité est une suite de grains d'une même nature, dont la taille vise 2 secondes. Il y a six natures :

| Nature | Repérée par | Résultat conservé |
|--------|-------------|-------------------|
| Contrôle du modèle | jeu, modèle et ses paramètres, forme de grille, grains | grilles et loi identiques ou non, puis grilles obtenues pour vérifier la loi, au plus 1 000 |
| Loi des grilles | jeu, modèle et ses paramètres, forme de grille, et si elle en dépend : historique et tirage | la loi déclarée par le modèle |
| Test | test, réglage, mise, grains | les répartitions décrites ci-dessous |
| Historique refait | test, réglage, mise, numéro de l'historique, passage, grains | les mêmes répartitions, réduites à la valeur de chaque indicateur une fois le passage complet |
| Prédiction | réglage, complément par tirage, date du tirage, version de l'historique | les grilles à jouer |
| Chance sur N tirages | réglage, complément par tirage, N, version de l'historique, numéro de l'historique refait s'il y en a un, grains | les mêmes répartitions que pour un test |

Chaque clé comprend aussi une **version de calcul**, faite de trois numéros : moteur, jeu et modèle. Chacun augmente quand une correction change les résultats, et celui du jeu aussi quand la liste de ses indicateurs change. Corriger un modèle ne périme que ses réglages, corriger le moteur ou le jeu périme tout. Pour réunir deux tests, seuls les numéros du moteur et du jeu doivent être identiques. Un réglage calculé avec une ancienne version de son modèle y figure « à actualiser », sans rang.

Les répartitions s'additionnent sans perte, ce qui permet de reprendre n'importe quel calcul interrompu :

- le nombre d'essais par tranche de gain de 0,1 % de la mise réelle, jusqu'à 300 %, plus une tranche pour le reste, pour la médiane ;
- le nombre d'essais dont les gains dépassent leur coût réel, pour « finir gagnant » ;
- le nombre d'essais où une grille, un code ou un jeu Numéro7 atteint le seuil à lui seul, pour le gros gain des modèles sans loi connue ;
- les totaux des gains et des mises, séparés entre les grilles, Numéro7 et les codes, car le retour affiché à côté des prédictions vérifiées ne porte que sur les grilles (décision 14) ;
- pour les modèles sans loi connue, une estimation du nombre de couples grille-tirage différents (HyperLogLog, 4 Ko, erreur d'environ 2 %), qui se réunit elle aussi sans perte. Un simple compteur ne suffirait pas : une grille toujours identique, jouée 20 fois à chaque tirage, y compterait 22 380 couples au lieu de 1 119 ;
- ce que le jeu déclare pour ses indicateurs propres, sous une forme qui s'additionne aussi.

Les tranches sont enregistrées dans un seul bloc compressé par unité, puis par réglage une fois les unités réunies : quelques kilooctets, là où le détail des montants donnerait des milliers de lignes par réglage. La médiane est ainsi connue à 0,1 % de la mise près, de la même façon pour tous les réglages.

Les deux compteurs sont nécessaires : le gain total d'un essai ne dit ni s'il vient d'une seule grille, ni ce que l'essai a coûté quand le prix a changé.

**Ordre.** Le contrôle des modèles encore jamais contrôlés, puis les passages de tous les réglages, puis leurs marges. Un réglage est « calculé » après ses passages, et « terminé » après ses marges.

Chaque unité est écrite dans SQLite avec la liste exacte de ses grains, dans la même transaction que son résultat. Un processus transmet chaque grain dès qu'il est fini : si le processus est tué, le superviseur enregistre les grains déjà reçus.

- **Pause et arrêt** : plus aucune unité n'est distribuée, et celles en cours s'arrêtent après leur grain. Les grains faits sont enregistrés comme une unité plus courte. Un processus encore occupé après 3 secondes est tué et remplacé, pour tenir les 5 secondes de la spec. Seul son grain en cours est perdu, et les autres processus ne sont pas touchés.
- **Modèle bloqué** : un appel au modèle qui dépasse 5 minutes fait tuer son processus et marque « en échec » tous les réglages qui dépendent de cet appel : un seul pour une grille, tous ceux qui partagent la loi pour une loi. Rien n'est relancé, et après 3 blocages d'un même modèle dans un test, ses réglages restants échouent sans être essayés. Si l'échec survient pendant les marges, les résultats déjà calculés sont gardés. La limite porte sur un appel, donc sur un seul tirage, et non sur l'essai, qui s'allonge avec la mise.
- **Reprise** : les grains absents de la base sont calculés, et eux seuls, sur la version de l'historique du test. Si la version de calcul a changé pour un de ses réglages, le test n'est pas repris, car ses résultats mélangeraient deux calculs : l'appli propose un nouveau test identique.
- **File** : un test en pause garde sa place et retient les suivants, un test arrêté la libère. C'est la seule différence entre les deux, puisqu'un test arrêté peut aussi être repris. Après un redémarrage, la file attend une action de l'utilisateur.
- **Nombre de cœurs** : choisi par une option de la commande de lancement, en attendant une section Paramètres.
- **Graines** : `numpy.random.SeedSequence` dérive une graine par nature de calcul, réglage, mise ou nombre N de tirages, numéro de l'historique refait s'il y en a un, passage et essai, à partir de la **graine enregistrée avec le test**, jamais de son identifiant : un test rejoué donne ainsi les mêmes résultats. Les historiques refaits partent d'une graine tirée de la version de l'historique, pour être communs à tous les tests. Le résultat ne dépend ni de l'ordre ni du nombre de cœurs.

*Écartés :* `ProcessPoolExecutor`, car l'arrêt d'un seul processus rend tout le groupe inutilisable. Des fils d'exécution, limités pour un modèle écrit en Python pur. Une file externe comme Celery ou Redis, trop lourde à installer pour une appli locale.

### 10. Stockage

Une base SQLite en mode WAL et un dossier de fichiers officiels, rangés par empreinte SHA-256. L'emplacement suit les usages du système (`platformdirs`) et peut être changé par la variable `DONTSTOP_DATA_DIR`.

Tables : `history_versions`, `draws`, `tests`, `settings`, `work_units`, `results`, `baselines`, `timings`, `predictions`. Le schéma porte un numéro de version, avec migrations appliquées au démarrage après copie de sauvegarde.

### 11. Récupération des fichiers FDJ

La mise à jour appartient au jeu : `Loto.update_history` connaît la page, le nom du fichier et ses colonnes, et ses jeux dérivés réutilisent ce code. La FDJ publie un fichier distinct pour le Loto, le Super Loto et le Grand Loto : chaque jeu désigne le sien et se met à jour séparément.

Le moteur fournit au jeu un client réseau commun, qui gère les délais et les nouvelles tentatives. Ce client n'est créé que pour une action de l'utilisateur et n'est valable que pour elle : un jeu ne peut donc rien télécharger de lui-même. La proposition de mise à jour vient du calendrier du jeu, sans requête.

La mise à jour lit la page officielle des historiques et y cherche les liens de tous les fichiers couvrant la période retenue, au lieu de figer une adresse. Il n'y en a qu'un aujourd'hui, mais la nouvelle formule du Loto en ouvrira sans doute un autre. Les fichiers sont réunis après contrôle, et la période est vérifiée avant les colonnes : les tirages de la nouvelle formule sont donc ignorés, avec un message, tant que le jeu n'en déclare pas les règles. L'adresse connue sert de secours, puis l'import manuel. Délai maximal de 30 secondes par requête, 3 nouvelles tentatives après 1, 2 et 4 secondes. L'archive est ouverte en mémoire, avec une taille maximale de 20 Mo.

### 12. Durée estimée

Aucun calcul n'est lancé pour estimer une durée. L'estimation compte séparément :

- les appels au modèle, au temps unitaire du modèle, y compris ceux de son contrôle s'il n'a pas encore eu lieu : 30, plus 80 s'il déclare une loi, par forme de grille et jeu de paramètres ;
- les passages calculés par le moteur, au temps unitaire du moteur.

Ces temps sont ceux des tests précédents sur la machine, sinon l'ordre de grandeur `cost_hint()` déclaré par le modèle et une valeur par défaut pour le moteur, présentés comme approximatifs. L'estimation s'affine dès les premières unités d'un test lancé.

### 13. Toutes les données et couverture

Les deux vues lisent les résultats enregistrés, sans calcul. Le tableau peut dépasser le million de lignes : avec tout coché et 50 mises, un test donne environ 570 000 résultats de 10 à 500 €, 1 350 000 de 200 à 10 000 €, et 1 520 000 pour les 50 plus grosses mises. SQLite se charge donc du tri, des filtres et de la note, et le navigateur ne reçoit que les lignes proches de celles affichées. Le tri ne porte que sur les identifiants, dont l'ordre est gardé le temps de la consultation : refaire le tri à chaque page prendrait 6 secondes en fin de tableau. Mesuré sur des lignes fictives, pour trier par note : 1,6 seconde pour 712 350 lignes en mémoire, 4,0 pour 1 522 650, et 5,3 quand elles sont lues dans un fichier. Le tableau utilise AG Grid Community, dont le mode de défilement « infinite » le permet. Ses filtres gratuits conviennent aux nombres, mais le filtre par liste de valeurs appartient à l'édition payante. Les filtres des paramètres sont donc des cases à cocher de l'appli, au-dessus du tableau, qui filtrent les données avant l'affichage. La couverture compare les réglages jouables, énumérés par le jeu, aux réglages présents en base pour la mise, le nombre exact de passages, la dernière version de l'historique et la version de calcul actuelle. Ces conditions sont plus strictes que pour réunir des tests dans l'écran Comparer, qui accepte deux tests faits sur une même version plus ancienne. Un résultat obtenu sur une version plus ancienne est « à actualiser », que la nouvelle ajoute des tirages ou en corrige. « Calculer les manquants » prépare un test avec la liste exacte des réglages concernés, car ils ne forment en général pas un croisement complet de cases. L'écran Tester affiche alors cette liste en résumé au lieu des cases, et demande la même confirmation.

### 14. Prédictions

Les grilles sont produites en arrière-plan, par le même mécanisme que les tests, avec la même limite de 5 minutes par appel et la possibilité d'arrêter. Un processus leur est réservé, en plus de ceux des tests. Sans lui, la demande attendrait la fin de l'essai en cours, soit 9 minutes pour 1 090 tirages à 0,5 seconde.

Une prédiction n'est acceptée que jusqu'à l'heure limite de prise de jeu, 20 h 15 pour le Loto, à l'heure de Paris quel que soit le réglage de la machine. Le paquet `tzdata` fournit les fuseaux horaires là où le système n'en a pas, comme sous Windows.

La graine d'une prédiction dérive du réglage et de son complément, de la date du tirage, de la version de l'historique et de la version de calcul : la même demande redonne la même grille, sans doublon. Après une mise à jour, une nouvelle prédiction peut donc s'ajouter pour un tirage déjà prédit. Toutes sont gardées, mais le total n'en compte qu'une par réglage, complément compris, et par tirage, la dernière enregistrée avant l'heure limite. Si la FDJ corrige un tirage déjà vérifié, la vérification est refaite et signalée.

Un réglage est prédit avec la mise d'un de ses résultats, qui fixe son complément. Chaque tirage prédit reçoit le nombre moyen de grilles de complément par tirage de ce résultat, arrondi à l'entier inférieur : une grille ne dépend ainsi que de la date, pas du nombre de tirages demandés. Le complément fait partie du réglage prédit, et compte dans le coût, le retour et la chance affichés.

La chance de finir gagnant sur `N` tirages vient du même moteur, à qui l'on demande directement des essais de `N` tirages au lieu de passer par une mise. Les bornes de mise ne s'appliquent donc pas. Le calcul utilise 100 passages et une graine tirée du réglage et de son complément, de N, de la version de l'historique et de la version de calcul. Il s'affiche avec sa marge. Le retour attendu est exact si la loi des grilles est connue, sinon il vient des mêmes essais. Le calcul n'est lancé d'office que s'il est estimé à moins de 10 secondes, ce qui est le cas du modèle aléatoire. Il se fait alors hors de la file, dans le processus réservé aux prédictions, après les grilles. Sinon, l'utilisateur décide, et le calcul passe par la file d'attente comme un autre test. En attendant, l'écran reprend le retour du résultat testé, signalé comme une estimation : l'arrondi du complément change un peu la part des grilles simples.

Avant le tirage, le coût, le retour attendu et la chance de finir gagnant portent sur le réglage entier, Numéro7 et codes compris. Après, le gain vérifié ne porte que sur les numéros prédits. Il exclut Numéro7, mise comprise, et les codes, puisqu'aucune vraie grille n'a été jouée. Le retour attendu affiché à côté est calculé sur la même base.

### 15. Tests

- Moteur : tests unitaires avec données fictives nommées comme telles.
- Justesse : comparaison à des valeurs énumérées par un code indépendant du moteur.
- Données réelles : tests marqués `history`, lancés seulement si l'historique est présent. Les fichiers de la FDJ ne sont pas commités.
- Interface : tests de bout en bout dans un navigateur sur les parcours principaux.

## Risks / Trade-offs

- [Trois nouveaux tirages par semaine rendent les résultats « à actualiser » en permanence] → les résultats restent consultables, un tirage de plus sur 1 119 les change peu, et l'utilisateur choisit quand recalculer.
- [La FDJ change la page, l'adresse ou le format] → contrôle strict du fichier, message précis et import manuel. L'historique déjà présent reste utilisable.
- [Avec une fourchette de mises, le nombre de résultats se multiplie vite] → nombre de résultats et durée affichés en continu, calcul des seuls manquants.
- [Un modèle qui joue peu de grilles différentes dépend de gros gains trop rares pour être mesurés] → « marge non fiable » et pas de rang. Pour le retour, le modèle aléatoire n'est pas concerné : même limité à 18 numéros, il répartit ses choix sur 85 680 grilles, soit 95,9 millions de couples.
- [La méthode des marges n'a été essayée que sur un indicateur et des gains fictifs] → contrôle sur les quatre indicateurs dès le groupe 5, avant de bâtir le classement. Sous 90 %, la méthode est revue avec le propriétaire avant de continuer.
- [Refaire des historiques multiplie le temps de calcul, surtout pour les modèles lents] → 60 historiques seulement, résultats consultables avant leurs marges, durée des deux étapes estimée, pause et reprise.
- [Les gains repris au hasard perdent le lien entre numéros populaires et petits gains] → effet limité à la marge, le résultat affiché vient toujours du vrai historique.
- [Les prix ou les gains fixes ont changé depuis 2019] → règles datées dans le contrat. Les gains du Loto viennent de l'historique, seuls les prix et la table de Numéro7 sont supposés constants. À vérifier sur les anciens règlements à la tâche 2.3.
- [L'estimation des codes est biaisée par les numéros populaires] → la part des codes est petite et signalée comme estimée.
- [Un réglage paraît bon parce qu'on en compare des milliers] → marges, rangs ex æquo et vérification des prédictions sur les tirages futurs. Le guide du jalon 4 l'expliquera.
- [Un modèle lent rend les tests interminables] → durée estimée avant lancement sans calcul, pause et reprise.

## Migration Plan

Aucune donnée existante à migrer. Le retour en arrière consiste à revenir au commit de fusion précédent. Le dossier de données local n'est jamais supprimé par l'appli.
