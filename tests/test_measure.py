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
