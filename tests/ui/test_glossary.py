"""The help defines every word of the app."""

import re
from pathlib import Path

import pytest

from dontstop.ui.glossary import GROUPS, find, plain, search

FRAMING = Path(__file__).parents[2] / "docs" / "cadrage.md"


def framing_words(section):
    """Return the first column of a table of the framing document."""
    text = FRAMING.read_text(encoding="utf-8")
    table = text[text.index(f"## {section}") :]
    lines = table.splitlines()
    start = next(number for number, line in enumerate(lines) if line.startswith("| "))
    words = []
    for line in lines[start + 2 :]:
        if not line.startswith("|"):
            break
        words.append(line.split("|")[1].strip())
    return words


@pytest.mark.parametrize("section", ["4. Vocabulaire", "5. Indicateurs et note"])
def test_every_word_of_the_framing_has_a_definition(section):
    words = framing_words(section)

    assert len(words) >= 5
    defined = {plain(entry.word) for _, entries in GROUPS for entry in entries}
    missing = [
        word
        for word in words
        if not any(each.startswith(plain(word)) or plain(word) in each for each in defined)
    ]
    assert missing == []


@pytest.mark.parametrize("typed", ["battu", "BATTU", " Battu "])
def test_a_search_ignores_capitals(typed):
    found = [entry.word for _, entries in search(typed) for entry in entries]

    assert "Battu" in found


def test_a_search_ignores_accents():
    assert search("EX AEQUO") == search("ex æquo")
    assert any(entry.word == "Réglage" for _, entries in search("reglage") for entry in entries)


def test_a_search_without_result():
    assert search("parapluie") == []


def test_a_word_without_definition_is_noticed():
    with pytest.raises(KeyError):
        find("parapluie")


def test_each_word_has_its_own_place_in_the_page():
    keys = [entry.key for _, entries in GROUPS for entry in entries]

    assert len(set(keys)) == len(keys)
    assert all(re.fullmatch(r"[a-z0-9()-]+", key) for key in keys)
