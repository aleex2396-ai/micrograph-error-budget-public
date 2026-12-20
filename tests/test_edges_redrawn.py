"""The edge line compares each shifted label with the same re-drawing at zero shift.

Built pictures only, never a real label. A shifted picture is the label traced, smoothed and cut
at half coverage, and then moved, so a ratio to the label's own pixels holds the move and the
re-drawing together. These tests pin what each ratio holds: the ratio to the re-drawn label is the
move alone, the ratio to the unshifted label is unchanged from before, and `redrawing` is what the
re-drawing alone does.
"""

import numpy as np
import pytest
from test_edges import crack

from errorbudget import edges
from errorbudget.cracks import CLASSES
from errorbudget.edges import edge_line, shift_edges
from errorbudget.measure import measure

SHIFTS = (-1.0, -0.5, 0.5, 1.0)
FIRST = CLASSES[0]


def stack(mask: np.ndarray) -> np.ndarray:
    out = np.zeros((len(CLASSES), *mask.shape), bool)
    out[0] = mask
    return out


def strip(length: int, width: int = 4, columns: bool = False) -> np.ndarray:
    """A straight strip of whole pixels on the pixel grid, along the rows or the columns."""
    mask = np.zeros((width + 56, length + 40), bool)
    mask[28 : 28 + width, 20 : 20 + length] = True
    return mask.T.copy() if columns else mask


def toothed(length: int = 120, together: bool = False) -> np.ndarray:
    """A strip 4 pixels wide with one-pixel teeth on both sides, a tooth every second pixel.
    `together` puts the teeth of the two sides at the same columns, otherwise they alternate."""
    mask = np.zeros((60, length + 40), bool)
    mask[28:32, 20 : 20 + length] = True
    mask[27, 20 + together : 20 + length : 2] = True
    mask[32, 21 : 20 + length : 2] = True
    return mask


def disc(radius: float) -> np.ndarray:
    y, x = np.mgrid[:60, :60] - 29.0
    return y**2 + x**2 <= radius**2


def redrawn_share(mask: np.ndarray) -> np.ndarray:
    """The shares of the label re-drawn with a shift of exactly 0, from the same functions that
    cut every shifted picture."""
    reach = edges._reach(SHIFTS)
    padded, windows = edges._fields(mask, reach)
    return edges._cut(padded, windows, 0, reach)


def rows(report: dict, name: str = FIRST) -> dict:
    return {r["shift"]: r for r in report["classes"][name]["shifts"]}


# 1. Straight strips -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("columns", "length"),
    [(False, 100), (False, 150), (False, 200), (False, 400), (True, 400)],
)
def test_on_a_straight_strip_the_ratios_to_the_redrawn_label_are_the_move_alone(columns, length):
    """4 px wide: area ratios 0.5, 0.75, 1.25 and 1.5 within the 2% edges.py states for that
    width; length within 2% of 1 at all four shifts.

    Left out on purpose, so that nothing here claims them: strips along the columns shorter than
    400 px, and bands at 45 degrees. `measure.py` reads the length of both wrongly after a shift,
    and that is the length measurement, not the move of the edge: a strip along the columns of 100
    to 200 px comes out up to 4.1% off, and a 4 px band at 45 degrees comes out with about half
    its length, about double or nothing, and up to 28% off at 44 or 46 degrees."""
    found = rows(edge_line(stack(strip(length, columns=columns)), shifts=SHIFTS))
    for by, expect in zip(SHIFTS, (0.5, 0.75, 1.25, 1.5), strict=True):
        assert found[by]["area_ratio_to_redrawn"] == pytest.approx(expect, rel=0.02), by
        assert found[by]["length_ratio_to_redrawn"] == pytest.approx(1.0, abs=0.02), by
        assert found[by]["count_ratio_to_redrawn"] == 1.0, by
    assert found[0.5]["area_ratio_to_redrawn"] - 1 == pytest.approx(0.25, abs=0.02 * 1.25)


def test_the_area_ratio_to_the_redrawn_label_is_the_area_over_the_redrawn_area():
    mask = strip(120)
    found = rows(edge_line(stack(mask), shifts=SHIFTS))
    redrawn = redrawn_share(mask).sum(dtype=np.float64)
    for by in SHIFTS:
        assert found[by]["area_ratio_to_redrawn"] == pytest.approx(found[by]["area"] / redrawn)


# 2. A jagged outline: the re-drawing alone shortens the length -----------------------------


@pytest.mark.parametrize("together", [False, True])
def test_a_toothed_strip_is_shortened_by_the_redrawing_and_the_move_alone_leaves_the_length(
    together,
):
    """The test that would have caught the fault: against the label's own pixels the length is
    below 1 even for an edge moved out, because the re-drawn outline is smoother; against the
    re-drawn label it stays within 3% of 1."""
    report = edge_line(stack(toothed(together=together)), shifts=SHIFTS)
    about = report["classes"][FIRST]
    assert about["redrawing"]["length"] < 1
    assert about["redrawn"]["length"] < about["unshifted"]["length"]
    found = rows(report)
    assert found[0.5]["length_ratio"] < 1  # to the unshifted label: the fault
    assert found[0.5]["length_ratio"] == pytest.approx(
        found[0.5]["length_ratio_to_redrawn"] * about["redrawing"]["length"]
    )
    for by in SHIFTS:
        assert found[by]["length_ratio_to_redrawn"] == pytest.approx(1.0, abs=0.03), by
    # the teeth are the only difference: the same strip without them is not shortened
    plain = edge_line(stack(strip(120)), shifts=SHIFTS)["classes"][FIRST]
    assert plain["redrawing"]["length"] == pytest.approx(1.0, abs=0.001)


# 3. Zero shift ---------------------------------------------------------------------------


def test_the_redrawn_area_at_zero_shift_is_the_sum_of_the_shares():
    for mask in (strip(40), disc(10), toothed()):
        redrawn = edge_line(stack(mask), shifts=SHIFTS)["classes"][FIRST]["redrawn"]
        share = redrawn_share(mask)
        assert redrawn["area"] == float(share.sum(dtype=np.float64))
        assert redrawn["pixels"] == int((share >= 0.5).sum())
        now = measure(share >= 0.5)
        assert (redrawn["length"], redrawn["count"]) == (float(now.length), int(now.count))
        # the same as a shift too small to matter, which is the public way to ask for it
        assert shift_edges(mask, 1e-9).sum() == pytest.approx(share.sum(), abs=0.05)


def test_the_redrawn_area_of_a_disc_and_of_a_short_strip_is_close_to_the_labels_own():
    disc_found = edge_line(stack(disc(10)), shifts=SHIFTS)["classes"][FIRST]
    assert disc_found["redrawn"]["area"] == pytest.approx(disc_found["unshifted"]["area"], rel=0.01)
    assert disc_found["redrawing"]["area"] == pytest.approx(1.0, abs=0.01)
    # a strip 4 pixels wide and 40 long, square ends: the issue asks for 2%
    short = edge_line(stack(strip(40)), shifts=SHIFTS)["classes"][FIRST]
    assert short["redrawn"]["area"] == pytest.approx(short["unshifted"]["area"], rel=0.02)


def test_redrawing_is_the_redrawn_over_the_unshifted_for_area_length_and_count():
    for mask in (toothed(), strip(120, columns=True), disc(10)):
        about = edge_line(stack(mask), shifts=SHIFTS)["classes"][FIRST]
        for key in ("area", "length", "count"):
            before = about["unshifted"][key]
            expect = None if before == 0 else about["redrawn"][key] / before
            assert about["redrawing"][key] == expect
        for by, row in rows(edge_line(stack(mask), shifts=SHIFTS)).items():
            for key in ("area", "length", "count"):
                if row[f"{key}_ratio"] is not None and about["redrawing"][key]:
                    assert row[f"{key}_ratio"] == pytest.approx(
                        row[f"{key}_ratio_to_redrawn"] * about["redrawing"][key]
                    ), (by, key)


def test_a_class_with_nothing_has_no_redrawing_and_no_ratio_to_the_redrawn_label():
    about = edge_line(stack(strip(60)), shifts=SHIFTS)["classes"][CLASSES[2]]
    assert about["redrawn"] == {"area": 0.0, "length": 0.0, "count": 0, "pixels": 0}
    assert about["redrawing"] == {"area": None, "length": None, "count": None}
    for row in about["shifts"]:
        for key in ("area", "length", "count"):
            assert row[f"{key}_ratio_to_redrawn"] is None


def test_a_label_with_no_length_has_none_to_compare_in_either_way():
    """measure.py gives a disc no length, so no ratio of length is defined to either reference."""
    about = edge_line(stack(disc(10)), shifts=SHIFTS)["classes"][FIRST]
    assert about["unshifted"]["length"] == 0 and about["redrawing"]["length"] is None
    for row in about["shifts"]:
        assert row["length_ratio"] is None
        assert row["length_ratio_to_redrawn"] is None or row["length"] > 0


# 4. The earlier fields are what they were --------------------------------------------------


def test_the_fields_that_were_there_before_are_unchanged():
    # the picture `tests/test_edges.py` builds with `crack(4, degrees=30)`, and the numbers
    # `edge_line` gave on it at the commit before this change
    mask = crack(4, degrees=30)
    report = edge_line(stack(mask), shifts=(0.5, -0.5, 1.0, -1.0))
    about = report["classes"][FIRST]
    assert about["unshifted"] == {"area": 816.0, "length": 204.152, "count": 1}
    expected = {
        0.5: (1021.375, 205.88400000000001, 1023, 1.2516850490196079, 1.008483874759983),
        -0.5: (610.625, 201.86399999999998, 608, 0.7483149509803921, 0.988792664289353),
        1.0: (1232.0625, 206.048, 1250, 1.5098805147058822, 1.0092871977742075),
        -1.0: (404.625, 205.49200000000002, 432, 0.4958639705882353, 1.0065637368235434),
    }
    for by, (area, length, pixels, area_ratio, length_ratio) in expected.items():
        row = rows(report)[by]
        assert row["area"] == pytest.approx(area, rel=1e-12)
        assert row["length"] == pytest.approx(length, rel=1e-12)
        assert row["pixels"] == pixels
        assert row["area_ratio"] == pytest.approx(area_ratio, rel=1e-12)
        assert row["length_ratio"] == pytest.approx(length_ratio, rel=1e-12)
        assert (row["count"], row["count_ratio"], row["removed"]) == (1, 1.0, 0)


def test_the_fields_that_were_there_before_follow_from_shift_edges_and_measure_py():
    for mask in (toothed(), strip(120, columns=True), disc(10), np.zeros((40, 40), bool)):
        before = measure(mask)
        report = edge_line(stack(mask), shifts=SHIFTS)
        for by, row in rows(report).items():
            share = shift_edges(mask, by)
            now = measure(share >= 0.5)
            assert row["area"] == float(share.sum(dtype=np.float64))
            assert (row["length"], row["count"]) == (float(now.length), int(now.count))
            assert row["pixels"] == int((share >= 0.5).sum())
            for key, found, was in (
                ("area", row["area"], before.area),
                ("length", now.length, before.length),
                ("count", now.count, before.count),
            ):
                assert row[f"{key}_ratio"] == (None if was == 0 else float(found / was)), key


def test_every_row_gains_the_three_ratios_to_the_redrawn_label_and_each_class_its_two_blocks():
    about = edge_line(stack(strip(60)))["classes"][FIRST]
    assert set(about) == {"unshifted", "redrawn", "redrawing", "shifts"}
    assert set(about["unshifted"]) == {"area", "length", "count"}
    assert set(about["redrawn"]) == {"area", "length", "count", "pixels"}
    assert set(about["redrawing"]) == {"area", "length", "count"}
    for row in about["shifts"]:
        assert {
            "area_ratio_to_redrawn",
            "length_ratio_to_redrawn",
            "count_ratio_to_redrawn",
        } <= set(row)
        assert all(type(v) in (int, float, type(None)) for v in row.values())
