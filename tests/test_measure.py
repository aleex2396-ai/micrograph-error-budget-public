"""Known answers: straight strips of known length and width at every angle."""

import numpy as np
import pytest
from scipy import ndimage
from skimage.morphology import skeletonize, thin

from errorbudget import measure as measuring
from errorbudget.measure import LENGTHS, Crack, distance_width, measure, skeleton_length

SIZE = 420
OLD, NEW = "2026-12-18", "2026-12-20"  # the two ways the length is measured; OLD is the default


def strip(length: float, width: float, degrees: float, shift=(0.0, 0.0)) -> np.ndarray:
    """Pixels whose centre lies inside a rectangle of the given length and width."""
    y, x = np.mgrid[:SIZE, :SIZE] - (SIZE - 1) / 2
    y, x = y - shift[0], x - shift[1]
    angle = np.deg2rad(degrees)
    along = x * np.cos(angle) + y * np.sin(angle)
    across = -x * np.sin(angle) + y * np.cos(angle)
    return (np.abs(along) < length / 2) & (np.abs(across) < width / 2)


@pytest.mark.parametrize("degrees", range(0, 91, 9))
def test_length_holds_at_every_angle(degrees):
    found = measure(strip(300, 5, degrees, (0.3, 0.2))).length
    assert found == pytest.approx(300, rel=0.07)


def test_counting_skeleton_pixels_reads_a_diagonal_crack_short():
    crack = measure(strip(300, 5, 45))
    assert crack.pixel_count_length < 0.75 * 300
    assert crack.length == pytest.approx(300, rel=0.07)


def test_area_is_the_drawn_area():
    for degrees in (0, 17, 45, 73):
        assert measure(strip(300, 8, degrees, (0.3, 0.1))).area == pytest.approx(2400, rel=0.03)


def test_count_and_the_smallest_crack_kept():
    mask = np.zeros((60, 60), bool)
    mask[10:14, 5:50] = True
    mask[30, 30] = True
    assert measure(mask).count == 2
    assert measure(mask, min_area=10).count == 1
    assert measure(np.zeros((20, 20))).length == 0


@pytest.mark.parametrize("width", [2, 3.5, 5, 8])
def test_both_width_rules_against_the_drawn_width(width):
    """Averaged over angle and position. Area over length is the closer of the two."""
    rng = np.random.default_rng(0)
    by_distance, by_area = [], []
    for _ in range(30):
        mask = strip(300, width, rng.uniform(0, 90), rng.uniform(-0.5, 0.5, 2))
        by_distance.append(np.mean(distance_width(mask)) - width)
        by_area.append(measure(mask).mean_width - width)
    assert abs(np.mean(by_distance)) < 0.6
    assert abs(np.mean(by_area)) < 0.12


# ---------------------------------------------------------------- straight bands on a grid
#
# The length of a band whose ends and width are known, over every width, angle, position and way
# of cutting the ends that was tried (issue 45). A band is drawn the way a scanner would see it:
# each pixel is sampled at 16 x 16 points and marked when at least half of it lies inside the
# exact shape. The package's own drawing functions are not used.

BAND_LENGTH = 100.0
CANVAS = 120
WIDTHS = (1, 1.2, 1.41, 1.5, 2, 2.2, 2.5, 2.83, 3, 3.5, 4, 4.24, 5, 6)
ANGLES = tuple(range(0, 91, 5))
SHIFTS = ((0.0, 0.0), (0.5, 0.5), (0.13, 0.71), (0.1, 0.3))  # (rows, columns), in pixels
CUTS = ("square", "pixel", "diagonal")
"""How the two ends are cut: square to the band; along the pixel row or column that crosses the
band more steeply (a cut along the band itself would be no end at all); along the diagonal that
does."""
SUBSAMPLES = 16


def drawn_band(width: float, degrees: float, shift=(0.0, 0.0), cut: str = "square") -> np.ndarray:
    """A band `BAND_LENGTH` long on its axis and `width` across, the axis through the middle pixel
    moved by `shift`, at `degrees` from the pixel row towards the pixel column.

    Each end is the line through the end of the axis in the direction named by `cut`, so the
    drawn length (the length of the axis between the two cuts) is `BAND_LENGTH` for every cut.
    """
    angle = np.deg2rad(degrees)
    along_axis = np.array([np.cos(angle), np.sin(angle)])  # (x, y): x runs along the columns
    across_axis = np.array([-np.sin(angle), np.cos(angle)])
    if cut == "square":
        cut_axis = across_axis
    else:
        wanted = [(1.0, 0.0), (0.0, 1.0)] if cut == "pixel" else [(1.0, 1.0), (1.0, -1.0)]
        cut_axis = max(
            (np.array(d) / np.hypot(*d) for d in wanted), key=lambda d: abs(d @ across_axis)
        )
    middle = np.array([CANVAS // 2 + shift[1], CANVAS // 2 + shift[0]])
    rows, cols = np.mgrid[:CANVAS, :CANVAS]

    def coordinates(y, x):
        across = (x - middle[0]) * across_axis[0] + (y - middle[1]) * across_axis[1]
        along = (x - middle[0]) * along_axis[0] + (y - middle[1]) * along_axis[1]
        return across, along - across * (cut_axis @ along_axis) / (cut_axis @ across_axis)

    across, along = coordinates(rows, cols)
    near = (np.abs(across) < width / 2 + 1.5) & (np.abs(along) < BAND_LENGTH / 2 + 1.5 * width + 3)
    where = np.argwhere(near)
    offsets = (np.arange(SUBSAMPLES) + 0.5) / SUBSAMPLES - 0.5
    y = where[:, 0, None, None] + offsets[None, :, None]
    x = where[:, 1, None, None] + offsets[None, None, :]
    across, along = coordinates(y, x)
    inside = (np.abs(across) < width / 2) & (np.abs(along) < BAND_LENGTH / 2)
    mask = np.zeros((CANVAS, CANVAS), bool)
    mask[where[:, 0], where[:, 1]] = inside.mean(axis=(1, 2)) >= 0.5
    return mask


def grid_cases():
    return [
        (width, degrees, shift, cut)
        for width in WIDTHS
        for degrees in ANGLES
        for shift in SHIFTS
        for cut in CUTS
    ]


def allowed_error(width: float) -> tuple[float, float]:
    """The error of length against the drawn length that is not a fault: within 10%, and a
    skeleton stops about half a width short of each end, so also one width short in all."""
    return -(0.10 + width / BAND_LENGTH), 0.10


@pytest.fixture(scope="module")
def grid_errors() -> dict:
    """Length over drawn length, less 1, for every case of the grid, with "2026-12-20"."""
    return {
        case: measure(drawn_band(*case), length=NEW).length / BAND_LENGTH - 1.0
        for case in grid_cases()
    }


def test_the_smallest_input_found_reads_its_length():
    """A band two pixel rows wide at 45 degrees, cut square: "2026-12-18" thins it away from one
    end to a single pixel and reads a length of 0 when its length is about 98."""
    i, j = np.mgrid[:80, :80]
    band = (i - j >= 0) & (i - j < 2) & (i + j >= 11) & (i + j < 150)
    assert measure(band, length=NEW).length == pytest.approx(98, rel=0.10)


@pytest.mark.parametrize("width", WIDTHS)
def test_every_band_of_the_grid_reads_its_drawn_length(grid_errors, width):
    low, high = allowed_error(width)
    wrong = [
        f"{case[1]} deg, shift {case[2]}, {case[3]} ends: {error:+.1%}"
        for case, error in grid_errors.items()
        if case[0] == width and not low <= error <= high
    ]
    assert not wrong, f"width {width} px, {len(wrong)} bands outside {low:+.0%}..{high:+.0%}:\n" + (
        "\n".join(wrong[:12])
    )


@pytest.mark.parametrize("width", [w for w in WIDTHS if w >= 1.41])
def test_no_band_of_the_grid_loses_a_quarter_of_its_length(grid_errors, width):
    """The fault itself: 25% or more off, from a band cut to a single pixel by the thinning."""
    catastrophic = [case for case, e in grid_errors.items() if case[0] == width and abs(e) > 0.25]
    assert not catastrophic, f"{len(catastrophic)} of the {len(SHIFTS) * len(CUTS)} bands"


# ---------------------------------------------------------------- the two lengths, by name


def test_the_smallest_input_found_reads_a_length_of_zero_with_the_earlier_name():
    """The fault, kept so that earlier results can be reproduced: the band is thinned away from
    one end to one pixel."""
    i, j = np.mgrid[:80, :80]
    band = (i - j >= 0) & (i - j < 2) & (i + j >= 11) & (i + j < 150)
    old = measure(band, length="2026-12-18")
    assert old == Crack(count=1, length=0.0, area=139.0, pixel_count_length=1)
    assert measure(band, length="2026-12-20").length == pytest.approx(98, rel=0.10)


def test_the_default_is_the_earlier_name_and_an_unknown_name_is_refused():
    assert LENGTHS == (OLD, NEW)
    assert measuring.DEFAULT_LENGTH == OLD
    band = drawn_band(2.83, 45, (0.1, 0.3))
    assert measure(band) == measure(band, length=OLD)
    assert measure(band) != measure(band, length=NEW)
    for unknown in ("2026-12-19", "", "thin", None):
        for call in (
            lambda u=unknown: measure(band, length=u),
            lambda u=unknown: measure(np.zeros((5, 5), bool), length=u),  # no crack: still refused
            lambda u=unknown: distance_width(band, length=u),
            lambda u=unknown: measuring.skeleton(band, u),
        ):
            with pytest.raises(ValueError, match="length must be one of"):
                call()


def test_with_no_length_given_everything_is_the_earlier_length_on_200_seeded_masks():
    """`measure`, `skeleton` and `distance_width` with no length given are the same as with
    "2026-12-18" (which the test after the next holds to `main` field for field); the default of
    each is that name, in the signature itself."""
    import inspect

    rng = np.random.default_rng(2027)
    for _ in range(200):
        mask = random_mask(rng)
        min_area = int(rng.choice([0, 1, 3, 9]))
        assert measure(mask, min_area) == measure(mask, min_area, length=OLD)
        assert np.array_equal(measuring.skeleton(mask), measuring.skeleton(mask, OLD))
        assert np.array_equal(distance_width(mask), distance_width(mask, length=OLD))
    for function in (measure, measuring.skeleton, distance_width):
        assert inspect.signature(function).parameters["length"].default == OLD


# `measure` and `distance_width` as they were on `main` (commit c4984ce) before the length had a
# name, copied here so that "2026-12-18" is held to them field for field.


def main_skeleton_length(skeleton: np.ndarray) -> float:
    s = skeleton.astype(bool)
    horizontal = s[:, :-1] & s[:, 1:]
    vertical = s[:-1] & s[1:]
    falling = s[:-1, :-1] & s[1:, 1:] & ~s[:-1, 1:] & ~s[1:, :-1]
    rising = s[:-1, 1:] & s[1:, :-1] & ~s[:-1, :-1] & ~s[1:, 1:]
    straight = int(horizontal.sum() + vertical.sum())
    diagonal = int(falling.sum() + rising.sum())
    return 0.948 * straight + 1.340 * diagonal


def main_measure(mask: np.ndarray, min_area: int = 0) -> Crack:
    mask = mask.astype(bool)
    labelled, count = ndimage.label(mask, structure=np.ones((3, 3), dtype=bool))
    if min_area > 1 and count:
        sizes = np.bincount(labelled.ravel())
        keep = sizes >= min_area
        keep[0] = False
        mask = keep[labelled]
        count = int(keep.sum())
    skeleton = skeletonize(mask)
    return Crack(count, main_skeleton_length(skeleton), float(mask.sum()), int(skeleton.sum()))


def main_distance_width(mask: np.ndarray) -> np.ndarray:
    mask = np.pad(mask.astype(bool), 1)
    return 2 * ndimage.distance_transform_edt(mask)[skeletonize(mask)]


def random_mask(rng: np.random.Generator) -> np.ndarray:
    """A few strips of any width, angle and place, a few single marked pixels and short bars."""
    size = int(rng.integers(40, 110))
    mask = np.zeros((size, size), bool)
    for _ in range(int(rng.integers(0, 5))):
        length, width = rng.uniform(5, size), rng.uniform(1, 7)
        y, x = (
            np.mgrid[:size, :size] - size / 2 - rng.uniform(-size / 4, size / 4, 2)[:, None, None]
        )
        angle = np.deg2rad(rng.uniform(0, 180))
        along = x * np.cos(angle) + y * np.sin(angle)
        across = -x * np.sin(angle) + y * np.cos(angle)
        mask |= (np.abs(along) < length / 2) & (np.abs(across) < width / 2)
    mask |= rng.random((size, size)) < rng.uniform(0, 0.03)
    return mask


def test_the_earlier_name_is_what_main_measured_on_200_random_masks_field_for_field():
    rng = np.random.default_rng(2026)
    for _ in range(200):
        mask = random_mask(rng)
        min_area = int(rng.choice([0, 1, 3, 9]))
        assert measure(mask, min_area, length="2026-12-18") == main_measure(mask, min_area)
        assert np.array_equal(distance_width(mask, length="2026-12-18"), main_distance_width(mask))


def test_the_newer_name_never_reads_a_crack_shorter_than_the_earlier_and_counts_alike():
    rng = np.random.default_rng(7)
    longer = 0
    for turn in range(100):
        mask = random_mask(rng)
        if turn % 10 == 0:  # a band the earlier thinning collapses, among the others
            mask[:CANVAS, :CANVAS] |= drawn_band(1.41, 45, (0.1, 0.3))[
                : mask.shape[0], : mask.shape[1]
            ]
        old, new = measure(mask, length="2026-12-18"), measure(mask, length="2026-12-20")
        assert (new.count, new.area) == (old.count, old.area)
        assert new.length >= old.length - 1e-9
        longer += new.length > old.length + 1e-9
    assert longer > 0  # the bands this was made for are among them


def test_each_crack_is_judged_alone_whatever_stands_beside_it():
    """Two bands in one mask: one the earlier thinning loses, one it reads well. Together they
    read as the sum of what each reads alone."""
    lost = drawn_band(1.41, 45, (0.1, 0.3))  # the earlier thinning reads 0
    kept = drawn_band(6, 0)
    both = np.zeros((CANVAS * 2 + 10, CANVAS), bool)
    both[:CANVAS] = lost
    both[CANVAS + 10 :] = kept
    assert measure(lost, length="2026-12-18").length == 0
    for name in LENGTHS:
        alone = measure(lost, length=name).length + measure(kept, length=name).length
        assert measure(both, length=name).length == pytest.approx(alone, rel=1e-12)
    assert measure(both).count == 2


def test_the_width_is_read_at_the_skeleton_of_the_length_chosen():
    i, j = np.mgrid[:80, :80]
    band = (i - j >= 0) & (i - j < 2) & (i + j >= 11) & (i + j < 150)
    assert len(distance_width(band, length=OLD)) == 1
    new = distance_width(band, length=NEW)
    assert len(new) > 60
    assert np.all((new > 1.9) & (new < 3.1))  # two rows across at 45 degrees: 1.4 wide, read 2 to 3
    assert measuring.skeleton(band, NEW).sum() == len(new)


def test_the_weights_of_the_steps_are_the_kulpa_constants_and_are_not_changed():
    """Reported, not tuned: a straight line along a row or a diagonal reads 5.2% short and one
    at 20 to 25 degrees 2.5% long (see the module text)."""
    assert (measuring.STRAIGHT_STEP, measuring.DIAGONAL_STEP) == (0.948, 1.340)
    line = np.zeros((5, 1001), bool)
    line[2] = True
    assert skeleton_length(line) == pytest.approx(0.948 * 1000)
    assert measuring.skeleton_length(line) == main_skeleton_length(line)


def test_the_module_text_quotes_the_20_position_table_of_every_width_over_this_sweep():
    text = measuring.__doc__ or ""
    assert "over this sweep" in text
    lines = [line.replace("|", " ").split() for line in text.splitlines()]
    start = next(i for i, line in enumerate(lines) if line[:2] == ["width", "px"])
    stated = {}
    for line in lines[start + 1 : start + 1 + len(SWEPT_20)]:
        stated[line[0]] = line[1:]
    assert list(stated) == [f"{w:g}" for w in SWEPT_20]
    for width, figures in SWEPT_20.items():
        assert stated[f"{width:g}"] == [f"{x:+.1%}" for x in figures]


def test_the_module_text_states_the_limits_of_the_newer_name_and_why_the_earlier_is_the_default():
    text = " ".join((measuring.__doc__ or "").split())
    for stated in (
        "Why the earlier length remains the default",
        "no thinning measured here is right everywhere",
        "the earlier one is what every earlier result used",
        "about 4.5 to 6 px wide and under 45 px long, can still read up to 28% short",
        "0.6% above at the median",
        "about 4% at the median",
        "What it costs",
        "`--length 2026-12-20`",
    ):
        assert stated in text, stated


def test_a_crack_the_screen_passes_keeps_its_earlier_length_and_one_it_stops_gets_the_longer():
    """On the cracks of random masks and the shapes above, each alone: where the earlier length is
    at least `SCREEN` times the `lee` length "2026-12-20" equals it to the last digit; where it is
    under, it is the longer of the earlier and the `thin` length, and never the `lee` length.
    No constant for the earlier rule (a crack read under 0.75 of `lee` is read by `lee`) remains."""
    assert measuring.SCREEN == 0.95 and not hasattr(measuring, "COLLAPSED")
    rng = np.random.default_rng(31)
    masks = [random_mask(rng) for _ in range(60)]
    masks += [draw(place) for draw, _ in SHAPES.values() for place in PLACES]
    kept = stopped = at_thin = 0
    for mask in masks:
        labelled, count = ndimage.label(mask, structure=np.ones((3, 3), bool))
        for number in range(1, count + 1):
            crack = labelled == number
            old = measure(crack, length=OLD).length
            lee = skeleton_length(skeletonize(crack, method="lee"))
            new = measure(crack, length=NEW).length
            if old >= measuring.SCREEN * lee:
                assert new == old
                kept += 1
            else:
                thin_length = skeleton_length(thin(crack))
                assert new == max(old, thin_length)
                assert new != lee or lee in (old, thin_length)
                stopped += 1
                at_thin += new > old
    assert kept > 100 and stopped > 5 and at_thin > 0


def test_a_crack_widened_by_half_a_pixel_is_not_read_long():
    """Why the lee skeleton is not taken wherever it is longer: on this crack, drawn 80 long and
    1.2 wide and then widened by half a pixel (as tests/test_edges.py does), its centre line
    zigzags, with 37 diagonal steps where the other thinnings have 13, and reads 8% to 12% long.
    "2026-12-20" is within 1% of "2026-12-18" and within 5% of the drawn length."""
    from errorbudget.edges import shift_edges

    for phase in ((0.37, 0.21), (0.11, 0.29), (0.13, 0.71)):
        narrow = drawn_band(1.2, 10, phase)
        wide = shift_edges(narrow, 0.5) >= 0.5
        old = measure(wide, length=OLD).length
        assert skeleton_length(skeletonize(wide, method="lee")) > 1.08 * old
        assert measure(wide, length=NEW).length == pytest.approx(old, rel=0.01)
        assert measure(wide, length=NEW).length == pytest.approx(BAND_LENGTH, rel=0.05)
        assert measure(wide, length=NEW).length / measure(narrow, length=NEW).length == (
            pytest.approx(1.0, abs=0.05)
        )


# ---------------------------------------------------------------- cracks that taper, bend or branch
#
# The grid above is straight bands of one width. A crack that widens along its length, turns, or
# branches is a different test of a thinning: `skeletonize` can lose a part of such a crack and not
# the whole (the error reads 25% to 33% short instead of 100%). Drawn the same way, each pixel at
# 16 x 16 points and marked at half coverage, from the exact shape (never the package's own
# drawing functions).


def sampled(inside, size: int = CANVAS) -> np.ndarray:
    """The mask of the shape `inside(y, x)`, which says for arrays of points (a pixel's centre at
    its row and column) whether each lies in the shape. Each pixel is sampled at 16 x 16 points
    and marked when at least half of them lie inside; only pixels within two of the shape's own
    pixels are sampled."""
    rows, cols = np.mgrid[:size, :size]
    near = ndimage.binary_dilation(inside(rows.astype(float), cols.astype(float)), iterations=2)
    where = np.argwhere(near)
    offsets = (np.arange(SUBSAMPLES) + 0.5) / SUBSAMPLES - 0.5
    y = where[:, 0, None, None] + offsets[None, :, None]
    x = where[:, 1, None, None] + offsets[None, None, :]
    mask = np.zeros((size, size), bool)
    mask[where[:, 0], where[:, 1]] = inside(y, x).mean(axis=(1, 2)) >= 0.5
    return mask


def arm(y, x, start, degrees, length, width, end_width=None, behind=0.0):
    """Points inside a strip that starts at `start` (x, y) and runs `length` along `degrees` (from
    the pixel row towards the pixel column), ends square to it, its width running from `width` to
    `end_width`; `behind` extends it that far behind its start."""
    end_width = width if end_width is None else end_width
    angle = np.deg2rad(degrees)
    dx, dy = x - start[0], y - start[1]
    along = dx * np.cos(angle) + dy * np.sin(angle)
    across = -dx * np.sin(angle) + dy * np.cos(angle)
    half = (width + (end_width - width) * np.clip(along / length, 0, 1)) / 2
    return (along >= -behind) & (along <= length) & (np.abs(across) < half)


def arc(y, x, centre, radius, start, sweep, width):
    """Points inside an arc of a circle about `centre` (x, y), `width` across, from the angle
    `start` through `sweep` radians; the ends lie along the radius, square to the arc."""
    dx, dy = x - centre[0], y - centre[1]
    phi = np.mod(np.arctan2(dy, dx) - start, 2 * np.pi)
    return (np.abs(np.hypot(dx, dy) - radius) < width / 2) & (phi <= sweep)


def tapering_strip(start, degrees, length, width, end_width=None):
    """The mask of one tapering strip (see `arm`)."""
    return sampled(lambda y, x: arm(y, x, start, degrees, length, width, end_width))


def straight_start(middle, degrees, length):
    """Where a strip of this length at this angle starts if its middle is at `middle` (x, y)."""
    a = np.deg2rad(degrees)
    return np.asarray(middle) - 0.5 * length * np.array([np.cos(a), np.sin(a)])


MIDDLE = np.array([CANVAS / 2, CANVAS / 2])


def tapered_crack(place):
    """60 px long at 45 degrees, widening from 1.5 to 5 px. True length 60."""
    start = straight_start(MIDDLE + place, 45, 60)
    return sampled(lambda y, x: arm(y, x, start, 45, 60, 1.5, 5))


def l_crack(place):
    """A 3 px arm along a row, 40 px, joined to one 2.83 px wide at 45 degrees, 40 px: length 80."""
    first = np.array([20.0, 50.0]) + place
    second = first + [40.0, 0.0]
    return sampled(
        lambda y, x: arm(y, x, first, 0, 40, 3) | arm(y, x, second, 45, 40, 2.83),
    )


def y_crack(place):
    """Three arms of 30 px, 3 px wide, from one point at 0, 135 and 225 degrees. True length 90
    (each arm starts 1.5 px behind the point so that they meet)."""
    centre = MIDDLE + place
    return sampled(
        lambda y, x: (
            arm(y, x, centre, 0, 30, 3, behind=1.5)
            | arm(y, x, centre, 135, 30, 3, behind=1.5)
            | arm(y, x, centre, 225, 30, 3, behind=1.5)
        )
    )


SHAPES = {"tapered": (tapered_crack, 60), "L": (l_crack, 80), "Y": (y_crack, 90)}
PLACES = tuple(
    np.array(p)
    for p in (
        (0.0, 0.0),
        (0.5, 0.5),
        (0.25, 0.75),
        (0.75, 0.25),
        (0.13, 0.71),
        (0.37, 0.21),
        (0.5, 0.0),
        (0.0, 0.5),
    )
)  # (x, y) shifts of a shape on the pixel grid


@pytest.mark.parametrize("place", PLACES, ids=lambda p: f"at {p[0]},{p[1]}")
@pytest.mark.parametrize("name", SHAPES)
def test_a_tapered_crack_an_l_and_a_y_read_within_15_per_cent_of_their_length(name, place):
    """Each shape at eight places on the pixel grid, with "2026-12-20". With "2026-12-18" the three
    shapes read 33%, 30% and 25% short at some of the places; "2026-12-20" is 6% to 11% short on
    all (the skeleton stops about a width short of an end)."""
    draw, true = SHAPES[name]
    assert measure(draw(place), length=NEW).length == pytest.approx(true, rel=0.15)


def test_the_earlier_name_reads_each_of_the_three_shapes_a_fifth_or_more_short_somewhere():
    for name, (draw, true) in SHAPES.items():
        worst = min(measure(draw(p), length=OLD).length / true - 1 for p in PLACES)
        assert worst < -0.20, name


def tapered_cracks(seed: int, count: int):
    """`count` cracks at 45 or 135 degrees, 40 to 100 px long, the width at each end drawn
    between 1.2 and 6 px, at a random sub-pixel place: (mask, true length)."""
    rng = np.random.default_rng(seed)
    for _ in range(count):
        degrees = int(rng.choice([45, 135]))
        length = float(rng.uniform(40, 100))
        first, last = rng.uniform(1.2, 6, 2)
        start = straight_start(MIDDLE + rng.uniform(0, 1, 2), degrees, length)
        yield tapering_strip(start, degrees, length, first, last), length


def test_200_tapered_cracks_at_45_and_135_degrees_are_none_more_than_25_per_cent_off():
    """The worst of the 200 measured is 18.7% short (and every one reads short: the least short
    is 5.0%), so this asserts 19.7% short, one point more, and 4.0% short at the other end."""
    errors = np.array(
        [measure(m, length=NEW).length / true - 1 for m, true in tapered_cracks(2045, 200)]
    )
    assert len(errors) == 200
    assert np.all(np.abs(errors) < 0.25)
    assert errors.min() > -0.197
    assert errors.max() < -0.0396


def blobby_masks(seed: int, count: int):
    """`count` masks of 128 x 128: Gaussian-smoothed noise (sigma 2 to 3 px) cut at 0.8 of its
    standard deviation. The blobs are 3 to 20 px across (the median 8, the tenth and ninetieth
    percentile 3 and 21) and there is no long band."""
    rng = np.random.default_rng(seed)
    for _ in range(count):
        noise = ndimage.gaussian_filter(rng.standard_normal((128, 128)), rng.uniform(2, 3))
        yield noise > 0.8 * noise.std()


def test_a_small_blob_does_not_change_300_blobby_masks_and_two_squares():
    """300 masks of 128 x 128 (`blobby_masks`): Gaussian-smoothed noise, sigma 2 to 3 px, cut at 0.8
    of its standard deviation, so blobs of 3 to 20 px. The total length with "2026-12-20" over the
    total with "2026-12-18": the median of the 300 is 1.0059, the largest 1.0322 (so 1.0372 is
    asserted, 0.5 point more). How much "2026-12-20" reads a blob longer depends on the blobs:
    smaller, sparser ones are read longer (a cut at 1.5 standard deviations of noise of sigma 1.5,
    median blob 3 px across, reads 4% longer at the median), larger and denser ones less (1.0000
    for sigma 4)."""
    ratios, extents = [], []
    for mask in blobby_masks(2046, 300):
        old, new = measure(mask, length=OLD), measure(mask, length=NEW)
        assert (new.count, new.area) == (old.count, old.area)
        ratios.append(new.length / old.length)
        found = ndimage.find_objects(ndimage.label(mask, structure=np.ones((3, 3)))[0])
        extents += [max(s[0].stop - s[0].start, s[1].stop - s[1].start) for s in found]
    assert 3 <= np.median(extents) <= 15 and max(extents) <= 90  # blobs, and no long band
    ratios = np.array(ratios)
    assert np.all(ratios >= 1 - 1e-9)
    assert abs(np.median(ratios) - 1) <= 0.01
    assert ratios.max() <= 1.0372
    for side in (2, 3):
        square = np.zeros((12, 12), bool)
        square[4 : 4 + side, 4 : 4 + side] = True
        assert measure(square, length=NEW) == measure(square, length=OLD)


def bent(centre, radius, begin, sweep, width):
    """The mask of one arc (see `arc`)."""
    return sampled(lambda y, x: arc(y, x, centre, radius, begin, sweep, width))


def gently_bent_cracks(seed: int, count: int):
    """`count` cracks 1.2 to 6 px wide and 40 to 100 px long at random angles, none of them (nor,
    for a bent one, any part of it) within 10 degrees of 45 or 135: half are straight, half bend
    gently, by up to 20 degrees over their length. Yields (mask, true length)."""
    rng = np.random.default_rng(seed)

    def clear(low, high):
        return all(
            abs(t % 180 - 45) >= 10 and abs(t % 180 - 135) >= 10 for t in np.linspace(low, high, 50)
        )

    for _ in range(count):
        while True:
            degrees = rng.uniform(0, 180)
            bend = rng.uniform(-20, 20) if rng.random() < 0.5 else 0.0
            if clear(min(degrees, degrees + bend), max(degrees, degrees + bend)):
                break
        length, width = float(rng.uniform(40, 100)), float(rng.uniform(1.2, 6))
        middle = MIDDLE + rng.uniform(0, 1, 2)
        if bend == 0.0:
            start = straight_start(middle, degrees, length)
            yield tapering_strip(start, degrees, length, width), length
            continue
        sweep, side = np.deg2rad(abs(bend)), np.sign(bend)
        radius = length / sweep
        tangent = np.deg2rad(degrees + bend / 2)  # the direction of the arc where it is `middle`
        centre = middle + radius * side * np.array([-np.sin(tangent), np.cos(tangent)])
        first = tangent - side * np.pi / 2 - side * sweep / 2  # its start, seen from `centre`
        begin = first if side > 0 else first - sweep
        yield bent(centre, radius, begin, sweep, width), length


def test_a_healthy_crack_is_not_changed_300_straight_and_gently_bent_ones():
    """None of the 300 read differently with "2026-12-20" (0 of 300), and the test allows 3 of 300;
    where one did differ, "2026-12-20" must be the nearer to the true length."""
    same, nearer, differing = 0, 0, 0
    for mask, true in gently_bent_cracks(2047, 300):
        old, new = measure(mask, length=OLD), measure(mask, length=NEW)
        if new.length == old.length:
            same += 1
        else:
            differing += 1
            nearer += abs(new.length - true) < abs(old.length - true)
    assert same + differing == 300
    assert same >= 297
    assert nearer == differing


# The stated error of the length ("2026-12-20") over drawn straight bands, over this sweep: every
# width below, every angle from 0 to 90 degrees in steps of 5, a number of seeded places on the
# pixel grid and one more place, `VERTICAL_AT_HALF`, ends square. Per width: the worst error
# short, the worst long and the mean, raw (length over drawn length, less 1), then the same with
# one width added to the length for the ends (a skeleton stops about half a width short of each
# end).
SWEEP_WIDTHS = (1, 1.2, 1.41, 2, 2.5, 2.83, 3, 4, 4.24, 5, 6)
SWEEP_PLACES = 5
VERTICAL_AT_HALF = (0.75, 0.0)
"""The place that the seeded ones missed: a band along a pixel column (90 degrees) whose edges lie
on pixel centres across, (rows, columns). A band 2 px wide there reads 9.94% short, which no
seeded place had shown (8.04%). It is a place of every sweep, added to the seeded ones."""


def random_places(count: int) -> np.ndarray:
    """The first `count` of 20 seeded places, then `VERTICAL_AT_HALF`."""
    seeded = np.random.default_rng(45).uniform(0, 1, (20, 2))[:count]
    return np.vstack([seeded, VERTICAL_AT_HALF])


SWEPT = {
    # width: (worst short, worst long, mean) raw, then the same with one width added. This is the
    # sweep this suite runs: 19 angles x (5 seeded places and VERTICAL_AT_HALF)
    1: (-0.0899, 0.0178, -0.0208, -0.0799, 0.0278, -0.0108),
    1.2: (-0.0899, 0.0178, -0.0207, -0.0779, 0.0298, -0.0087),
    1.41: (-0.0822, 0.0188, -0.0206, -0.0681, 0.0329, -0.0065),
    2: (-0.0994, 0.0178, -0.0235, -0.0794, 0.0378, -0.0035),
    2.5: (-0.0804, 0.0178, -0.0240, -0.0554, 0.0428, 0.0010),
    2.83: (-0.0822, 0.0283, -0.0274, -0.0539, 0.0566, 0.0009),
    3: (-0.0994, 0.0283, -0.0274, -0.0694, 0.0583, 0.0026),
    4: (-0.0955, 0.0312, -0.0297, -0.0555, 0.0712, 0.0103),
    4.24: (-0.1185, 0.0188, -0.0309, -0.0761, 0.0612, 0.0115),
    5: (-0.1144, 0.0368, -0.0321, -0.0644, 0.0868, 0.0179),
    6: (-0.1239, 0.0702, -0.0255, -0.0639, 0.1302, 0.0345),
}


SWEPT_20 = {
    # the same over all 20 seeded places and VERTICAL_AT_HALF (a script run with the same code on
    # 20 Dec 2026): this is what the text of `measure` and docs/checks.md quote. The 5 seeded
    # places are the first 5 of the 20, so the worst short of the 6 can be no worse than that of
    # the 21, nor the worst long. Against the 20 seeded places alone (the first table of this
    # branch) two worst-short figures rose, 2 px from 8.0% to 9.9% and 6 px from 11.6% to 12.4%,
    # and none fell.
    1: (-0.0899, 0.0178, -0.0194, -0.0799, 0.0278, -0.0094),
    1.2: (-0.0899, 0.0178, -0.0200, -0.0779, 0.0298, -0.0080),
    1.41: (-0.0899, 0.0188, -0.0216, -0.0758, 0.0329, -0.0075),
    2: (-0.0994, 0.0178, -0.0235, -0.0794, 0.0378, -0.0035),
    2.5: (-0.0804, 0.0254, -0.0234, -0.0554, 0.0504, 0.0016),
    2.83: (-0.0862, 0.0283, -0.0268, -0.0579, 0.0566, 0.0015),
    3: (-0.0994, 0.0283, -0.0274, -0.0694, 0.0583, 0.0026),
    4: (-0.0966, 0.0312, -0.0306, -0.0566, 0.0712, 0.0094),
    4.24: (-0.1185, 0.0479, -0.0304, -0.0761, 0.0903, 0.0120),
    5: (-0.1144, 0.0652, -0.0295, -0.0644, 0.1152, 0.0205),
    6: (-0.1239, 0.1081, -0.0254, -0.0639, 0.1681, 0.0346),
}


def swept(width: float, places: np.ndarray) -> np.ndarray:
    """The raw error of every band of one width over the angles and places given."""
    return np.array(
        [
            measure(drawn_band(width, degrees, tuple(place), "square"), length=NEW).length
            / BAND_LENGTH
            - 1
            for degrees in range(0, 91, 5)
            for place in places
        ]
    )


@pytest.mark.parametrize("width", SWEEP_WIDTHS)
def test_the_stated_error_of_each_width_over_this_sweep(width):
    """The table `SWEPT`, to within a point either way. It is the sweep this suite runs: 19 angles x
    (5 seeded places and `VERTICAL_AT_HALF`) = 114 bands a width. The text of `measure` and
    docs/checks.md quote `SWEPT_20`, the same code over 21 places (a script, about a minute),
    whose worst errors these cannot exceed."""
    raw = swept(width, random_places(SWEEP_PLACES))
    assert len(raw) == 19 * (SWEEP_PLACES + 1)
    added = raw + width / BAND_LENGTH
    found = (raw.min(), raw.max(), raw.mean(), added.min(), added.max(), added.mean())
    for stated, measured in zip(SWEPT[width], found, strict=True):
        assert measured == pytest.approx(stated, abs=0.01)
    assert raw.mean() < 0  # the mean error of every width, raw, is short
    twenty = SWEPT_20[width]
    assert raw.min() >= twenty[0] - 1e-4 and raw.max() <= twenty[1] + 1e-4  # a subset of the 21


def test_a_vertical_band_2_px_wide_on_pixel_centres_reads_9_9_per_cent_short():
    """The case the seeded places missed (8.04% at 2 px), now a place of the sweep."""
    error = measure(drawn_band(2, 90, VERTICAL_AT_HALF), length=NEW).length / BAND_LENGTH - 1
    assert error == pytest.approx(-0.0994, abs=1e-4)


# --------------------------------------------------------------- short, wide cracks near 45 degrees
#
# What "2026-12-20" still gets wrong: a band 4.5 to 6 px wide and under 45 px long, near 45
# degrees, is thinned short by `skeletonize` and by `lee` alike, so the screen does not fire.


def short_wide_bands(seed: int, count: int):
    """`count` straight bands 30 to 45 px long and 4.5 to 6 px wide, at angles spread over 0 to
    180 degrees, at a random sub-pixel place, drawn by `sampled` (16 x 16 points a pixel, half
    coverage): (mask, true length)."""
    rng = np.random.default_rng(seed)
    for _ in range(count):
        degrees, length, width = rng.uniform(0, 180), rng.uniform(30, 45), rng.uniform(4.5, 6)
        start = straight_start(MIDDLE + rng.uniform(0, 1, 2), degrees, length)
        yield tapering_strip(start, degrees, length, width), float(length)


def test_1000_short_wide_bands_the_worst_of_2026_12_20_is_within_30_per_cent():
    """Measured: "2026-12-20" reads the worst of the 1,000 25.7% short and 2 of them beyond 25%
    (0.2%), "2026-12-18" 59.3% short and 16 beyond 25% (1.6%). The bounds asserted are 30% and 1%
    (10 of 1,000). "2026-12-18" is asserted only to have more beyond 25% than "2026-12-20", which
    shows what the alternative buys."""
    old, new = [], []
    for mask, true in short_wide_bands(2048, 1000):
        old.append(measure(mask, length=OLD).length / true - 1)
        new.append(measure(mask, length=NEW).length / true - 1)
    old, new = np.array(old), np.array(new)
    assert len(new) == 1000
    assert np.abs(new).max() <= 0.30
    beyond_new, beyond_old = int((np.abs(new) > 0.25).sum()), int((np.abs(old) > 0.25).sum())
    assert beyond_new <= 10
    assert beyond_old > beyond_new
