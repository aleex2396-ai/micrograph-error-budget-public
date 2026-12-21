"""The second half of the report: the blocks of Study 3 and of Part B, the table of the four
predictions, the length of the prose and the links.

Every block is checked on a file built by hand, with the sentence worked out by hand. The page is
checked against the real files only where they are present (those tests skip when they are not)."""

import re
from pathlib import Path

import pytest
from test_front import built_files
from test_report import PAGE, TABLE, TEXT, text_of, write
from test_scored_tables import built_cell

from errorbudget import cli, front, report

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
CLASSES = ("in_grain", "hairline", "open", "any")
VERDICTS = report.VERDICTS
WORDS = "corrected towards the dataset's published labels, not towards the truth"


# ---------------------------------------------------------------- the verdicts file, built by hand


def cell(total, estimate, lower, upper, held, over):
    return {
        "published_total": total,
        "model_total": 0,
        "first_repeat": {"estimate": estimate, "lower": lower, "upper": upper},
        "share_holding": held,
        "median_width": 1,
        "median_width_over_total": over,
        "share_no_range": 0,
        "share_unbounded": 0,
    }


def runs(crops):
    return {
        str(n): {
            "in_grain": cell(1000, 800, 500, 1600, 0.9, 1.0),
            "hairline": cell(2000, 2100, 1500, 3000, 0.95, 0.75),
            "open": cell(500, None, None, None, 0.5, "n/a"),
            "any": cell(3500.4, 2999.5, 2000, 4999.5, 0.931, 1.37),
        }
        for n in crops
    }


def shares(real_b=0.0, no=0.0, real_a=0.0):
    return {
        "real difference": real_b + real_a,
        "no difference that matters": no,
        "cannot tell": 1 - real_b - real_a - no,
        "real_higher_A": real_a,
        "real_higher_B": real_b,
    }


def verdict(cls, level, crops, answer, higher, over, ranged=True):
    got = {"answer": answer, "higher": higher}
    entry = {
        "sections": ["initial", "cycled"],
        "class": cls,
        "level": level,
        "crops": crops,
        "first_repeat": {
            "ratio": 2.0,
            "lower": 1.5,
            "upper": 3.0,
            "no_range": None,
            "answers": {"1.1": got, "1.2": got},
            "flips": {"first": 1.5, "second": 3.0},
            "cost_table": {
                k: {"worth_considering": cls in ("hairline", "any")} for k in ("1.1", "1.2")
            },
        },
        "over_repeats": {"repeats": 2000, "shares": {"1.1": over, "1.2": over}},
    }
    if not ranged:
        entry["first_repeat"].update(
            ratio=None, lower=None, upper=None, no_range="no range: x", cost_table=None
        )
    return entry


def verdicts_file(met=True):
    entries = [
        verdict("in_grain", "scored", [10, 11], "cannot tell", None, shares(0.05, 0.1)),
        verdict("hairline", "scored", [10, 11], "cannot tell", None, shares(0.05, 0.1)),
        verdict("open", "scored", [10, 11], "cannot tell", None, shares(), ranged=False),
        verdict("any", "scored", [10, 11], "real difference", "B", shares(0.1, 0.05)),
    ]
    for cls in CLASSES:
        over = shares(0.9) if cls == "any" else shares()
        entries.append(verdict(cls, "20", [20, 20], "cannot tell", None, over))
    per = {
        "initial": {
            "crops": 10,
            "narrower": False,
            "guided_median_width": 5000.4,
            "random_median_width": 1000,
            "guided_share_holding": 0.75,
            "random_share_holding": 0.5,
        },
        "cycled": {
            "crops": 11,
            "narrower": True,
            "guided_median_width": 366497.4,
            "random_median_width": 406391.9,
            "guided_share_holding": 0.937,
            "random_share_holding": 0.83,
        },
        "stored": {
            "crops": 10,
            "narrower": met,
            "guided_median_width": 100,
            "random_median_width": 200,
            "guided_share_holding": 0.4,
            "random_share_holding": 0.6,
        },
    }
    return {
        "k": 0.0,
        "method": "log-t",
        "repeats": 2000,
        "seed": 1,
        "tolerances": [1.1, 1.2],
        "costs": {
            "wrong_accept": 20.0,
            "wrong_reject": 5.0,
            "more_imaging": 1.0,
            "assumption": "example costs: assumptions",
        },
        "corrected_totals": {
            "initial": {"runs": runs([10, 20])},
            "cycled": {"runs": runs([11, 20])},
        },
        "verdicts": entries,
        "prediction_3": {
            "met": met,
            "needed": 2,
            "class": "open",
            "sections_narrower": ["cycled", "stored"] if met else ["cycled"],
            "per_section": per,
        },
    }


def beside_file(answer_differs=False):
    file = verdicts_file()
    file["k"] = 1.0
    file["prediction_3"] = {"scored": False, "problems": ["k is 1"]}
    if answer_differs:
        other = {"answer": "cannot tell", "higher": None}
        file["verdicts"][3]["first_repeat"]["answers"]["1.2"] = other
    return file


def prediction_1_file():
    def share(at, passes, failed, ch, uh, widths):
        return {
            "share": at,
            "passes": passes,
            "failed": failed,
            "pooled": {
                "corrected": {"holds": ch, "repeats": 8000, "no_range": 179},
                "uncorrected": {"holds": uh, "repeats": 8000, "no_range": 381},
            },
            "files": [
                {"corrected": {"width_median": c}, "uncorrected": {"width_median": u}}
                for c, u in widths
            ],
        }

    pooled = {"corrected": {"holds": 5824, "repeats": 8000}}
    pooled_two = {"corrected": {"holds": 7771, "repeats": 8000}}
    return {
        "scored": {
            "met": False,
            "pass_marks": {
                "corrected_at_least": 0.92,
                "corrected_at_most": 0.98,
                "uncorrected_below": 0.8,
            },
            "settings": {"crops": 10, "method": "log-t", "k": 0.0},
            "shares": [
                share(
                    0.0005, False, ["uncorrected"], 7604, 7101, [(7.431, 19.69), (16.449, 37.97)]
                ),
                share(0.01, True, [], 7703, 1845, [(0.79, 1.86), (0.82, 1.88)]),
            ],
        },
        "beside": {
            "variants": [
                {
                    "label": "k 1",
                    "shares": [
                        {"share": 0.0005, "pooled": pooled},
                        {"share": 0.01, "pooled": pooled_two},
                    ],
                },
                {"label": "k 0, other settings", "scoring_settings": True, "shares": []},
            ]
        },
    }


def surface_file():
    return {
        "length": "2026-12-18",
        "faces": 2,
        "factor": 1.2732395,
        "assumption": "S_V = (4/pi) L_A holds for random surfaces.",
        "not_computed": "The outer surface is not computed: it needs a pass over the images.",
    }


def cell_score_file():
    return built_cell()["result"]


def folder_with(folder, **files):
    for name, result in files.items():
        write(folder, name, result)
    return folder


def lines(text):
    return [line.removeprefix("- ") for line in text.splitlines()]


def with_verdicts(tmp_path, file=None):
    return folder_with(tmp_path, **{VERDICTS: file or verdicts_file()})


# ---------------------------------------------------------------- test 1: the blocks, by hand


def test_1_prediction_3_says_met_in_how_many_sections_and_marks_the_narrower_that_holds_less(
    tmp_path,
):
    got = lines(text_of(with_verdicts(tmp_path), "prediction 3"))
    assert got[0].startswith(
        "Prediction 3 was met: the guided choice had the narrower range for open cracks in 2 of "
        "3 sections (cycled, stored); 2 were needed."
    )
    assert "Initial section, 10 crops: the median width was 5,000 pixels" in got[1]
    assert "and 1,000 for the random one, so the guided range was not narrower" in got[1]
    assert "in 75.0% of the repeats and the random one in 50.0%" in got[1]
    assert "Cycled section, 11 crops: the median width was 366,497 pixels" in got[2]
    assert "the narrower range held it less often" not in got[2]
    assert "so the guided range was narrower; the guided range held" in got[3]
    assert "in 40.0% of the repeats and the random one in 60.0%; the narrower range" in got[3]
    assert all(f"(`results/{VERDICTS}`," in line for line in got)
    assert all(WORDS in line for line in got[1:])


def test_1_three_blocks_shares_from_corrected_ranges_say_they_are_corrected_towards_the_labels(
    tmp_path,
):
    # Issue 85, A.1: beside every corrected number. The lines that give a share of repeats (or of
    # cases) from corrected ranges: all of "crops that would settle it" (five on the real file:
    # its first line and one for each tolerance), the first two of "verdicts between sections"
    # and the first of "prediction 3". The front page's answer and the moved-edges lines are held
    # word for word by tests/test_report.py and tests/test_front.py.
    folder = with_verdicts(tmp_path)
    for name, count in (
        ("crops that would settle it", None),
        ("verdicts between sections", 2),
        ("prediction 3", 1),
    ):
        got = lines(text_of(folder, name))
        assert len(got) >= 2 or count == 1, name
        for line in got if count is None else got[:count]:
            assert f"({WORDS}) (`results/" in line, (name, line)


def test_1_prediction_3_not_met_is_written_as_a_result_and_not_scored_as_not_scored(tmp_path):
    got = lines(text_of(with_verdicts(tmp_path, verdicts_file(met=False)), "prediction 3"))
    assert got[0].startswith(
        "Prediction 3 was not met: the guided choice had the narrower range for open cracks in "
        "1 of 3 sections (cycled); 2 were needed."
    )
    unscored = verdicts_file()
    unscored["prediction_3"] = {"scored": False, "problems": ["k is 1", "no seed"]}
    text = text_of(with_verdicts(tmp_path / "b", unscored), "prediction 3")
    assert text.startswith("Prediction 3 was not scored: k is 1; no seed")


def test_1_corrected_totals_give_the_first_draw_the_published_total_and_how_often_it_held(
    tmp_path,
):
    got = lines(text_of(with_verdicts(tmp_path), "corrected totals"))
    assert got[0].startswith("The corrected totals are made from the labelled crops alone")
    assert "(k 0), with the log-t range, from 2000 repeated draws of seed 1" in got[0]
    assert got[1].startswith(
        "Initial section, 10 crops, all classes together: the corrected total from the first "
        "draw was 3,000 pixels, a 95% range of 2,000 to 5,000, against the published total of "
        "3,500 pixels; the range held the published total in 93.1% of the 2000 repeats, with a "
        f"median width of 1.37 times the published total ({WORDS})"
    )
    assert got[2].startswith("Cycled section, 11 crops, all classes together:")
    assert got[3].startswith(
        "Over the 16 combinations of section, number of crops and crack class, the range held "
        "the published total in 50.0% to 95.0% of the repeats; the lowest was open cracks in "
        "the initial section at 10 crops; the first draw gave no range in 4 of them"
    )


def test_1_the_verdicts_are_counted_by_answer_at_each_tolerance_and_the_repeats_come_next(
    tmp_path,
):
    got = lines(text_of(with_verdicts(tmp_path), "verdicts between sections"))
    assert got[0].startswith(
        "At the sections' own numbers of crops there are 4 cases (a pair of sections and a "
        "crack class). The answers of the first draw, counted over the cases, were at 10%: "
        '"real difference" in 1, "no difference that matters" in 0, "cannot tell" in 3; at '
        '20%: "real difference" in 1, "no difference that matters" in 0, "cannot tell" in 3 '
        "(each case is one draw)"
    )
    assert got[1].startswith(
        'Over the 2000 repeated draws, the most common answer at 20% was "cannot tell" in 4 of '
        "4 cases, and the share of the repeats that gave it ran from 85.0% to 100.0%"
    )
    assert got[2].startswith(
        "Initial and cycled, all classes: the first draw gave a ratio of 2.00 with a range of "
        "1.50 to 3.00, a real difference with the cycled section higher at 20%, flipping at the "
        'ratios 1.50 and 3.00; over the repeats the answer was "cannot tell" in 85.0% of them '
        f"({WORDS})"
    )
    assert len(got) == 3


def test_1_a_case_is_settled_at_the_smallest_crops_where_one_answer_holds_in_80_percent(tmp_path):
    got = lines(text_of(with_verdicts(tmp_path), "crops that would settle it"))
    assert "given in at least 80% of the 2000 repeats" in got[0]
    assert "The numbers of crops tried are 10, 11, 20" in got[0]
    assert got[1].startswith(
        "At 10%, 1 of 4 cases were settled within 20 crops: initial and cycled, all classes, at "
        "20 crops of each section (real difference, the cycled section higher, in 90.0% of the "
        "repeats)"
    )
    assert got[2].startswith("At 20%, 1 of 4 cases were settled within 20 crops:")


def test_1_a_case_that_never_reaches_80_percent_is_none_and_not_a_guess(tmp_path):
    file = verdicts_file()
    for entry in file["verdicts"]:
        entry["over_repeats"]["shares"] = {k: shares(0.79) for k in ("1.1", "1.2")}
    got = lines(text_of(with_verdicts(tmp_path, file), "crops that would settle it"))
    assert "0 of 4 cases were settled within 20 crops: none (" in got[1]


def test_1_the_cost_lines_count_the_cases_worth_more_imaging_and_call_the_costs_assumptions(
    tmp_path,
):
    got = lines(text_of(with_verdicts(tmp_path), "cost of acting now"))
    assert got[0].startswith(
        "The example costs are assumptions, not measurements: a wrong accept costs 20, a wrong "
        "reject 5 and one more day of imaging 1, in units of one more day of imaging"
    )
    assert got[1].startswith(
        "At 10%, from the first draw, more imaging was worth considering in 2 of the 3 cases "
        "that had a range (initial and cycled, hairline; initial and cycled, all classes); the "
        "other 1 cases had no range and no cost was computed"
    )
    assert "with example costs" in got[1]


def test_1_prediction_1_says_met_or_not_the_shares_against_the_marks_and_the_widths_beside(
    tmp_path,
):
    folder = folder_with(tmp_path, **{"prediction-1.json": prediction_1_file()})
    got = lines(text_of(folder, "prediction 1"))
    assert got[0].startswith(
        "Prediction 1 was not met: 1 of 2 shares passed. A share passes when the corrected range "
        "holds the true total in 92% to 98% of the pooled repeats and the uncorrected range in "
        "below 80%; the prediction needed all 2. Each repeat drew 10 crops, with the log-t range "
        "and k 0"
    )
    assert got[1].startswith(
        "At the share 0.0005 of the area, the corrected range held the true total in 95.1% of "
        "8000 repeats and the uncorrected range in 88.8%, so the share fails on the uncorrected "
        "range; the median width of the range over the true total, in each of the 2 files, was "
        "7.43 to 16.45 for the corrected range and 19.69 to 37.97 for the uncorrected one"
    )
    assert "so the share passes" in got[2]
    assert got[3].startswith(
        "A repeat with no range counts as not holding the true total. The corrected range gave "
        "none in 179, 179 and the uncorrected range in 381, 381 of 8000 repeats, at the shares "
        "0.0005, 0.01"
    )


def test_1_a_percentage_that_ends_in_a_half_is_rounded_up_as_the_table_command_does(tmp_path):
    file = prediction_1_file()
    file["scored"]["shares"][0]["pooled"]["corrected"]["holds"] = 7604  # exactly 95.05 per cent
    file["scored"]["shares"][1]["pooled"]["corrected"]["holds"] = 7600  # exactly 95 per cent
    folder = folder_with(tmp_path, **{"prediction-1.json": file})
    got = lines(text_of(folder, "prediction 1"))
    assert "held the true total in 95.1% of 8000" in got[1]
    assert "held the true total in 95.0% of 8000" in got[2]


def test_1_the_other_correction_is_beside_scores_nothing_and_counts_the_cases_that_differ(
    tmp_path,
):
    folder = folder_with(
        tmp_path,
        **{
            VERDICTS: verdicts_file(),
            report.VERDICTS_K1: beside_file(answer_differs=True),
            "prediction-1.json": prediction_1_file(),
        },
    )
    got = lines(text_of(folder, "the other correction, beside"))
    assert got[0].startswith(
        "The file made with k 1 (shown beside, never scoring) gave, at 20%, the same first-draw "
        "answer as the file made with k 0 in 3 of 4 cases; the cases that differ are initial and "
        'cycled, all classes; the share of its repeats giving "cannot tell" ran from 85.0% to '
        "100.0%"
    )
    assert got[1].startswith("Prediction 3 is not scored from the k 1 file")
    assert got[2].startswith(
        "For Prediction 1, with k 1 (beside, not scoring), the corrected range held the true "
        "total in 72.8%, 97.1% of the pooled repeats at the shares 0.0005, 0.01, inside the "
        "pass mark of 92% to 98% at 1 of 2"
    )


def test_1_prediction_4_says_the_verdict_and_the_cells_and_prints_a_set_sentence_only_if_set(
    tmp_path,
):
    result = cell_score_file()
    folder = folder_with(tmp_path, **{"cell-score.json": result})
    got = lines(text_of(folder, "prediction 4"))
    assert got[0].startswith("Prediction 4 was not met: it holds for a cell when some resistance")
    assert "needed 15 of 3 cells under each way of charging" in got[0]
    assert len(got) == 3
    assert "The rule's own sentence" not in text_of(folder, "prediction 4")
    result["score"]["sentence"] = "the answer depends on the charge current"
    again = folder_with(tmp_path / "b", **{"cell-score.json": result})
    assert 'The rule\'s own sentence: "the answer depends on the charge current"' in text_of(
        again, "prediction 4"
    )


def test_1_the_two_sentences_of_the_plan_are_worked_from_the_rows_and_the_band(tmp_path):
    # Counted by hand from the rows of the built file (tests/test_scored_tables.py: a pair lands
    # at 69 to 79 and 0 to 9). Landings: own-rate, 0.2 and 0.4 ohm in cell 0 without a hold, 0.8
    # in cell 1 without a hold, 0.1 in cell 1 with a hold; fixed-c3, 0.4 in cell 0 with a hold
    # and 0.1 in cell 1 without one: 6. Of them two delivered nothing at C/3 (0.4 ohm in cell 0
    # of each way). Lowest 0.1 and highest 0.8 ohm; over the maker's 0.06 ohm: 1.67 and 13.3.
    folder = folder_with(tmp_path, **{"cell-score.json": cell_score_file()})
    first, second = lines(text_of(folder, "prediction 4, said whatever the score"))
    assert first == (
        "The band for the discharge at C/3 runs from 0% to 9% of the same cell with no added "
        "resistance, so it reaches down to nothing, and a cell that delivers nothing at C/3 "
        "lands: 2 of the 6 resistances that landed, over both ways of charging and both holds, "
        "delivered nothing at C/3 (`results/cell-score.json`, `rows`)."
    )
    assert second == (
        "A resistance between 0.5 and 1 ohm is 8 to 17 times the 60 milliohm that the maker gives "
        "as an upper limit of the impedance at 1 kHz (as the paper quotes it, not checked against "
        "the paper), a different measure from a steady resistance; the resistances that landed "
        "in this run ran from 0.100 to 0.800 ohm, which is 2 to 13 times it "
        "(`results/cell-score.json`, `rows; the plan, section 6, point 7`)."
    )


def test_1_the_exposed_surface_names_the_length_the_factor_the_assumption_and_what_is_not_computed(
    tmp_path,
):
    folder = folder_with(tmp_path, **{report.SURFACE: surface_file()})
    got = lines(text_of(folder, "exposed surface"))
    assert got[0].startswith(
        "The crack lengths already recorded are turned into the surface that the faces of the "
        "cracks expose, with 2 faces for each crack and a factor of 1.273, from the length "
        "measurement named 2026-12-18 (`results/surface.json`"
    )
    assert got[1].startswith("The assumption: S_V = (4/pi) L_A holds for random surfaces (`")
    assert got[2].startswith(
        "Not computed: the outer surface is not computed: it needs a pass over the images (`"
    )


SECOND_HALF = report.BLOCK_NAMES[report.BLOCK_NAMES.index("prediction 1") :]


def test_1_a_missing_file_gives_not_yet_read_for_each_new_block(tmp_path):
    for name in SECOND_HALF:
        text, refused = report.block(name, tmp_path)
        assert text.startswith("not yet read: `results/") and not refused, name
        assert "does not exist" in text, name


@pytest.mark.parametrize("name", SECOND_HALF)
def test_1_a_run_that_did_not_finish_is_refused_for_each_new_block(tmp_path, name):
    for file in report.BLOCKS[name][0]:
        write(tmp_path, file, {}, exit_code=1)
    text, refused = report.block(name, tmp_path)
    assert refused and text.startswith("refused:") and "`results/" in text


@pytest.mark.parametrize("name", SECOND_HALF)
def test_1_a_file_changed_after_it_was_written_is_refused_for_each_new_block(tmp_path, name):
    for file in report.BLOCKS[name][0]:
        write(tmp_path, file, {"a": 1}, sha="0" * 64)
    text, refused = report.block(name, tmp_path)
    assert refused and text.startswith("refused:")


def test_1_every_line_of_every_new_block_names_its_file_on_built_files(tmp_path):
    files = {
        VERDICTS: verdicts_file(),
        report.VERDICTS_K1: beside_file(),
        "prediction-1.json": prediction_1_file(),
        "cell-score.json": cell_score_file(),
        report.SURFACE: surface_file(),
    }
    folder = folder_with(tmp_path, **files)
    for name in SECOND_HALF:
        for line in text_of(folder, name).splitlines():
            assert "`results/" in line, (name, line)


# ---------------------------------------------------------------- test 2: the four predictions


def lay_four(folder, met=(False, False, False, False), exit_code=0):
    built = built_files(met)
    for key, name in front.FILE_NAMES.items():
        write(folder, name, built[key], exit_code=exit_code if key == "cell score" else 0)


def table_of(folder):
    return report.TABLES["four predictions"](folder)


def test_2_the_four_predictions_table_says_met_for_met_and_not_met_for_not_met(tmp_path):
    lay_four(tmp_path, met=(True, False, True, False))
    rows = [r for r in table_of(tmp_path).splitlines() if r.startswith("| Prediction")]
    assert [r.split(" | ")[3] for r in rows] == ["met", "not met", "met", "not met"]


def test_2_a_file_of_a_run_with_a_non_zero_exit_code_is_refused_not_tabled(tmp_path):
    lay_four(tmp_path, exit_code=3)
    with pytest.raises(ValueError):
        table_of(tmp_path)


def test_2_a_missing_file_of_the_four_is_not_found_so_that_the_page_test_skips(tmp_path):
    lay_four(tmp_path)
    (tmp_path / front.FILE_NAMES["prediction 1"]).unlink()
    with pytest.raises(FileNotFoundError):
        table_of(tmp_path)


def test_2_the_table_is_the_front_pages_command_and_not_a_second_one():
    assert "front.predictions_table(front.read_files(folder))" in Path(report.__file__).read_text(
        encoding="utf-8"
    )


# ---------------------------------------------------------------- test 3: the length of the prose


WORDS_AT_MOST = 3000


def words_outside_markers(text: str) -> int:
    """The words of the prose: what is left once the text blocks, the tables, the code and the
    comments are taken out; a link counts the words of its label, not its target."""
    text = TEXT.sub("", text)
    text = TABLE.sub("", text)
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"\]\([^)]*\)", "]", text)
    text = re.sub(r"[#*`\[\]|>-]", " ", text)
    return len(text.split())


def page_of(words: int) -> str:
    return " ".join(["word"] * words) + "\n"


def test_3_the_prose_of_the_report_is_at_most_3000_words():
    assert words_outside_markers(PAGE.read_text(encoding="utf-8")) <= WORDS_AT_MOST


def test_3_the_count_passes_at_3000_and_fails_at_3001_on_a_built_page():
    assert words_outside_markers(page_of(3000)) <= WORDS_AT_MOST
    assert words_outside_markers(page_of(3001)) > WORDS_AT_MOST


def test_3_words_inside_blocks_tables_code_and_comments_are_not_counted():
    inside = (
        "<!-- text: a -->\n" + "x " * 5000 + "\n<!-- end text -->\n"
        "<!-- table: b -->\n" + "| y " * 5000 + "|\n<!-- end table -->\n"
        "```\n" + "z " * 5000 + "\n```\n"
        "<!-- " + "c " * 5000 + " -->\n"
    )
    assert words_outside_markers(page_of(10) + inside) == 10


# ---------------------------------------------------------------- test 4: every link and heading


def slug(heading: str) -> str:
    """The anchor GitHub makes of a heading: lower case, the marks other than hyphens and spaces
    taken out, each space a hyphen."""
    text = re.sub(r"[`*_]", "", heading).strip().lower()
    return re.sub(r"[^\w\- ]", "", text).replace(" ", "-")


def anchors_of(text: str) -> set[str]:
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    return {slug(m) for m in re.findall(r"^#+ +(.+?)\s*#*\s*$", text, flags=re.M)}


def bad_links(text: str, here: Path) -> list[str]:
    bad = []
    for target in re.findall(r"\]\(([^)\s]+)\)", text):
        if target.startswith(("http://", "https://", "mailto:")):
            continue
        name, _, anchor = target.partition("#")
        path = here if not name else (here.parent / name)
        if (
            not path.is_file()
            or anchor
            and anchor not in anchors_of(path.read_text(encoding="utf-8"))
        ):
            bad.append(target)
    return bad


def test_4_every_link_of_the_report_reaches_a_page_and_a_heading_that_exist():
    assert bad_links(PAGE.read_text(encoding="utf-8"), PAGE) == []


def test_4_a_link_to_a_heading_that_is_not_there_is_found(tmp_path):
    (tmp_path / "other.md").write_text("# One\n\n## The second part\n", encoding="utf-8")
    page = tmp_path / "page.md"
    good = "[a](other.md#the-second-part) [b](other.md) [c](#top) [d](https://x.org/y#z)"
    page.write_text("# Top\n" + good, encoding="utf-8")
    assert bad_links(page.read_text(encoding="utf-8"), page) == []
    for bad in ("[a](other.md#the-third-part)", "[a](missing.md)", "[a](#nowhere)"):
        assert bad_links("# Top\n" + bad, page) != [], bad


def test_4_the_report_links_each_page_it_is_written_from():
    text = PAGE.read_text(encoding="utf-8")
    for page in ("blind-labels.md", "verdict.md", "failed-cell.md", "analysis-plan.md"):
        assert f"]({page}" in text, page


# ---------------------------------------------------------------- the words the issue asks for


def test_5_every_corrected_number_says_what_it_is_corrected_towards_on_the_page():
    page = PAGE.read_text(encoding="utf-8")
    for name, text in TEXT.findall(page):
        if name in ("corrected totals", "verdicts between sections", "cost of acting now"):
            for line in text.splitlines()[2 if name == "verdicts between sections" else 1 :]:
                assert WORDS in line, (name, line[:80])
    for name, text in TABLE.findall(page):
        if name.startswith(("corrected totals", "verdicts between sections", "cost of acting")):
            assert WORDS in text, name


def test_5_the_rule_of_the_first_tile_is_quoted_from_the_page_that_holds_it_not_retyped():
    page = PAGE.read_text(encoding="utf-8")
    part = page.split("**A rule that decides many labels.**")[1].split("\n\n")[0]
    quotes = re.findall(r"\"([^\"]{20,})\"", part)
    assert len(quotes) == 2
    source = " ".join((DOCS / "blind-labels.md").read_text(encoding="utf-8").split())
    for quote in quotes:
        assert quote.rstrip(".") in source, quote


def test_5_the_page_names_the_three_first_budget_files_and_links_the_page_that_sets_them_aside():
    page = PAGE.read_text(encoding="utf-8")
    study_two = page.split("## Study 2")[1].split("\n## ")[0]
    for name in (
        "budget-initial.20261220T103449+0800.json",
        "budget-cycled.20261220T103725+0800.json",
        "budget-stored.20261220T105344+0800.json",
    ):
        assert f"`{name}`" in study_two, name
    assert "](error-budget.md" in study_two


def test_5_the_page_says_no_cause_is_stated_or_ranked_and_that_it_is_one_cell():
    page = PAGE.read_text(encoding="utf-8")
    assert "states no cause of the stored cell's failure and ranks none of the explanations" in page
    assert "It is one cell." in page


def test_5_the_fragile_naming_rule_is_in_the_failed_cell_pages_own_words():
    page = PAGE.read_text(encoding="utf-8")
    source = (DOCS / "failed-cell.md").read_text(encoding="utf-8")
    assert "The rule is fragile" in page and "The rule is fragile" in source


def test_6_the_command_takes_the_new_blocks_by_name(tmp_path):
    out = tmp_path / "t.md"
    args = ["report-text", "--results", str(tmp_path / "r"), "--only", "prediction 4", "--out"]
    assert cli.main([*args, str(out)]) == 0
    assert "<!-- text: prediction 4 -->\nnot yet read:" in out.read_text(encoding="utf-8")


# ---------------------------------------------------------------- the empty results folder


def test_7_with_an_empty_results_folder_every_page_comparison_would_skip_and_none_would_fail(
    tmp_path,
):
    empty = tmp_path / "empty"
    empty.mkdir()
    for name in report.BLOCK_NAMES:
        text, refused = report.block(name, empty)
        assert text.startswith("not yet read") and not refused, name
    for make in report.TABLES.values():
        with pytest.raises((FileNotFoundError, OSError)):
            make(empty)
