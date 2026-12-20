"""Known answers for the error budget's line "labelling, the dataset's own repeat".

The line is measured on the places where the cycled section's first hand labels were drawn twice
(`checks.repeat_pairs`). Every test here uses built pairs of labels and the stand-ins of
`test_budget`: no real label is read (a guard below makes `cracks.root` fail the test that asks for
it), no model, no graphics card, and every file a test writes goes to a temporary folder.
"""

import json
import math
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pytest
from test_budget import coarse_result, planes, side_by_side, stand_in_section

from errorbudget import budget, checks, cracks, edges
from errorbudget.blocks import measure_blocks
from errorbudget.budget import BIAS, NOT_MEASURED, RANDOM, Line, build, combine, result
from errorbudget.cracks import CLASSES

NM = 2.0
STEP = 0.948  # measure.STRAIGHT_STEP: one step along a pixel row
GOLDEN = Path(__file__).with_name("budget_before_repeat.json")
ALL_MEASURES = budget.MEASURES


@pytest.fixture(autouse=True)
def no_real_label(monkeypatch):
    """A test of this file that asks where the real data is fails."""

    def refuse():
        raise AssertionError("a test of the repeat line asked for the real data")

    monkeypatch.setattr(cracks, "root", refuse)


# ------------------------------------------------------------------ built pairs of labels


def drawn(spec, rows=32, cols=64):
    """One drawing of a place: each class gives strips (row, first column, end column), one pixel
    high, so that area, length and count can be worked out by hand: a strip of w pixels has area w,
    length 0.948 (w - 1) (w - 1 steps along a row) and counts as one crack."""
    found = np.zeros((len(CLASSES), rows, cols), dtype=bool)
    for name, strips in spec.items():
        for row, start, end in strips:
            found[CLASSES.index(name), row, start:end] = True
    return found


# Four places drawn twice. The first drawing of each is the left tile's, the second the
# neighbour's. in_grain: strips of 30 | 40 and 20 pixels; 20, 20 and 10 | 50; none; none.
# hairline: 10 | 10; none; 20 | 30; none. open: none anywhere.
PLACES = [
    (
        {"in_grain": [(5, 0, 30)], "hairline": [(5, 0, 10)]},
        {"in_grain": [(5, 0, 40), (10, 0, 20)], "hairline": [(5, 0, 10)]},
    ),
    (
        {"in_grain": [(5, 0, 20), (10, 0, 20), (15, 0, 10)]},
        {"in_grain": [(5, 0, 50)]},
    ),
    ({"hairline": [(5, 0, 20)]}, {"hairline": [(5, 0, 30)]}),
    ({}, {}),
]


def pairs():
    return [(drawn(a), drawn(b)) for a, b in PLACES]


def figures(length="2026-12-18", which=None):
    return budget.repeat_figures(pairs() if which is None else which, NM, length)


def spread_of(first, second):
    """The root of half the mean squared difference, over the mean of both: by hand."""
    first, second = np.array(first, float), np.array(second, float)
    return math.sqrt(np.mean((first - second) ** 2) / 2) / np.mean(np.concatenate([first, second]))


# ------------------------------------------------------------------ test 1: hand-worked values


def test_spread_and_ratio_of_built_pairs_equal_hand_worked_values_for_count_length_and_area():
    found = figures()
    assert found["overlaps"] == 4 and found["length"] == "2026-12-18"
    grain = found["classes"]["in_grain"]["measures"]
    # area, in pixels: first 30 50 0 0 (80), second 60 50 0 0 (110). The differences are -30, 0,
    # 0, 0: half their mean square is 900 / 8 = 112.5; the mean of all eight totals is 190 / 8
    # = 23.75; the spread is root 112.5 / 23.75 = 0.44659; the ratio is 80 / 110.
    assert grain["area"]["spread"] == pytest.approx(math.sqrt(112.5) / 23.75, rel=1e-12)
    assert grain["area"]["spread"] == pytest.approx(0.44659, abs=1e-5)
    assert grain["area"]["ratio"] == pytest.approx(80 / 110, rel=1e-12)
    assert grain["area"]["first"] == 80 * NM**2 and grain["area"]["second"] == 110 * NM**2
    # count: first 1 3 0 0 (4), second 2 1 0 0 (3). Differences -1 and 2: half the mean square is
    # 5 / 8 = 0.625; the mean is 7 / 8 = 0.875; spread root 0.625 / 0.875 = 0.90351; ratio 4 / 3.
    assert grain["count"]["spread"] == pytest.approx(math.sqrt(0.625) / 0.875, rel=1e-12)
    assert grain["count"]["spread"] == pytest.approx(0.90351, abs=1e-5)
    assert grain["count"]["ratio"] == pytest.approx(4 / 3, rel=1e-12)
    # length, in steps of 0.948 pixel: first 29 and 19 + 19 + 9 = 47 (76), second 39 + 19 = 58 and
    # 49 (107). Differences -29 and -2: half the mean square is 845 / 8 = 105.625; the mean is
    # 183 / 8 = 22.875; spread root 105.625 / 22.875 = 0.44929; ratio 76 / 107.
    assert grain["length"]["spread"] == pytest.approx(math.sqrt(105.625) / 22.875, rel=1e-12)
    assert grain["length"]["spread"] == pytest.approx(0.44929, abs=1e-5)
    assert grain["length"]["ratio"] == pytest.approx(76 / 107, rel=1e-12)
    assert grain["length"]["first"] == pytest.approx(76 * STEP * NM, rel=1e-12)
    assert grain["length"]["second"] == pytest.approx(107 * STEP * NM, rel=1e-12)
    # hairline: area 10 0 20 0 against 10 0 30 0; count 1 0 1 0 against the same: a spread of 0
    # that was measured is a 0, and its ratio is 1
    hair = found["classes"]["hairline"]["measures"]
    assert hair["area"]["spread"] == pytest.approx(math.sqrt(12.5) / 8.75, rel=1e-12)
    assert hair["area"]["ratio"] == pytest.approx(30 / 40)
    assert hair["count"]["spread"] == 0.0 and hair["count"]["ratio"] == 1.0
    # the places that hold no crack of the class in either drawing
    assert [found["classes"][c]["no_crack"] for c in CLASSES] == [2, 2, 4]


def test_spread_is_worked_out_by_the_stated_formula_from_the_per_place_totals_by_hand():
    found = figures()
    area_first, area_second = [30, 50, 0, 0], [60, 50, 0, 0]
    assert found["classes"]["in_grain"]["measures"]["area"]["spread"] == pytest.approx(
        spread_of(area_first, area_second), rel=1e-12
    )
    assert spread_of([100, 60, 200], [150, 60, 120]) == pytest.approx(
        math.sqrt(8900 / 6) / 115, rel=1e-12
    )  # the divisor is the mean of both, not the first drawing's total


def test_for_area_the_spread_equals_the_scatter_of_double_labels_on_the_same_pairs(monkeypatch):
    monkeypatch.setattr(checks, "_twice_labelled", lambda section, labels: iter(pairs()))
    scatter = checks.double_labels()["cycled_first_hand_labels"]["scatter"]
    ratio = checks.double_labels()["cycled_first_hand_labels"]["total_ratio"]
    found = figures()["classes"]
    for crack in ("in_grain", "hairline"):
        measures = found[crack]["measures"]["area"]
        assert measures["spread"] == pytest.approx(scatter[crack], abs=0.005)  # it rounds to 2
        assert measures["ratio"] == pytest.approx(ratio[crack], abs=0.0005)
    assert math.isnan(scatter["open"]) and found["open"]["measures"]["area"]["spread"] is None


def test_the_totals_of_a_place_are_measured_as_the_budget_measures_a_block():
    """The same counting, the same length and the same area as `blocks.measure_blocks` over a
    block that is the whole place, for each drawing."""
    rng = np.random.default_rng(5)
    one = rng.random((3, 40, 70)) < 0.08
    two = rng.random((3, 40, 70)) < 0.1
    for length in ("2026-12-18", "2026-12-20"):
        found = budget.repeat_figures([(one, two)], NM, length)
        whole = [budget.blocks.Block(0, 40, 0, 70)]
        for crack in CLASSES:
            mine = found["classes"][crack]["measures"]
            first = measure_blocks(one, whole, NM, length)["blocks"][0]["classes"][crack]
            second = measure_blocks(two, whole, NM, length)["blocks"][0]["classes"][crack]
            for measure, key in budget.KEYS.items():
                assert mine[measure]["first"] == first[key]
                assert mine[measure]["second"] == second[key]


def test_one_place_with_two_equal_drawings_gives_a_spread_of_0_and_a_ratio_of_1():
    same = drawn({"open": [(5, 0, 30)]})
    found = budget.repeat_figures([(same, same.copy())], NM, "2026-12-18")
    one_place = found["classes"]["open"]["measures"]
    assert all(one_place[m]["spread"] == 0.0 and one_place[m]["ratio"] == 1.0 for m in ALL_MEASURES)


# ------------------------------------------------------------------ test 2: no crack at all


def test_a_class_with_no_crack_in_any_place_is_not_measured_and_never_a_zero():
    found = figures()
    for measure in ALL_MEASURES:
        none = found["classes"]["open"]["measures"][measure]
        assert none["spread"] is None and none["ratio"] is None
        assert none["why_spread"] == none["why_ratio"] == "no labelled crack of this class"
        lines = budget.repeat_lines(found, measure, "open")
        assert [x.kind for x in lines] == [NOT_MEASURED, NOT_MEASURED]
        assert all(x.value is None and x.reason == budget.NO_LABEL for x in lines)
        assert all(x.samples == 4 for x in lines)
    assert found["classes"]["open"]["no_crack"] == 4


def test_no_place_at_all_is_not_measured_with_its_own_reason():
    found = budget.repeat_figures([], NM, "2026-12-18")
    assert found["overlaps"] == 0
    for crack in CLASSES:
        for measure in ALL_MEASURES:
            figure = found["classes"][crack]["measures"][measure]
            assert figure["spread"] is None and figure["why_spread"] == budget.NO_OVERLAP


def test_a_class_drawn_only_in_the_first_drawings_has_a_spread_and_no_ratio():
    first = drawn({"hairline": [(5, 0, 30)]})
    found = budget.repeat_figures([(first, drawn({}))], NM, "2026-12-18")
    figure = found["classes"]["hairline"]["measures"]["area"]
    assert figure["spread"] == pytest.approx(math.sqrt(30**2 / 2) / 15, rel=1e-12)
    assert figure["ratio"] is None and figure["why_ratio"] == budget.NO_SECOND
    lines = budget.repeat_lines(found, "area", "hairline")
    assert [x.kind for x in lines] == [RANDOM, NOT_MEASURED]


def test_a_class_with_a_crack_but_no_length_is_not_called_unlabelled():
    dots = np.zeros((3, 8, 8), dtype=bool)
    dots[0, 2, 2] = True  # one pixel: a crack with no step, so a length of 0
    found = budget.repeat_figures([(dots, dots.copy())], NM, "2026-12-18")
    figure = found["classes"]["in_grain"]["measures"]["length"]
    assert figure["spread"] is None and figure["why_spread"] == budget.NO_THIS_LABEL
    assert found["classes"]["in_grain"]["measures"]["count"]["spread"] == 0.0


def test_a_place_that_is_not_three_boolean_planes_is_refused():
    with pytest.raises(ValueError, match="boolean"):
        budget.repeat_figures([(drawn({}).astype(np.uint8), drawn({}))], NM, "2026-12-18")
    with pytest.raises(ValueError, match="3, rows, columns"):
        budget.repeat_figures([(drawn({})[:2], drawn({}))], NM, "2026-12-18")
    with pytest.raises(ValueError, match="length"):
        budget.repeat_figures([], NM, "2026-12-19")


# ------------------------------------------------------------------ the lines


def built(repeat, coarse=None, length="2026-12-18"):
    label = planes(
        64,
        128,
        in_grain=[(10, 14, 5, 55), (30, 34, 70, 120)],
        open=[(40, 44, 10, 40)],
        hairline=[(20, 22, 0, 30), (50, 52, 80, 100)],
    )
    marked = planes(64, 128, in_grain=[(10, 14, 5, 50)], open=[(40, 44, 10, 40)])
    kept = side_by_side(2, 64, 64)
    return build(
        measure_blocks(label, kept, NM, length),
        {0: measure_blocks(label, kept, NM, length), 1: measure_blocks(marked, kept, NM, length)},
        edges.edge_line(label),
        coarse,
        "average",
        repeat,
    )


def lines_of(found, measure, crack):
    return [
        x
        for x in found.lines
        if (x.measure, x.crack, x.name) == (measure, crack, budget.NAME_REPEAT)
    ]


def test_the_spread_is_a_random_line_and_the_ratio_a_signed_bias_with_the_words_of_their_source():
    found = built(figures())
    spread, ratio = lines_of(found, "area", "in_grain")
    assert (spread.kind, ratio.kind) == (RANDOM, BIAS)
    assert spread.value == pytest.approx(math.sqrt(112.5) / 23.75, rel=1e-12)
    assert ratio.value == pytest.approx(80 / 110 - 1, rel=1e-12) and ratio.value < 0  # its sign
    assert spread.samples == ratio.samples == 4  # the number of places drawn twice
    assert "measured on the cycled section's first hand labels" in spread.setting
    assert "measured on the cycled section's first hand labels" in ratio.setting
    assert "not combined" not in spread.setting
    assert "2 with no crack of this class" in spread.source  # the places with no crack
    assert spread.name == "labelling, the dataset's own repeat"
    for measure in ALL_MEASURES:
        for crack in CLASSES:
            assert len(lines_of(found, measure, crack)) == 2


def test_without_the_figures_the_line_is_one_line_not_measured_with_its_reason():
    found = built(None)
    for measure in ALL_MEASURES:
        for crack in CLASSES:
            (only,) = lines_of(found, measure, crack)
            assert only.kind == NOT_MEASURED and only.value is None
            assert only.reason == "the dataset's own repeat was not given to this budget"
    assert "labelling, person against person" not in {x.name for x in found.lines}


def test_the_figures_must_have_been_measured_with_the_length_of_the_blocks():
    with pytest.raises(ValueError, match="length"):
        built(figures("2026-12-20"))


# ------------------------------------------------------------------ test 3: combined, shown without


def squares(values):
    return math.sqrt(sum(v * v for v in values))


def test_by_hand_the_total_has_every_random_line_and_the_total_without_omits_the_repeat():
    # by hand: 0.03, 0.04 and 0.12 give 0.13 (0.0009 + 0.0016 + 0.0144 = 0.0169); without it 0.05
    lines = [
        Line("area", "open", "first", RANDOM, 0.03, 5, "built"),
        Line("area", "open", budget.NAME_REPEAT, RANDOM, 0.12, 4, "built", "any"),
        Line("area", "open", "second", RANDOM, 0.04, 5, "built"),
    ]
    found = combine(lines)
    assert found.value == pytest.approx(0.13, rel=1e-12)
    assert found.without_repeat == pytest.approx(0.05, rel=1e-12)
    assert found.random == ("first", f"{budget.NAME_REPEAT}, any", "second")


def test_on_a_built_budget_the_total_includes_the_repeat_spread_and_the_total_without_does_not():
    with_it, without = built(figures()), built(None)
    for measure in ALL_MEASURES:
        for crack in CLASSES:
            mine = [x for x in with_it.lines if (x.measure, x.crack) == (measure, crack)]
            theirs = [x for x in without.lines if (x.measure, x.crack) == (measure, crack)]
            a, b = combine(mine), combine(theirs)
            every = [x.value for x in mine if x.kind == RANDOM]
            others = [x.value for x in mine if x.kind == RANDOM and x.name != budget.NAME_REPEAT]
            repeated = [x for x in mine if x.kind == RANDOM and x.name == budget.NAME_REPEAT]
            assert a.value == (pytest.approx(squares(every), rel=1e-12) if every else None)
            assert a.without_repeat == (
                pytest.approx(squares(others), rel=1e-12) if others else None
            )
            # without the line it is what a budget that was not given the line gives
            assert a.without_repeat == b.value
            assert any(budget.NAME_REPEAT in name for name in a.random) == bool(repeated)
    # a hand-worked case: in_grain area, the spread is sqrt(112.5) / 23.75 = 0.4466
    mine = [x for x in with_it.lines if (x.measure, x.crack) == ("area", "in_grain")]
    spread = next(x for x in mine if x.name == budget.NAME_REPEAT and x.kind == RANDOM)
    assert spread.value == pytest.approx(math.sqrt(112.5) / 23.75, rel=1e-12)
    found = combine(mine)
    assert found.value**2 == pytest.approx(found.without_repeat**2 + spread.value**2, rel=1e-12)
    assert found.value > found.without_repeat > 0


def test_the_bias_rows_are_in_neither_total_and_the_ratio_stays_listed_with_its_sign():
    lines = [
        Line("area", "open", "first", RANDOM, 0.03, 5, "built"),
        Line("area", "open", budget.NAME_REPEAT, RANDOM, 0.12, 4, "built", "spread"),
        Line("area", "open", budget.NAME_REPEAT, BIAS, -0.5, 4, "built", "ratio"),
        Line("area", "open", "edge", BIAS, 0.25, 5, "built"),
        Line("area", "open", "second", RANDOM, 0.04, 5, "built"),
    ]
    found = combine(lines)
    assert found.value == pytest.approx(0.13, rel=1e-12)  # no 0.5 and no 0.25 in it
    assert found.without_repeat == pytest.approx(0.05, rel=1e-12)
    assert dict(found.bias) == {f"{budget.NAME_REPEAT}, ratio": -0.5, "edge": 0.25}
    alone = combine(lines[2:4])
    assert alone.value is None and alone.without_repeat is None
    assert alone.words == "no random line measured"


def test_with_the_line_not_measured_the_two_totals_are_equal_and_never_a_gap():
    # a class with no crack in any place, and a budget not given the figures at all
    found = built(figures())
    for measure in ALL_MEASURES:
        mine = [x for x in found.lines if (x.measure, x.crack) == (measure, "open")]
        assert all(x.kind == NOT_MEASURED for x in mine if x.name == budget.NAME_REPEAT)
        a = combine(mine)
        assert a.value is not None and a.value == a.without_repeat
    plain = result(found)
    for measure in ALL_MEASURES:
        one = plain["combined"][measure]["open"]
        assert one["value"] == one["without_repeat"] is not None
    # the table shows them equal, in the same cell text
    for part in plain["table"].split("### ")[1:]:
        both = [x for x in part.splitlines() if x.startswith("| combined random lines")]
        assert len(both) == 2
        total, without = (x.split("|")[-4:-1] for x in both)
        assert total[2] == without[2] and "no random" not in total[2]
    # and a budget given no figures has the one line not measured and the total of the others
    for measure in ALL_MEASURES:
        for crack in CLASSES:
            mine = [x for x in built(None).lines if (x.measure, x.crack) == (measure, crack)]
            assert combine(mine).value == combine(mine).without_repeat


def test_the_result_and_the_table_give_both_totals_with_the_words_only_when_the_figures_are_held():
    with_it, without = result(built(figures())), result(built(None))
    for measure in ALL_MEASURES:
        for crack in CLASSES:
            x, y = with_it["combined"][measure][crack], without["combined"][measure][crack]
            assert "without_repeat" not in y  # as the recorded budgets, which do not hold the line
            assert x["without_repeat"] == y["value"]
            if crack == "in_grain":
                assert x["value"] > x["without_repeat"]
            assert any(budget.NAME_REPEAT in name for name in x["random"]) == (crack != "open")
    assert with_it["repeat"]["overlaps"] == 4 and without["repeat"] is None
    text, plain = with_it["table"], without["table"]
    # the table without the figures is what it was: no second row, no paragraph
    assert "without the dataset's own repeat" not in plain
    assert "Labelling, the dataset's own repeat:" not in plain
    assert [x for x in plain.splitlines() if x.startswith("| combined random lines")] == [
        x for x in plain.splitlines() if "combined random lines" in x
    ]
    # with them, each table has the total and, under it, the total without the line
    for part in text.split("### ")[1:]:
        rows = [x for x in part.splitlines() if x.startswith("| combined random lines")]
        assert [x.split("|")[1].strip() for x in rows] == [
            "combined random lines",
            "combined random lines, without the dataset's own repeat",
        ]
    area = text.split("### Area")[1]
    spread_row = next(x for x in area.splitlines() if "spread of two labellings" in x)
    assert spread_row.startswith("| labelling, the dataset's own repeat, spread of two labellings")
    assert "measured on the cycled section's first hand labels" in spread_row
    assert "(random) |" in spread_row and "not combined" not in spread_row
    assert "44.7%" in spread_row  # 0.4466, in_grain, area
    ratio_row = next(x for x in area.splitlines() if "first labelling's total over" in x)
    assert "(bias)" in ratio_row and "-27.3%" in ratio_row  # 80 / 110 - 1, with its sign
    total_row, without_row = (
        next(x for x in area.splitlines() if x.startswith(start))
        for start in ("| combined random lines |", "| combined random lines, without")
    )
    cells = lambda row: [c.strip() for c in row.split("|")[2:-1]]  # noqa: E731
    cell = lambda value: f"{value * 100:.1f}%"  # noqa: E731
    mine = [x for x in built(figures()).lines if (x.measure, x.crack) == ("area", "in_grain")]
    assert cells(total_row)[0] == cell(combine(mine).value)
    assert cells(without_row)[0] == cell(combine(mine).without_repeat)
    assert cells(total_row)[0] != cells(without_row)[0]
    # the words under each table: combined, the total without it, and the two reasons
    note = next(
        x for x in text.splitlines() if x.startswith("Labelling, the dataset's own repeat:")
    )
    for words in (
        "measured on the cycled section's first hand labels",
        "on 4 overlaps",
        "combined into the combined row like every other random line",
        "the total without it is also shown in the row below",
        "about 11 by 23 micrometres while the other random lines are per block",
        "does not say whether a second person drew the second drawing",
        "a bias, never added in",
        "Overlaps with no crack of the class in either drawing: in_grain 2, hairline 2, open 4.",
        "no label of this section is read for it",
    ):
        assert words in note, words
    assert "not combined" not in note
    assert text.count("Labelling, the dataset's own repeat:") == 3  # once under each table


def test_a_random_line_of_any_name_is_combined_and_only_the_repeat_is_left_out_of_the_other_total():
    others = [
        Line("area", "open", "first", RANDOM, 0.03, 5, "built"),
        Line("area", "open", budget.NAME_REPEAT, RANDOM, 0.12, 4, "built", "any"),
        Line("area", "open", "second", RANDOM, 0.04, 5, "built"),
    ]
    found = combine(others)
    assert found.random == ("first", f"{budget.NAME_REPEAT}, any", "second")
    alone = combine(others[1:2])
    assert alone.value == pytest.approx(0.12, rel=1e-12)
    assert alone.without_repeat is None  # no other random line: words, never 0


# ------------------------------------------------------------------ the two entries it changes


def test_the_person_against_person_entry_is_replaced_and_the_new_reader_reason_is_the_new_one():
    names = [name for name, _ in budget.STATED]
    assert "labelling, person against person" not in names
    assert names == [
        "labelling, a new reader against the published labels",
        "settings (cut-off and smallest object)",
        "section to section and cell to cell",
    ]
    reasons = dict(budget.STATED)
    assert reasons["labelling, a new reader against the published labels"] == (
        "no new labels were made; the labelling kit in this repository was not used for any result"
    )
    assert reasons["settings (cut-off and smallest object)"] == "a later piece of work"
    assert reasons["section to section and cell to cell"] == (
        "one section per condition, so no spread between them"
    )


# ------------------------------------------------------------------ test 4: the length named


def band():
    """A band two pixels wide at 45 degrees: "2026-12-18" thins it to one pixel, a length of 0,
    where "2026-12-20" reads about 98."""
    i, j = np.mgrid[:80, :80]
    return (i - j >= 0) & (i - j < 2) & (i + j >= 11) & (i + j < 150)


def band_pairs():
    first = np.zeros((3, 80, 80), dtype=bool)
    second = first.copy()
    first[0] = band()
    second[0] = band() & (np.mgrid[:80, :80][0] < 60)
    return [(first, second)]


def test_the_length_figures_use_the_length_named_and_the_default_uses_the_default():
    early = budget.repeat_figures(band_pairs(), NM, "2026-12-18")
    later = budget.repeat_figures(band_pairs(), NM, "2026-12-20")
    early_length = early["classes"]["in_grain"]["measures"]["length"]
    later_length = later["classes"]["in_grain"]["measures"]["length"]
    assert early_length["first"] == 0.0  # the earlier thinning loses the whole band
    assert later_length["first"] == pytest.approx(98 * NM, rel=0.10)
    first, second = band_pairs()[0]
    for name, found in (("2026-12-18", early), ("2026-12-20", later)):
        whole = [budget.blocks.Block(0, 80, 0, 80)]
        own = measure_blocks(first, whole, NM, name)["blocks"][0]["classes"]["in_grain"]
        assert found["classes"]["in_grain"]["measures"]["length"]["first"] == own["length_nm"]
        assert found["length"] == name
    # count and area do not depend on the length
    for measure in ("count", "area"):
        assert (
            early["classes"]["in_grain"]["measures"][measure]
            == (later["classes"]["in_grain"]["measures"][measure])
        )


def small_run(tmp_path, section, repeat, length="2026-12-18"):
    """`budget.run` on one built tile of 1,024 pixels with a stand-in reader and stand-in model
    files in a temporary folder: the section's own labels are the built `truth`."""
    results = tmp_path / "results"
    (results / "models").mkdir(parents=True, exist_ok=True)
    (results / "models" / f"{section}-seed0.pt").write_bytes(b"weights")
    truth = np.zeros((3, 1024, 1024), dtype=bool)
    truth[0, 100:104, 100:300] = True
    truth[2, 500:504, 200:500] = True
    return budget.run(
        section, 1024, 0, 1024, 0.5, [0], length, results,
        load=lambda name, file: (lambda image: image.copy()),
        tiles=[cracks.Tile(section, 0)],
        mask_of=lambda tile: truth,
        image_of=lambda tile: truth,
        shape=(1024, 1024),
        repeat=repeat,
    )  # fmt: skip


def own_length_spread(found):
    (line,) = [
        x
        for x in found["lines"]
        if (x["measure"], x["crack"], x["name"]) == ("length", "in_grain", budget.NAME_REPEAT)
        and x["kind"] == RANDOM
    ]
    return line["value"]


def test_the_budget_gives_the_length_it_was_asked_for_to_the_line(tmp_path):
    nm = cracks.SECTIONS["cycled"].nm_per_px
    default = small_run(tmp_path, "initial", lambda: iter(band_pairs()))
    later = small_run(tmp_path, "initial", lambda: iter(band_pairs()), "2026-12-20")
    for found, name in ((default, "2026-12-18"), (later, "2026-12-20")):
        direct = budget.repeat_figures(band_pairs(), nm, name)
        assert found["repeat"] == direct
        assert found["repeat"]["length"] == name == found["length"]
        assert (
            own_length_spread(found)
            == direct["classes"]["in_grain"]["measures"]["length"]["spread"]
        )
    # the first drawing's band reads 0 under the earlier thinning, so the spread is another one
    assert own_length_spread(default) != own_length_spread(later)


# ------------------------------------------------------------------ test 5: other sections


@pytest.mark.parametrize("section", ["initial", "stored"])
def test_a_budget_of_another_section_shows_the_line_and_reads_no_label_of_that_section_for_it(
    monkeypatch, tmp_path, section
):
    asked = []

    def only_the_first_hand_labels_of_the_cycled_section(name, labels):
        asked.append((name, labels))
        if (name, labels) != ("cycled", "manual"):
            raise AssertionError(f"the repeat line asked for the labels {labels} of {name}")
        return iter(pairs())

    monkeypatch.setattr(checks, "_twice_labelled", only_the_first_hand_labels_of_the_cycled_section)
    found = small_run(tmp_path, section, None)  # no stand-in for the places: the default is read
    assert asked == [("cycled", "manual")]  # the one thing read for the line
    repeat = [x for x in found["lines"] if x["name"] == budget.NAME_REPEAT]
    assert len(repeat) == 3 * 3 * 2
    assert all("measured on the cycled section's first hand labels" in x["setting"] for x in repeat)
    assert found["section"] == section and found["repeat"]["overlaps"] == 4
    assert "measured on the cycled section's first hand labels" in found["table"]
    assert "spread of two labellings of one area" in found["table"]
    assert found["repeat_over"] == (
        "checks.repeat_pairs, the overlaps of the cycled section's first hand labels, not the "
        "labels of this section; length as of 2026-12-18"
    )
    # the figures are those of the pairs read, at the pixel size of the section they come from
    direct = budget.repeat_figures(pairs(), cracks.SECTIONS["cycled"].nm_per_px, "2026-12-18")
    assert found["repeat"] == direct


def test_the_pairs_the_budget_reads_are_the_first_hand_labels_of_the_cycled_section_only():
    assert (checks.REPEAT_SECTION, checks.REPEAT_LABELS) == ("cycled", "manual")
    # nothing here may reach the real data: the guard above makes `cracks.root` fail
    with pytest.raises(AssertionError, match="real data"):
        next(checks.repeat_pairs())


def test_the_command_passes_the_budget_the_places_through_the_same_stand_in_as_the_tests_use(
    monkeypatch, tmp_path
):
    """The command's own run, with the stand-in section of `test_budget`, reads the stand-in
    places and none of the (unreachable) real ones."""
    stand_in_section(monkeypatch, tmp_path)
    asked = []
    monkeypatch.setattr(
        checks, "_twice_labelled", lambda name, labels: asked.append((name, labels)) or iter([])
    )
    found = budget.run("stored", 1024, 0, 1024, 0.5, [0])
    assert asked == [("cycled", "manual")]
    assert found["repeat"]["overlaps"] == 0
    assert {x["reason"] for x in found["lines"] if x["name"] == budget.NAME_REPEAT} == {
        budget.NO_OVERLAP
    }


# ------------------------------------------------------------------ test 6: nothing else changes


def golden_inputs():
    """The built inputs the file `budget_before_repeat.json` was made from, by the code of `main`
    before this line existed: `budget.result(budget.build(*inputs))`."""
    label = planes(
        64,
        128,
        in_grain=[(10, 14, 5, 55), (30, 34, 70, 120)],
        open=[(40, 44, 10, 40)],
        hairline=[(20, 22, 0, 30), (50, 52, 80, 100)],
    )
    marked = planes(64, 128, in_grain=[(10, 14, 5, 50)], open=[(40, 44, 10, 40)])
    kept = side_by_side(2, 64, 64)
    return (
        measure_blocks(label, kept, NM, "2026-12-18"),
        {
            0: measure_blocks(label, kept, NM, "2026-12-18"),
            1: measure_blocks(marked, kept, NM, "2026-12-18"),
        },
        edges.edge_line(label),
        coarse_result(0.8),
    )


def golden():
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


def kept_lines(rows, drop):
    return [x for x in rows if x["name"] != drop]


def non_empty(text):
    return [x for x in text.splitlines() if x.strip()]


@pytest.mark.parametrize("given", [True, False])
def test_every_field_that_existed_before_is_what_main_gave_except_the_two_entries(given):
    before = golden()
    new = result(build(*golden_inputs(), "average", figures() if given else None))
    assert set(new) - set(before) == {"repeat"}  # the one field that is new
    for key in ("blocks", "seeds", "model_seed"):
        assert new[key] == before[key]
    # lines: the same ones in the same order, without the line that went and the lines that came
    gone = "labelling, person against person"
    came = budget.NAME_REPEAT
    old_lines, new_lines = kept_lines(before["lines"], gone), kept_lines(new["lines"], came)
    assert len(old_lines) == len(new_lines) == 3 * 3 * 12
    reader = "labelling, a new reader against the published labels"
    for x, y in zip(old_lines, new_lines, strict=True):
        if x["name"] == reader:
            assert x["reason"] == "waits for the blind labels, which a second reader makes"
            assert y["reason"] == (
                "no new labels were made; the labelling kit in this repository was not used for "
                "any result"
            )
            x = {**x, "reason": y["reason"]}
        assert x == y
    assert [x["name"] for x in before["lines"]].count(gone) == 9
    assert [x["name"] for x in new["lines"]].count(came) == (18 if given else 9)
    assert gone not in [x["name"] for x in new["lines"]]
    # the combined figures: with the line given, the total is the new one (it holds the line) and
    # the total without the line is what main gave; every other field is the same, but the list of
    # names not measured and the names of what went in, which now hold the line's spread and ratio
    for measure in ALL_MEASURES:
        for crack in CLASSES:
            x, y = before["combined"][measure][crack], new["combined"][measure][crack]
            assert [n for n in x.pop("not_measured") if n != gone] == [
                n for n in y.pop("not_measured") if not n.startswith(came)
            ]
            if given:
                assert y.pop("without_repeat") == x["value"]
                y["random"] = [n for n in y["random"] if not n.startswith(came)]
                y["bias"] = [b for b in y["bias"] if not b[0].startswith(came)]
                if y["value"] != x["value"]:
                    assert y["value"] > x["value"]
                    y["value"] = x["value"]
            else:
                assert "without_repeat" not in y
            assert x == y
    # the table: every line of it that is not about the two entries or the combined rows is the same
    keep = lambda t: [  # noqa: E731
        x
        for x in non_empty(t)
        if "person against person" not in x
        and "the dataset's own repeat" not in x
        and "a new reader" not in x
        and not (given and "combined random lines" in x)
        and not (given and x.startswith(("Combined: ", "in_grain: ")))
    ]
    assert keep(before["table"]) == keep(new["table"])
    one = lambda t: [x for x in non_empty(t) if "a new reader" in x]  # noqa: E731
    assert len(one(before["table"])) == len(one(new["table"])) == 6
    assert all("labelling kit" in x or "(not measured)" in x for x in one(new["table"]))


def test_the_golden_file_is_made_by_main_and_is_not_a_result_of_a_real_section():
    before = golden()
    assert set(before) == {"blocks", "seeds", "model_seed", "lines", "combined", "table"}
    assert len(before["lines"]) == 3 * 3 * 13
    assert all(x["source"] != "" for x in before["lines"])
    assert before["blocks"] == 2 and before["seeds"] == [0, 1]
    assert [asdict(x) for x in []] == []
    assert GOLDEN.stat().st_size < 200_000


def test_the_other_not_measured_lines_keep_their_reasons_in_a_built_budget():
    found = built(figures())
    for measure in ALL_MEASURES:
        for crack in CLASSES:
            reasons = {
                x.name: x.reason
                for x in found.lines
                if (x.measure, x.crack, x.kind) == (measure, crack, NOT_MEASURED)
                and x.name in dict(budget.STATED)
            }
            assert reasons == dict(budget.STATED)
