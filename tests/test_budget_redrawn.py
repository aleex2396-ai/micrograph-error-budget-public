"""The label-edge lines of the budget are compared with the label re-drawn at zero shift.

Built pictures and stand-in readers only: no real section, no trained model, no graphics card.
Every file a test writes goes to a temporary results folder. Also here: one test for each of five
small corrections found when the first budgets were checked, each of which fails without it.
"""

import math

import numpy as np
import pytest
from test_budget import coarse_result, make, one, planes, stand_in_section
from test_edges_redrawn import strip, toothed

from errorbudget import budget, edges
from errorbudget.budget import (
    BIAS,
    NOT_MEASURED,
    RANDOM,
    Budget,
    Line,
    edge_lines,
    image_quality,
    table,
)
from errorbudget.cracks import CLASSES

REDRAWING = "label edges, re-drawing at zero shift"
SETTINGS = ["-1 px", "-0.5 px", "+0.5 px", "+1 px"]


def label_with_teeth() -> np.ndarray:
    """A toothed strip as `hairline` and a plain one as `open`; `in_grain` has nothing."""
    found = np.zeros((len(CLASSES), 60, 160), bool)
    found[CLASSES.index("hairline")] = toothed()
    found[CLASSES.index("open")] = strip(120)
    return found


# 5, first half: the label-edge lines are the ratios to the re-drawn label ------------------


def test_the_label_edge_lines_are_the_ratios_to_the_redrawn_label_minus_one():
    label = label_with_teeth()
    found = make(label, [label])
    report = edges.edge_line(label)
    for crack in ("hairline", "open"):
        rows = report["classes"][crack]["shifts"]
        for measure in budget.MEASURES:
            lines = [
                x
                for x in found.lines
                if (x.measure, x.crack, x.name) == (measure, crack, "label edges")
            ]
            assert [x.setting for x in lines] == SETTINGS
            for line, row in zip(lines, rows, strict=True):
                assert line.kind == BIAS
                assert line.value == pytest.approx(row[f"{measure}_ratio_to_redrawn"] - 1)
    # on the toothed strip the earlier ratio would have said something else about length
    line = one(found, "length", "hairline", "label edges", "+0.5 px")
    earlier = report["classes"]["hairline"]["shifts"][2]["length_ratio"] - 1
    assert earlier < -0.005 and abs(line.value) < 0.03  # the re-drawing is not in this line
    assert line.value != pytest.approx(earlier, abs=0.005)


def test_the_new_line_is_what_the_redrawing_alone_does_minus_one_and_is_a_bias_with_no_setting():
    label = label_with_teeth()
    found = make(label, [label])
    redrawing = edges.edge_line(label)["classes"]["hairline"]["redrawing"]
    for measure in budget.MEASURES:
        line = one(found, measure, "hairline", REDRAWING)
        assert line.kind == BIAS and line.setting is None
        assert line.value == pytest.approx(redrawing[measure] - 1)
        assert line.samples == 1  # the cracks the label has
        assert "re-drawn" in line.source and "unshifted" in line.source
    assert one(found, "length", "hairline", REDRAWING).value < -0.005  # the teeth are smoothed
    plain = one(found, "length", "open", REDRAWING)
    assert plain.value == pytest.approx(0.0, abs=0.001)
    empty = one(found, "length", "in_grain", REDRAWING)
    assert (empty.kind, empty.value, empty.reason) == (NOT_MEASURED, None, budget.NO_LABEL)


def test_each_label_edge_line_says_which_ratio_it_is():
    label = label_with_teeth()
    found = make(label, [label])
    for line in found.lines:
        if line.name == "label edges":
            assert "re-drawn" in line.source and "zero shift" in line.source
            assert "minus one" in line.source
    text = table(found)
    assert f"| {REDRAWING} (bias) |" in text
    assert "| label edges, +0.5 px (bias) |" in text
    assert "Label edges: " in text and "re-drawing" in text


def test_edge_lines_and_the_new_line_equal_hand_calculations_on_a_built_edge_result():
    shift = {"area_ratio": 9.0, "length_ratio": 9.0, "count_ratio": 9.0}  # not the ones used
    edge = {
        "shifts": [-1, 0.5],
        "classes": {
            "open": {
                "unshifted": {"area": 100.0, "length": 20.0, "count": 4},
                "redrawing": {"area": 0.98, "length": 0.8, "count": 1.0},
                "shifts": [
                    {
                        "shift": -1,
                        **shift,
                        "area_ratio_to_redrawn": 0.5,
                        "length_ratio_to_redrawn": 0.9,
                        "count_ratio_to_redrawn": 0.75,
                    },
                    {
                        "shift": 0.5,
                        **shift,
                        "area_ratio_to_redrawn": 1.25,
                        "length_ratio_to_redrawn": 1.1,
                        "count_ratio_to_redrawn": 1.0,
                    },
                ],
            },
            "hairline": {
                "unshifted": {"area": 0.0, "length": 0.0, "count": 0},
                "redrawing": {"area": None, "length": None, "count": None},
                "shifts": [
                    {
                        "shift": by,
                        **shift,
                        "area_ratio_to_redrawn": None,
                        "length_ratio_to_redrawn": None,
                        "count_ratio_to_redrawn": None,
                    }
                    for by in (-1, 0.5)
                ],
            },
        },
    }
    assert [x.value for x in edge_lines(edge, "area", "open")] == [pytest.approx(-0.5), 0.25]
    assert [x.value for x in edge_lines(edge, "length", "open")] == [
        pytest.approx(-0.1),
        pytest.approx(0.1),
    ]
    assert [x.value for x in edge_lines(edge, "count", "open")] == [-0.25, 0.0]
    for measure, expect in (("area", -0.02), ("length", -0.2), ("count", 0.0)):
        line = budget.redrawing_line(edge, measure, "open")
        assert (line.kind, line.name, line.setting) == (BIAS, REDRAWING, None)
        assert line.value == pytest.approx(expect)
        assert line.samples == 4
        none = budget.redrawing_line(edge, measure, "hairline")
        assert (none.kind, none.value, none.reason) == (NOT_MEASURED, None, budget.NO_LABEL)
    for line in edge_lines(edge, "area", "hairline"):
        assert (line.kind, line.value) == (NOT_MEASURED, None)


def test_a_budget_has_thirteen_lines_for_each_measurement_and_class():
    label = label_with_teeth()
    found = make(label, [label, label])
    for crack in CLASSES:
        for measure in budget.MEASURES:
            names = [x.name for x in found.lines if (x.measure, x.crack) == (measure, crack)]
            assert len(names) == 1 + 1 + 1 + 4 + 1 + 1 + 4
            assert names.count("label edges") == 4 and names.count(REDRAWING) == 1
            assert names.index(REDRAWING) == 3 + 4  # straight after the four shifted lines


# 6 (a): a coarsening result that lacks a class or holds a None total ------------------------


def broken(where: str, *, drop: bool):
    """A coarsening result with the class `open` missing, or its totals None, at full sharpness
    or at the first coarser size."""
    found = coarse_result(0.8)
    totals = found["totals"]
    held = totals["full_sharpness"] if where == "full" else totals["coarsened"]["average"]["45"]
    if drop:
        del held["open"]
    else:
        held["open"] = {"count": None, "length_nm": None, "area_nm2": None}
    return found


@pytest.mark.parametrize("where", ["full", "coarser"])
@pytest.mark.parametrize("drop", [True, False])
@pytest.mark.parametrize("measure", budget.MEASURES)
def test_a_result_that_lacks_a_class_or_holds_none_gives_a_line_not_measured_not_an_error(
    where, drop, measure
):
    line = image_quality(broken(where, drop=drop), "average", measure, "open")
    assert (line.kind, line.value) == (NOT_MEASURED, None)
    assert line.reason and line.setting is not None


def test_a_class_that_lacks_a_total_does_not_stop_the_budget_being_built():
    label = label_with_teeth()
    found = make(label, [label], coarse=broken("coarser", drop=True))
    quality = [x for x in found.lines if x.name == budget.NAME_QUALITY and x.crack == "open"]
    assert {x.kind for x in quality} == {NOT_MEASURED}
    assert table(found)  # and the table is made


def test_a_whole_result_with_every_class_is_still_measured():
    line = image_quality(coarse_result(0.8), "average", "area", "open")
    assert line.kind == BIAS and line.value == pytest.approx(-0.2)


# 6 (b): a random line is a spread ----------------------------------------------------------


def test_a_random_line_cannot_be_negative():
    with pytest.raises(ValueError, match="spread and cannot be negative"):
        Line("area", "open", "x", RANDOM, -0.01, 3, "built")
    assert Line("area", "open", "x", RANDOM, 0.0, 3, "built").value == 0.0
    assert Line("area", "open", "x", BIAS, -0.5, 3, "built").value == -0.5  # a bias has a sign


# 6 (c): the names of the combined lines are joined with '; ' --------------------------------


def test_the_names_of_the_combined_lines_are_joined_with_semicolons_as_one_name_holds_a_comma():
    label = planes(64, 300, in_grain=[(10, 14, 0, 20), (10, 14, 100, 130), (10, 14, 200, 240)])
    narrower = planes(64, 300, in_grain=[(10, 14, 0, 18), (10, 14, 100, 120), (10, 14, 200, 230)])
    found = make(label, [label, narrower], width=100)
    assert one(found, "area", "in_grain", budget.NAME_AREA).kind == RANDOM
    assert one(found, "area", "in_grain", budget.NAME_SEEDS).kind == RANDOM
    assert "in_grain: area imaged; segmentation, between seeds." in table(found)
    one_name = Budget(
        (Line("area", "open", "a, b", RANDOM, 0.1, 3, "built"),)
        + (Line("area", "open", "c", RANDOM, 0.2, 3, "built"),),
        ("open",),
        3,
        (0, 1),
    )
    assert "open: a, b; c." in table(one_name)


# 6 (d): what the results file says the edge line is over ------------------------------------


def test_the_results_file_says_what_the_edge_line_is_over_and_which_length(monkeypatch, tmp_path):
    stand_in_section(monkeypatch, tmp_path)
    found = budget.run("initial", 1024, 0, 1024, 0.5, [0, 1])
    assert found["edge_line_over"] == (
        "edges.edge_line of the whole label picture, not only the kept blocks; "
        "length as of 2026-12-18"
    )


# 6 (e): a bias that rounds to zero ----------------------------------------------------------


def test_a_bias_that_rounds_to_zero_is_shown_as_0_0_never_with_a_sign():
    lines = tuple(
        Line("area", "open", f"b{i}", BIAS, value, 3, "built")
        for i, value in enumerate((0.0, -0.0, 0.0003, -0.0004, 0.00049, -0.00049, 0.0006, -0.0006))
    )
    text = table(Budget(lines, ("open",), 3, (0,)))
    for i in range(6):
        assert f"| b{i} (bias) | 0.0% |" in text
    assert "| b6 (bias) | +0.1% |" in text
    assert "| b7 (bias) | -0.1% |" in text
    assert "+0.0%" not in text and "-0.0%" not in text
    assert math.copysign(1, -0.0) == -1  # the built value really was a negative zero
    # a random line of zero is a plain 0.0%, as before
    random = table(
        Budget((Line("area", "open", "r", RANDOM, 0.0, 3, "built"),), ("open",), 3, (0,))
    )
    assert "| r (random) | 0.0% |" in random
