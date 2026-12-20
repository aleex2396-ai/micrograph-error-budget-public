"""The page says what is computed and what is not yet read, about the type changes and look-alikes.

Nothing is run: the pages are read as text, and the figures the text gives about the lists it
describes (18 conditions, six pixel sizes, 3 pixels) are compared with the lists themselves.
"""

import re
from pathlib import Path

import pytest

from errorbudget import degrade, look_alikes, paths

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "docs" / "image-quality.md").read_text(encoding="utf-8")


def section(heading: str) -> str:
    """The text of a `##` section of the page, up to the next one."""
    start = PAGE.index(f"\n## {heading}\n") + 1
    end = PAGE.find("\n## ", start + 1)
    return PAGE[start : end if end != -1 else len(PAGE)]


def flat(text: str) -> str:
    return " ".join(text.split())


TYPES = flat(section("How crack types turn into each other, and look-alikes"))


def test_the_section_says_what_was_run_and_that_what_the_tables_show_is_not_yet_written():
    assert "**Run on 20 December 2026.**" in TYPES
    assert "**Not yet read.**" not in TYPES
    assert "from a clean commit, `cecb2e0`, each ending with exit code 0" in TYPES
    assert "(step `read-transitions-20261220`;" in TYPES
    assert "(step `look-alikes-20261220`;" in TYPES
    assert "wrote `transitions.json`" in TYPES and "wrote `look-alikes.json`" in TYPES
    assert "what the tables show is not yet written" in TYPES
    assert (
        "The counts of the recorded run are in the table below; what they show is not yet "
        "written." in TYPES
    )
    assert "Still **not yet read**" not in TYPES
    assert "no number, share or count of this section comes from a results file" not in TYPES


def test_the_section_holds_the_two_tables_the_command_makes_and_no_other():
    from errorbudget import coarse_reading

    own = section("How crack types turn into each other, and look-alikes")
    names = re.findall(r"<!-- table: (.+?) -->", own)
    assert names == [coarse_reading.LOOK_ALIKES_TABLE, coarse_reading.TRANSITIONS_TABLE]


def test_the_commit_and_the_exit_codes_the_section_gives_are_those_of_the_run_records():
    import json

    steps = ("look-alikes-20261220", "read-transitions-20261220")
    runs = paths.RESULTS / "runs"
    if not all((runs / f"{name}.run.json").is_file() for name in steps):
        pytest.skip("the two run records are not here")
    for name in steps:
        record = json.loads((runs / f"{name}.run.json").read_text(encoding="utf-8"))
        assert record["exit_code"] == 0 and record["status"] == "finished"
        assert record["commit"].startswith("cecb2e0")
        assert record["start"].startswith("2026-12-20")
        assert f"`{name}`" in TYPES


def test_the_section_names_the_two_recorded_runs_that_make_the_readings():
    assert "uv run errorbudget read-transitions initial cycled --seed 0" in TYPES
    assert "uv run errorbudget look-alikes initial cycled" in TYPES
    assert "graphics card" in TYPES and "no model, no graphics card" in TYPES
    assert "`transitions.json`" in TYPES and "`look-alikes.json`" in TYPES
    assert "an estimate of 9 minutes, not a measurement" in TYPES


def test_the_section_says_both_commands_refuse_the_stored_section_and_why():
    assert "Both commands refuse the stored section" in TYPES
    assert "docs/analysis-plan.md, section 2" in TYPES


def test_the_look_alikes_are_said_to_be_sorted_by_a_rule_not_checked_by_a_person():
    assert look_alikes.RULE_WORDS == "sorted by a rule, not checked by a person"
    assert f"**{look_alikes.RULE_WORDS}**" in TYPES


def test_the_three_choices_of_the_project_are_named_as_its_own_with_their_alternatives():
    assert "(proposed, the project's own choice; none is a ruling)" in TYPES
    assert "*Rows from the model's own marks.*" in TYPES
    assert "*The rule for look-alikes.*" in TYPES
    assert "*Widths from the labels.*" in TYPES
    assert len(re.findall(r"The alternative is", TYPES)) == 4
    assert "Only the first is built" in TYPES  # the second reading of the rows is not made


def test_the_lists_the_section_describes_are_the_lists_the_code_uses():
    assert "each of the 18 conditions" in TYPES and len(degrade.conditions()) == 18
    assert "each of the six pixel sizes" in TYPES and len(degrade.PIXEL_NM) == 6
    assert "(32 to 180 nm" in TYPES and (degrade.PIXEL_NM[0], degrade.PIXEL_NM[-1]) == (32, 180)
    assert f"within {look_alikes.NEAR} pixels" in TYPES
    assert "the cell none to none is not counted" in TYPES.lower()


def test_the_kinds_are_named_by_the_words_the_code_uses():
    for words in look_alikes.WORDS.values():
        assert words in TYPES


def test_the_limits_as_pixels_across_section_gives_its_choice_and_its_source_files():
    text = flat(section("Limits as pixels across a crack"))
    assert "(proposed, the project's own choice; not a ruling)" in text
    for name in ("coarsen-initial.json", "coarsen-cycled.json", "coarsen-read.json"):
        assert name in text
    assert "The stored section's published labels are not read here" in text
    assert "`appearance.traces`" in text  # the alternative: the gap as the headline


def test_the_readme_and_the_checks_page_name_the_commands_and_the_tests():
    readme = (ROOT / "docs" / "commands.md").read_text(encoding="utf-8")
    assert "errorbudget look-alikes initial cycled" in readme
    assert "errorbudget read-transitions initial cycled --seed 0" in readme
    checks = (ROOT / "docs" / "checks.md").read_text(encoding="utf-8")
    for name in ("test_across", "test_transitions", "test_look_alikes"):
        assert name in checks
    assert "sorted by a rule, not checked by a person" in checks


def test_the_estimate_for_the_type_change_reading_is_the_corrected_one():
    assert (
        "an estimate of 9 minutes, not a measurement: two of the three sections that "
        "`read-conditions` read in 7 minutes, with 25 readings of each tile instead of 19, and "
        "the look-alikes sorted once on each section" in TYPES
    )
    assert "about as long as `read-conditions` on two sections" not in TYPES


def test_the_threshold_is_said_to_be_found_once_on_each_sections_whole_picture():
    assert "found on each tile, not on the whole section" not in TYPES
    assert "once, on the section's whole picture" in TYPES
    assert "sorted by its whole shape" in TYPES
    assert "what they show is not yet written" in TYPES


def test_the_page_says_the_figure_quoted_is_the_total_with_its_four_bands_beside_it():
    assert "(under 5; 5 to 19; 20 to 99; 100 and more)" in TYPES
    assert len(look_alikes.BANDS) == 4
    assert (
        "**The figure quoted is the total of each kind, with its four bands beside it.**" in TYPES
    )
    assert "no sentence or table quotes a total with a band taken out or names one band" in TYPES
    assert "*Size bands, not a smallest size.*" in TYPES
    commands = (ROOT / "docs" / "commands.md").read_text(encoding="utf-8")
    assert "a total with four size bands beside it" in commands
    checks = (ROOT / "docs" / "checks.md").read_text(encoding="utf-8")
    assert "about 3 seconds" not in checks and "no band is the count" in checks
