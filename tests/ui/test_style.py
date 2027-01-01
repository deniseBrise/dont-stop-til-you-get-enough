"""Every text can be read, and everything the page shows comes from this computer."""

import pytest

from tests.ui.test_compare import rows

pytestmark = pytest.mark.e2e

FAINT = """() => {
  const channel = value => {
    value /= 255;
    return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  };
  const light = ([r, g, b]) => 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
  const read = color => (color.match(/[\\d.]+/g) || [0, 0, 0, 0]).map(Number);
  const behind = element => {
    for (let each = element; each; each = each.parentElement) {
      const color = read(getComputedStyle(each).backgroundColor);
      if (color.length < 4 || color[3] === 1) return color;
    }
    return [255, 255, 255];
  };
  const found = [];
  const texts = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (texts.nextNode()) {
    const element = texts.currentNode.parentElement;
    const text = texts.currentNode.textContent.trim();
    if (!text || !element.checkVisibility({ visibilityProperty: true })) continue;
    if (element.closest("script, style, :disabled, [aria-disabled=true]")) continue;
    const both = [light(read(getComputedStyle(element).color)), light(behind(element))];
    const contrast = (Math.max(...both) + 0.05) / (Math.min(...both) + 0.05);
    if (contrast < 4.5) found.push(`${text.slice(0, 40)}: ${contrast.toFixed(2)}`);
  }
  return [...new Set(found)];
}"""


@pytest.mark.parametrize("width", [1280, 390])
def test_every_text_has_enough_contrast(filled, visit, width):
    app = filled({"count": 30})
    for path in ("/tester", "/comparer", "/comparer/donnees", "/comparer/completer", "/predire"):
        page = visit(app, path, width=width)
        page.locator("h1").first.wait_for()
        if path == "/comparer":
            rows(page)
            page.locator("#beaten-count", has_text="battu").wait_for()
        assert page.evaluate(FAINT) == [], path
        assert page.evaluate("document.documentElement.scrollWidth") <= width, path
    page = visit(app, "/aide", width=width)
    page.locator("h1").first.wait_for()
    assert page.evaluate(FAINT) == []


def test_the_fonts_come_with_the_app(filled, visit):
    page = visit(filled())
    page.locator("#summary h2").wait_for()

    used = """document.fonts.ready.then(() =>
        [...document.fonts].filter(font => font.status === "loaded").map(font => font.family))"""
    loaded = {family.strip('"') for family in page.evaluate(used)}

    assert {"Barlow Condensed", "Schibsted Grotesk"} <= loaded
    assert page.locator("link[rel='icon'], link[rel='shortcut icon']").count() == 1
