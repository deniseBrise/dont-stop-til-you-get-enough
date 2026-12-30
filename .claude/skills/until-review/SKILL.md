---
name: until-review
description: À utiliser quand l'utilisateur tape /until-review, demande de relire un travail jusqu'à ce qu'il n'y ait plus rien à corriger, ou veut vérifier une branche avant de la fusionner.
argument-hint: "[cible, par défaut ce que la branche ajoute à master] [--max-passes N, 10 par défaut]"
---

# Revue jusqu'à épuisement

Enchaîner des passes de revue de code et corriger les problèmes **pertinents,
importants et prouvés**, eux seuls. **La boucle s'arrête quand une passe ne donne
lieu à aucun commit**, et pas avant, sauf dans les cas de « S'arrêter plus tôt ».

## Préparer

1. Travailler sur la branche à relire, jamais directement sur `master`, avec un
   dépôt sans modification en attente. Si la cible désigne une autre branche, y
   passer d'abord : les corrections vont sur la branche courante. Lancer
   `git fetch origin master`.
2. Lire les arguments, tous deux facultatifs :
   - **la cible**, sinon `origin/master...HEAD`. Si elle est vide, le dire et
     s'arrêter ;
   - **`--max-passes N`**, le nombre maximal de passes, 10 par défaut. L'accepter
     aussi en toutes lettres (« 3 passes maximum »), et ne pas le transmettre à
     `code-review`.
3. Garder le même point de départ pour toutes les passes, et toujours aller
   jusqu'à `HEAD`. Si l'argument désigne un commit ou une plage déjà terminée,
   l'étendre à `HEAD` dès la deuxième passe, pour relire aussi les corrections.

## Une passe

1. **Relire.** Appeler la skill `code-review` au niveau `high`, sauf si
   l'utilisateur en demande un autre, et avec `--include-nits`. Sans niveau, elle
   reprendrait le dernier utilisé, peut-être trop superficiel. Sans l'option, elle
   tairait un manquement aux règles du projet qu'elle juge mineur. Relire la cible
   entière, pas seulement les dernières corrections : une correction peut casser
   autre chose.
2. **Trier.** Donner à chaque point le premier classement qui convient, de haut en
   bas :

   | Classement | Quand | Suite |
   |------------|-------|-------|
   | Déjà vu | Il a été classé rejeté, non prouvé ou à trancher dans une passe précédente, et n'apporte pas d'argument nouveau | Ne pas le compter |
   | Nit | Il ne touche ni à la sécurité, ni à la confidentialité, ni à une règle d'`AGENTS.md`. De plus, la revue lui donne la gravité `nit`, ou bien il ne mène ni à un résultat faux, ni à une perte de données, ni à un blocage, ni à une contradiction | L'écarter sans l'étudier |
   | Hors sujet | Il ne concerne pas la cible, ou ne peut pas se produire dans l'usage prévu par `docs/cadrage.md` et par le jalon en cours | L'écarter |
   | Rejeté | Le dépôt montre qu'il est faux ou déjà traité | Noter la raison |
   | Non prouvé | Aucune preuve n'a été obtenue | L'écarter |
   | À trancher | Il est prouvé, mais le corriger contredirait `docs/cadrage.md` ou un choix de l'utilisateur | Ne pas corriger, le garder pour les questions |
   | Retenu | Il est pertinent, important et prouvé. Un manquement à une règle d'`AGENTS.md` est toujours important | Corriger |

   Une **preuve** s'obtient dans le dépôt, pas dans le texte de la revue. C'est :
   - une commande, un test ou un calcul exécuté, dont la sortie montre le problème ;
   - ou deux passages, cités avec leur fichier et leur ligne, qui ne peuvent pas
     être vrais ensemble ;
   - ou un passage, cité de la même façon, qui mène au problème quand on le suit à
     la lettre.

   Une explication convaincante n'est pas une preuve, ni un problème qui suppose
   une erreur de la personne qui codera.
3. **Corriger** les points retenus, puis relire les passages touchés et ceux qui en
   dépendent.
4. **Contrôler.** `mise exec -- openspec validate --all --strict`, ainsi que les
   tests et le lint du projet s'ils existent. Tout doit passer.
5. **Commiter** les corrections de la passe en un seul commit, et pousser la
   branche.
6. **Décider.** Un commit a été fait : recommencer une passe. Aucun commit : la
   boucle est terminée.

## S'arrêter plus tôt

S'arrêter et demander à l'utilisateur dans deux cas :

- un point retenu demande de défaire la correction d'une passe précédente ;
- la dernière passe autorisée donne encore lieu à un commit.

## Questions à trancher

Garder les points à trancher jusqu'à la fin de la boucle, puis les poser **en une
seule fois**. Réunir ceux qui dépendent de la même décision. Chaque question se
comprend seule, sans avoir lu la revue ni les documents, et comporte dans l'ordre :

1. **le contexte** : ce que fait l'appli à cet endroit et pourquoi la question se
   pose, en deux phrases, sans numéro de ligne ni terme non défini ;
2. **la question**, sur une seule décision ;
3. **deux à quatre réponses**, chacune avec sa conséquence concrète, si possible
   un exemple chiffré. Mettre la réponse recommandée en premier et la signaler.

Exemple :

> L'appli compte la part des essais qui touchent un « gros gain » d'au moins
> 1 000 €. Avec deux grilles qui gagnent 600 € au même tirage, faut-il compter un
> gros gain ?
>
> a. **Non, une seule grille doit atteindre 1 000 €** (recommandé) : le calcul est
>    exact, même à petite mise.
> b. **Oui, on additionne les gains du tirage** : plus proche de ce que touche le
>    joueur, mais le résultat est simulé et moins précis.

Utiliser l'outil de questions s'il existe, par groupes de 4 au plus. Sinon, une
liste numérotée à laquelle on peut répondre « 1a, 2b ». Appliquer ensuite les
réponses, les commiter et les relire dans une nouvelle passe s'il en reste une.

## Bilan

Donner le nombre de passes et, pour chacune, le nombre de points remontés,
corrigés, à trancher et écartés, par classement. Lister ensuite les rejets et les
points non prouvés qui méritent d'être connus. Ne pas détailler les nits ni les
points hors sujet. Finir par les questions encore sans réponse.

Fusionner dans `master` seulement si l'utilisateur l'a demandé, si la dernière
passe n'a donné lieu à aucun commit et si aucune question ne reste sans réponse.
Un commit fait après cette passe, même pour appliquer une réponse, doit d'abord
être relu.
