"""Known answers: straight strips of known length and width at every angle."""

import numpy as np
import pytest
from scipy import ndimage
from skimage.morphology import skeletonize

from errorbudget import measure as measuring
from errorbudget.measure import LENGTHS, Crack, distance_width, measure, skeleton_length

SIZE = 420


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


STATED = {
    # width: (worst error short, worst error long, mean signed error) of length over drawn length,
    # over the 228 bands of each width, each as a fraction of the drawn length. The same numbers
    # are in the text of `measure`, and an independent sweep (every band drawn at 16 x 16 samples
    # a pixel, each thinning called on its own) found the same to the last digit.
    1: (-0.08044, 0.02440, -0.01867),
    1.2: (-0.08044, 0.02440, -0.01818),
    1.41: (-0.08224, 0.02440, -0.02042),
    1.5: (-0.09564, 0.02440, -0.02024),
    2: (-0.08044, 0.02440, -0.01993),
    2.2: (-0.08044, 0.02732, -0.01974),
    2.5: (-0.08880, 0.02732, -0.02073),
    2.83: (-0.08880, 0.02732, -0.02526),
    3: (-0.08880, 0.02832, -0.02324),
    3.5: (-0.08880, 0.03124, -0.02080),
    4: (-0.10220, 0.03516, -0.02274),
    4.24: (-0.11852, 0.03516, -0.02100),
    5: (-0.10220, 0.06524, -0.01633),
    6: (-0.11836, 0.09468, -0.01224),
}


def allowed_error(width: float) -> tuple[float, float]:
    """The error of length against the drawn length that is not a fault: within 10%, and a
    skeleton stops about half a width short of each end, so also one width short in all."""
    return -(0.10 + width / BAND_LENGTH), 0.10


@pytest.fixture(scope="module")
def grid_errors() -> dict:
    """Length over drawn length, less 1, for every case of the grid, with the default length."""
    return {case: measure(drawn_band(*case)).length / BAND_LENGTH - 1.0 for case in grid_cases()}


def test_the_smallest_input_found_reads_its_length():
    """A band two pixel rows wide at 45 degrees, cut square: thinned away from one end to a
    single pixel, so it read a length of 0 when its length is about 98."""
    i, j = np.mgrid[:80, :80]
    band = (i - j >= 0) & (i - j < 2) & (i + j >= 11) & (i + j < 150)
    assert measure(band).length == pytest.approx(98, rel=0.10)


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


@pytest.mark.parametrize("width", WIDTHS)
def test_the_stated_worst_and_mean_error_of_each_width_are_what_the_grid_gives(grid_errors, width):
    """The error is length over drawn length less 1, so it includes the skeleton stopping about
    half a width short of each end: one width in all is `width` / 100 of these bands, and a cut
    along a pixel row or a diagonal costs up to 1.4 widths. The weights of the steps are a second
    part: a straight line along a pixel row or a diagonal reads 5.2% short, one at 20 to 25 degrees
    2.5% long. The tests assert this error, the raw one."""
    errors = np.array([e for case, e in grid_errors.items() if case[0] == width])
    assert len(errors) == len(ANGLES) * len(SHIFTS) * len(CUTS)
    short, long, mean = STATED[width]
    assert errors.min() == pytest.approx(short, abs=1e-4)
    assert errors.max() == pytest.approx(long, abs=1e-4)
    assert errors.mean() == pytest.approx(mean, abs=1e-4)


# ---------------------------------------------------------------- the two lengths, by name


def test_the_smallest_input_found_reads_a_length_of_zero_with_the_earlier_name():
    """The fault, kept so that earlier results can be reproduced: the band is thinned away from
    one end to one pixel."""
    i, j = np.mgrid[:80, :80]
    band = (i - j >= 0) & (i - j < 2) & (i + j >= 11) & (i + j < 150)
    old = measure(band, length="2026-12-18")
    assert old == Crack(count=1, length=0.0, area=139.0, pixel_count_length=1)
    assert measure(band, length="2026-12-20").length == pytest.approx(98, rel=0.10)


def test_the_default_is_the_newer_name_and_an_unknown_name_is_refused():
    assert LENGTHS == ("2026-12-18", "2026-12-20")
    assert measuring.DEFAULT_LENGTH == "2026-12-20"
    band = drawn_band(2.83, 45, (0.1, 0.3))
    assert measure(band) == measure(band, length="2026-12-20")
    assert measure(band) != measure(band, length="2026-12-18")
    for unknown in ("2026-12-19", "", "thin", None):
        for call in (
            lambda u=unknown: measure(band, length=u),
            lambda u=unknown: measure(np.zeros((5, 5), bool), length=u),  # no crack: still refused
            lambda u=unknown: distance_width(band, length=u),
            lambda u=unknown: measuring.skeleton(band, u),
        ):
            with pytest.raises(ValueError, match="length must be one of"):
                call()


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
    assert len(distance_width(band, length="2026-12-18")) == 1
    new = distance_width(band)
    assert len(new) > 60
    assert np.all((new > 1.9) & (new < 3.1))  # two rows across at 45 degrees: 1.4 wide, read 2 to 3
    assert measuring.skeleton(band).sum() == len(new)


def test_the_weights_of_the_steps_are_the_kulpa_constants_and_are_not_changed():
    """Reported, not tuned: a straight line along a row or a diagonal reads 5.2% short and one
    at 20 to 25 degrees 2.5% long (see the module text)."""
    assert (measuring.STRAIGHT_STEP, measuring.DIAGONAL_STEP) == (0.948, 1.340)
    line = np.zeros((5, 1001), bool)
    line[2] = True
    assert skeleton_length(line) == pytest.approx(0.948 * 1000)
    assert measuring.skeleton_length(line) == main_skeleton_length(line)


def test_the_module_text_states_the_worst_and_mean_error_of_every_width():
    lines = [line.split() for line in (measuring.__doc__ or "").splitlines()]
    start = next(i for i, line in enumerate(lines) if line[:2] == ["width", "px"])
    stated = {}
    for line in lines[start + 1 : start + 1 + len(STATED)]:
        stated[line[0]] = line[1:]
    assert list(stated) == [f"{w:g}" for w in STATED]
    for width, (short, long, mean) in STATED.items():
        assert stated[f"{width:g}"] == [f"{short:+.1%}", f"{long:+.1%}", f"{mean:+.1%}"]


def test_a_crack_that_skeletonize_reads_well_keeps_exactly_its_earlier_length():
    """Only a crack the earlier thinning has collapsed (under three quarters of what `lee` reads)
    is measured differently, so on every other crack the two names agree to the last digit."""
    rng = np.random.default_rng(31)
    same = rescued = 0
    for _ in range(60):
        labelled, count = ndimage.label(random_mask(rng), structure=np.ones((3, 3), bool))
        for number in range(1, count + 1):
            crack = labelled == number
            old = measure(crack, length="2026-12-18").length
            lee = skeleton_length(skeletonize(crack, method="lee"))
            new = measure(crack).length
            if old < measuring.COLLAPSED * lee:
                assert new == lee
                rescued += 1
            else:
                assert new == old
                same += 1
    assert same > 100 and rescued > 0


def test_a_crack_widened_by_half_a_pixel_is_not_read_ten_per_cent_longer():
    """Why the lee skeleton is not taken wherever it is longer: on this crack, drawn 80 long and
    1.2 wide and then widened by half a pixel (as tests/test_edges.py does), its centre line
    zigzags, with 37 diagonal steps where the other thinning has 13, and reads 8% to 12% long."""
    from errorbudget.edges import shift_edges

    for phase in ((0.37, 0.21), (0.11, 0.29), (0.13, 0.71)):
        narrow = drawn_band(1.2, 10, phase)
        wide = shift_edges(narrow, 0.5) >= 0.5
        old = measure(wide, length="2026-12-18").length
        lee = skeleton_length(skeletonize(wide, method="lee"))
        assert lee > 1.08 * old
        assert measure(wide).length == old
        assert measure(wide).length / measure(narrow).length == pytest.approx(1.0, abs=0.05)
