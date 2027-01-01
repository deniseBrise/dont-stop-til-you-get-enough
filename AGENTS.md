# Guide pour les contributeurs et les agents

## Avant de commencer

1. Lire `docs/cadrage.md` : but, principes et vocabulaire.
2. Lire `docs/feuille-de-route.md` : le jalon en cours.
3. Lancer `mise exec -- openspec list`, puis lire le changement concerné.

`openspec/specs/` décrit ce que l'appli fait déjà. `openspec/changes/` décrit ce
qui est prévu. Une évolution du comportement passe d'abord par un changement
OpenSpec accepté.

## Règles

- **Langues.** Code, commentaires, noms de fichiers de code et messages de commit
  en anglais. Documentation, specs et interface en français.
- **Tests d'abord.** Un comportement nouveau ou corrigé arrive avec son test.
- **Données inventées.** Toute donnée fictive dans un test est nommée comme telle
  (`fixture`, `fake`). Les fichiers de la FDJ ne sont pas commités.
- **Chiffres.** Tout résultat affiché vient d'un calcul vérifiable. Une estimation
  est signalée comme telle.
- **Dépendances.** Libres uniquement, et ajoutées avec `uv add`.
- **Commits.** Format `feat:`, `fix:`, `docs:`, `test:`, `chore:`.

## Avant une fusion

Lancer la skill `until-review` (`.claude/skills/until-review`) : elle enchaîne les
revues de code jusqu'à ce qu'une passe ne demande plus de correction.

## Outils

L'installation est décrite dans le `README.md`. Pour contrôler les specs :

```sh
mise exec -- openspec validate --all --strict
```

Les skills OpenSpec du dépôt écrivent `openspec …`. Si la commande est introuvable,
le projet utilise bien OpenSpec : lancer `mise exec -- openspec …`, ou activer mise
dans le terminal.
