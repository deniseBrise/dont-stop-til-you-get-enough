# Cadrage du projet

Ce document fixe le but, les principes et le périmètre. Le comportement détaillé
est décrit dans `openspec/`. En cas de désaccord entre les deux, le cadrage
l'emporte et la spec est corrigée. Il ne change qu'avec l'accord du propriétaire
du projet.

## 1. But

Pour un jeu de hasard donné :

1. mettre en évidence les réglages (options, modèle de prédiction, paramètres)
   qui donnent les meilleurs résultats ;
2. prédire les N prochains tirages, postérieurs à l'historique, avec ces mêmes
   réglages.

Le projet est né d'une curiosité : certains réglages sont-ils rentables, ou
peut-on prouver le contraire ? Les deux réponses sont de bons résultats. L'appli
mesure le hasard, elle ne prétend pas le vaincre.

## 2. Public

Des curieux qui installent l'appli eux-mêmes et l'utilisent en local. Elle doit
être simple à prendre en main, fiable, robuste et facile à étendre.

## 3. Principes

Ces principes ont été décidés par le propriétaire du projet.

| N° | Principe |
|----|----------|
| P1 | **Toutes les options d'un jeu se testent de la même façon** : même mise, même nombre d'essais, mêmes tirages, mêmes indicateurs. Aucune n'est écartée d'avance parce qu'elle semble peu rentable. |
| P2 | **Tout l'historique sert**, et chaque tirage est joué le même nombre de fois. L'historique n'est pas coupé en deux. |
| P3 | **Plusieurs indicateurs**, choisis avant les calculs, jamais le seul retour par euro joué. |
| P4 | Certains indicateurs sont **communs à tous les jeux** et servent à les comparer. D'autres peuvent être propres à un jeu. |
| P5 | **La mise est un paramètre**, avec une valeur ou une fourchette. Les réglages se comparent à mise égale. Celui qui ne peut pas jouer toute la mise demandée est quand même classé, car sa note tient compte de la somme vraiment jouée, toujours affichée. |
| P6 | **La note est toujours sur 100** et prend en compte tous les indicateurs calculés. |
| P7 | **Rien ne se calcule ni ne se télécharge sans l'accord de l'utilisateur**, y compris au lancement. La mise à jour d'un historique est proposée, jeu par jeu. |
| P8 | L'appli est dimensionnée dès le départ pour **beaucoup de données** et des **modèles lents**. |
| P9 | Ajouter un jeu ou un modèle revient à **déposer un fichier**, sans toucher au reste. |

Deux garde-fous complètent ces principes :

- **Pas de triche avec le futur.** Pour jouer un tirage, un modèle ne voit que
  les tirages antérieurs.
- **Un résultat est toujours donné avec sa marge d'erreur**, ou avec une mention
  qui dit pourquoi elle manque. Sans marge, il n'est pas classé. Multiplier les
  essais efface la chance du modèle, pas celle de l'historique.

## 4. Vocabulaire

| Terme | Sens |
|-------|------|
| Jeu | Un jeu de hasard avec ses règles, ses prix, ses gains et ses données. |
| Tirage | Les numéros tirés au sort pour un jeu à une date, avec les gains payés ce jour-là. Au Loto, le 2nd tirage du même soir en fait partie. Les tirages connus forment l'historique du jeu. |
| Option | Un choix proposé par le jeu (2nd tirage, Étoile+, Numéro7…). |
| Paramètre du modèle | Un choix qui règle le modèle, sans existence sur le bulletin (plage des numéros tirés…). |
| Réglage | Une combinaison complète : options et paramètres du jeu, modèle et paramètres du modèle. |
| Mise | La somme jouée pendant un essai. |
| Grille multiple | Une grille qui réunit plusieurs grilles simples, dont la plupart des numéros sont en commun. Elle se joue, et gagne, comme une seule grille. |
| Complément | Les grilles simples ajoutées à un réglage de grilles simples, avec l'argent qui reste sur la mise. |
| Essai | Une suite de tirages consécutifs joués avec un réglage. Leur nombre dépend de la mise et du prix le plus élevé de l'historique : la mise n'est jamais dépassée. |
| Version d'un modèle | Son numéro et l'empreinte de son fichier. Un modèle modifié compte comme un nouveau modèle : les résultats de l'ancienne version restent valables. |
| Passage | Une série d'essais où chaque tirage de l'historique sert une fois de point de départ. C'est comme un joueur, avec sa graine, gardée pour tous les tests, les mises à jour et les prédictions. |
| Graine | Le nombre qui fixe les tirages au sort d'un passage : la même graine redonne toujours les mêmes grilles. |
| Test | Le calcul d'un ou plusieurs réglages avec les mêmes mises et le même nombre de passages. |
| Repère | Une loterie étalon : un ticket fictif aux règles figées, le même pour tous les jeux. |
| À actualiser | Se dit d'un résultat qui n'utilise pas la dernière version de l'historique, du moteur de calcul ou du jeu. |
| Gros lot | Un gain d'au moins 1 000 000 € avec une seule combinaison simple ou un seul code. Au Loto, c'est presque toujours le premier rang du tirage principal. |

## 5. Indicateurs et note

Cinq indicateurs sont communs à tous les jeux :

| Indicateur | Question à laquelle il répond |
|------------|-------------------------------|
| Retour par euro joué | Combien d'euros reviennent en moyenne pour 1 € joué ? |
| Finir gagnant | Quelle part des essais rapporte plus que la mise ? |
| Gros gain | Quelle part des essais touche au moins 1 000 € en un seul gain : celui d'une grille, d'un code ou d'un jeu Numéro7 ? |
| Part récupérée (médiane) | Quelle part de sa mise récupère un joueur « du milieu » ? |
| Gros lot | Quelle chance a un essai de toucher au moins 1 000 000 € avec une seule combinaison ou un seul code ? |

Les quatre premiers se mesurent sur l'historique. Le gros lot est trop rare pour
être mesuré : sa chance se calcule d'après les règles du jeu. Elle dépend du nombre
de combinaisons différentes et de codes joués, jamais des numéros choisis.

**Note.** Chaque indicateur donne une note partielle
`100 × valeur / (valeur + repère)`. La note est la moyenne pondérée des notes
partielles. Un résultat égal au repère vaut 50, et rien ne peut dépasser 100.

**Objectifs.** Un objectif est un jeu de poids, modifiable. Aucun poids n'est nul.

| Objectif | Retour | Part récupérée | Finir gagnant | Gros gain | Gros lot |
|----------|-------:|---------------:|--------------:|----------:|---------:|
| Perdre le moins possible | 50 % | 30 % | 10 % | 5 % | 5 % |
| Finir gagnant | 20 % | 10 % | 60 % | 5 % | 5 % |
| Viser un gros gain | 15 % | 10 % | 10 % | 60 % | 5 % |
| Viser le gros lot | 15 % | 10 % | 10 % | 5 % | 60 % |

**Entre deux jeux**, seuls les indicateurs communs comptent. Le premier rang de gain
est retiré des quatre indicateurs mesurés, pour tous, repère compris : l'historique
d'Euromillions ne donne pas son montant quand personne ne le gagne. La chance de
gros lot reste, car elle ne demande pas ce montant.

## 6. Périmètre

### Jeux du MVP

| Jeu | Grille simple | Tirages | Historique retenu | Options |
|-----|--------------:|---------|-------------------|---------|
| Loto | 2,20 € | lundi, mercredi, samedi | depuis novembre 2019, 1 119 tirages | 2nd tirage, Numéro7, grilles multiples |
| Super Loto | 3,00 € | dates annoncées | depuis juillet 2019, 35 tirages | Numéro7, grilles multiples |
| Grand Loto | 5,00 € | un ou deux par an | depuis décembre 2019, 9 tirages | Numéro7, grilles multiples |
| Euromillions | 2,50 € | mardi, vendredi | depuis février 2020, 721 tirages | Étoile+, grilles multiples |

Super Loto et Grand Loto sont des **jeux séparés** du Loto, dont ils dérivent. Ils
partagent les mêmes numéros, mais ont leur prix, leur calendrier, leur historique
et leurs règles de gros lot, et n'ont pas de 2nd tirage.

### Modèles du MVP

- Le modèle **aléatoire**. Son résultat théorique se calcule exactement, ce qui
  permet de prouver que le moteur est juste.
- Le modèle à **grille fixe**, qui joue à chaque tirage les grilles saisies par
  l'utilisateur, autant qu'il en faut pour le test.

Chaque modèle peut ranger ce qu'il veut en base, rattaché à un test, un passage ou
un tirage, sans jamais pouvoir y lire l'avenir.

### Hors MVP

- Autres modèles : fréquences des numéros, etc.
- Choix du passage qui fait les prédictions.
- Suppression d'un test et de ses résultats.
- Jeux à données générées, comme le video poker. Le contrat d'un jeu les prévoit
  dès le départ.
- Anglais. Les textes sont regroupés pour faciliter la traduction.
- Carte de chaleur en 3D des résultats selon plusieurs paramètres.
- Section Paramètres de l'appli.
- Site public hébergé, comptes, partage en ligne.
- Achat de grilles ou connexion à un compte FDJ.
- « Jeu en groupe » et « Packs MultiChances » : ce sont des façons de partager
  des combinaisons déjà couvertes par les grilles multiples.

## 7. Choix techniques

- **Python 3.13**, géré par mise et uv.
- **Dash** pour l'interface, **NumPy** pour les calculs, **SQLite** pour le
  stockage local.
- Uniquement des composants libres. Licence du projet : MIT.
- Les logos des jeux sont ceux de la FDJ. Ce sont des marques protégées : l'appli les
  télécharge avec l'historique, et le dépôt public ne les contient pas.

## 8. Faits vérifiés

Vérifiés le 30 décembre 2026 sur les fichiers et règlements officiels.

- Les historiques sont publiés par la FDJ avec les gains réels par rang :
  [Loto, Super Loto, Grand Loto](https://www.fdj.fr/jeux-de-tirage/loto/historique),
  [Euromillions](https://www.fdj.fr/jeux-de-tirage/euromillions-my-million/historique).
- Prix, grilles multiples et rangs du Loto :
  [règlement homologué, décision ANJ 2026-PR-023](https://www.anj.fr/sites/default/files/2026-02/D%C3%A9cision%20n%C2%B0%202026-PR-023_HOM%20R%C3%A8glement_Loto2dTirage_PDV-Ligne.pdf).
- Gains et probabilités de Numéro7, nouveau nom de Joker+ depuis le 30 mars 2026 :
  [règlement homologué, décision ANJ 2026-PR-021](https://www.anj.fr/sites/default/files/2026-02/D%C3%A9cision%20n%C2%B0%202026-PR-021_HOM%20R%C3%A8glement_Num%C3%A9ro7_PDV-Ligne.pdf).
- Le numéro de Numéro7 est attribué par la FDJ : on peut évaluer cette option,
  pas prédire son numéro.
- Étoile+ paie pour une étoile seule, mais pas pour 1 numéro et 1 étoile.
- Quand personne ne gagne le gros lot du Grand Loto, il est réparti entre les
  autres rangs. D'après nos estimations, il a reversé un peu plus que les mises sur
  9 tirages. Cet échantillon est trop petit pour conclure.

## 9. Limites connues

- **Codes Loto et My Million.** Le nombre de codes en jeu n'est pas publié. Il est
  estimé à partir du nombre de gagnants, et l'appli le signale.
- **Règles futures.** Une nouvelle formule du Loto est annoncée pour le
  4 octobre 2027. Les prix et les gains doivent donc être datés.
- **Passé et futur.** Un bon résultat passé ne garantit rien : les tirages sont
  indépendants.
