# dont-stop-til-you-get-enough

Compare les réglages d'un jeu de hasard sur ses vrais tirages, puis prédit les
prochains avec les meilleurs.

L'appli tourne sur votre ordinateur, sans compte ni envoi de données. Elle joue
des milliers d'essais sur l'historique officiel, à mise égale, et donne pour chaque
réglage ce qu'il rend en moyenne, avec sa marge d'erreur. Aucun réglage ne rend un
numéro plus probable qu'un autre, et tous perdent de l'argent en moyenne.

Le projet est en cours de reconstruction : cette version ne propose que le Loto.
L'ancienne application Vue 2 reste disponible sous le tag `vue-legacy`.

## Installation

Il faut [Git](https://git-scm.com) et [mise](https://mise.jdx.dev), qui installe
les bonnes versions de Python et de uv :

```sh
git clone https://github.com/deniseBrise/dont-stop-til-you-get-enough.git
cd dont-stop-til-you-get-enough
mise trust
mise install --locked python uv
mise exec -- uv sync --locked
```

## Utilisation

```sh
mise exec -- uv run dontstop
```

L'interface s'ouvre dans le navigateur, à une adresse qui n'est joignable que depuis
votre ordinateur. Au premier lancement :

1. **Téléchargez l'historique du Loto** (190 Ko, sur le site de la FDJ). Rien n'est
   téléchargé sans votre accord. Si le site refuse, l'appli accepte aussi le fichier
   récupéré à la main.
2. **Tester** : cochez des options et une mise, puis lancez le test. Il continue même
   si vous fermez l'onglet.
3. **Comparer** : classez les réglages selon votre objectif, parcourez toutes les
   données, et complétez les réglages peu testés.
4. **Prédire** : obtenez les grilles des prochains tirages avec n'importe quel réglage
   testé. Elles sont enregistrées, puis vérifiées quand le tirage est connu.

L'aide de l'appli définit chaque terme. Pour l'arrêter, utilisez « Quitter » ou
Ctrl+C : un test en cours se met en pause, et reprendra où il en était.

| Option | Effet |
|--------|-------|
| `--cores N` | Nombre de cœurs pour les calculs. Par défaut : tous sauf un. |
| `--port N` | Port local. Par défaut : 7777. Avec `0`, un port libre. |
| `--no-browser` | Affiche l'adresse sans ouvrir le navigateur. |

Vos données sont dans un seul dossier, dont l'aide donne l'emplacement. La variable
`DONTSTOP_DATA_DIR` permet d'en choisir un autre.

## Documentation

- [Cadrage](docs/cadrage.md) : but, principes, périmètre et vocabulaire
- [Feuille de route](docs/feuille-de-route.md) : jalons et état d'avancement
- [Guide des contributeurs](AGENTS.md)

## Développement

Les versions des outils sont gérées par [mise](https://mise.jdx.dev). `mise install
--locked`, sans autre argument, ajoute **Node.js**, qui ne sert qu'à
[OpenSpec](https://github.com/Fission-AI/OpenSpec) : il gère les spécifications dans
`openspec/`.

```sh
mise exec -- uv run ruff check .
mise exec -- uv run pytest -m "not history and not e2e"
```

Deux groupes de tests demandent une préparation :

- **`history`** compare le moteur à des valeurs connues sur le vrai historique. Placez
  le fichier officiel dans `data/loto_201911.zip` : il se télécharge sur
  [la page des historiques de la FDJ](https://www.fdj.fr/jeux-de-tirage/loto/historique),
  et il n'est jamais commité.
- **`e2e`** pilote l'appli dans un navigateur, à installer une fois avec
  `mise exec -- uv run playwright install --with-deps chromium`.

```sh
mise exec -- uv run pytest -m history
mise exec -- uv run pytest -m e2e
```

Le contrôle de justesse compare les indicateurs à un calcul indépendant du moteur, sur
l'historique déjà téléchargé dans l'appli :

```sh
mise exec -- uv run python -m dontstop.accuracy
```
