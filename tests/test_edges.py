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
    assert gone["area_ratio"] < 0.01 and gone["length"] == 0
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


@pytest.mark.parametrize("width", [3, 4, 6, 9])
@pytest.mark.parametrize("degrees", [0, 30, 45])
def test_out_by_half_and_in_by_half_returns_the_area(width, degrees):
    """The second shift takes the shares of the first, not a cut of them."""
    mask = crack(width, degrees=degrees)
    out = shift_edges(mask, 0.5)
    assert out.sum() > 1.1 * mask.sum()
    assert shift_edges(out, -0.5).sum() == pytest.approx(mask.sum(), rel=0.015)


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
        assert (found["count"], found["removed"]) == (0, 1) and found["area"] < 1


def test_a_single_pixel_is_not_lost_going_out():
    mask = np.zeros((30, 30), bool)
    mask[15, 15] = True
    share = shift_edges(mask, 0.5)
    assert share.sum() > 2 and share[15, 15] == 1
    assert shift_edges(mask, 1.0).sum() > 5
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
        "area_ratio_to_redrawn",
        "length_ratio_to_redrawn",
        "count_ratio_to_redrawn",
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


# Shapes drawn independently of the package: exact geometry, 16 x 16 points a pixel ----------

POINTS = 16
PHASES = ((0.37, 0.21), (0.11, 0.29), (0.13, 0.71))
DISC_PHASES = (*PHASES, (0.5, 0.5))  # the last puts the centre of a disc on a pixel corner
ANGLES = (0, 10, 20, 30, 45)
EVERY_SHIFT = (-1.0, -0.5, 0.5, 1.0)


def sampled(inside, shape) -> np.ndarray:
    """Pixels at least half covered, the cover found at 16 x 16 points in every pixel."""
    k = (np.arange(POINTS) + 0.5) / POINTS - 0.5
    rows, columns = np.arange(shape[0])[:, None], np.arange(shape[1])[None, :]
    cover = sum(inside(rows + dy, columns + dx) for dy in k for dx in k) / POINTS**2
    return cover >= 0.5


def strip(width: float, degrees: float, phase, size: int = 100, length: float = 64.0):
    """A strip of exact width, and the distance along it of every pixel, from its middle."""
    t = np.deg2rad(degrees)
    middle = np.array([size / 2 + phase[0], size / 2 + phase[1]])

    def along_across(y, x):
        y, x = y - middle[0], x - middle[1]
        return x * np.cos(t) + y * np.sin(t), -x * np.sin(t) + y * np.cos(t)

    def inside(y, x):
        a, c = along_across(y, x)
        return (np.abs(a) <= length / 2) & (np.abs(c) <= width / 2)

    mask = sampled(inside, (size, size))
    a, _ = along_across(*np.mgrid[:size, :size])
    return mask, np.exp(-(a**2) / (2 * 9.0**2)) / (9.0 * np.sqrt(2 * np.pi))


def strip_widths(width: float, degrees: float, phase, shifts=EVERY_SHIFT):
    """The width of the mask, and of the strip after each shift, as areas per unit of length."""
    mask, weight = strip(width, degrees, phase)
    return (weight * mask).sum(), [(weight * shift_edges(mask, by)).sum() for by in shifts]


def round_disc(radius: float, phase, shape=None):
    size = int(2 * radius + 12)
    middle = size / 2 - 0.5 + np.array(phase)
    return sampled(
        lambda y, x: (y - middle[0]) ** 2 + (x - middle[1]) ** 2 <= radius**2, (size,) * 2
    )


# What the page states, per width of strip and per radius of disc: the largest error of the
# area after a shift, over the angles, positions and the four shifts, as a fraction. "Method" is
# against the width the label itself has (the area of the mask plus or minus the shift on both
# sides); "drawn" is against the width that was drawn, which adds what the pixels lost.
STRIP_FIGURES = {2: (0.07, 0.56), 3: (0.04, 0.17), 4: (0.02, 0.23), 6: (0.01, 0.10)}
DISC_FIGURES = {3: (0.095, 0.25), 5: (0.026, 0.10), 10: (0.010, 0.025), 20: (0.003, 0.010)}
# The width the pixels of a label have, against the width drawn, at the angles and positions
# above: the label is the drawn shape cut at half coverage, so this is lost before any shift.
RASTER = {2: 0.295, 3: 0.07, 4: 0.12, 6: 0.07}


@pytest.mark.parametrize("width", [2, 3, 4, 6])
def test_strips_move_by_the_shift_within_the_stated_errors(width):
    method, drawn = STRIP_FIGURES[width]
    worst_method = worst_drawn = worst_raster = 0.0
    for degrees in ANGLES:
        for phase in PHASES:
            mine, after = strip_widths(width, degrees, phase)
            worst_raster = max(worst_raster, abs(mine / width - 1))
            for by, found in zip(EVERY_SHIFT, after, strict=True):
                if width + 2 * by <= 0.3:  # a strip this thin is gone: nothing is left
                    assert found < 0.2, (degrees, phase, by)
                else:
                    worst_drawn = max(worst_drawn, abs(found / (width + 2 * by) - 1))
                if mine + 2 * by > 0.3:
                    worst_method = max(worst_method, abs(found / (mine + 2 * by) - 1))
    assert worst_method <= method
    assert worst_drawn <= drawn
    assert worst_raster <= RASTER[width]


@pytest.mark.parametrize("radius", [3, 5, 10, 20])
def test_discs_move_by_the_shift_within_the_stated_errors(radius):
    method, drawn = DISC_FIGURES[radius]
    found = [[], []]
    for phase in DISC_PHASES:
        mask = round_disc(radius, phase)
        mine = np.sqrt(mask.sum() / np.pi)
        for by in EVERY_SHIFT:
            area = shift_edges(mask, by).sum()
            found[0].append(area / (np.pi * (mine + by) ** 2) - 1)
            found[1].append(area / (np.pi * (radius + by) ** 2) - 1)
    assert max(abs(e) for e in found[0]) <= method
    assert max(abs(e) for e in found[1]) <= drawn
    # a small round label always comes out slightly too small, whichever way it is moved
    # (its outline is smoothed, which rounds it)
    assert max(found[0]) <= 0.003


def offset_area(rectangles, by: float, size: int = 150) -> float:
    """Exact area of the union of rotated rectangles, offset by `by` (a distance to each)."""

    def inside(y, x):
        near = np.inf
        for (cy, cx), (hy, hx), degrees in rectangles:
            t = np.deg2rad(degrees)
            a = (x - cx) * np.cos(t) + (y - cy) * np.sin(t)
            c = -(x - cx) * np.sin(t) + (y - cy) * np.cos(t)
            near = np.minimum(
                near, np.hypot(np.maximum(np.abs(a) - hx, 0), np.maximum(np.abs(c) - hy, 0))
            )
        return near <= by

    k = (np.arange(POINTS) + 0.5) / POINTS - 0.5
    rows, columns = np.arange(size)[:, None], np.arange(size)[None, :]
    return sum(inside(rows + dy, columns + dx).sum() for dy in k for dx in k) / POINTS**2


@pytest.mark.parametrize("by", [0.5, 1.0])
def test_a_one_pixel_tail_on_a_wide_crack_is_kept_going_out(by):
    cy, cx = 75.37, 75.21
    body = ((cy, cx), (2.0, 25.0), 0)
    tail = ((cy, cx + 40), (0.5, 15.0), 0)
    mask = sampled(
        lambda y, x: (
            (np.abs(x - cx) <= 25) & (np.abs(y - cy) <= 2)
            | (np.abs(x - cx - 40) <= 15) & (np.abs(y - cy) <= 0.5)
        ),
        (150, 150),
    )
    report = edge_line(np.array([mask]), shifts=(by,), names=("crack",))
    found = row(report, "crack", by)
    assert found["count"] == 1 and found["removed"] == 0
    assert found["length_ratio"] == pytest.approx(1.0, abs=0.05)
    exact = offset_area([body, tail], by)
    assert found["area"] == pytest.approx(exact, rel=0.10)
    tail_only = shift_edges(mask, by)[:, int(cx + 30) :].sum()
    assert tail_only > 1.4 * mask[:, int(cx + 30) :].sum()


@pytest.mark.parametrize("by", [0.5, 1.0])
@pytest.mark.parametrize("degrees", [10, 20, 30])
@pytest.mark.parametrize("phase", PHASES)
def test_a_crack_a_pixel_and_a_fifth_wide_is_kept_going_out(degrees, phase, by):
    centre = (50 + phase[0], 50 + phase[1])
    t = np.deg2rad(degrees)

    def inside(y, x):
        a = (x - centre[1]) * np.cos(t) + (y - centre[0]) * np.sin(t)
        c = -(x - centre[1]) * np.sin(t) + (y - centre[0]) * np.cos(t)
        return (np.abs(a) <= 40) & (np.abs(c) <= 0.6)

    mask = sampled(inside, (100, 100))
    report = edge_line(np.array([mask]), shifts=(by,), names=("crack",))
    found = row(report, "crack", by)
    assert found["count"] == 1 and found["removed"] == 0
    assert found["length_ratio"] == pytest.approx(1.0, abs=0.05)
    exact = offset_area([(centre, (0.6, 40.0), degrees)], by, size=100)
    assert found["area"] == pytest.approx(exact, rel=0.10)


def test_going_in_removes_what_is_thinner_than_the_shift_allows_and_keeps_the_rest():
    """A part 2 px wide or less goes under -1, a part 1 px wide or less under -0.5."""
    mask = np.zeros((60, 120), bool)
    mask[10:14, 10:110] = True  # 4 px wide
    mask[20:23, 10:110] = True  # 3 px wide
    mask[30:32, 10:110] = True  # 2 px wide
    mask[40, 10:110] = True  # 1 px wide
    for by, left in ((-0.5, (3, 2, 1, 0)), (-1.0, (2, 1, 0, 0))):
        share = shift_edges(mask, by)
        for rows, width in zip(((10, 14), (20, 23), (30, 32), (40, 41)), left, strict=True):
            assert share[rows[0] - 2 : rows[1] + 2, 60].sum() == pytest.approx(width, abs=0.15)


def test_going_out_never_uncovers_a_pixel_and_a_larger_shift_covers_more():
    rng = np.random.default_rng(3)
    mask = ndimage.binary_dilation(rng.random((80, 80)) > 0.97, iterations=1)
    mask[10:40, 60:61] = True  # a line one pixel wide
    shares = [shift_edges(mask, by) for by in (-1.0, -0.5, 0.5, 1.0)]
    for lower, higher in zip(shares[:-1], shares[1:], strict=True):
        assert (higher >= lower - 1e-6).all()
    assert (shares[2][mask] >= 0.99).all()


def test_a_rectangle_moved_out_is_within_three_per_cent_of_the_exact_rounded_shape():
    for phase in PHASES:
        cy, cx = 40 + phase[0], 40 + phase[1]
        mask = sampled(lambda y, x, cy=cy, cx=cx: (abs(y - cy) <= 3) & (abs(x - cx) <= 6), (80, 80))
        for by in (0.5, 1.0):
            exact = 72 + 36 * by + np.pi * by * by
            assert shift_edges(mask, by).sum() == pytest.approx(exact, rel=0.03)
