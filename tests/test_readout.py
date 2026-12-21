"""The mock readout (`docs/readout.md`) and the command that makes its tables.

The first group runs on a built `section-verdicts` result (three sections, the shape of the real
file, with numbers made up so that every answer can be worked by hand): which pair and which
classes are chosen, that the section held back is never used, that the decision at the buyer's
tolerance is what `verdict.across` says on the same range, that the "what to label next" number is
the hand-worked one, and that a file of `k` 1 as the headline and a file with a non-zero exit code
are refused. The second group reads the page: its tables equal the command's output on the
recorded files byte for byte (skipped, with the reason, where a file is not there), its prose
holds no figure and at most 700 words, and its first line says "mock". Nothing here runs a model
or a scoring command; nothing is written into the results folder.
"""

import json
import math
import re
from functools import cache
from pathlib import Path

import pytest

from errorbudget import cli, paths, readout, tables, verdict
from errorbudget.coarse_reading import marked

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs" / "readout.md"
BLOCK = re.compile(r"<!-- table: (.+?) -->\n(.*?)\n<!-- end table -->", re.S)
K0 = "section-verdicts-k0-log-t-initial-cycled-stored.json"
K1 = "section-verdicts-k1-log-t-initial-cycled-stored.json"
TOLERANCES = [1.1, 1.2, 1.3, 1.5]
REPEATS = 100
# ratios that only the section held back (7.48) and a crack class not asked for (7.75) carry
DECOYS = ("7.48", "7.75")

# ---------------------------------------------------------------- a built result


def shares_at(real_a=0.0, real_b=0.0, no_matter=0.0):
    """The shares of the repeats at one tolerance as the file holds them."""
    return {
        "real difference": real_a + real_b,
        "no difference that matters": no_matter,
        "cannot tell": 1 - real_a - real_b - no_matter,
        "real_higher_A": real_a,
        "real_higher_B": real_b,
    }


def entry(sections, cls, crops, lower, upper, shares, no_range=None):
    """One verdict of the file, made from a range and from shares given by hand, with the answers,
    the flips and the cost table worked by the verdict module from that range."""
    answers = {}
    for t in TOLERANCES:
        v = verdict.verdict(lower, upper, t)
        answers[format(t, "g")] = {"answer": v.answer, "higher": v.higher, "detail": v.detail}
    first, second = verdict.flips(lower, upper)
    ratio = None if lower is None else math.sqrt(lower * upper)
    costs = None
    if lower is not None:
        costs = {}
        for t in TOLERANCES:
            c = verdict.cost_table(math.log(ratio), 0.4, 12, t, 20.0, 5.0, 1.0)
            costs[format(t, "g")] = {
                "chance_beyond": c.chance_beyond,
                "cost_accept": c.cost_accept,
                "cost_reject": c.cost_reject,
                "smaller": c.smaller,
                "worth_considering": c.worth_considering,
                "line": c.line,
            }
    return {
        "sections": list(sections),
        "class": cls,
        "level": "scored",
        "crops": list(crops),
        "first_repeat": {
            "ratio": ratio,
            "lower": lower,
            "upper": upper,
            "no_range": no_range,
            "answers": answers,
            "flips": {"first": first, "second": second},
            "cost_table": costs,
        },
        "over_repeats": {
            "repeats": REPEATS,
            "no_range": 0 if no_range is None else 7,
            "shares": {format(t, "g"): shares for t in TOLERANCES},
        },
    }


def totals(estimate):
    return {
        "published_total": 1000.0,
        "model_total": 900.0,
        "first_repeat": {
            "estimate": estimate,
            "lower": estimate / 2,
            "upper": estimate * 2,
            "unbounded_above": False,
            "range_status": "ok",
            "standard_error": 1.0,
            "degrees_of_freedom": 9.0,
        },
        "share_holding": 0.95,
        "median_width": 10.0,
        "median_width_over_total": 1.5,
    }


# what the file says about each level of crops, by hand (REPEATS = 100):
#   open:     10, 11 no range; 20 real B 79%; 40 real B 80% exactly; 80 real B 95%
#   hairline: the answer "cannot tell" 95% at every level, real A 45% and real B 45% at 80
OPEN = {
    (10, 11): (None, None, shares_at(real_b=0.05)),
    (20, 20): (1.1, 9.0, shares_at(real_b=0.79)),
    (40, 40): (1.3, 5.0, shares_at(real_b=0.80)),
    (80, 80): (2.0, 3.0, shares_at(real_b=0.95)),
}
HAIRLINE = {
    (10, 11): (0.6, 1.7, shares_at(real_b=0.05)),
    (20, 20): (0.5, 1.9, shares_at(real_b=0.03, real_a=0.02)),
    (40, 40): (0.5, 1.9, shares_at(real_b=0.03, real_a=0.02)),
    (80, 80): (0.7, 1.6, shares_at(real_b=0.45, real_a=0.45)),
}


def built(k=0, exit_code=0):
    found = []
    for pair in (("initial", "cycled"), ("initial", "stored"), ("cycled", "stored")):
        for cls, levels in (("open", OPEN), ("hairline", HAIRLINE), ("in_grain", HAIRLINE)):
            for crops, (lower, upper, shares) in levels.items():
                if pair != ("initial", "cycled"):  # the sections held back: numbers to be spotted
                    lower, upper, shares = 7.0, 8.0, shares_at(no_matter=0.9)
                elif cls == "in_grain":  # a class that is not asked for
                    lower, upper = 7.7, 7.8
                reason = None if lower is not None else "total A is at or below zero: no log"
                found.append(entry(pair, cls, crops, lower, upper, shares, reason))
    runs = {
        s: {
            str(c): {
                name: totals(float(i + 1) * 100)
                for i, name in enumerate(("in_grain", "hairline", "open", "any"))
            }
            for c in (10, 11, 20, 40, 80)
        }
        for s in ("initial", "cycled", "stored")
    }
    result = {
        "words": "built",
        "k": float(k),
        "method": "log-t",
        "repeats": REPEATS,
        "seed": 1,
        "tolerances": TOLERANCES,
        "costs": {
            "wrong_accept": 20.0,
            "wrong_reject": 5.0,
            "more_imaging": 1.0,
            "assumption": "example costs given on the command line: assumptions, not measured",
        },
        "sections": ["initial", "cycled", "stored"],
        "corrected_totals": {s: {"runs": r} for s, r in runs.items()},
        "prediction_3": {"scored": False, "problems": ["built"]},
        "verdicts": found,
        "skipped": [],
        "files": [],
    }
    return {
        "commit": "0" * 40,
        "command": "errorbudget section-verdicts built",
        "exit_code": exit_code,
        "result": result,  # a run that failed may still have left a result in its file
    }


def settle(levels):
    """The hand-worked answer for `levels`, a dict of crops to (lower, upper, shares)."""
    return readout.settling([(c, v[2]) for c, v in levels.items()], REPEATS)


# ---------------------------------------------------------------- what is chosen


def test_the_pair_and_the_classes_are_initial_cycled_open_and_hairline_and_never_the_held_back():
    text = readout.markdown(built(), built(k=1))
    assert [c for c, _ in readout.CASES] == ["open", "hairline"]
    assert readout.PAIR == ("initial", "cycled")
    chosen = readout.selected(built()["result"])
    assert [(e["sections"], e["class"], e["crops"]) for e in chosen] == [
        (["initial", "cycled"], "open", [10, 11]),
        (["initial", "cycled"], "hairline", [10, 11]),
    ]
    assert "stored" not in text.lower()
    assert not any(d in text for d in DECOYS)


def test_the_headline_is_the_sections_own_number_of_crops_not_the_largest_level():
    chosen = readout.selected(built()["result"])
    assert {tuple(e["crops"]) for e in chosen} == {(10, 11)}


# ---------------------------------------------------------------- the decision


def test_the_decision_at_the_buyers_tolerance_is_verdict_across_on_the_same_range():
    text = readout.tables_of(built())["readout, decision"]
    hairline = next(
        e
        for e in built()["result"]["verdicts"]
        if e["class"] == "hairline" and e["crops"] == [10, 11]
    )
    first = hairline["first_repeat"]
    said = verdict.across(first["lower"], first["upper"], [1.2])[0]
    assert said.answer == "cannot tell" and said.sentence in text
    assert "20%" in text
    # the open case has no range, and the decision says so in the verdict's own words
    nothing = verdict.across(None, None, [1.2])[0]
    assert nothing.sentence in text


def test_a_decided_case_is_worded_with_the_section_that_is_higher():
    record = built()
    for e in record["result"]["verdicts"]:
        if (
            e["class"] == "open"
            and e["crops"] == [10, 11]
            and e["sections"] == ["initial", "cycled"]
        ):
            fresh = entry(e["sections"], "open", e["crops"], 1.5, 3.0, shares_at(real_b=0.05))
            e.update(fresh)
    text = readout.tables_of(record)["readout, decision"]
    assert verdict.verdict(1.5, 3.0, 1.2).sentence in text
    assert "real difference, lot B higher" in text


def test_a_recorded_answer_that_the_range_does_not_give_is_refused():
    record = built()
    for e in record["result"]["verdicts"]:
        if (
            e["class"] == "hairline"
            and e["crops"] == [10, 11]
            and e["sections"] == ["initial", "cycled"]
        ):
            e["first_repeat"]["answers"]["1.2"]["answer"] = "real difference"
    with pytest.raises(ValueError, match="not the answer"):
        readout.tables_of(record)


# ---------------------------------------------------------------- what to label next


def test_the_smallest_number_of_crops_with_one_answer_in_80_percent_is_the_hand_worked_one():
    # 79 of 100 at 20 crops is not enough; 80 of 100 at 40 crops is (at least 80%)
    assert settle(OPEN) == ((40, 40), "real difference, lot B higher", 80)


def test_not_within_80_crops_when_no_level_gives_one_answer_in_80_percent():
    # "cannot tell" is 95% at three levels, and a split of 45% and 45% at 80 is no answer
    assert settle(HAIRLINE) is None


def test_the_label_table_says_forty_for_open_and_not_within_80_crops_for_hairline():
    text = readout.tables_of(built())["readout, what to label next"]
    assert "40 crops of each lot" in text
    assert "not within 80 crops" in text


def test_no_difference_that_matters_settles_a_case_too_and_a_level_of_unequal_crops_is_named():
    levels = [((10, 11), shares_at(no_matter=0.85)), ((20, 20), shares_at(no_matter=0.9))]
    assert readout.settling(levels, REPEATS) == ((10, 11), "no difference that matters", 85)
    assert "10 crops of lot A and 11 of lot B" in readout.crops_words((10, 11))


def test_the_two_answers_of_one_side_are_not_added_to_make_one():
    both = [((10, 10), shares_at(real_a=0.45, real_b=0.45))]
    assert readout.settling(both, REPEATS) is None


# ---------------------------------------------------------------- what waiting costs


def test_every_cost_row_says_in_the_same_row_that_its_costs_are_assumptions():
    text = readout.tables_of(built())["readout, what waiting costs"]
    rows = [r for r in text.splitlines() if r.startswith("| ") and "---" not in r][1:]
    assert len(rows) == 2
    assert all("assumption" in r and "20" in r and "5" in r for r in rows)
    assert "not computed" in rows[0]  # the open case had no range: no cost table


def test_the_cost_row_holds_the_files_numbers_at_the_buyers_tolerance():
    record = built()
    hairline = next(
        e
        for e in record["result"]["verdicts"]
        if e["class"] == "hairline" and e["crops"] == [10, 11] and e["sections"][1] == "cycled"
    )
    one = hairline["first_repeat"]["cost_table"]["1.2"]
    text = readout.tables_of(record)["readout, what waiting costs"]
    assert tables._percent(one["chance_beyond"]) in text
    assert f"{one['cost_accept']:.2f}" in text and f"{one['cost_reject']:.2f}" in text


# ---------------------------------------------------------------- refusals


def test_a_file_of_k_1_as_the_headline_is_refused():
    with pytest.raises(ValueError, match="k 1"):
        readout.tables_of(built(k=1))


def test_a_file_that_is_not_k_1_beside_is_refused():
    with pytest.raises(ValueError, match="beside"):
        readout.tables_of(built(), built(k=0))


def test_a_file_with_a_non_zero_exit_code_is_refused_as_headline_and_beside():
    with pytest.raises(ValueError, match="not the record of a finished run"):
        readout.tables_of(built(exit_code=1))
    with pytest.raises(ValueError, match="not the record of a finished run"):
        readout.tables_of(built(), built(k=1, exit_code=1))


def test_a_file_with_no_result_is_refused():
    record = built()
    record["result"] = None
    with pytest.raises(ValueError, match="not the record of a finished run"):
        readout.tables_of(record)


def test_a_file_without_the_buyers_tolerance_or_the_pair_is_refused():
    record = built()
    record["result"]["tolerances"] = [1.1, 1.3]
    with pytest.raises(ValueError, match="tolerance"):
        readout.tables_of(record)
    record = built()
    record["result"]["verdicts"] = [
        e for e in record["result"]["verdicts"] if e["sections"] != ["initial", "cycled"]
    ]
    with pytest.raises(ValueError, match="no verdict for"):
        readout.tables_of(record)


def test_the_command_prints_the_marked_tables_and_refuses_the_same_files(tmp_path, capsys):
    k0, k1 = tmp_path / "k0.json", tmp_path / "k1.json"
    k0.write_text(json.dumps(built()), encoding="utf-8")
    k1.write_text(json.dumps(built(k=1)), encoding="utf-8")
    assert cli.main(["readout-tables", str(k0), "--beside", str(k1)]) == 0
    shown = capsys.readouterr().out
    assert shown == readout.markdown(built(), built(k=1))
    assert [n for n, _ in BLOCK.findall(shown)] == list(readout.NAMES)
    assert cli.main(["readout-tables", str(k1)]) == 1
    assert "k 1" in capsys.readouterr().err
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(built(exit_code=1)), encoding="utf-8")
    assert cli.main(["readout-tables", str(bad)]) == 1
    assert "finished run" in capsys.readouterr().err


def test_the_command_writes_to_a_file_outside_the_results_folder_and_refuses_one_inside(
    tmp_path, capsys
):
    k0 = tmp_path / "k0.json"
    k0.write_text(json.dumps(built()), encoding="utf-8")
    out = tmp_path / "out.md"
    assert cli.main(["readout-tables", str(k0), "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == readout.markdown(built())
    inside = Path(paths.RESULTS) / "readout-must-not-be-written.md"
    assert cli.main(["readout-tables", str(k0), "--out", str(inside)]) == 1
    assert "inside the results folder" in capsys.readouterr().err
    assert not inside.exists()


# ---------------------------------------------------------------- the page


def page_text() -> str:
    assert PAGE.is_file(), "docs/readout.md is not there"
    return PAGE.read_text(encoding="utf-8")


def prose_of(text: str) -> str:
    return BLOCK.sub("", text)


UNIT_AFTER = re.compile(r"(?:percent|per cent|%)", re.I)


def figures_in(prose: str) -> list[str]:
    """Every figure of a prose text: a digit anywhere, or a percentage or a share in words."""
    found = re.findall(r"\d", prose)
    found += UNIT_AFTER.findall(prose)
    found += re.findall(
        r"\b(?:twenty|thirty|forty|fifty|eighty|hundred|thousand|half|quarter)\b", prose, re.I
    )
    return found


def words_of(prose: str) -> int:
    return len(prose.split())


def says_mock(text: str) -> bool:
    return "mock" in text.splitlines()[0].lower()


def test_the_prose_check_can_fail_on_a_digit_a_percentage_and_a_share_in_words():
    assert figures_in("The ratio was 3.") != []
    assert figures_in("A difference of twenty in a hundred.") != []
    assert figures_in("A fifth of it, 20 percent.") != []
    assert figures_in("Lot B is one section of one dataset.") == []
    assert words_of("a b c") == 3


def test_the_first_line_check_can_fail():
    assert says_mock("# Mock readout: two lots")
    assert not says_mock("# Readout: two lots")
    assert not says_mock("# Readout\nA mock on the second line")


def test_the_prose_of_the_page_holds_no_figure_and_at_most_700_words():
    prose = prose_of(page_text())
    assert figures_in(prose) == []
    assert words_of(prose) <= 700


def test_the_first_line_of_the_page_says_mock():
    assert says_mock(page_text())


def test_the_page_says_what_the_issue_requires_in_words_and_links():
    text = " ".join(prose_of(page_text()).split())
    for needed in (
        "does lot B crack more than lot A",
        "not two suppliers",
        "nothing here is a claim about any supplier",
        "docs/imaging-request.md",
        "verdict.md",
        "not computed",
    ):
        assert needed.lower() in text.lower(), needed
    assert "stored" not in page_text().lower()


@cache
def record(name: str) -> dict:
    path = paths.RESULTS / name
    if not path.is_file():
        pytest.skip(f"a results file is not here: {name}")
    return json.loads(path.read_text(encoding="utf-8"))


def made() -> dict[str, str]:
    return dict(BLOCK.findall(readout.markdown(record(K0), record(K1))))


def page_blocks() -> list[tuple[str, str]]:
    return BLOCK.findall(page_text())


def mismatches(blocks, made_):
    out = []
    if [n for n, _ in blocks] != list(made_):
        out.append(f"names: page {[n for n, _ in blocks]} against command {list(made_)}")
    for name, text in blocks:
        if name in made_ and text != made_[name]:
            out.append(f"the table {name!r} is not the command's output")
    return out


def test_every_block_of_the_page_is_the_commands_output_byte_for_byte():
    assert mismatches(page_blocks(), made()) == []


def test_changing_one_digit_in_a_block_of_the_page_fails_the_comparison():
    expected = made()
    blocks = page_blocks()
    assert mismatches(blocks, expected) == []
    for at, (name, text) in enumerate(blocks):
        digits = [i for i, c in enumerate(text) if c.isdigit()]
        if not digits:
            continue
        i = digits[len(digits) // 2]
        changed = text[:i] + str((int(text[i]) + 1) % 10) + text[i + 1 :]
        wrong = [*blocks[:at], (name, changed), *blocks[at + 1 :]]
        assert mismatches(wrong, expected) == [f"the table {name!r} is not the command's output"]


def test_the_command_on_the_recorded_files_is_what_the_page_holds(capsys):
    record(K0), record(K1)
    words = ["readout-tables", str(paths.RESULTS / K0), "--beside", str(paths.RESULTS / K1)]
    assert cli.main(words) == 0
    assert dict(BLOCK.findall(capsys.readouterr().out)) == dict(page_blocks())


def test_the_recorded_files_the_page_rests_on_are_the_scored_k_0_and_the_k_1_beside():
    for name, k in ((K0, 0), (K1, 1)):
        found = record(name)
        assert found["exit_code"] == 0 and found["result"]["k"] == k


def test_the_cases_of_the_page_are_the_two_fixed_and_the_stored_section_is_not_in_it():
    expected = made()
    assert "stored" not in readout.markdown(record(K0), record(K1)).lower()
    decision = expected["readout, decision"]
    assert "open cracks" in decision and "hairline cracks" in decision
    assert "20%" in decision
    costs = expected["readout, what waiting costs"]
    for line in costs.splitlines():
        if line.startswith("| ") and "---" not in line and "Case" not in line:
            assert "assumption" in line


def test_the_sentences_of_the_page_about_the_results_are_what_the_recorded_files_give():
    """The prose says what the tables hold in words; a result that changed would make it stale."""
    k0, k1 = record(K0)["result"], record(K1)["result"]
    open_, hairline = readout.selected(k0)
    for entry in (open_, hairline):
        assert verdict_of(entry) == "cannot tell"  # "for both cases the answer is cannot tell"
    first = open_["first_repeat"]  # lot A held no open crack: a total of nothing, no range
    assert first["no_range"] is not None and first["ratio"] is None
    total = k0["corrected_totals"]["initial"]["runs"]["10"]["open"]["first_repeat"]["estimate"]
    assert total == 0
    low, high = hairline["first_repeat"]["lower"], hairline["first_repeat"]["upper"]
    assert low < 1 / readout.TOLERANCE and high > readout.TOLERANCE  # beyond both edges
    assert low <= 1 <= high
    # a larger number of crops settles open cracks and none settles hairline cracks
    found = {}
    for cls, _ in readout.CASES:
        rows = readout.levels(k0, cls)
        got = readout.settling(
            [(v["crops"], v["over_repeats"]["shares"][readout.KEY]) for v in rows], k0["repeats"]
        )
        found[cls] = got
        cannot = [v["over_repeats"]["shares"][readout.KEY]["cannot tell"] for v in rows]
        if cls == "hairline":
            assert min(cannot) >= 0.9  # "nearly every repeat"
    assert found["open"] is not None and found["hairline"] is None
    # the other form of correction gives the same answer to the buyer's question
    beside = readout.selected(k1)
    assert [verdict_of(e) for e in beside] == ["cannot tell", "cannot tell"]


def verdict_of(entry) -> str:
    return entry["first_repeat"]["answers"][readout.KEY]["answer"]


def test_the_marked_text_of_a_command_is_what_a_page_holds_between_its_markers():
    assert BLOCK.findall(marked({"a": "| x |"})) == [("a", "| x |")]


# ---------------------------------------------------------------- the words of a first reader


def open_entry(record):
    return next(
        e
        for e in record["result"]["verdicts"]
        if e["class"] == "open"
        and e["crops"] == [10, 11]
        and e["sections"] == ["initial", "cycled"]
    )


def test_a_case_with_no_range_is_said_in_plain_words_and_not_in_the_files_shorthand():
    record = built()
    sure = readout.tables_of(record)["readout, how sure"]
    assert "total A is at or below zero" not in sure
    assert "no range (the initial section's crops gave a total of zero or less)" in sure
    # where the file's corrected total of that section is nothing, it is said to hold no crack
    for crops in ("10", "11", "20", "40", "80"):
        record["result"]["corrected_totals"]["initial"]["runs"][crops]["open"]["first_repeat"][
            "estimate"
        ] = 0
    sure = readout.tables_of(record)["readout, how sure"]
    assert "no range (the initial section's crops held no open crack)" in sure
    assert readout.no_range_words(open_entry(record), record["result"]) in sure
    # total B at or below zero names the other section; any other reason keeps the file's words
    one = open_entry(record)
    one["first_repeat"]["no_range"] = "total B is at or below zero: x"
    assert "the cycled section's crops" in readout.no_range_words(one, record["result"])
    one["first_repeat"]["no_range"] = "no standard error: x"
    assert readout.no_range_words(one, record["result"]) == "no standard error"


def test_the_notes_under_the_blocks_are_in_the_blocks_and_hold_no_stored_section():
    made = readout.tables_of(built(), built(k=1))
    assert made["readout, verdicts at the four tolerances"].endswith(readout.FLIPS_NOTE)
    assert readout.IMAGING_NOTE in made["readout, what waiting costs"]
    assert made["readout, beside, k 1"].endswith(readout.TWO_FORMS_NOTE)
    assert readout.MEDIAN_NOTE in made["readout, corrected totals"]
    for note in (
        readout.FLIPS_NOTE,
        readout.IMAGING_NOTE,
        readout.TWO_FORMS_NOTE,
        readout.MEDIAN_NOTE,
    ):
        assert "stored" not in note.lower()
    assert "the assumed cost of one more day of imaging is below the smaller of the two" in (
        readout.IMAGING_NOTE
    )
    assert "below the first number" in readout.FLIPS_NOTE and "inverted" in readout.FLIPS_NOTE


def median_note_with(changes):
    """The note of a built file where the given rows are changed: `(section, class)` to
    (median width over the total, published total)."""
    record = built()
    runs = record["result"]["corrected_totals"]
    crops = {"initial": "10", "cycled": "11"}
    for (section, cls), (over, total) in changes.items():
        one = runs[section]["runs"][crops[section]][cls]
        one["median_width_over_total"], one["published_total"] = over, total
    return readout.tables_of(record)["readout, corrected totals"]


WHERE = (
    "It is largest for open cracks in the initial section, where the median width itself "
    "(this value times the published total) is"
)


def test_the_note_on_the_median_width_says_what_the_file_shows_of_the_row_with_the_largest_value():
    # the largest value, the largest median width itself and the smallest total: all three
    text = median_note_with({("initial", "open"): (30000.0, 500.0)})
    assert (
        f"{WHERE} the largest in the table and the published total, the divisor, is the smallest."
        in text
    )
    assert "range itself" not in text
    # the largest median width, but not the smallest total (another row has a smaller one)
    text = median_note_with(
        {("initial", "open"): (30000.0, 1000.0), ("initial", "hairline"): (1.5, 400.0)}
    )
    assert f"{WHERE} the largest in the table." in text and "divisor" not in text.split("\n")[-1]
    # the smallest total, but another row has the larger median width (20000 x 1000 against
    # 30000 x 500)
    text = median_note_with(
        {("initial", "open"): (30000.0, 500.0), ("cycled", "open"): (20000.0, 1000.0)}
    )
    assert (
        "It is largest for open cracks in the initial section, whose published total, the "
        "divisor, is the smallest in the table."
    ) in text
    # neither: the plain note alone
    text = median_note_with(
        {
            ("initial", "open"): (30000.0, 1000.0),
            ("cycled", "open"): (20000.0, 2000.0),
            ("initial", "hairline"): (1.5, 400.0),
        }
    )
    assert "It is largest" not in text and text.endswith(readout.MEDIAN_NOTE)
    assert "this is why" not in readout._median_note.__doc__
    # a width the file gives in words is not a number: no row is named
    text = median_note_with({("initial", "open"): ("unbounded", 500.0)})
    assert "It is largest for open cracks in the initial section" not in text


def test_the_page_says_why_the_buyer_cannot_read_the_published_totals_and_where_they_are():
    text = " ".join(prose_of(page_text()).split())
    assert (
        "The buyer cannot simply read the published totals: the buyer holds only the images, the "
        "model's reading of them and the dataset's labels for a few crops."
    ) in text
    assert "are the reference this mock is held against" in text and "several-fold" in text
    before = page_text().split("<!-- table: readout, decision -->")[0]
    assert "cannot simply read the published totals" in before  # before the first table


def test_the_page_says_one_thing_about_no_range_with_the_front_page_and_which_share_each_shows():
    page = page_text()
    assert "at or below zero" not in page and "its corrected total is nothing" not in page
    text = " ".join(prose_of(page).split())
    assert "the initial section's crops held no open crack, so no range can be given" in text
    front = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "at or below zero" not in front
    assert "held no open crack, so no range" in front
    # both pages say which share of a real difference they show
    assert "a real difference there is one share, the two sides added" in text
    assert "Here the two sides of a real difference are counted apart, never added" in text
    assert "the table of how sure adds them, as the front page does" in text
    assert "the two sides together" in front


def test_the_sentences_of_the_page_on_the_settled_cases_are_still_what_the_files_give():
    record = built()
    open_ = readout.settled(record["result"], "open")
    hairline = readout.settled(record["result"], "hairline")
    assert open_[0][0] == (40, 40) and hairline[0] is None and hairline[1] == 80


def test_the_costs_block_says_which_action_the_example_costs_favour_and_that_the_verdict_stays():
    record = built()
    text = readout.tables_of(record)["readout, what waiting costs"]
    hairline = next(
        e
        for e in record["result"]["verdicts"]
        if e["class"] == "hairline" and e["crops"] == [10, 11] and e["sections"][1] == "cycled"
    )
    one = hairline["first_repeat"]["cost_table"]["1.2"]
    action = "accepting" if one["cost_accept"] < one["cost_reject"] else "rejecting"
    other = "rejecting" if action == "accepting" else "accepting"
    assert f"for hairline cracks the smaller expected cost is that of {action} now" in text
    assert other not in text.split("By the example costs")[1]
    assert "the verdict is made from the range alone, so it stays what the first table says" in text
    assert "open cracks the smaller" not in text  # no cost table where there is no range
    # equal costs favour neither
    one["cost_reject"] = one["cost_accept"]
    assert "By the example costs" not in readout.tables_of(record)["readout, what waiting costs"]
