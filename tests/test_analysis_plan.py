"""The analysis plan page (`docs/analysis-plan.md`) is there, whole, and says what was decided.

The page is the project's promise about how the final run is scored, made before the run. These
tests read the text only: that the ten sections are there, that the figures and option strings that
matter most are on it exactly as decided, and that it names no tool or role. They do not run any
command and do not read a results file.
"""

import re
from pathlib import Path

import pytest

PAGE = Path(__file__).resolve().parents[1] / "docs" / "analysis-plan.md"

SECTIONS = [
    "1. What this page is",
    "2. Fixed for everything",
    "3. Prediction 1:",
    "4. Prediction 2:",
    "5. Prediction 3:",
    "6. Prediction 4:",
    "7. Corrected totals and verdicts on the real sections",
    "8. The error budget",
    "9. What had been seen when these rules were fixed",
    "10. Order of the final run",
    "Notes after the tag",  # added 20 December 2026: dated notes, after the ten sections
]

PINNED = [
    "--share 0.0005",
    "--cuts 0.7 0.9 --allocation neyman --crops 10",
    "--repeats 2000 --seed 1 --method log-t --k 0",
    "--width 2048 --top 320 --bottom 1536 --share 0.9 --seeds 0 1 2",
    "met only if it holds under both ways of charging",
    "at least 2 of the 3 sections",
    "92% to 98%",
    "below 80%",
    "wholly within rows 320 to 1,536",
    "(`plan.cuts_of` on those crops)",
    "the nominal capacity is 3.4 Ah",
    "at or after the tag",
]

# Written in pieces so that this file does not hold the words it keeps off the page.
NOT_ON_A_PUBLIC_PAGE = ["build" + "er", "check" + "er", "lea" + "d", "age" + "nt", "assist" + "ant"]


def text() -> str:
    return PAGE.read_text(encoding="utf-8")


def test_the_page_exists():
    assert PAGE.is_file()


def test_the_page_holds_the_ten_sections_in_order():
    headings = re.findall(r"^## (.+)$", text(), flags=re.MULTILINE)
    assert len(headings) == len(SECTIONS), headings
    for heading, start in zip(headings, SECTIONS, strict=True):
        assert heading.startswith(start), (heading, start)


def test_the_notes_after_the_tag_are_the_last_thing_on_the_page_and_change_no_section():
    last = text().split("\n## Notes after the tag\n\n")[1]
    assert last.startswith("20 December 2026, before any draw on the published labels was made: ")
    assert "\n## " not in last
    first, *scores = last.rstrip("\n").split("\n\n")
    assert first.endswith("as the development counts were.")
    assert "\n" not in first
    # one dated line for each prediction, naming the file and the recorded step of its one score
    assert [line.split(": ")[0] for line in scores] == [
        "19 December 2026, Prediction 2",
        "20 December 2026, Prediction 1",
        "20 December 2026, Prediction 3",
        "20 December 2026, Prediction 4",
    ]
    for line, (file, step) in zip(
        scores,
        [
            ("results/coarsen-read.json", "coarsen-read-all"),
            ("results/prediction-1.json", "p1-score"),
            ("results/section-verdicts-k0-log-t-initial-cycled-stored.json", "p3-verdicts-k0"),
            ("results/cell-score.json", "p4-cell-score"),
        ],
        strict=True,
    ):
        assert "\n" not in line and f"`{file}`" in line and f"`{step}`" in line


@pytest.mark.parametrize("pinned", PINNED)
def test_the_page_holds_each_decided_string_on_one_line(pinned):
    assert any(pinned in line for line in text().splitlines()), pinned


@pytest.mark.parametrize("word", NOT_ON_A_PUBLIC_PAGE)
def test_the_page_names_no_tool_or_role(word):
    found = re.findall(rf"\b{word}\b", text(), flags=re.IGNORECASE)
    assert found == [], found
