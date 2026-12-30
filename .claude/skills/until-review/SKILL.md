---
name: until-review
description: À utiliser quand l'utilisateur tape /until-review, demande de relire un travail jusqu'à ce qu'il n'y ait plus rien à corriger, ou veut vérifier une branche avant de la fusionner.
argument-hint: "[cible de la revue, par défaut ce que la branche ajoute à master]"
---

# Revue jusqu'à épuisement

Enchaîner des passes de revue de code. **La boucle s'arrête quand une passe ne
donne lieu à aucun commit**, et pas avant.

## Préparer

1. Travailler sur une branche, jamais directement sur `master`, avec un dépôt
   sans modification en attente. Lancer `git fetch origin master`.
2. Fixer la cible : l'argument reçu, sinon `origin/master...HEAD`. Si elle est
   vide, le dire et s'arrêter.
3. Garder le même point de départ pour toutes les passes, et toujours aller
   jusqu'à `HEAD`. Si l'argument désigne un commit ou une plage déjà terminée,
   l'étendre à `HEAD` dès la deuxième passe, pour relire aussi les corrections.

## Une passe

1. **Relire.** Appeler la skill `code-review` sur la cible entière, pas seulement
   sur les dernières corrections : une correction peut casser autre chose.
2. **Trier.** Vérifier chaque point dans le dépôt, par une lecture ou un calcul,
   avant de le croire. Le classer :

   | Classement | Quand | Suite |
   |------------|-------|-------|
   | Pertinent | Il mène à un résultat faux, un blocage, une contradiction ou une mauvaise compréhension | Corriger |
   | Rejeté | Il est faux, déjà traité, ou n'apporte rien de concret | Noter la raison |
   | À trancher | Il contredit `docs/cadrage.md` ou un choix de l'utilisateur | Ne pas corriger, le garder pour le bilan |

3. **Corriger** les points pertinents, même mineurs, puis relire les passages
   touchés et ceux qui en dépendent.
4. **Contrôler.** `mise exec -- openspec validate --all --strict`, ainsi que les
   tests et le lint du projet s'ils existent. Tout doit passer.
5. **Commiter** les corrections de la passe en un seul commit, et pousser la
   branche.
6. **Décider.** Un commit a été fait : recommencer une passe. Aucun commit : la
   boucle est terminée.

Un point rejeté ou à trancher qui revient ne compte pas dans les passes
suivantes, sauf argument nouveau.

## S'arrêter plus tôt

S'arrêter et demander à l'utilisateur dans deux cas :

- un point demande de défaire la correction d'une passe précédente ;
- la dixième passe donne encore lieu à un commit.

## Bilan

Donner le nombre de passes et, pour chacune, le nombre de points remontés,
corrigés et rejetés. Lister ensuite les points à trancher et les rejets qui
méritent d'être connus.

Fusionner dans `master` seulement si l'utilisateur l'a demandé.
