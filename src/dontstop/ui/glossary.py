"""Plain definitions of every word of the app, for the help and for the other screens."""

import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class Entry:
    word: str
    text: str

    @property
    def key(self) -> str:
        """Name of its place in the help page."""
        return "-".join(plain(self.word).replace("'", " ").split())


RANKING = (
    Entry(
        "Note sur 100",
        "Réunit tous les indicateurs selon votre objectif. 50 correspond au repère. Aucun "
        "réglage ne dépasse 100.",
    ),
    Entry(
        "Objectif",
        "Ce que vous recherchez : perdre le moins possible, finir gagnant, viser un gros gain "
        "ou le gros lot. Il fixe le poids de chaque indicateur dans la note, que vous pouvez "
        "modifier.",
    ),
    Entry(
        "Battu",
        "Un autre réglage, à la même mise, fait nettement mieux sur les quatre indicateurs "
        "mesurés. La chance de gros lot compte aussi si vous lui donnez du poids. C'est un "
        "constat : le réglage reste utilisable partout.",
    ),
    Entry("Ex æquo", "Les données ne permettent pas de départager ces réglages."),
    Entry("Incertain", "La marge d'erreur est trop large pour donner un rang."),
    Entry(
        "Provisoire",
        "Des réglages attendent encore leur marge d'erreur : les rangs peuvent changer.",
    ),
    Entry(
        "Marge d'erreur",
        "De combien le résultat aurait pu varier si d'autres numéros étaient sortis. Plus elle "
        "est large, plus il faut être prudent. Faire plus d'essais réduit la part due au hasard "
        "des essais, pas celle due à l'historique : personne ne peut rejouer le passé.",
    ),
    Entry(
        "Marge en attente",
        "La marge d'erreur se calcule encore. Le réglage sera classé ensuite.",
    ),
    Entry(
        "Marge non calculée",
        "Le test a été arrêté et ne peut plus être repris. Le résultat s'affiche, sans rang.",
    ),
    Entry(
        "Marge impossible à calculer",
        "Le modèle ou le jeu a échoué pendant le calcul de la marge. Le résultat s'affiche, "
        "sans rang.",
    ),
    Entry(
        "Marge non fiable",
        "Les gros gains sont trop rares pour mesurer ce réglage : ses grilles manquent de "
        "variété, ou ses passages sont trop peu nombreux. Il s'affiche, sans rang.",
    ),
    Entry(
        "Ancienne version du modèle",
        "Le modèle a changé depuis ce test. Le résultat reste valable pour la version testée.",
    ),
)
INDICATORS = (
    Entry(
        "Retour par euro joué",
        "Combien d'euros reviennent en moyenne pour 1 € joué. À 0,56 €, on perd 0,44 € par euro.",
    ),
    Entry("Finir gagnant", "La part des essais qui rapportent plus que ce qu'ils ont coûté."),
    Entry(
        "Gros gain",
        "La part des essais où une grille, un code ou un jeu Numéro7 rapporte à lui seul "
        "1 000 € ou plus. Une grille multiple compte comme une seule grille.",
    ),
    Entry(
        "Part récupérée (médiane)",
        "Ce que récupère un joueur « du milieu » : la moitié des essais fait mieux, l'autre "
        "moins bien.",
    ),
    Entry(
        "Gros lot",
        "La chance de toucher 1 000 000 € ou plus avec une seule combinaison ou un seul code. "
        "Elle est calculée d'après les règles du jeu, et non mesurée. Elle dépend seulement du "
        "nombre de combinaisons différentes et de codes joués, jamais des numéros choisis.",
    ),
)
WORDS = (
    Entry("Jeu", "Un jeu de hasard avec ses règles, ses prix, ses gains et ses tirages."),
    Entry(
        "Tirage",
        "Les numéros tirés au sort pour un jeu à une date, avec les gains payés ce jour-là. Au "
        "Loto, le 2nd tirage du même soir en fait partie. Les tirages connus forment "
        "l'historique du jeu.",
    ),
    Entry("Option", "Un choix proposé sur le bulletin, comme le 2nd tirage ou Numéro7."),
    Entry(
        "Modèle",
        "Ce qui choisit les numéros des grilles. Aucun ne rend un numéro plus probable.",
    ),
    Entry(
        "Paramètre du modèle",
        "Un choix qui règle le modèle, sans existence sur le bulletin.",
    ),
    Entry(
        "Réglage",
        "Une combinaison complète : les options du jeu, le modèle et ses paramètres.",
    ),
    Entry(
        "Mise",
        "La somme à jouer pendant un essai. Elle n'est jamais dépassée. La mise réelle, "
        "affichée à côté, est ce que le réglage joue vraiment.",
    ),
    Entry(
        "Grille multiple",
        "Une grille avec plus de numéros cochés. Elle réunit plusieurs grilles simples, qui ont "
        "la plupart de leurs numéros en commun et gagnent souvent ensemble.",
    ),
    Entry(
        "Complément",
        "Les grilles simples ajoutées à un réglage de grilles simples, avec l'argent qui reste "
        "sur la mise.",
    ),
    Entry("Essai", "Une suite de tirages joués avec un réglage, jusqu'à épuisement de la mise."),
    Entry(
        "Passage",
        "Une série d'essais où chaque tirage de l'historique sert une fois de départ. C'est "
        "comme un joueur, avec sa graine, gardée pour tous les tests, les mises à jour et les "
        "prédictions.",
    ),
    Entry(
        "Graine",
        "Le nombre qui fixe les tirages au sort d'un passage : la même graine redonne toujours "
        "les mêmes grilles.",
    ),
    Entry(
        "Test",
        "Le calcul d'un ou plusieurs réglages avec les mêmes mises et le même nombre de passages.",
    ),
    Entry(
        "Version d'un modèle",
        "Son numéro et l'empreinte de son fichier. Un modèle modifié compte comme un nouveau "
        "modèle.",
    ),
    Entry(
        "Repère",
        "Une loterie fictive aux règles figées, la même pour tous les jeux. Un ticket coûte 2 € "
        "et rend 1,02 € en moyenne.",
    ),
    Entry(
        "À actualiser",
        "Se dit d'un résultat qui n'utilise pas la dernière version de l'historique, du moteur "
        "de calcul ou du jeu.",
    ),
    Entry(
        "Données générées",
        "Les tirages de ce jeu sont créés par l'appli, et non repris d'un vrai historique.",
    ),
    Entry(
        "Historique refait",
        "Un passé imaginaire du jeu : d'autres numéros tirés au hasard, avec de vrais gains. "
        "L'appli en invente 60 pour calculer les marges d'erreur.",
    ),
)
GROUPS = (
    ("Lire un classement", RANKING),
    ("Les indicateurs", INDICATORS),
    ("Les mots de l'appli", WORDS),
)


def plain(text: str) -> str:
    """Write a text without capitals or accents, to compare it with what the user types."""
    text = text.lower().replace("æ", "ae").replace("œ", "oe").replace("’", "'")
    return "".join(
        letter for letter in unicodedata.normalize("NFD", text) if not unicodedata.combining(letter)
    )


def find(word: str) -> Entry:
    """Return the definition of a word. A word without one is a mistake in the app."""
    wanted = plain(word)
    for _, entries in GROUPS:
        for entry in entries:
            if plain(entry.word) == wanted:
                return entry
    raise KeyError(word)


def search(text: str) -> list[tuple[str, list[Entry]]]:
    """List the definitions that hold a text, by group."""
    wanted = plain(text.strip())
    found = []
    for title, entries in GROUPS:
        kept = [entry for entry in entries if wanted in plain(f"{entry.word} {entry.text}")]
        if kept:
            found.append((title, kept))
    return found
