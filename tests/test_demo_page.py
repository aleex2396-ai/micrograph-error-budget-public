"""The demo page (`docs/demo/index.html`): it holds no figure of its own, loads nothing from the
network, computes nothing, and reads only what the data file holds.

Each rule is a function of the page's text, tried on built text as well as on the real page, so
that each can fail. No browser is opened here: what the page shows for a setting is checked by hand
(the pull request lists three settings and the row each must show). Nothing needs a results file.
"""

import json
import re
from pathlib import Path

from errorbudget import demo_data

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "docs" / "demo"
PAGE = DEMO / "index.html"
README = ROOT / "README.md"
STYLE = re.compile(r"<style>.*?</style>", re.S)
SCRIPT = re.compile(r"<script>(.*?)</script>", re.S)
INDEX = re.compile(r"\[\d+\]")
SOURCES = re.compile(r"""\b(?:src|href|action|data|poster|srcset)\s*=\s*["']([^"']*)["']""", re.I)
LOADED = {"data.js"}
"""The one file the page loads: the script beside it that holds the recorded table."""
ALLOWED_LABELS: tuple[str, ...] = ()
"""Strings with a digit that may stand in the page's text; none: the labels of the settings
(pixel sizes, numbers of crops, tolerances) are put there from the data file by the script."""


def page_text() -> str:
    return PAGE.read_text(encoding="utf-8")


TAG = re.compile(r"<[^>!][^>]*>")
ATTRIBUTE = re.compile(r"""([\w-]+)\s*=\s*["']([^"']*)["']""")
NOT_SHOWN = ("charset",)
"""Attributes that hold a digit by their own name (the encoding) and show nothing."""


def figures_outside_script(html: str) -> list[str]:
    """Every run of characters with a digit in it that the page can show outside its script: the
    text between tags and in comments, and the value of any attribute but `NOT_SHOWN`. The style
    and the script are taken out first (`figures_in_script` and `figures_made_by_style` hold
    those), and so are the allowed labels. A tag's own name (`h2`) is not a figure."""
    rest = SCRIPT.sub("", STYLE.sub("", html))
    for label in ALLOWED_LABELS:
        rest = rest.replace(label, "")
    found = []
    for tag in TAG.findall(rest):
        found += [
            f'{name}="{value}"'
            for name, value in ATTRIBUTE.findall(tag)
            if name not in NOT_SHOWN and re.search(r"\d", value)
        ]
    text = TAG.sub(" ", rest)
    return re.findall(r"\S*\d\S*", text) + found


def figures_in_script(html: str) -> list[str]:
    """The digits of the script that are not an index like `[0]`."""
    found = []
    for script in SCRIPT.findall(html):
        found += re.findall(r"\S*\d\S*", INDEX.sub("", script))
    return found


def figures_made_by_style(html: str) -> list[str]:
    """A style that writes text onto the page (`content:`) could show a figure."""
    return re.findall(r"content\s*:", "".join(STYLE.findall(html)))


def network_addresses(html: str) -> list[str]:
    """Every address the page names that is not a file beside it, and any `http` at all."""
    found = [m for m in re.findall(r"http", html, re.I)]
    found += [t for t in SOURCES.findall(html) if t not in LOADED]
    found += re.findall(r"(?<![\w:])//[\w.-]+", INDEX.sub("", html))
    return found


COMPUTING = ("Math.", "parseFloat", "parseInt", "Number(", "toFixed", "reduce(", "eval(")
FETCHING = ("fetch(", "XMLHttpRequest", "WebSocket", "import(", "sendBeacon", "localStorage")


def uses(html: str, words: tuple[str, ...]) -> list[str]:
    script = "".join(SCRIPT.findall(html))
    return [w for w in words if w in script]


# ---------------------------------------------------------------- 3. no figure of its own


def test_3_the_page_holds_no_figure_of_its_own():
    html = page_text()
    assert figures_outside_script(html) == []
    assert figures_in_script(html) == []
    assert figures_made_by_style(html) == []


def test_3_a_figure_in_the_text_a_tag_a_comment_or_the_script_is_found():
    html = page_text()
    assert figures_outside_script(html.replace("<h1>", "<h1>12 ")) == ["12"]
    assert figures_outside_script(html.replace("<body>", "<body><!-- 7 -->")) == ["7"]
    assert figures_outside_script(html.replace('lang="en"', 'lang="en" title="3"')) == ['title="3"']
    assert figures_in_script(html.replace('"holds"', '"holds 4"')) == ['4"']
    assert figures_in_script(html.replace("var data", "var x = 0.75; var data")) == ["0.75;"]
    assert figures_made_by_style(html.replace("</style>", "p::after { content: '1'; }</style>"))


def test_3_an_index_in_the_script_and_a_digit_in_the_style_are_not_figures():
    built = (
        "<style>p { margin: 1.5rem; color: #123; }</style><p>No digit.</p>"
        "<script>var a = rows[0]; var b = rows[1];</script>"
    )
    assert figures_outside_script(built) == []
    assert figures_outside_script('<h2>Head</h2><meta charset="utf-8">') == []
    assert figures_in_script(built) == []
    assert figures_in_script("<script>var a = rows[i + 1];</script>") == ["1];"]


def test_3_the_first_line_says_what_the_page_is_built_from_and_what_it_is_not():
    html = page_text()
    first = re.search(r'<p class="first">(.*?)</p>', html, re.S).group(1)
    assert "recorded results of one dataset" in first
    assert "simulated except pixel size" in first
    assert "not a measurement of your images" in first.replace("Nothing here is", "not")
    assert html.index(first) < html.index("<h2>")


def test_3_the_page_computes_nothing_and_changes_no_recorded_figure():
    html = page_text()
    assert uses(html, COMPUTING) == []
    assert uses("<script>var x = Math.sqrt(a);</script>", COMPUTING) == ["Math."]
    # the image area has no setting: no control of the page names it
    assert "area" not in "".join(re.findall(r'<select id="([^"]*)"', html))
    assert "<input" not in html


# ---------------------------------------------------------------- 4. no network address


def test_4_the_page_loads_no_address_on_the_network():
    html = page_text()
    assert network_addresses(html) == []
    assert SOURCES.findall(html) == ["data.js"]
    assert uses(html, FETCHING) == []


def test_4_an_address_a_protocol_relative_one_or_a_fetch_is_found():
    html = page_text()
    assert network_addresses(html.replace("</head>", '<link href="https://x.org/a.css"></head>'))
    assert network_addresses(html.replace('src="data.js"', 'src="//cdn.example/x.js"'))
    assert network_addresses(html.replace('src="data.js"', 'src="other.js"')) == ["other.js"]
    assert network_addresses(html.replace("<h1>", "<h1>see http"))
    assert uses(html.replace("var data", 'fetch("data.json"); var data'), FETCHING) == ["fetch("]


# ---------------------------------------------------------------- the page and its data


def test_the_page_loads_the_script_the_command_writes_and_reads_the_name_it_assigns():
    html = page_text()
    assert f"window.{demo_data.SCRIPT_NAME}" in html
    assert (
        (DEMO / "data.js")
        .read_text(encoding="utf-8")
        .startswith(f"window.{demo_data.SCRIPT_NAME} = ")
    )
    assert demo_data.script_path(DEMO / "data.json") == DEMO / "data.js"


def test_every_field_the_page_reads_is_in_the_data_file():
    data = json.loads((DEMO / "data.json").read_text(encoding="utf-8"))
    script = "".join(SCRIPT.findall(page_text()))
    read = set(re.findall(r"data\.(\w+)\.(\w+)", script))
    assert {("pixel", "band"), ("labels", "rows"), ("area", "rows"), ("area", "blocks")} <= read
    for part, field in read:
        assert field in data[part], f"data.{part}.{field} is not in the data file"
    for field in re.findall(r"\brow\.(\w+)", script):
        for part in ("pixel", "labels", "area"):
            if field in data[part]["rows"][0]:
                break
        else:
            raise AssertionError(f"row.{field} is in no row of the data file")


def test_every_setting_of_the_page_is_filled_from_the_data_and_none_is_typed():
    html = page_text()
    for control in ("pixel", "crops", "class", "tolerance"):
        assert re.search(rf'<select id="{control}"></select>', html), control
    data = json.loads((DEMO / "data.json").read_text(encoding="utf-8"))
    assert data["pixel"]["sizes"] and data["labels"]["crops"] == ["10", "20", "40", "80"]


# ---------------------------------------------------------------- the front page links it


def test_the_front_page_links_the_page_once_under_the_demo_after_the_first_figure():
    text = README.read_text(encoding="utf-8")
    target = "docs/demo/index.html"
    assert text.count(f"]({target})") == 1
    assert (ROOT / target).is_file()
    assert text.index("![") < text.index(target)
    assert text.index("uv run errorbudget demo\n") < text.index(target)
    assert text.index(target) < text.index("### Second level")
