"""The spaces of every text on the screen."""

from dash import html

from dontstop.ui.app import typeset_children


def test_every_text_of_a_component_is_typeset_and_nothing_else():
    made = html.Div(
        [html.P("Mise : 10"), html.A(["Voir ?", html.B("« a »")], href="/a : b"), None, 3],
        className="un : deux",
    )

    found = typeset_children(made)

    assert found.children[0].children == "Mise\N{NO-BREAK SPACE}: 10"
    link = found.children[1]
    assert link.children[0] == "Voir\N{NARROW NO-BREAK SPACE}?"
    assert link.children[1].children == "«\N{NO-BREAK SPACE}a\N{NO-BREAK SPACE}»"
    assert link.href == "/a : b"
    assert found.className == "un : deux"
    assert found.children[2:] == [None, 3]
