"""The pilot plan (`docs/pilot-plan.md`) and the reasons file (`docs/reasons.md`).

Both pages are read as text and nothing else is read: no results file, no image, no model, no
command is run. Every rule is a function of text, tried on built text as well as on the real
pages, so that each can fail:

1. Neither page holds a figure typed in prose. Allowed, and nothing else: text in backticks (a
   command, a file name, or a phrase of at least three words copied from another page; a figure
   alone in backticks is still a figure), the target of a link, a date
   ("21 December 2026", "December 2026"), the name of a prediction or a study ("Prediction 2",
   "Study 1"), and a section or point number ("section 8", "point 4").
2. Every link of the reasons file reaches a page and a heading that exist; every entry has the
   four parts (the choice, what else was considered, why it lost, where it is stated) with a link
   in the last; and every phrase copied between backticks is on a page that entry links.
3. The pilot plan is at most 550 words, holds its parts in order, links the imaging request
   instead of copying its limits, and names roles, not people.
4. The checks above take under 5 seconds together.
"""

import re
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
PLAN = DOCS / "pilot-plan.md"
REASONS = DOCS / "reasons.md"

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
CODE = re.compile(r"`([^`]+)`")
PLAN_WORDS = 550
REASONS_WORDS = 1700
QUOTE_WORDS = 3  # a copied phrase is at least this many words; commands and file names are exempt
COMMANDS = ("errorbudget", "python", "uv", "git", "pytest", "ruff")
FILE_NAME = re.compile(r"[\w.\-]*[A-Za-z][\w.\-]*\.(?:md|py|json|toml|txt|csv|yml|yaml)")
PARTS = ["Choice", "Else considered", "Why it lost", "Where stated"]
PLAN_PARTS = [
    "Who supplies what",
    "Acceptance of incoming images",
    "Milestones and decision points",
    "When images are sent back",
    "What the pilot cannot show",
]
ROLES = {"Partner", "Analyst", "Labeller", "Second labeller"}


# ---------------------------------------------------------------- the rules, as functions of text


def is_command_or_file(code: str) -> bool:
    """Text in backticks that is a command (or an option of one) or a file name or path."""
    words = code.split()
    if not words:
        return False
    if re.match(r"--[A-Za-z]", words[0]) or words[0] in COMMANDS:
        return True
    path = "/" in code and bool(re.fullmatch(r"[\w.\-]*[A-Za-z][\w.\-/]*", code))
    return len(words) == 1 and (path or bool(FILE_NAME.fullmatch(code)))


def is_quotable(code: str) -> bool:
    """Backticked text that may stand without being counted as a figure or a thin quote: a
    command or file name, or a phrase of at least QUOTE_WORDS words."""
    return is_command_or_file(code) or len(code.split()) >= QUOTE_WORDS


def figures_in_prose(text: str) -> list[str]:
    """The digits left once the allowed text is taken out (see the module's first rule)."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    text = re.sub(r"`([^`]*)`", lambda m: "" if is_quotable(m.group(1)) else m.group(1), text)
    text = re.sub(r"\]\([^)]*\)", "]", text)
    text = re.sub(rf"\b(?:\d{{1,2}} )?(?:{MONTHS}) (?:19|20)\d\d\b", "", text)
    text = re.sub(r"\b(?:Prediction|Study) \d\b|\b[Ss]ection \d+\b|\bpoint \d+\b", "", text)
    return re.findall(r"\S*\d\S*", text)


def words_of(text: str) -> int:
    """The words of a page: a run of characters with a letter or a digit in it; comments, the
    targets of links, the bars and rules of a table are not words."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"\]\([^)]*\)", "]", text)
    return sum(1 for w in text.split() if re.search(r"[A-Za-z0-9]", w))


def slug(heading: str) -> str:
    """The anchor GitHub gives a heading: lower case, hyphens for spaces, no other punctuation."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def anchors_of(text: str) -> set[str]:
    found, seen, fenced = set(), {}, False
    for line in text.splitlines():
        if line.startswith("```"):
            fenced = not fenced
        match = None if fenced else re.match(r"#{1,6} (.+)$", line)
        if match:
            base = slug(match.group(1))
            n = seen.get(base, 0)
            seen[base] = n + 1
            found.add(base if n == 0 else f"{base}-{n}")
    return found


def headings_of(text: str) -> list[str]:
    return [m.group(1).strip() for m in re.finditer(r"^#{1,6} (.+)$", text, re.M)]


def flat(text: str) -> str:
    """A page for finding a copied phrase in: no emphasis marks, no backticks, one space."""
    return " ".join(text.replace("*", "").replace("`", "").split())


def entries_of(text: str) -> list[list[str]]:
    """The rows of the tables whose header is the four parts, header and rule line left out."""
    rows, header = [], False
    for line in text.splitlines():
        if not line.startswith("|"):
            header = False
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells == PARTS:
            header = True
        elif header and not set("".join(cells)) <= set("-: "):
            rows.append(cells)
    return rows


def link_problems(text: str, base: Path = DOCS) -> list[str]:
    """Links that reach no page, or a page with no such heading."""
    bad = []
    for target in LINK.findall(text):
        if target.startswith(("http://", "https://", "mailto:")):
            continue
        name, _, fragment = target.partition("#")
        path = (base / name) if name else None
        missing = path is None or not path.is_file()
        if missing or (fragment and fragment not in anchors_of(path.read_text(encoding="utf-8"))):
            bad.append(target)
    return bad


def entry_problems(text: str, base: Path = DOCS) -> list[str]:
    """What is wrong with an entry: not four parts, an empty part, no link in the last, or a
    phrase between backticks that is on none of the pages the entry links."""
    bad = []
    rows = entries_of(text)
    if not rows:
        return ["no entries"]
    for cells in rows:
        label = cells[0][:40]
        if len(cells) != 4 or not all(cells):
            bad.append(f"not four parts: {label}")
            continue
        targets = [t.partition("#")[0] for t in LINK.findall(cells[3])]
        if not targets:
            bad.append(f"no link: {label}")
            continue
        pages = [
            flat((base / t).read_text(encoding="utf-8"))
            for t in targets
            if t and (base / t).is_file()
        ]
        for phrase in CODE.findall(" ".join(cells[:3])):
            if not is_quotable(phrase):
                bad.append(f"quote too short: {phrase} ({label})")
            elif " ".join(phrase.split()) not in " ".join(pages):
                bad.append(f"phrase not on a linked page: {phrase} ({label})")
    return bad


def plan_problems(text: str) -> list[str]:
    bad = []
    if words_of(text) > PLAN_WORDS:
        bad.append("too long")
    found = [h for h in headings_of(text) if h in PLAN_PARTS]
    if found != PLAN_PARTS:
        bad.append(f"parts {found}")
    if "](imaging-request.md" not in text:
        bad.append("does not link the imaging request")
    roles = {cells[0] for cells in table_rows(text, "Who supplies what")}
    if not roles or not roles <= ROLES:
        bad.append(f"roles {roles}")
    return bad


def table_rows(text: str, heading: str) -> list[list[str]]:
    """The body rows of the first table under a heading."""
    under = text.split(f"## {heading}", 1)[-1]
    rows = []
    for line in under.splitlines()[1:]:
        if line.startswith("## "):
            break
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if not set("".join(cells)) <= set("-: "):
                rows.append(cells)
    return rows[1:]  # the header


def page(path: Path) -> str:
    assert path.is_file(), f"{path.name} is not there"
    return path.read_text(encoding="utf-8")


# ---------------------------------------------------------------- 1. no figure typed in prose


def test_the_figure_rule_lets_names_code_links_and_dates_through_and_finds_a_typed_figure():
    allowed = (
        "See Prediction 2 and Study 1, section 8, point 4, written on 21 December 2026 or in "
        "December 2026, [a page](docs/p2.md) and `errorbudget accept --nm-per-px` and "
        "`rows 320 to 1,536`.\n```bash\nuv sync 1.2\n```\n<!-- 7 -->\n"
    )
    assert figures_in_prose(allowed) == []
    for typed in (
        "It held in 88% of repeats.",
        "About 3 sections.",
        "Version 2 of it.",
        "A pixel of 22.28 nm.",
        "The year 2048.",
        "Three days, 14 in all.",
        "Ends in 2026.",
        "It held in `88%` of repeats.",
        "Only `3` sections.",
        "Only `3/4` held.",
        "It held in `--88%`.",
        "See `88.md`.",
        "Held in `88% of`.",
    ):
        assert figures_in_prose(allowed + typed), typed
    for kept in (
        "Run `--k 0` and `errorbudget coverage --repeats 2000`.",
        "See `results/plan.json`.",
    ):
        assert figures_in_prose(allowed + kept) == [], kept


@pytest.mark.parametrize("path", [PLAN, REASONS], ids=lambda p: p.name)
def test_1_a_page_holds_no_figure_typed_in_prose(path):
    assert figures_in_prose(page(path)) == []


# ---------------------------------------------------------------- 2. the reasons file


def test_a_link_to_no_page_or_to_no_heading_is_found(tmp_path):
    (tmp_path / "a.md").write_text("# Top\n\n## A heading, with `code`\n", encoding="utf-8")
    good = "[x](a.md#a-heading-with-code) [y](a.md) [z](https://example.org/p#q)"
    assert link_problems(good, tmp_path) == []
    assert link_problems("[x](a.md#no-such) [y](gone.md) [z](#here)", tmp_path) == [
        "a.md#no-such",
        "gone.md",
        "#here",
    ]


def test_a_heading_met_twice_gets_the_hyphen_and_number_github_gives_it():
    assert anchors_of("# A\n## Count\n## Count\n```\n# not a heading\n```\n") == {
        "a",
        "count",
        "count-1",
    }


def test_2_every_link_of_the_reasons_file_reaches_a_page_and_a_heading_that_exist():
    text = page(REASONS)
    assert len(LINK.findall(text)) >= 30
    assert link_problems(text) == []


def built_entries(extra: str = "") -> str:
    head = "| " + " | ".join(PARTS) + " |\n| --- | --- | --- | --- |\n"
    return head + "| The choice `a phrase of`. | Else. | Lost. | [p](a.md#top) |\n" + extra + "\n"


def test_an_entry_missing_a_part_a_link_or_a_copied_phrase_is_found(tmp_path):
    (tmp_path / "a.md").write_text("# Top\n\nHere is **a phrase of** the page.\n", encoding="utf-8")
    assert entry_problems(built_entries(), tmp_path) == []
    assert entry_problems(built_entries("| Only three | parts | here |"), tmp_path) != []
    assert entry_problems(built_entries("| A | B | | [p](a.md) |"), tmp_path) != []
    assert entry_problems(built_entries("| A | B | C | no link |"), tmp_path) != []
    assert (
        entry_problems(built_entries("| A `not on any page` | B | C | [p](a.md) |"), tmp_path) != []
    )
    assert entry_problems("no table at all", tmp_path) == ["no entries"]


def test_a_quote_of_one_or_two_words_is_found_and_a_command_or_file_name_is_not(tmp_path):
    (tmp_path / "a.md").write_text(
        "# Top\n\nHere is a phrase of the page, run `--k 0`, see a.md and errorbudget coverage.\n",
        encoding="utf-8",
    )
    assert entry_problems(built_entries("| A `a` | B | C | [p](a.md) |"), tmp_path) != []
    assert entry_problems(built_entries("| A `of the` | B | C | [p](a.md) |"), tmp_path) != []
    for kept in ("`a phrase of`", "`--k 0`", "`a.md`", "`errorbudget coverage`"):
        assert entry_problems(built_entries(f"| A {kept} | B | C | [p](a.md) |"), tmp_path) == []


def test_2_the_reasons_file_is_at_most_1700_words():
    assert words_of("a " * REASONS_WORDS) == REASONS_WORDS
    assert words_of("a " * (REASONS_WORDS + 1)) > REASONS_WORDS
    assert words_of(page(REASONS)) <= REASONS_WORDS


def test_2_every_entry_of_the_reasons_file_has_its_four_parts_and_a_link_and_true_quotes():
    text = page(REASONS)
    assert len(entries_of(text)) >= 25
    assert entry_problems(text) == []


# ---------------------------------------------------------------- 3. the pilot plan


def test_3_the_word_count_passes_at_the_limit_and_fails_one_over_and_leaves_links_out():
    assert words_of("a " * PLAN_WORDS) == PLAN_WORDS
    assert words_of("a " * (PLAN_WORDS + 1)) == PLAN_WORDS + 1
    assert words_of("a [b](a/very/long/target.md#x) c <!-- not words -->") == 3


def test_3_the_pilot_plan_is_at_most_550_words():
    assert words_of(page(PLAN)) <= PLAN_WORDS


def test_3_a_plan_that_is_long_out_of_order_unlinked_or_names_a_person_is_found():
    good = page(PLAN)
    assert plan_problems(good) == []
    assert "too long" in plan_problems(good + " word" * PLAN_WORDS)
    assert plan_problems(good.replace("## Acceptance of incoming images\n", "")) != []
    assert plan_problems(good.replace("](imaging-request.md", "](gone.md")) != []
    assert plan_problems(good.replace("| Analyst |", "| Dr Smith |")) != []


def test_3_the_pilot_plan_holds_its_parts_in_order_links_the_limits_and_names_roles():
    assert plan_problems(page(PLAN)) == []
    assert link_problems(page(PLAN)) == []


# ---------------------------------------------------------------- 4. the time


def test_4_the_checks_on_both_pages_take_under_five_seconds_of_processor_time():
    started = time.process_time()
    for path in (PLAN, REASONS):
        figures_in_prose(page(path))
        link_problems(page(path))
    entry_problems(page(REASONS))
    plan_problems(page(PLAN))
    assert time.process_time() - started < 5
