"""Known answers: straight strips of known length and width at every angle."""

import numpy as np
import pytest

from errorbudget.measure import distance_width, measure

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
WIDTHS = (1, 1.41, 2, 2.83, 3, 4, 4.24, 6)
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
