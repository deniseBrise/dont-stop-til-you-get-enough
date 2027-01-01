"""French typography."""

import pytest

from dontstop.french import NARROW_SPACE, NO_BREAK_SPACE, typeset


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Mise : 330", "Mise_: 330"),
        ("Prêt ? Oui ! Non ; fin", "Prêt-? Oui-! Non-; fin"),
        ("l'objectif « Perdre »", "l'objectif «_Perdre_»"),
        ("http://fdj.fr, 20:15, a:b", "http://fdj.fr, 20:15, a:b"),
        ("", ""),
    ],
)
def test_marks_never_start_a_line(text, expected):
    found = typeset(text).replace(NO_BREAK_SPACE, "_").replace(NARROW_SPACE, "-")

    assert found == expected
