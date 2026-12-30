# dont-stop-til-you-get-enough

Compare les réglages d'un jeu de hasard sur ses vrais tirages, puis prédit les
prochains avec les meilleurs.

Le projet est en cours de reconstruction. L'ancienne application Vue 2 reste
disponible sous le tag `vue-legacy`.

## Documentation

- [Cadrage](docs/cadrage.md) : but, principes, périmètre et vocabulaire
- [Feuille de route](docs/feuille-de-route.md) : jalons et état d'avancement
- [Guide des contributeurs](AGENTS.md)

## Outillage

Les versions des outils sont gérées par [mise](https://mise.jdx.dev) :

```sh
mise trust
mise install --locked
```

- **Python et uv** servent à l'application.
- **Node.js** ne sert qu'à [OpenSpec](https://github.com/Fission-AI/OpenSpec),
  qui gère les spécifications dans `openspec/`.
