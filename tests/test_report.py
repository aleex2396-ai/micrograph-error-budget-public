"""The report (`docs/report.md`), the whole report: its sentences, its tables and its rules.

Three kinds of test, each able to fail:

- the page against the real results files: every `text` block and every table between markers is
  compared, byte for byte, with the command that writes it; where a results file is not there the
  test is skipped with the reason, and a run that reports a skip has not checked the page;
- `errorbudget report-text` on files built by hand under pytest's temporary folder, in the shape of
  each recorded file, small enough to work out in the comment beside it: each sentence equals a
  hand-written sentence, an absent file gives "not yet read", a file of a run that did not finish
  (or one changed after it was written) is refused;
- the rules about the page, tried on built text as well as on the real page: no digit typed outside
  a block, every line of a block names its file, every link reaches a page.

No test here runs a model, a simulation or a scoring command; the real results are only read.
"""

import json
import re
from pathlib import Path

import pytest
from test_front import built_files

from errorbudget import cli, front, paths, report
from errorbudget.record import output_hash

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs" / "report.md"
TEXT = re.compile(r"<!-- text: (.+?) -->\n(.*?)\n<!-- end text -->", re.S)
TABLE = re.compile(r"<!-- table: (.+?) -->\n(.*?)\n<!-- end table -->", re.S)
LINK = re.compile(r"\]\(([^)\s]+)\)")


# ---------------------------------------------------------------- the rules, as functions of text


def figures_outside_markers(text: str) -> list[str]:
    """The digits left on the page once the blocks, the tables, the code, the link targets, the
    names (`Prediction 2`, `Study 1`), the dates (a day, a month and a year; a year, a month and a
    day) and the section numbers that follow a link are taken out. A year alone is not taken out:
    "over 2000 repeats" is a figure. Neither is a section number that follows no link."""
    text = TEXT.sub("", text)
    text = TABLE.sub("", text)
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    text = re.sub(r"`[^`]*`", "", text)
    text = re.sub(r"(\]\([^)]*\)),? [Ss]ection \d+(?:, point \d+)?", r"\1", text)
    text = re.sub(r"\]\([^)]*\)", "]", text)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    months = "January|February|March|April|May|June|July|August|September|October|November|December"
    text = re.sub(rf"\b\d{{1,2}} (?:{months}) (?:19|20)\d\d\b", "", text)
    text = re.sub(r"\b(?:19|20)\d\d-\d\d-\d\d\b", "", text)
    text = re.sub(r"\b(?:Prediction|Study) \d\b", "", text)
    return re.findall(r"\S*\d\S*", text)


def lines_without_a_file(blocks: dict[str, str]) -> list[str]:
    """The lines of the blocks that name no results file and are not a 'not yet read' or a
    refusal."""
    left = []
    for name, text in blocks.items():
        if text.startswith(("not yet read", "refused")):
            continue
        left += [f"{name}: {line}" for line in text.splitlines() if "`results/" not in line]
    return left


# ---------------------------------------------------------------- built files


def write(folder: Path, name: str, result, exit_code: int = 0, sha: str | None = None) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    record = {
        "exit_code": exit_code,
        "output_sha256": output_hash(result) if sha is None else sha,
        "result": result,
    }
    (folder / name).write_text(json.dumps(record), encoding="utf-8")


def text_of(folder: Path, name: str) -> str:
    text, refused = report.block(name, folder)
    assert not refused, text
    return text


COARSEN = {
    "score": {
        "scored_by": "average",
        "types_passing": 1,
        "prediction_met": False,
        "average": {"types": {"a": {}, "b": {}, "c": {}}},
    }
}


def test_2_prediction_2_is_written_from_the_score_in_the_file_and_names_it(tmp_path):
    write(tmp_path, "coarsen-read.json", COARSEN)
    assert text_of(tmp_path, "prediction 2") == (
        "Prediction 2 was not met: 1 of 3 crack types passed. A type passes when the limit for "
        "length lies at least 2 steps of the pixel grid beyond the limit for area; the "
        "prediction needed 2 of 3 types, scored on the average reading "
        "(`results/coarsen-read.json`, `score`)."
    )
    met = json.loads(json.dumps(COARSEN))
    met["score"].update(prediction_met=True, types_passing=3)
    write(tmp_path, "coarsen-read.json", met)
    assert text_of(tmp_path, "prediction 2").startswith("Prediction 2 was met: 3 of 3 crack types")


def test_2_the_answer_is_the_front_pages_answer_with_the_four_files_named(tmp_path):
    for key, name in front.FILE_NAMES.items():
        write(tmp_path, name, built_files()[key])
    assert text_of(tmp_path, "answer") == (
        "Two sections of one published dataset, the initial and the cycled, with 10 and 11 "
        "labelled crops and a tolerance of 20%: open cracks, real difference, section B higher; "
        "hairline cracks, no difference that matters. Each answer is from the first of the 2000 "
        "repeated draws, as the plan fixes it; 10.0% and 20.0% of the draws give the same "
        "answer (corrected towards the dataset's published labels, not towards the truth). All 4 "
        "predictions were scored once and 0 were met; a prediction not met is a result. (Files: "
        "`results/coarsen-read.json`, `results/prediction-1.json`, "
        "`results/section-verdicts-k0-log-t-initial-cycled-stored.json`, "
        "`results/cell-score.json`.)"
    )


def test_2_the_limits_for_imaging_are_written_kind_by_kind_with_below_and_at_least(tmp_path):
    asked = {
        "pixel size": ("below", None, None, [32.0, 45.0]),
        "blur": ("at", 1, 1.0, [0.5, 1.0]),
        "noise": ("at", 0, 5.0, [5.0, 10.0]),
        "low_contrast": ("none", None, None, [0.25, 0.5]),
        "streaks": ("at_least", 1, 20.0, [10.0, 20.0]),
        "stripes": ("at_least", 1, 10.0, [5.0, 10.0]),
    }
    kinds = {
        k: {"strengths": s, "asked": {"status": a, "index": i, "strength": v}}
        for k, (a, i, v, s) in asked.items()
    }
    write(
        tmp_path,
        "limits.json",
        {"asked_from": "the stricter of two sections", "rule": "a rule", "kinds": kinds},
    )
    f = " (`results/limits.json`, `kinds.{}.asked`)."
    assert text_of(tmp_path, "limits for imaging") == "\n".join(
        [
            "The limits for imaging are, for each fault, the stricter of two sections; the rule "
            "is: a rule (`results/limits.json`, `asked_from, rule`).",
            "- Pixel size (nm): below 32" + f.format("pixel size"),
            "- Blur (pixels of extra blur): 1" + f.format("blur"),
            "- Noise (grey levels): 5" + f.format("noise"),
            "- Low contrast (share): n/a" + f.format("low_contrast"),
            "- Streaks (grey levels): at least 20" + f.format("streaks"),
            "- Stripes (grey levels): at least 10" + f.format("stripes"),
        ]
    )


def moves(**counts):
    """One reading's moves: each type's pixels by the type they are marked as."""
    empty = {"in_grain": 0, "hairline": 0, "open": 0, "none": 0}
    return {c: {**empty, **counts.get(c, {})} for c in ("in_grain", "hairline", "open")}


def test_2_crack_types_names_the_largest_move_of_each_type_and_the_reading(tmp_path):
    # in-grain: 10 of 100 pixels go to hairline under noise-5 and none under the other reading;
    # hairline: 100 pixels, none move; open: no pixel is marked at all
    readings = {
        "noise-5": {
            "moves": moves(in_grain={"in_grain": 90, "hairline": 10}, hairline={"hairline": 100})
        },
        "blur-1": {"moves": moves(in_grain={"in_grain": 100}, hairline={"hairline": 100})},
    }
    write(tmp_path, "transitions.json", {"over_sections": {"readings": readings}})
    f = " (`results/transitions.json`, `over_sections.readings`)."
    assert text_of(tmp_path, "crack types") == "\n".join(
        [
            "- In-grain: the largest move into another type is to hairline, 10.0% of the pixels "
            "marked in-grain at full sharpness, under `noise-5`" + f,
            "- Hairline: no pixel marked hairline at full sharpness moved into another type "
            "under any reading" + f,
            "- Open: no pixel was marked open at full sharpness" + f,
        ]
    )


def test_2_look_alikes_are_counted_by_kind_and_said_to_be_sorted_by_a_rule(tmp_path):
    kinds = {
        "gap_between_particles": {"count": 7},
        "enclosed": {"count": 5},
        "dead_end": {"count": 3},
        "wide_enclosed": {"count": 1},
    }
    write(
        tmp_path,
        "look-alikes.json",
        {
            "rule": "sorted by a rule, not checked by a person",
            "over_sections": {"sections": ["initial", "cycled"], "kinds": kinds},
        },
    )
    assert text_of(tmp_path, "look-alikes") == (
        "The dark features that are not labelled cracks, sorted by a rule, not checked by a "
        "person, number 7 (gap between particles); 5 (enclosed: pore or pulled-out grain, not "
        "told apart); 3 (dead end); 1 (wide enclosed dark region), over the initial and cycled "
        "sections together (`results/look-alikes.json`, `rule, over_sections.kinds`)."
    )


def test_2_real_and_drawn_cracks_give_the_share_found_and_the_conditions_that_held(tmp_path):
    def line(found, holds):
        return {
            "0 to 99 px": {
                "full_sharpness": {"found": found},
                "conditions": {f"c{i}": {"holds": h} for i, h in enumerate(holds)},
            }
        }

    found = {
        "real": line(0.8, [True, True, False, True]),
        "copied": line(0.9, [True, False, False, True]),
        "new": line(0.5, [True, True, True, True]),
    }
    write(
        tmp_path,
        "detect-conditions.json",
        {
            "over_sections": {
                "sections": ["initial", "cycled"],
                "cracks_read": 40,
                "cracks_standing_alone": 100,
                "found": found,
            }
        },
    )
    f = " (`results/detect-conditions.json`, `over_sections.found.<line>.0 to 99 px.{}`)."
    assert text_of(tmp_path, "real and drawn cracks") == "\n".join(
        [
            "- At full sharpness, in the initial and cycled sections together, the model found "
            "80.0% of the real cracks, 50.0% of the drawn cracks of new paths, 90.0% of the drawn "
            "cracks copied from real ones, from the 40 cracks read of the 100 that stand alone"
            + f.format("full_sharpness"),
            "- The number of conditions at which the share found stayed within 0.75 to 1.25 of "
            "its full-sharpness value was 3 of 4 for the real cracks, 4 of 4 for the drawn "
            "cracks of new paths, 2 of 4 for the drawn cracks copied from real ones"
            + f.format("conditions"),
        ]
    )


SECOND = {
    "accept": {
        "statement": (
            "checked against limits made for crack measurement on another laboratory's images"
        ),
        "headline": "returned: pixel size not given",
        "limits": {
            "pixel_size_nm": {"limit": 22.28, "direction": "most", "unit": "nm"},
            "contrast_grey": {"limit": 141.75, "direction": "least", "unit": "grey levels"},
        },
    },
    "agreement": {"threshold_pore_share": 0.2, "segmentation_pore_share": 0.06, "dice": 0.444},
    "under_conditions": {
        "band": [0.75, 1.25],
        "conditions": {"a": {"holds": True}, "b": {"holds": False}, "c": {"holds": True}},
    },
}


def test_2_the_second_image_is_written_from_its_verdict_agreement_and_conditions(tmp_path):
    write(tmp_path, "nmc811.json", SECOND)
    assert text_of(tmp_path, "second image") == "\n".join(
        [
            "- Checked against limits made for crack measurement on this dataset's images, the "
            "second image (from another laboratory) was returned: pixel size not given "
            "(`results/nmc811.json`, `accept.statement, accept.headline`).",
            "- Its pore share by a threshold was 0.200 against 0.060 by the published "
            "segmentation, with a Dice score of 0.44 (`results/nmc811.json`, `agreement`).",
            "- The pore share stayed within 0.75 to 1.25 of its untouched value in 2 of 3 "
            "conditions (`results/nmc811.json`, `under_conditions.conditions`).",
        ]
    )


def test_2_accept_or_return_says_what_an_image_is_returned_for_and_what_the_baseline_was(tmp_path):
    write(tmp_path, "nmc811.json", SECOND)
    write(
        tmp_path,
        "accept-baseline.json",
        {"sections": {"initial": {"tiles": 48}, "cycled": {"tiles": 47}}},
    )
    assert text_of(tmp_path, "accept or return") == "\n".join(
        [
            "- The accept-or-return check measured 48 tiles of the initial section and 47 tiles "
            "of the cycled section (images only) for its baseline "
            "(`results/accept-baseline.json`, `sections`).",
            "- It returns an image for: pixel size above 22.28 nm; contrast below 141.75 grey "
            "levels (`results/nmc811.json`, `accept.limits`).",
        ]
    )


# ---------------------------------------------------------------- the budgets
#
# Every section holds, for each of count, length and area and each crack class, three random lines
# (area imaged 0.10, 0.12 and 0.14 for the initial, cycled and stored section; between seeds 0.05;
# the dataset's own repeat 0.30, the same in every section), combined to 0.40, 0.42 and 0.44 (0.20,
# 0.22 and 0.24 without the repeat). The label-edge lines of the open class are half those of the
# other two, so each spread has two ends.

NAMES = ("initial", "cycled", "stored")
CRACKS = ("in_grain", "hairline", "open")
MEASURES = ("count", "length", "area")
SETTINGS = ("-1 px", "-0.5 px", "+0.5 px", "+1 px")
REPEAT = "labelling, the dataset's own repeat"


def budget(section, shifts, redrawn, extra=0.0):
    """shifts: for each measure, the values of the four shifts of a class that is not open;
    redrawn: the same for the re-drawing, by crack."""
    n = NAMES.index(section)
    lines = []
    for m in MEASURES:
        for c in CRACKS:
            half = 0.5 if c == "open" else 1.0

            def line(name, kind, value, setting=None, m=m, c=c):
                return {
                    "measure": m,
                    "crack": c,
                    "name": name,
                    "kind": kind,
                    "value": value,
                    "setting": setting,
                    "reason": None,
                }

            lines += [
                line("area imaged", "random", 0.10 + 0.02 * n),
                line("segmentation, between seeds", "random", 0.05),
                line(REPEAT, "random", 0.30),
                *(
                    line("label edges", "bias", v * half, s)
                    for s, v in zip(SETTINGS, shifts[m], strict=True)
                ),
                line("label edges, re-drawing at zero shift", "bias", redrawn[c]),
            ]
    for name, reason in (("a new reader", "no new labels"), ("settings", "a later piece")):
        lines.append(
            {
                "measure": "count",
                "crack": "open",
                "name": name,
                "kind": "not measured",
                "value": None,
                "setting": None,
                "reason": reason,
            }
        )
    combined = {
        m: {
            c: {"value": 0.40 + 0.02 * n + extra, "without_repeat": 0.20 + 0.02 * n} for c in CRACKS
        }
        for m in MEASURES
    }
    return {
        "section": section,
        "lines": lines,
        "combined": combined,
        "blocks": 8,
        "layout": {"width": 2048},
        "seeds": [0, 1, 2],
    }


SHIFTS = {
    "count": (0.10, 0.05, -0.03, -0.20),
    "length": (-0.10, -0.10, -0.10, -0.10),
    "area": (-0.30, -0.15, 0.15, 0.30),
}
REDRAWN = {"in_grain": -0.02, "hairline": -0.01, "open": -0.015}


def write_budgets(folder, outside, inside=0.02):
    """Six files: the default length, and `2026-12-20` with the half-pixel rows at `outside`
    (outward) and `inside` of the class that is not open."""
    for s in NAMES:
        write(folder, f"budget-{s}.json", budget(s, SHIFTS, REDRAWN))
        beside = {**SHIFTS, "length": (-0.10, inside, outside, -0.10)}
        write(folder, f"budget-{s}-length-2026-12-20.json", budget(s, beside, REDRAWN, 0.002))


def test_2_the_largest_line_is_the_dataset_own_repeat_and_then_the_area_imaged(tmp_path):
    write_budgets(tmp_path, 0.12)
    files = (
        "`results/budget-initial.json`, `results/budget-cycled.json`, `results/budget-stored.json`"
    )
    assert text_of(tmp_path, "largest lines") == "\n".join(
        [
            "- In each of the 27 cases (each crack class and measure, in each section), the "
            "largest random line is: labelling, the dataset's own repeat in 27; that line is "
            "measured once, on the cycled section's first hand labels, and is the same figure in "
            f"every section ({files}, `result.lines`).",
            "- Leaving out the dataset's own repeat, the largest random line is: area imaged in "
            f"27 ({files}, `result.lines`).",
            "- The combined random lines run from 40.0% to 44.0%, and, without the dataset's "
            f"own repeat, from 20.0% to 24.0% ({files}, `result.combined`).",
        ]
    )


def test_2_a_changed_random_line_changes_which_is_largest_and_the_sentence(tmp_path):
    write_budgets(tmp_path, 0.12)
    changed = budget("cycled", SHIFTS, REDRAWN)
    for line in changed["lines"]:
        if line["measure"] == "area" and line["crack"] == "open" and line["name"] == "area imaged":
            line["value"] = 0.40
    write(tmp_path, "budget-cycled.json", changed)
    text = text_of(tmp_path, "largest lines")
    assert "labelling, the dataset's own repeat in 26, area imaged in 1" in text
    assert "is the same figure in every section" in text
    # the repeat line made different in one section: no longer said to be the same figure
    changed["lines"][2]["value"] = 0.31
    write(tmp_path, "budget-cycled.json", changed)
    assert "the same figure" not in text_of(tmp_path, "largest lines")


def test_2_the_blocks_behind_each_spread_and_what_was_not_measured_are_read_from_the_file(tmp_path):
    write_budgets(tmp_path, 0.12)
    assert text_of(tmp_path, "blocks behind each spread").splitlines()[2] == (
        "- The stored section's spreads rest on 8 blocks of 2048 columns and 3 seeds "
        "(`results/budget-stored.json`, `result.blocks, result.layout.width, result.seeds`)."
    )
    assert text_of(tmp_path, "not measured") == (
        "Not measured: a new reader (no new labels); settings (a later piece) "
        "(`results/budget-initial.json`, `result.lines (not measured)`)."
    )


def test_2_the_area_line_is_given_as_a_spread_with_signs_over_the_nine_cases(tmp_path):
    write_budgets(tmp_path, 0.12)
    files = (
        "`results/budget-initial.json`, `results/budget-cycled.json`, `results/budget-stored.json`"
    )
    assert text_of(tmp_path, "label edges, area") == "\n".join(
        [
            "- Moving every label edge changes the area, over the nine cases of the three "
            "sections and three classes, by (shift: change) -1 px: -30.0% to -15.0%; "
            "-0.5 px: -15.0% to -7.5%; +0.5 px: +7.5% to +15.0%; +1 px: +15.0% to +30.0% "
            f"({files}, `result.lines (label edges)`).",
            "- The re-drawing of the label alone, at zero shift, changes the area by -2.0% to "
            f"-1.0% ({files}, `result.lines (label edges, re-drawing at zero shift)`).",
        ]
    )


def test_2_a_re_drawing_that_rounds_to_zero_is_printed_without_a_sign(tmp_path):
    # the largest re-drawing value is -0.0004: it rounds to zero and is not "+0.0%"
    for s in NAMES:
        write(tmp_path, f"budget-{s}.json", budget(s, SHIFTS, {**REDRAWN, "open": -0.0004}))
    again = text_of(tmp_path, "label edges, area").splitlines()[1]
    assert "changes the area by -2.0% to 0.0% (" in again
    assert "+0.0%" not in again and "-0.0%" not in again
    assert [report._percent(v, signed=True) for v in (0.0004, -0.0004, 0.0006, -0.0006)] == [
        "0.0%",
        "0.0%",
        "+0.1%",
        "-0.1%",
    ]


def test_2_the_largest_lines_name_the_cases_that_are_not_the_most_common_winner(tmp_path):
    write_budgets(tmp_path, 0.12)
    changed = budget("cycled", SHIFTS, REDRAWN)
    for line in changed["lines"]:
        if line["measure"] == "area" and line["crack"] == "open" and line["name"] == "area imaged":
            line["value"] = 0.01  # below the 0.05 between seeds
        if (
            line["measure"] == "count"
            and line["crack"] == "in_grain"
            and line["name"] == "area imaged"
        ):
            line["value"] = 0.01
    write(tmp_path, "budget-cycled.json", changed)
    second = text_of(tmp_path, "largest lines").splitlines()[1]
    assert "area imaged in 25, segmentation, between seeds in 2 (" in second
    assert "the 2: cycled section, count, in-grain; cycled section, area, open" in second


def test_2_the_length_line_is_not_readable_when_the_rule_is_not_met(tmp_path):
    # with the length of 2026-12-20 the half-pixel rows are -0.12 outward... here 0.12 and 0.02
    write_budgets(tmp_path, 0.12)
    default = ", ".join(f"`results/budget-{s}.json`" for s in NAMES)
    beside = ", ".join(f"`results/budget-{s}-length-2026-12-20.json`" for s in NAMES)
    assert text_of(tmp_path, "label edges, length") == "\n".join(
        [
            "- With the default length measurement, the length line at the four shifts is "
            "-10.0% to -5.0% against the label re-drawn at zero shift, and is below it in 36 of "
            "36 cases; the re-drawing alone changes the length by -2.0% to -1.0% "
            f"({default}, `result.lines (label edges, length)`).",
            "- With the length of 2026-12-20, the length line at half a pixel outward and inward "
            "is +1.0% to +12.0% against the label re-drawn, over 18 cases "
            f"({beside}, `result.lines (label edges, length)`).",
            "- The rule fixed before that run asked whether these lay within 5% in all three "
            "sections: it was not met, so the line is not readable, cause not established "
            f"({default}, {beside}, `result.lines`).",
            "- The expectation of the scope, that length and count barely move with the label "
            "edge, is not shown for length: the length line cannot be read as the effect of "
            "moving an edge (`results/budget-initial.json`, `result.lines`).",
            "- The count line at the four shifts runs from -20.0% to +10.0% "
            f"({default}, `result.lines (label edges, count)`).",
        ]
    )


def test_2_the_length_line_names_the_default_measurement_when_the_rule_is_met(tmp_path):
    write_budgets(tmp_path, 0.04, inside=-0.05)  # 0.05 on the edge of the rule: within
    text = text_of(tmp_path, "label edges, length")
    assert "it was met, so the cause is the default length measurement" in text
    assert "not shown for length" not in text
    write_budgets(tmp_path, 0.0501, inside=-0.05)  # the class that is not open, a hair beyond
    assert "it was not met" in text_of(tmp_path, "label edges, length")


def test_2_the_length_beside_is_the_largest_gap_of_the_combined_lines_in_points(tmp_path):
    write_budgets(tmp_path, 0.12)
    files = ", ".join(f"`results/budget-{s}-length-2026-12-20.json`" for s in NAMES)
    assert text_of(tmp_path, "length of 2026-12-20, beside") == (
        "With the length of 2026-12-20, the combined random lines differ from those of the "
        "default length by at most 0.2 percentage points over 27 cases "
        f"({files}, `result.combined`)."
    )


# ---------------------------------------------------------------- the verdicts with edges moved


def row(kind, cannot, differs=()):
    return {
        "kind": kind,
        "over_repeats": {
            "repeats": 2000,
            "shares": {
                "1.2": {
                    "real difference": round(1 - cannot, 3),
                    "no difference that matters": 0.0,
                    "cannot tell": cannot,
                }
            },
        },
        "differs_from_zero_shift": {"differs": bool(differs), "tolerances": list(differs)},
    }


def shifted_file():
    one = lambda extra: [  # noqa: E731
        row("published", 0.90),
        row("base", 0.90),
        row("both", 0.80, ["1.3"]),
        row("one", 0.95, extra),
    ]
    return {"verdicts": {"in_grain": one(["1.5"]), "open": one([])}}


def test_2_the_moved_edges_give_the_repeats_beside_the_first_draw(tmp_path):
    write(tmp_path, "shifted-verdicts-initial-cycled.json", shifted_file())
    f = " (`results/shifted-verdicts-initial-cycled.json`, `result.verdicts`)."
    assert text_of(tmp_path, "label edges moved, verdicts") == "\n".join(
        [
            "- At 20%, the most common answer over the repeats is the zero-shift row's answer "
            "in 8 of 8 rows (each class, as published, re-drawn, and every shift) (corrected "
            "towards the dataset's published labels, not towards the truth)" + f,
            "- In-grain: the first draw gives a different answer from the zero-shift row, at at "
            "least one tolerance, in 2 of 2 rows with moved edges; over the 2000 repeats, "
            '"cannot tell" is the answer at 20% in 90.0% of the repeats of the zero-shift row, '
            "and in 80.0% to 95.0% of the repeats across all 4 rows (corrected towards the "
            "dataset's published labels, not towards the truth)" + f,
            "- Open: the first draw gives a different answer from the zero-shift row, at at "
            "least one tolerance, in 1 of 2 rows with moved edges; over the 2000 repeats, "
            '"cannot tell" is the answer at 20% in 90.0% of the repeats of the zero-shift row, '
            "and in 80.0% to 95.0% of the repeats across all 4 rows (corrected towards the "
            "dataset's published labels, not towards the truth)" + f,
        ]
    )


def test_2_a_row_where_most_repeats_give_another_answer_is_counted_apart(tmp_path):
    made = shifted_file()
    made["verdicts"]["open"][2] = row("both", 0.40)  # most repeats now say real difference
    write(tmp_path, "shifted-verdicts-initial-cycled.json", made)
    assert "in 7 of 8 rows (each class" in text_of(tmp_path, "label edges moved, verdicts")


# ---------------------------------------------------------------- a file that is absent or refused


def test_2_an_absent_file_gives_not_yet_read_for_each_file_that_is_missing(tmp_path):
    assert report.block("prediction 2", tmp_path) == (
        "not yet read: `results/coarsen-read.json` does not exist.",
        False,
    )
    write(tmp_path, "accept-baseline.json", {"sections": {}})
    assert report.block("accept or return", tmp_path)[0] == (
        "not yet read: `results/nmc811.json` does not exist."
    )
    made, bad = report.blocks(tmp_path)
    assert bad == [] and set(made) == set(report.BLOCK_NAMES)
    assert all(t.startswith("not yet read") for t in made.values())


def test_2_a_file_of_a_run_that_did_not_finish_is_refused_with_a_sentence(tmp_path):
    write(tmp_path, "coarsen-read.json", COARSEN, exit_code=1)
    assert report.block("prediction 2", tmp_path) == (
        "refused: `results/coarsen-read.json` records a run that did not finish, so it is not read",
        True,
    )
    write(tmp_path, "coarsen-read.json", None)  # no result at all
    assert report.block("prediction 2", tmp_path)[1] is True


def test_2_a_file_changed_after_it_was_written_is_refused(tmp_path):
    write(tmp_path, "coarsen-read.json", COARSEN, sha="0" * 64)
    text, refused = report.block("prediction 2", tmp_path)
    assert refused and "was changed after it was written" in text


def test_2_a_refused_file_makes_the_command_exit_with_1_and_names_it(tmp_path, capsys):
    results = tmp_path / "results"  # the output lies beside it, not inside it
    write(results, "coarsen-read.json", COARSEN, exit_code=2)
    out = tmp_path / "elsewhere" / "t.md"
    out.parent.mkdir()
    code = cli.main(
        ["report-text", "--results", str(results), "--only", "prediction 2", "--out", str(out)]
    )
    assert code == 1
    assert "prediction 2: refused:" in capsys.readouterr().err
    assert "refused: `results/coarsen-read.json`" in out.read_text(encoding="utf-8")


def test_2_the_command_prints_marked_blocks_and_refuses_an_unknown_block(tmp_path, capsys):
    write(tmp_path, "coarsen-read.json", COARSEN)
    assert cli.main(["report-text", "--results", str(tmp_path), "--only", "prediction 2"]) == 0
    shown = capsys.readouterr().out
    assert dict(TEXT.findall(shown)) == {"prediction 2": text_of(tmp_path, "prediction 2")}
    assert cli.main(["report-text", "--results", str(tmp_path), "--only", "no such block"]) == 1
    assert "no such block" in capsys.readouterr().err


# ------------------------------------------------------------ 4. nothing into the results folder


def test_4_the_command_refuses_to_write_inside_the_results_folder(tmp_path, monkeypatch):
    results = tmp_path / "results"
    results.mkdir()
    monkeypatch.setattr(paths, "RESULTS", results)
    inside = results / "report-test-must-not-exist.md"
    assert cli.main(["report-text", "--out", str(inside)]) == 1
    assert not inside.exists()
    nested = results / "sub" / "t.md"
    assert cli.main(["report-text", "--out", str(nested)]) == 1
    assert not nested.exists() and sorted(p.name for p in results.iterdir()) == []


def test_4_the_command_refuses_to_write_inside_a_folder_given_with_results(tmp_path):
    folder = tmp_path / "r"
    folder.mkdir()
    for inside in (folder / "x.md", folder / "sub" / "x.md"):
        assert cli.main(["report-text", "--results", str(folder), "--out", str(inside)]) == 1
        assert not inside.exists()
    assert list(folder.iterdir()) == []
    outside = tmp_path / "x.md"
    assert cli.main(["report-text", "--results", str(folder), "--out", str(outside)]) == 0
    assert outside.exists()


def test_4_the_command_writes_a_file_outside_the_results_folder(tmp_path, monkeypatch):
    results = tmp_path / "results"
    results.mkdir()
    monkeypatch.setattr(paths, "RESULTS", results)
    out = tmp_path / "t.md"
    assert cli.main(["report-text", "--out", str(out)]) == 0
    assert set(dict(TEXT.findall(out.read_text(encoding="utf-8")))) == set(report.BLOCK_NAMES)
    assert list(results.iterdir()) == []


# ------------------------------------------------------------ 3. no figure typed outside markers


def test_3_the_report_holds_no_figure_outside_its_markers():
    assert figures_outside_markers(PAGE.read_text(encoding="utf-8")) == []


def test_3_a_figure_typed_in_a_sentence_is_found_and_names_and_code_are_not():
    allowed = (
        "See Prediction 2 and Study 1, written on 21 December 2026 and by the length of "
        "2026-12-20, [a page](docs/p2.md), section 8, and [another](p.md), section 9, point 5, "
        "and `uv run x --length 2026-12-20` and\n```bash\nuv sync 1.2\n```\n"
        "<!-- text: a -->\n12 and 3.4\n<!-- end text -->\n"
        "<!-- table: b -->\n| 5 | 6 |\n<!-- end table -->\n"
    )
    assert figures_outside_markers(allowed) == []
    for typed in (
        "It held in 88% of repeats.",
        "About 3 sections.",
        "Version 2 of it.",
        "Prediction 2 met in 3 of 3.",
        "A pixel of 22.28 nm.",
        "Over 2000 repeats.",
        "Written in 2026.",
        "In section 12.",
        "As the plan says in section 8.",
    ):
        assert figures_outside_markers(allowed + typed), typed


def test_3_every_line_of_every_block_on_the_page_names_its_file():
    blocks = dict(TEXT.findall(PAGE.read_text(encoding="utf-8")))
    assert blocks and lines_without_a_file(blocks) == []


def test_3_a_line_that_names_no_file_is_found_and_a_refusal_is_not():
    assert lines_without_a_file({"a": "- one (`results/x.json`, `f`).\n- two."}) == ["a: - two."]
    assert lines_without_a_file({"a": "not yet read: `results/x.json` does not exist."}) == []
    assert lines_without_a_file({"a": "refused: it is not read"}) == []


def test_3_every_block_built_by_the_command_names_its_file(tmp_path):
    write(tmp_path, "coarsen-read.json", COARSEN)
    write(tmp_path, "nmc811.json", SECOND)
    write(tmp_path, "accept-baseline.json", {"sections": {"initial": {"tiles": 4}}})
    write_budgets(tmp_path, 0.12)
    made, bad = report.blocks(tmp_path)
    assert bad == [] and lines_without_a_file(made) == []
    assert made["prediction 2"].startswith("Prediction 2 was")
    assert made["accept or return"].startswith("- The accept-or-return")


# ---------------------------------------------------------------- 1. the page against the files

_REAL: dict = {}


def real_block(name: str) -> str:
    text, refused = report.block(name)
    if text.startswith("not yet read"):
        pytest.skip(f"a results file is not here: {text}")
    assert not refused, text
    return text


def real_table(name: str) -> str:
    if name not in _REAL:
        try:
            _REAL[name] = report.TABLES[name](None)
        except (FileNotFoundError, OSError) as missing:
            pytest.skip(f"a results file is not here: {missing}")
    return _REAL[name]


def test_1_the_page_holds_each_block_and_table_once_in_the_order_of_the_commands():
    page = PAGE.read_text(encoding="utf-8")
    assert [n for n, _ in TEXT.findall(page)] == list(report.BLOCK_NAMES)
    assert [n for n, _ in TABLE.findall(page)] == list(report.TABLES)


@pytest.mark.parametrize("name", report.BLOCK_NAMES)
def test_1_every_text_block_is_the_commands_output_byte_for_byte(name):
    on_page = dict(TEXT.findall(PAGE.read_text(encoding="utf-8")))
    assert on_page[name] == real_block(name), f"the block {name!r} is not the command's output"


@pytest.mark.parametrize("name", list(report.TABLES))
def test_1_every_table_is_the_table_commands_output_byte_for_byte(name):
    on_page = dict(TABLE.findall(PAGE.read_text(encoding="utf-8")))
    assert on_page[name] == real_table(name), f"the table {name!r} is not the command's output"


def test_1_one_digit_typed_differently_on_the_page_fails_the_comparison(tmp_path):
    write(tmp_path, "coarsen-read.json", COARSEN)
    made = {"prediction 2": text_of(tmp_path, "prediction 2")}
    page = report.marked(made)
    assert dict(TEXT.findall(page)) == made
    digit = next(i for i, ch in enumerate(page) if ch == "1" and i > 40)
    changed = page[:digit] + "2" + page[digit + 1 :]
    assert dict(TEXT.findall(changed)) != made


def test_1_the_tables_are_those_the_table_commands_of_their_pages_write(tmp_path, capsys):
    name = "limits in pixels across the crack"
    out = tmp_path / "t.md"
    if cli.main(["result-tables", "--only", name, "--out", str(out)]) != 0:
        pytest.skip("a results file is not here")
    assert dict(TABLE.findall(out.read_text(encoding="utf-8")))[name] == real_table(name)
    for section in ("initial", "cycled", "stored"):
        file = paths.RESULTS / f"budget-{section}.json"
        assert cli.main(["budget-tables", str(file), "--section", section, "--out", str(out)]) == 0
        assert dict(TABLE.findall(out.read_text(encoding="utf-8"))) == {
            f"budget, {section}": real_table(f"budget, {section}")
        }


# ---------------------------------------------------------------- 6. links, and 5. nothing heavy


def test_6_every_link_of_the_report_reaches_a_page_that_exists():
    text = PAGE.read_text(encoding="utf-8")
    assert len(LINK.findall(text)) >= 8
    missing = [
        t
        for t in LINK.findall(text)
        if not t.startswith(("http://", "https://", "mailto:", "#"))
        and not (PAGE.parent / t.split("#")[0]).exists()
    ]
    assert missing == []


def test_5_the_report_code_runs_no_model_simulation_or_scoring_command():
    text = Path(report.__file__).read_text(encoding="utf-8")
    for name in ("torch", "pybamm", "train", "recorded(", "--record", "tifffile", "load_reader"):
        assert name not in text, name
    cli_text = Path(cli.__file__).read_text(encoding="utf-8")
    start = cli_text.index('args.command == "report-text"')
    end = cli_text.index('args.command == "cell-timing"', start)
    assert "recorded(" not in cli_text[start:end]
