"""Known answers for the error budget: each line against a hand calculation on built inputs.

Built pictures and stand-in readers only: no trained model, no graphics card, no downloaded image,
and no figure of a real section. Every file a test writes goes to a temporary results folder.
"""

import ast
import json
import math
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pytest
from scipy import ndimage

from errorbudget import budget, checks, cli, coarse_reading, cracks, edges, paths
from errorbudget.blocks import Block, label_picture, layout, marks_picture, measure_blocks
from errorbudget.budget import (
    BIAS,
    NOT_MEASURED,
    RANDOM,
    Budget,
    Line,
    area_imaged,
    between_seeds,
    build,
    combine,
    edge_lines,
    image_quality,
    model_against_labels,
    stated_lines,
    table,
)
from errorbudget.cracks import CLASSES, TILE, Tile

# ------------------------------------------------------------------ built things


def planes(rows, cols, **boxes):
    """A built picture (3, rows, cols): each keyword is a class, each value a list of boxes
    (r0, r1, c0, c1) filled in that class."""
    found = np.zeros((len(CLASSES), rows, cols), dtype=bool)
    for name, where in boxes.items():
        for r0, r1, c0, c1 in where:
            found[CLASSES.index(name), r0:r1, c0:c1] = True
    return found


def side_by_side(count, width, rows):
    return [Block(0, rows, k * width, (k + 1) * width, 1.0) for k in range(count)]


def read(picture, blocks_, nm=2.0, length="2026-12-18"):
    return measure_blocks(picture, blocks_, nm, length)


def make(label, readers, coarse=None, nm=2.0, width=None, how="average"):
    """The budget of a built label picture and built pictures of what each seed's reader marked
    (seed 0, 1, ... in the order given), in blocks `width` wide."""
    width = width or label.shape[2]
    blocks_ = side_by_side(label.shape[2] // width, width, label.shape[1])
    return build(
        read(label, blocks_, nm),
        {seed: read(marked, blocks_, nm) for seed, marked in enumerate(readers)},
        edges.edge_line(label),
        coarse,
        how,
    )


def one(found, measure, crack, name, setting=None):
    """The single line of a budget with this measure, crack class, name and setting."""
    lines = [
        line
        for line in found.lines
        if (line.measure, line.crack, line.name, line.setting) == (measure, crack, name, setting)
    ]
    assert len(lines) == 1, (measure, crack, name, setting, [line.name for line in found.lines])
    return lines[0]


def coarse_result(ratio, first="45", later="90", how="average", sections=3):
    """A coarsening result of the shape `coarse_reading.run` returns, with one crack class
    whose total at the first coarser size is `ratio` times that at full sharpness."""
    full = {"count": 10, "length_nm": 1000.0, "area_nm2": 40000.0}

    def at(factor):
        return {k: v * factor for k, v in full.items()}

    empty = {"count": 0, "length_nm": 0.0, "area_nm2": 0.0}
    totals = {name: dict(empty) for name in CLASSES}
    totals["open"] = full
    coarser = {name: dict(empty) for name in CLASSES}
    coarser["open"] = at(ratio)
    farther = {name: dict(empty) for name in CLASSES}
    farther["open"] = at(0.1)
    other = {"average": "sample", "sample": "average"}[how]
    return {
        "seed": 0,
        "grid": ["full sharpness", first, later],
        "sections": {s: {"tiles_used": 4} for s in list(cracks.SECTIONS)[:sections]},
        "totals": {
            "full_sharpness": totals,
            "coarsened": {
                how: {first: coarser, later: farther},
                other: {first: at_all(empty), later: at_all(empty)},
            },
        },
    }


def at_all(empty):
    return {name: dict(empty) for name in CLASSES}


# ------------------------------------------------------------------ test 1: area imaged


def test_area_imaged_from_eight_built_block_values_equals_a_hand_calculation():
    # mean 5; squares of the differences 9 1 1 1 0 0 4 16 = 32; sd (n - 1) = sqrt(32 / 7);
    # over root 8 = sqrt(4 / 7); as a share of the mean, sqrt(4 / 7) / 5 = 2 / (5 sqrt(7))
    line = area_imaged([2, 4, 4, 4, 5, 5, 7, 9], "length", "hairline")
    assert line.kind == RANDOM
    assert line.value == pytest.approx(2 / (5 * math.sqrt(7)), rel=1e-12)
    assert line.value == pytest.approx(0.1511858, abs=1e-7)
    assert line.samples == 8  # the number of blocks is part of the line
    assert (line.measure, line.crack, line.name) == ("length", "hairline", budget.NAME_AREA)
    assert line.reason is None


def test_one_block_gives_not_measured_and_says_so_and_so_does_a_mean_of_zero():
    one_block = area_imaged([3.0], "area", "open")
    assert (one_block.kind, one_block.value, one_block.samples) == (NOT_MEASURED, None, 1)
    assert one_block.reason == "fewer than two blocks"
    none = area_imaged([], "area", "open")
    assert none.kind == NOT_MEASURED and none.samples == 0
    zero = area_imaged([0, 0, 0], "count", "open")
    assert zero.kind == NOT_MEASURED and zero.value is None
    assert "mean is zero" in zero.reason


def test_area_imaged_in_a_built_mosaic_is_the_spread_of_the_blocks_of_that_mosaic():
    # four blocks 10 wide, each with a strip 2 rows high and 1, 2, 3, 4 columns wide: areas
    # 2, 4, 6, 8 pixels of 2 nm squared; mean 5 px = 20 nm2, sd (n - 1) = sqrt(20 / 3) px
    label = planes(
        6,
        40,
        in_grain=[(1, 3, 0, 1), (1, 3, 10, 12), (1, 3, 20, 23), (1, 3, 30, 34)],
    )
    found = make(label, [label], width=10)
    line = one(found, "area", "in_grain", budget.NAME_AREA)
    assert line.samples == 4
    assert line.value == pytest.approx(math.sqrt(20 / 3) / 2 / 5, rel=1e-12)


# ------------------------------------------------------------------ test 2: between seeds


def test_three_readers_marking_90_100_and_110_percent_give_a_seed_line_of_0_1_with_3_seeds():
    rows = [(10, 28, 0, 200), (10, 30, 0, 200), (10, 32, 0, 200)]  # 3600, 4000 and 4400 pixels
    label = planes(64, 256, in_grain=[rows[1]])
    readers = [planes(64, 256, in_grain=[r]) for r in rows]
    found = make(label, readers, width=64)
    line = one(found, "area", "in_grain", budget.NAME_SEEDS)
    assert line.kind == RANDOM
    assert line.value == pytest.approx(0.1, rel=1e-12)  # sd (n - 1) 400 over mean 4000
    assert line.samples == 3
    assert found.seeds == (0, 1, 2)


def test_one_reader_gives_not_measured_for_the_seed_line_and_a_mean_of_zero_does_too():
    label = planes(64, 128, in_grain=[(10, 30, 0, 100)])
    found = make(label, [label], width=64)
    line = one(found, "area", "in_grain", budget.NAME_SEEDS)
    assert (line.kind, line.value, line.samples) == (NOT_MEASURED, None, 1)
    assert "one seed" in line.reason
    assert between_seeds([], "area", "open").kind == NOT_MEASURED
    nothing = between_seeds([0.0, 0.0, 0.0], "count", "open")
    assert nothing.kind == NOT_MEASURED and nothing.samples == 3
    assert "zero" in nothing.reason


def test_the_seed_spread_uses_n_minus_1_over_the_mean_of_the_totals():
    line = between_seeds([8.0, 10.0, 12.0, 14.0], "length", "open")  # mean 11, sd sqrt(20 / 3)
    assert line.value == pytest.approx(math.sqrt(20 / 3) / 11, rel=1e-12)
    assert line.samples == 4


# ------------------------------------------------------------------ test 3: model against labels


def test_a_reader_marking_exactly_the_labels_gives_zero_and_one_marking_nothing_gives_minus_1():
    label = planes(
        64,
        128,
        in_grain=[(10, 14, 5, 55), (30, 34, 70, 120)],
        open=[(40, 44, 10, 40)],
    )
    nothing = np.zeros_like(label)
    found = make(label, [label, nothing], width=64)
    for measure in budget.MEASURES:
        exact = one(found, measure, "in_grain", budget.NAME_MODEL, "seed 0")
        assert exact.kind == BIAS and exact.value == 0.0
        assert exact.samples == 2  # the number of blocks
    swapped = make(label, [nothing, label], width=64)
    for measure in budget.MEASURES:
        for crack in ("in_grain", "open"):
            empty = one(swapped, measure, crack, budget.NAME_MODEL, "seed 0")
            assert empty.kind == BIAS and empty.value == -1.0


def test_the_model_line_is_for_the_first_seed_named_and_says_which():
    label = planes(64, 64, open=[(10, 14, 5, 55)])
    nine_tenths = planes(64, 64, open=[(10, 14, 5, 50)])  # 45 of 50 columns
    found = make(label, [nine_tenths, label])
    line = one(found, "area", "open", budget.NAME_MODEL, "seed 0")
    assert line.value == pytest.approx(-0.1)
    assert [x.setting for x in found.lines if x.name == budget.NAME_MODEL] == ["seed 0"] * 9


def test_the_model_line_is_the_model_total_over_the_label_total_minus_one_with_its_sign():
    line = model_against_labels(200.0, 250.0, "length", "hairline", 7, 5)
    assert line.kind == BIAS and line.value == pytest.approx(0.25)
    assert (line.samples, line.setting) == (5, "seed 7")
    assert model_against_labels(200.0, 150.0, "length", "hairline", 7, 5).value == -0.25


def test_no_label_of_the_class_is_not_measured_and_never_a_division_by_zero():
    line = model_against_labels(0.0, 40.0, "area", "open", 0, 6)
    assert (line.kind, line.value) == (NOT_MEASURED, None)
    assert line.reason == "no labelled crack of this class"
    label = planes(64, 64, in_grain=[(10, 14, 5, 55)])
    found = make(label, [planes(64, 64, open=[(10, 14, 5, 55)])])  # marks a class with no label
    for measure in budget.MEASURES:
        assert one(found, measure, "open", budget.NAME_MODEL, "seed 0").kind == NOT_MEASURED


# ------------------------------------------------------------------ test 4: label edges


@pytest.mark.parametrize("direction", ["rows", "columns"])
def test_edge_line_of_strips_four_pixels_wide_is_25_percent_at_plus_half_within_the_stated_error(
    direction,
):
    # edges.py: for a 4 px width the error of the shift alone is at most 2% (of the area)
    found = planes(60, 400, hairline=[(10, 14, 20, 380), (30, 34, 20, 380), (50, 54, 20, 380)])
    if direction == "columns":
        found = found.transpose(0, 2, 1).copy()
    lines = edge_lines(edges.edge_line(found), "area", "hairline")
    assert [x.setting for x in lines] == ["-1 px", "-0.5 px", "+0.5 px", "+1 px"]
    assert all(x.kind == BIAS and x.name == budget.NAME_EDGES for x in lines)
    values = [x.value for x in lines]
    assert [v < 0 for v in values] == [True, True, False, False]  # the signs
    assert values == sorted(values)
    assert values[2] == pytest.approx(0.25, abs=0.02 * 1.25)
    assert values[3] == pytest.approx(0.5, abs=0.02 * 1.5)
    assert values[1] == pytest.approx(-0.25, abs=0.02 * 0.75)
    assert values[0] == pytest.approx(-0.5, abs=0.02 * 0.5 + 0.0)
    assert {x.samples for x in lines} == {3}  # the cracks the label has


def test_edge_lines_are_the_ratio_minus_one_of_the_measure_asked_for_and_none_gives_not_measured():
    edge = {
        "shifts": [-1, 0.5],
        "classes": {
            "open": {
                "unshifted": {"area": 100.0, "length": 20.0, "count": 4},
                "shifts": [
                    {
                        "shift": -1,
                        "area_ratio_to_redrawn": 0.5,
                        "length_ratio_to_redrawn": 0.9,
                        "count_ratio_to_redrawn": 0.75,
                    },
                    {
                        "shift": 0.5,
                        "area_ratio_to_redrawn": 1.25,
                        "length_ratio_to_redrawn": 1.1,
                        "count_ratio_to_redrawn": 1.0,
                    },
                ],
            },
            "hairline": {
                "unshifted": {"area": 0.0, "length": 0.0, "count": 0},
                "shifts": [
                    {
                        "shift": by,
                        "area_ratio_to_redrawn": None,
                        "length_ratio_to_redrawn": None,
                        "count_ratio_to_redrawn": None,
                    }
                    for by in (-1, 0.5)
                ],
            },
        },
    }
    area = edge_lines(edge, "area", "open")
    assert [x.value for x in area] == [pytest.approx(-0.5), pytest.approx(0.25)]
    assert [x.value for x in edge_lines(edge, "length", "open")] == [
        pytest.approx(-0.1),
        pytest.approx(0.1),
    ]
    assert [x.value for x in edge_lines(edge, "count", "open")] == [-0.25, 0.0]
    for line in edge_lines(edge, "area", "hairline"):
        assert (line.kind, line.value) == (NOT_MEASURED, None)
        assert line.reason == "no labelled crack of this class"


# ------------------------------------------------------------------ test 5: image quality


def test_from_a_coarsening_result_with_a_ratio_of_0_8_the_image_quality_line_is_minus_0_2():
    found = image_quality(coarse_result(0.8), "average", "area", "open")
    assert found.kind == BIAS
    assert found.value == pytest.approx(-0.2, abs=1e-12)
    for measure in budget.MEASURES:
        assert image_quality(coarse_result(0.8), "average", measure, "open").value == (
            pytest.approx(-0.2)
        )
    assert "three sections together" in found.setting  # not this section's own ratio
    assert found.samples == 12  # the tiles read, over the three sections


def test_the_first_coarser_size_the_method_and_the_class_are_the_ones_taken():
    result = coarse_result(1.5, first="64", later="128", how="sample")
    assert image_quality(result, "sample", "length", "open").value == pytest.approx(0.5)
    assert "64 nm" in image_quality(result, "sample", "length", "open").setting
    assert image_quality(result, "average", "length", "open").value == -1.0  # the other way: 0
    other = image_quality(result, "sample", "length", "hairline")
    assert (other.kind, other.value) == (NOT_MEASURED, None)  # nothing at full sharpness
    assert "zero" in other.reason
    with pytest.raises(ValueError, match="method"):
        image_quality(result, "median", "length", "open")


def test_no_coarsening_result_is_not_measured_and_a_whole_results_file_is_read_as_its_result():
    none = image_quality(None, "average", "area", "open")
    assert (none.kind, none.value) == (NOT_MEASURED, None)
    assert none.reason == "no coarsening result"
    file = {"commit": "x", "exit_code": 0, "result": coarse_result(0.8)}
    assert image_quality(file, "average", "area", "open").value == pytest.approx(-0.2)
    failed = {"commit": "x", "exit_code": 1, "result": None}
    assert image_quality(failed, "average", "area", "open").kind == NOT_MEASURED


# ------------------------------------------------------------------ test 6: combine


def lined(kind, value, name="x", measure="area", crack="open", reason=None):
    return Line(measure, crack, name, kind, value, 5, "built", None, reason)


def test_combine_of_random_lines_0_03_and_0_04_is_0_05_and_names_both_and_a_bias_changes_nothing():
    a = lined(RANDOM, 0.03, "first")
    b = lined(RANDOM, 0.04, "second")
    plus = lined(BIAS, 0.25, "shifted")
    alone = combine([a, b])
    assert alone.value == pytest.approx(0.05, rel=1e-12)
    assert alone.random == ("first", "second")
    beside = combine([a, plus, b])
    assert beside.value == alone.value  # not 0.05 plus anything
    assert beside.random == ("first", "second")
    assert beside.bias == (("shifted", 0.25),)  # listed with its sign, beside the figure
    assert combine([a, lined(BIAS, -0.9, "other"), b]).value == alone.value


def test_with_no_random_line_combine_says_so_in_words_and_never_gives_0():
    only_bias = combine([lined(BIAS, 0.25, "shifted")])
    assert only_bias.value is None
    assert only_bias.words == "no random line measured"
    assert combine([]).value is None and combine([]).words == "no random line measured"
    measured_zero = combine([lined(RANDOM, 0.0, "flat")])
    assert measured_zero.value == 0.0 and measured_zero.words is None  # a measured 0 is a 0


def test_combine_lists_the_lines_not_measured_by_name_and_leaves_them_out():
    found = combine(
        [
            lined(RANDOM, 0.03, "first"),
            lined(NOT_MEASURED, None, "missing", reason="no second reader"),
            lined(BIAS, -0.1, "shifted"),
        ]
    )
    assert found.value == pytest.approx(0.03)
    assert found.not_measured == ("missing",)
    assert found.random == ("first",)


def test_combine_never_mixes_measurements_or_crack_classes():
    with pytest.raises(ValueError, match="measurement"):
        combine([lined(RANDOM, 0.03, measure="area"), lined(RANDOM, 0.04, measure="length")])
    with pytest.raises(ValueError, match="class"):
        combine([lined(RANDOM, 0.03, crack="open"), lined(RANDOM, 0.04, crack="hairline")])


def test_a_line_must_carry_what_its_kind_needs():
    with pytest.raises(ValueError, match="value"):
        Line("area", "open", "x", RANDOM, None, 3, "built")
    with pytest.raises(ValueError, match="reason"):
        Line("area", "open", "x", NOT_MEASURED, None, 3, "built")
    with pytest.raises(ValueError, match="value"):
        Line("area", "open", "x", NOT_MEASURED, 0.1, 3, "built", reason="why")
    with pytest.raises(ValueError, match="kind"):
        Line("area", "open", "x", "guess", 0.1, 3, "built")
    with pytest.raises(ValueError, match="measurement"):
        Line("width", "open", "x", RANDOM, 0.1, 3, "built")


# ------------------------------------------------------------------ test 7: the table


def built_budget():
    """Two crack classes and one measurement, with every kind of line in it."""

    def both(name, kind, values, setting=None, reason=None):
        return [
            Line("area", crack, name, kind, v, 8, "built", setting, reason)
            for crack, v in zip(("in_grain", "open"), values, strict=True)
        ]

    lines = [
        *both("area imaged", RANDOM, (0.03, 0.12)),
        *both("model", BIAS, (-0.1, 0.0), "seed 0"),
        Line("area", "in_grain", "between seeds", RANDOM, 0.04, 3, "built"),
        Line(
            "area",
            "open",
            "between seeds",
            NOT_MEASURED,
            None,
            3,
            "built",
            None,
            "the mean of the totals is zero",
        ),
        *both("edges", BIAS, (-0.5, -0.5), "-1 px"),
        *both("edges", BIAS, (0.25, 0.25), "+0.5 px"),
        *both("labelling", NOT_MEASURED, (None, None), reason="no second reader"),
    ]
    return Budget(tuple(lines), ("in_grain", "open"), 8, (0, 1, 2))


def test_the_table_equals_the_expected_table_cell_by_cell():
    expected = "\n".join(
        [
            "### Area",
            "",
            "8 blocks, 3 seeds (0, 1, 2). Every figure is a share of the measurement itself; "
            "the model-against-labels line is for seed 0.",
            "",
            "| Line | in_grain | open |",
            "| --- | --- | --- |",
            "| area imaged (random) | 3.0% | 12.0% |",
            "| model, seed 0 (bias) | -10.0% | 0.0% |",
            "| between seeds (random) | 4.0% | not measured |",
            "| edges, -1 px (bias) | -50.0% | -50.0% |",
            "| edges, +0.5 px (bias) | +25.0% | +25.0% |",
            "| labelling (not measured) | not measured | not measured |",
            "| combined random lines | 5.0% | 12.0% |",
            "",
            "Combined: the root of the sum of squares of the random lines only. "
            "in_grain: area imaged; between seeds. open: area imaged. "
            "A bias is shown with its sign and is never added in.",
            "",
            "Not measured:",
            "- between seeds, open: the mean of the totals is zero",
            "- labelling, in_grain and open: no second reader",
        ]
    )
    assert table(built_budget()) == expected + "\n"


def test_every_not_measured_line_appears_with_its_reason_and_a_missing_random_line_in_words():
    only_bias = Budget(
        (
            Line("count", "open", "model", BIAS, 0.5, 4, "built", "seed 1"),
            Line("count", "open", "labelling", NOT_MEASURED, None, None, "built", None, "why not"),
        ),
        ("open",),
        4,
        (1,),
    )
    text = table(only_bias)
    assert "| combined random lines | no random line measured |" in text
    assert "- labelling, open: why not" in text
    assert "4 blocks, 1 seed (1)." in text
    assert "| model, seed 1 (bias) | +50.0% |" in text


def test_each_measurement_has_its_own_table_in_the_order_count_length_area():
    lines = tuple(
        Line(m, "open", "x", RANDOM, 0.1, 3, "built") for m in ("area", "count", "length")
    )
    text = table(Budget(lines, ("open",), 3, (0, 1)))
    assert [t for t in text.splitlines() if t.startswith("### ")] == [
        "### Count",
        "### Length",
        "### Area",
    ]
    assert text.count("| x (random) | 10.0% |") == 3


def test_a_built_budget_carries_the_stated_lines_for_every_measurement_and_class():
    label = planes(64, 128, in_grain=[(10, 14, 5, 55)], open=[(30, 34, 70, 120)])
    found = make(label, [label, label], width=64)
    stated = {line.name: line for line in stated_lines("area", "open")}
    assert len(stated) == 3
    assert all(line.kind == NOT_MEASURED and line.reason for line in stated.values())
    text = table(found)
    for line in stated.values():
        assert f"- {line.name}, in_grain, hairline and open: {line.reason}" in text
    assert "no new labels were made" in text
    assert "one section per condition" in text
    assert text.count("### ") == 3
    for crack in CLASSES:
        for measure in budget.MEASURES:
            names = [x.name for x in found.lines if (x.measure, x.crack) == (measure, crack)]
            assert names[:3] == [budget.NAME_AREA, budget.NAME_MODEL, budget.NAME_SEEDS]
            assert budget.NAME_QUALITY in names and budget.NAME_EDGES in names


# ------------------------------------------------------------------ test 8: the command


def built_repeat_pairs(truth):
    """Two built places drawn twice, cut from the built labels, standing for the cycled section's
    first hand labels that the budget's line "labelling, the dataset's own repeat" reads."""
    return [
        (truth[:, :256, :512], truth[:, 256:512, 512:1024]),
        (truth[:, 512:768, :512], truth[:, 768:, 1024:1536]),
    ]


def stand_in_section(monkeypatch, tmp_path):
    """A built section of three tiles side by side, the labels also standing for each tile's
    image, stand-in readers for seeds 0 to 2 (the labels, a little less, a little more), stand-in
    model files, and everything redirected to a temporary results folder. Returns the truth, the
    readers by seed, the results folder and the list of (section, model file) the loader was
    asked for."""
    results = tmp_path / "results"
    height, width = TILE, 3 * TILE
    truth = np.zeros((3, height, width), dtype=bool)
    rng = np.random.default_rng(3)
    for k in range(18):
        r, c = rng.integers(20, height - 40), rng.integers(20, width - 140)
        truth[k % 3, r : r + 4, c : c + int(rng.integers(30, 100))] = True

    def narrower(image):
        return ndimage.binary_erosion(image, structure=np.ones((1, 1, 2), dtype=bool))

    def wider(image):
        return ndimage.binary_dilation(image, structure=np.ones((1, 2, 2), dtype=bool))

    readers = {0: lambda image: image.copy(), 1: narrower, 2: wider}
    monkeypatch.setattr(paths, "RESULTS", results)
    monkeypatch.setattr(cracks, "tiles", lambda name: [Tile(name, n) for n in (0, 2, 4)])
    monkeypatch.setattr(cracks, "tile_mask", lambda tile: truth[(slice(None), *tile.box)])
    monkeypatch.setattr(cracks, "tile_image", lambda tile: truth[(slice(None), *tile.box)])
    monkeypatch.setattr(cracks, "panorama", lambda name: np.zeros((height, width), np.uint8))
    monkeypatch.setattr(
        checks, "_twice_labelled", lambda section, labels: iter(built_repeat_pairs(truth))
    )
    asked = []

    def load(section, file):
        asked.append((section, file.name))
        return readers[int(file.stem.rsplit("seed", 1)[1])]

    monkeypatch.setattr(coarse_reading, "load_reader", load)
    (results / "models").mkdir(parents=True)
    for name in cracks.SECTIONS:
        for seed in readers:
            (results / "models" / f"{name}-seed{seed}.pt").write_bytes(f"weights {seed}".encode())
    return truth, readers, results, asked


def direct(truth, section, readers, width, top, bottom, share, length, coarse):
    """The budget worked out straight from the blocks functions, for the command to equal."""
    tiles = [Tile(section, n) for n in (0, 2, 4)]
    shape = truth.shape[1:]
    nm = cracks.SECTIONS[section].nm_per_px

    def of(tile):
        return truth[(slice(None), *tile.box)]

    label = label_picture(tiles, of, shape)
    kept = layout(label.labelled, width, top, bottom, share).blocks
    marks = {
        seed: read(marks_picture(tiles, reader, of, shape), kept, nm, length)
        for seed, reader in readers.items()
    }
    repeat = budget.repeat_figures(
        built_repeat_pairs(truth), cracks.SECTIONS["cycled"].nm_per_px, length
    )
    return build(
        read(label, kept, nm, length),
        marks,
        edges.edge_line(label.classes),
        coarse,
        repeat=repeat,
    )


@pytest.mark.parametrize("section", ["initial", "stored"])
def test_the_command_writes_a_recorded_file_whose_lines_equal_those_computed_directly(
    monkeypatch, tmp_path, capsys, section
):
    truth, readers, results, asked = stand_in_section(monkeypatch, tmp_path)
    coarse = {"commit": "built", "exit_code": 0, "result": coarse_result(0.8)}
    (results / "coarsen-read.json").write_text(json.dumps(coarse), encoding="utf-8")
    before = sorted(p.name for p in results.iterdir())

    code = cli.main(
        [
            "budget",
            section,
            "--width", "1024",
            "--top", "0",
            "--bottom", "1024",
            "--share", "0.5",
            "--seeds", "0", "1", "2",
        ]
    )  # fmt: skip
    assert code == 0
    written = json.loads((results / f"budget-{section}.json").read_text(encoding="utf-8"))
    for key in ("commit", "start", "end", "output_sha256"):
        assert key in written
    assert written["exit_code"] == 0
    assert written["command"] == (
        f"errorbudget budget {section} --width 1024 --top 0 --bottom 1024 --share 0.5 --seeds 0 1 2"
    )
    assert asked == [(section, f"{section}-seed{k}.pt") for k in (0, 1, 2)]
    found = written["result"]
    expected = direct(truth, section, readers, 1024, 0, 1024, 0.5, "2026-12-18", coarse)
    assert found["lines"] == [asdict(line) for line in expected.lines]
    assert len(found["lines"]) == 3 * 3 * (1 + 1 + 1 + 4 + 1 + 1 + 2 + 3)
    assert found["blocks"] == expected.blocks == 3
    assert found["seeds"] == [0, 1, 2] and found["model_seed"] == 0
    assert found["length"] == "2026-12-18" and found["section"] == section
    assert found["layout"] == {
        "width": 1024,
        "top": 0,
        "bottom": 1024,
        "share": 0.5,
        "left": 0,
        "right": 3 * TILE,
        "leftover": 0,
        "blocks": [
            {"top": 0, "bottom": 1024, "left": k * 1024, "right": (k + 1) * 1024, "share": 1.0}
            for k in range(3)
        ],
        "dropped": [],
    }
    assert found["models"]["1"]["file"] == f"{section}-seed1.pt"
    assert found["table"] == table(expected)
    assert table(expected) in capsys.readouterr().out
    # the only new thing is the results file, inside the temporary folder
    assert sorted(p.name for p in results.iterdir()) == sorted([*before, f"budget-{section}.json"])
    assert list(tmp_path.iterdir()) == [results]


def test_the_command_reads_the_coarsening_result_it_finds_and_says_none_when_there_is_none(
    monkeypatch, tmp_path
):
    _, _, results, _ = stand_in_section(monkeypatch, tmp_path)
    flags = ["--width", "1024", "--top", "0", "--bottom", "1024", "--share", "0.5"]
    found = budget.run("initial", 1024, 0, 1024, 0.5, [0, 1])
    quality = [x for x in found["lines"] if x["name"] == budget.NAME_QUALITY]
    assert {x["kind"] for x in quality} == {NOT_MEASURED}
    assert {x["reason"] for x in quality} == {"no coarsening result"}
    assert not list(results.glob("budget-*"))  # `run` alone writes nothing; the command does
    (results / "coarsen-read.json").write_text(
        json.dumps({"result": coarse_result(0.8)}), encoding="utf-8"
    )
    assert cli.main(["budget", "initial", *flags, "--seeds", "0", "1"]) == 0
    written = json.loads((results / "budget-initial.json").read_text(encoding="utf-8"))
    quality = [x for x in written["result"]["lines"] if x["name"] == budget.NAME_QUALITY]
    assert {x["kind"] for x in quality if x["crack"] == "open"} == {BIAS}


def test_the_length_is_passed_through_recorded_and_named_in_the_file_unless_it_is_the_default(
    monkeypatch, tmp_path
):
    _, _, results, _ = stand_in_section(monkeypatch, tmp_path)
    flags = ["--width", "1024", "--top", "0", "--bottom", "1024", "--share", "0.5"]
    assert cli.main(["budget", "initial", *flags, "--seeds", "0", "1"]) == 0
    assert (
        cli.main(["budget", "initial", *flags, "--seeds", "0", "1", "--length", "2026-12-20"]) == 0
    )
    default = json.loads((results / "budget-initial.json").read_text(encoding="utf-8"))
    later = json.loads(
        (results / "budget-initial-length-2026-12-20.json").read_text(encoding="utf-8")
    )
    assert default["result"]["length"] == "2026-12-18"
    assert later["result"]["length"] == "2026-12-20"
    assert later["command"].endswith("--seeds 0 1 --length 2026-12-20")


def test_the_command_has_no_default_layout_and_refuses_to_run_without_each_flag(
    monkeypatch, tmp_path, capsys
):
    _, _, results, asked = stand_in_section(monkeypatch, tmp_path)
    full = {
        "--width": "1024",
        "--top": "0",
        "--bottom": "1024",
        "--share": "0.5",
        "--seeds": ["0", "1"],
    }
    for left_out in full:
        given = []
        for flag, value in full.items():
            if flag != left_out:
                given += [flag, *(value if isinstance(value, list) else [value])]
        with pytest.raises(SystemExit) as stopped:
            cli.main(["budget", "initial", *given])
        assert stopped.value.code == 2
        assert left_out in capsys.readouterr().err
    assert not asked and not list(results.glob("budget-*"))  # nothing was read or written


def test_seeds_must_be_given_once_each_and_a_layout_that_keeps_no_block_is_refused(
    monkeypatch, tmp_path
):
    _, _, results, asked = stand_in_section(monkeypatch, tmp_path)
    with pytest.raises(ValueError, match="seed"):
        budget.run("initial", 1024, 0, 1024, 0.5, [])
    with pytest.raises(ValueError, match="more than once"):
        budget.run("initial", 1024, 0, 1024, 0.5, [0, 0])
    with pytest.raises(ValueError, match="no block"):
        budget.run("initial", 4096, 0, 1024, 0.5, [0, 1])
    assert not asked and not list(results.glob("budget-*"))


def test_a_run_that_fails_is_recorded_as_failed_and_the_error_is_raised_again(
    monkeypatch, tmp_path
):
    _, _, results, _ = stand_in_section(monkeypatch, tmp_path)
    (results / "models" / "initial-seed1.pt").unlink()
    with pytest.raises(FileNotFoundError):
        cli.main(
            ["budget", "initial", "--width", "1024", "--top", "0", "--bottom", "1024"]
            + ["--share", "0.5", "--seeds", "0", "1"]
        )
    written = json.loads((results / "budget-initial.json").read_text(encoding="utf-8"))
    assert written["exit_code"] == 1 and written["result"] is None


# ------------------------------------------------------------------ the module itself


def test_the_module_names_no_section_takes_no_default_layout_and_loads_no_model_library():
    source = Path(budget.__file__).read_text(encoding="utf-8")
    tree = ast.parse(source)
    strings = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant)}
    for section in cracks.SECTIONS:
        assert section not in strings  # `stored` and the others are names like any other
    top_level = [n for n in tree.body if isinstance(n, ast.Import | ast.ImportFrom)]
    imported = {
        (n.module if isinstance(n, ast.ImportFrom) else a.name)
        for n in top_level
        for a in (n.names if isinstance(n, ast.Import) else [None])
    }
    assert not {m for m in imported if m and m.split(".")[0] in {"torch", "timm"}}
    assert "errorbudget.train" not in imported
    run = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "run")
    positional = run.args.args[:6]
    assert [a.arg for a in positional] == ["section", "width", "top", "bottom", "share", "seeds"]
    assert len(run.args.defaults) == len(run.args.args) - 6  # none of those six has a default
