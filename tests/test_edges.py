"""Known answers for moving label edges: built pictures only, never a real label."""

import numpy as np
import pytest
from scipy import ndimage

from errorbudget.cracks import CLASSES
from errorbudget.edges import edge_line, shift_edges
from errorbudget.implant import Line, draw
from errorbudget.measure import measure

SHAPE = (300, 300)
SHIFTS = (0.5, -0.5, 1.0, -1.0)
RATIOS = (1.25, 0.75, 1.5, 0.5)


def crack(width: float, length: float = 200.0, degrees: float = 0.0, centre=(150.5, 150.5)):
    """The label of a straight drawn crack: pixels at least half covered, as `draw` paints it."""
    t = np.deg2rad(degrees)
    half = length / 2 * np.array([np.sin(t), np.cos(t)])
    points = np.array([np.array(centre) - half, np.array(centre) + half])
    return draw([Line(points, np.array([width, width]))], SHAPE).mask


def pair(width: float, gap: int) -> np.ndarray:
    """Two horizontal cracks with `gap` empty pixel rows between them."""
    mask = np.zeros(SHAPE, bool)
    mask[100 : 100 + width, 50:250] = True
    mask[100 + width + gap : 100 + 2 * width + gap, 50:250] = True
    return mask


def disc(radius: float) -> np.ndarray:
    y, x = np.mgrid[:60, :60] - 29.0
    return y**2 + x**2 <= radius**2


def row(report: dict, name: str, shift: float) -> dict:
    return next(r for r in report["classes"][name]["shifts"] if r["shift"] == shift)


def stack(*masks: np.ndarray) -> np.ndarray:
    """A label stack in the order of CLASSES, empty where a class is not given."""
    out = np.zeros((len(CLASSES), *SHAPE), bool)
    for i, mask in enumerate(masks):
        out[i] = mask
    return out


# 1. Area follows the shift in every direction ---------------------------------------------


@pytest.mark.parametrize(("by", "ratio"), list(zip(SHIFTS, RATIOS, strict=True)))
@pytest.mark.parametrize(("degrees", "rel"), [(0, 0.02), (30, 0.03)])
def test_area_of_a_four_pixel_crack_follows_the_shift(by, ratio, degrees, rel):
    mask = crack(4, degrees=degrees)
    assert 4 * 200 < mask.sum() < 4 * 200 + 20
    found = shift_edges(mask, by).sum() / mask.sum()
    assert found == pytest.approx(ratio, rel=rel)


def test_area_of_the_edge_line_is_the_area_of_the_shares():
    mask = crack(4, degrees=30)
    report = edge_line(stack(mask), shifts=SHIFTS)
    for by in SHIFTS:
        found = row(report, CLASSES[0], by)
        assert found["area"] == pytest.approx(shift_edges(mask, by).sum(), rel=1e-6)
        assert found["area_ratio"] == pytest.approx(found["area"] / mask.sum(), rel=1e-6)


def test_the_shift_is_the_same_in_every_direction():
    mask = disc(10)
    for by, expect in ((1.0, 1.1**2), (0.5, 1.05**2), (-0.5, 0.95**2), (-1.0, 0.9**2)):
        found = shift_edges(mask, by).sum() / mask.sum()
        assert found == pytest.approx(expect, rel=0.02), by


def test_a_straight_edge_moves_exactly_as_far_as_asked():
    """On a straight edge on the grid the method is exact: half a pixel is two fine pixels."""
    mask = np.zeros((40, 60), bool)
    mask[10:20, 5:55] = True
    share = shift_edges(mask, 0.5)
    assert share[9, 20] == 0.5 and share[20, 20] == 0.5 and share[8, 20] == 0
    share = shift_edges(mask, -0.5)
    assert share[10, 20] == 0.5 and share[19, 20] == 0.5 and share[11, 20] == 1


# 2. Length and count ---------------------------------------------------------------------


@pytest.mark.parametrize("degrees", [0, 30])
def test_length_stays_and_count_stays_one_while_the_crack_stays(degrees):
    mask = crack(4, degrees=degrees)
    report = edge_line(stack(mask), shifts=SHIFTS)
    assert row(report, CLASSES[0], 1.0)["count"] == 1
    for by in SHIFTS:
        found = row(report, CLASSES[0], by)
        assert found["count"] == 1 and found["removed"] == 0
        assert found["length_ratio"] == pytest.approx(1.0, abs=0.03), by


def test_length_and_count_are_measure_py_on_the_half_covered_pixels():
    mask = crack(4, degrees=30)
    report = edge_line(stack(mask), shifts=SHIFTS)
    for by in SHIFTS:
        cut = shift_edges(mask, by) >= 0.5
        found = row(report, CLASSES[0], by)
        assert found["length"] == measure(cut).length
        assert found["count"] == measure(cut).count
        assert found["pixels"] == int(cut.sum())
    unshifted = report["classes"][CLASSES[0]]["unshifted"]
    assert unshifted == {
        "area": float(mask.sum()),
        "length": measure(mask).length,
        "count": measure(mask).count,
    }


# 3. A crack the shift removes ------------------------------------------------------------


def test_a_two_pixel_crack_is_removed_by_minus_one_and_reported():
    report = edge_line(stack(crack(2)), shifts=SHIFTS)
    gone = row(report, CLASSES[0], -1.0)
    assert gone["removed"] == 1 and gone["count"] == 0
    assert gone["area"] == 0 and gone["area_ratio"] == 0 and gone["length"] == 0
    for by in (-0.5, 0.5, 1.0):
        assert row(report, CLASSES[0], by)["removed"] == 0


def test_a_two_pixel_crack_keeps_half_its_area_under_minus_half():
    mask = crack(2)
    assert shift_edges(mask, -0.5).sum() / mask.sum() == pytest.approx(0.5, rel=0.05)


def test_only_the_crack_that_goes_is_counted_as_removed():
    mask = np.zeros(SHAPE, bool)
    mask[50:52, 20:120] = True  # 2 px wide: goes under -1
    mask[100:104, 20:120] = True  # 4 px wide: stays
    mask[200, 200] = True  # one pixel: goes under -0.5
    report = edge_line(stack(mask), shifts=(-1, -0.5))
    assert report["classes"][CLASSES[0]]["unshifted"]["count"] == 3
    assert (row(report, CLASSES[0], -1)["removed"], row(report, CLASSES[0], -1)["count"]) == (2, 1)
    assert (row(report, CLASSES[0], -0.5)["removed"], row(report, CLASSES[0], -0.5)["count"]) == (
        1,
        2,
    )


# 4. Zero shift ---------------------------------------------------------------------------


def test_a_shift_of_zero_returns_the_input_exactly():
    rng = np.random.default_rng(0)
    for mask in (crack(4, degrees=30), rng.random(SHAPE) > 0.6, np.zeros(SHAPE, bool)):
        out = shift_edges(mask, 0)
        assert np.array_equal(out, mask)
        assert set(np.unique(out)) <= {0.0, 1.0}
    report = edge_line(stack(crack(4, degrees=30)), shifts=(0,))
    found = row(report, CLASSES[0], 0)
    assert found["area_ratio"] == found["length_ratio"] == found["count_ratio"] == 1.0


# 5. Out and back in ----------------------------------------------------------------------


@pytest.mark.parametrize("width", [4, 6, 9])
@pytest.mark.parametrize("degrees", [0, 30])
def test_out_by_half_and_in_by_half_returns_the_area(width, degrees):
    """The second shift takes the shares of the first, not a cut of them."""
    mask = crack(width, degrees=degrees)
    out = shift_edges(mask, 0.5)
    assert out.sum() > 1.1 * mask.sum()
    assert shift_edges(out, -0.5).sum() == pytest.approx(mask.sum(), rel=0.01)


def test_a_label_cut_at_half_coverage_between_two_shifts_is_not_the_original():
    """A pixel that an edge half covers counts as crack, as in `draw`: +0.5 then cutting
    lands a whole pixel out on a straight edge, so the round trip must stay on the shares."""
    mask = crack(4)
    cut = shift_edges(mask, 0.5) >= 0.5
    assert cut.sum() > 1.4 * mask.sum()
    assert shift_edges(cut, -0.5).sum() / mask.sum() > 1.2


# 6. Cracks that come to touch ------------------------------------------------------------


def test_two_cracks_three_pixels_apart_are_still_two_under_plus_one():
    """Three empty rows between them leave one empty row after both edges move out a pixel."""
    report = edge_line(stack(pair(4, gap=3)), shifts=(1.0,))
    found = row(report, CLASSES[0], 1.0)
    assert report["classes"][CLASSES[0]]["unshifted"]["count"] == 2
    assert found["count"] == 2 and found["count_ratio"] == 1.0


def test_two_cracks_that_the_shift_makes_touch_are_counted_as_one():
    """The count is that of the cut picture: cracks whose half-covered pixels touch are one."""
    mask = pair(4, gap=2)
    assert row(edge_line(stack(mask), shifts=(1.0,)), CLASSES[0], 1.0)["count"] == 1
    assert shift_edges(mask, 1.0)[98:112, 100].tolist() == [0] + [1] * 12 + [0]


def test_a_gap_that_half_a_pixel_fills_half_from_each_side_counts_as_closed():
    """Half covered counts as covered, so two rows each half filled join the cracks."""
    assert row(edge_line(stack(pair(4, gap=2)), shifts=(0.5,)), CLASSES[0], 0.5)["count"] == 1
    assert row(edge_line(stack(pair(4, gap=1)), shifts=(0.5,)), CLASSES[0], 0.5)["count"] == 1
    assert row(edge_line(stack(pair(4, gap=3)), shifts=(0.5,)), CLASSES[0], 0.5)["count"] == 2


# 7. The same in every direction ----------------------------------------------------------


def test_a_disc_of_radius_ten_grows_by_the_square_of_its_radius_ratio():
    mask = disc(10)
    assert shift_edges(mask, 1.0).sum() / mask.sum() == pytest.approx((11 / 10) ** 2, rel=0.02)


def test_a_line_one_pixel_wide_is_not_lost_going_out_and_goes_coming_in():
    """Too thin to survive the smoothing, so it is moved the plain way."""
    mask = np.zeros(SHAPE, bool)
    mask[100, 50:250] = True
    report = edge_line(stack(mask), shifts=(-1, -0.5, 0.5, 1))
    for by, ratio in ((0.5, 2.0), (1.0, 3.0)):
        found = row(report, CLASSES[0], by)
        assert (found["count"], found["removed"]) == (1, 0)
        assert found["area_ratio"] == pytest.approx(ratio, rel=0.1)
    for by in (-0.5, -1.0):
        found = row(report, CLASSES[0], by)
        assert (found["count"], found["removed"], found["area"]) == (0, 1, 0)


def test_a_single_pixel_is_not_lost_going_out():
    mask = np.zeros((30, 30), bool)
    mask[15, 15] = True
    share = shift_edges(mask, 0.5)
    assert share.sum() > 2 and share[15, 15] == 1 and (share >= 0.5).sum() >= 5
    assert shift_edges(mask, -0.5).sum() == 0


# Each class on its own, and the shape of the result --------------------------------------


def test_each_class_is_shifted_on_its_own_and_nothing_joins_two_classes():
    first = np.zeros(SHAPE, bool)
    first[100:104, 50:250] = True
    second = np.zeros(SHAPE, bool)
    second[105:109, 50:250] = True  # one empty row from the first
    both = edge_line(stack(first, second), shifts=(1.0,))
    for i, mask in enumerate((first, second)):
        alone = edge_line(stack(mask), shifts=(1.0,))
        assert row(both, CLASSES[i], 1.0) == row(alone, CLASSES[0], 1.0)
        assert row(both, CLASSES[i], 1.0)["count"] == 1
    # The union is one crack already under +0.5, because its edges meet; apart they are two.
    union = edge_line(stack(first | second), shifts=(0.5,))
    assert row(union, CLASSES[0], 0.5)["count"] == 1
    assert row(edge_line(stack(first, second), shifts=(0.5,)), CLASSES[0], 0.5)["count"] == 1
    assert row(edge_line(stack(first, second), shifts=(0.5,)), CLASSES[1], 0.5)["count"] == 1
    assert row(both, CLASSES[2], 1.0)["count"] == 0


def test_the_result_names_every_class_shift_and_number():
    report = edge_line(stack(crack(4), crack(6, degrees=60)))
    assert report["shifts"] == [-1, -0.5, 0.5, 1]
    assert list(report["classes"]) == list(CLASSES)
    for name in CLASSES:
        assert [r["shift"] for r in report["classes"][name]["shifts"]] == [-1, -0.5, 0.5, 1]
    found = row(report, CLASSES[0], 0.5)
    assert set(found) == {
        "shift",
        "area",
        "length",
        "count",
        "pixels",
        "area_ratio",
        "length_ratio",
        "count_ratio",
        "removed",
    }
    assert all(type(v) in (int, float, type(None)) for v in found.values())


def test_an_empty_class_has_no_ratios_and_no_error():
    found = row(edge_line(stack(crack(4))), CLASSES[2], 0.5)
    assert found["area"] == 0 and found["count"] == 0 and found["removed"] == 0
    assert found["area_ratio"] is None and found["length_ratio"] is None
    assert found["count_ratio"] is None


def test_a_wrong_shape_or_shift_is_refused():
    with pytest.raises(ValueError, match="three"):
        edge_line(crack(4))
    with pytest.raises(ValueError, match="finite"):
        shift_edges(crack(4), float("nan"))
    with pytest.raises(ValueError, match="two-dimensional"):
        shift_edges(stack(crack(4)), 0.5)


# Where the picture ends and how the work is cut up ---------------------------------------


def test_a_crack_that_runs_off_the_picture_is_not_cut_short_there():
    mask = np.zeros((40, 60), bool)
    mask[10:20, :30] = True
    for by in (-1, -0.5, 0.5, 1):
        share = shift_edges(mask, by)
        assert np.array_equal(share[:, 0], share[:, 6]), by
    assert shift_edges(np.ones((8, 8), bool), -1).min() == 1
    assert shift_edges(np.zeros((8, 8), bool), 1).max() == 0


def test_groups_of_cracks_far_apart_are_shifted_as_if_alone():
    """The work is cut into windows; a window must not see, or change, another's pixels."""
    rng = np.random.default_rng(1)
    first = np.zeros((90, 120), bool)
    second = np.zeros((90, 120), bool)
    first[5:9, 3:50] = True  # near the top edge
    first[70:73, 20:22] = True
    second[40:44, 80:] = True  # runs off the right edge
    second[60:80, 90:94] = ndimage.binary_dilation(rng.random((20, 4)) > 0.5)
    for by in (-1, -0.5, 0.5, 1):
        both = shift_edges(first | second, by)
        assert np.allclose(both, shift_edges(first, by) + shift_edges(second, by), atol=0.07), by


def test_a_label_in_a_larger_picture_is_shifted_as_in_a_smaller_one_that_it_runs_off():
    mask = np.zeros((40, 60), bool)
    mask[10:16, :30] = True
    mask[30:33, 45:] = True
    big = np.pad(mask, 12, mode="edge")
    for by in (-1, -0.5, 0.5, 1):
        small = shift_edges(mask, by)
        inner = shift_edges(big, by)[12:-12, 12:-12]
        assert np.abs(small - inner).max() <= 0.07, by
        assert np.abs(small - inner).mean() < 1e-3, by
