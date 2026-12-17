"""Known answers for measuring how cracks look, for choosing places, and for the realism score."""

import numpy as np
import pytest

from errorbudget.appearance import Blur, Trace, across, fit_blur, follow, gap_width
from errorbudget.cracks import Tile
from errorbudget.implant import Optics, boundary_cost, draw, implant, tapered
from errorbudget.place import CLEAR, Place, fits, new_crack, room_around, with_widths
from errorbudget.realism import auc, classify

BLUR = Blur(1.0, 2.0, 0.3)


def grey(rng, shape=(300, 300), level=180.0, noise=4.0):
    return np.clip(rng.normal(level, noise, shape), 0, 255).astype(np.uint8)


def drawn_gap(width, rng, degrees=20.0):
    t = np.deg2rad(degrees)
    points = np.array([150.0, 60.0]) + np.linspace(0, 170, 171)[:, None] * [np.sin(t), np.cos(t)]
    drawn = draw([tapered(points, width, 0)], (300, 300))
    image = implant(grey(rng), drawn, Optics(BLUR), rng)
    return points[8:-8], image


@pytest.mark.parametrize("width", [0.5, 1.0, 2.0, 4.0, 6.0])
def test_gap_width_is_recovered_even_below_the_blur(width):
    points, image = drawn_gap(width, np.random.default_rng(0))
    assert np.nanmedian(gap_width(across(image, points))) == pytest.approx(width, abs=0.2)


def test_blur_is_recovered_from_cracks_of_many_widths():
    rng = np.random.default_rng(1)
    found = []
    for width in (0.6, 0.8, 1.2, 1.4, 1.9, 2.1, 2.8, 3.2, 4.5, 5.5):
        points, image = drawn_gap(width, rng)
        read = across(image, points)
        found.append(Trace(Tile("cycled", 0), "hairline", points, gap_width(read), read))
    blur, misfit = fit_blur(found)
    half = BLUR.profile(2.0)
    assert misfit < 0.03
    assert np.abs(blur.profile(2.0) - half).max() < 0.05


def test_follow_splits_at_a_junction_and_keeps_order():
    skeleton = np.zeros((60, 60), bool)
    skeleton[30, 5:55] = True
    skeleton[5:30, 30] = True
    paths = follow(skeleton)
    assert len(paths) == 3
    for path in paths:
        assert np.abs(np.diff(path, axis=0)).max() <= 1


def test_room_counts_labels_and_unlabelled_dark_spots():
    image = np.full((100, 100), 180, np.uint8)
    image[20:24, 20:24] = 30
    labels = np.zeros((100, 100), bool)
    labels[80, 80] = True
    room = room_around(image, labels, 180)
    assert room[21, 21] == 0 and room[80, 80] == 0
    assert room[80, 70] == pytest.approx(10)


def test_rescaled_widths_have_the_wanted_mean():
    points = np.c_[np.full(101, 20.0), np.arange(10.0, 111.0)]
    line = with_widths(points, np.array([1.0, 3.0, 2.0, 5.0]), mean=2.0)
    assert draw([line], (40, 140)).area == pytest.approx(200, rel=0.05)


@pytest.mark.parametrize("kind", ["in_grain", "hairline", "open"])
@pytest.mark.parametrize("branches", [0, 2])
def test_new_cracks_have_the_asked_branches_and_stay_clear(kind, branches):
    rng = np.random.default_rng(4)
    image = grey(rng, (1024, 1024))
    image[:, 500:520] = 20
    where = Place(
        Tile("cycled", 0),
        image,
        room_around(image, np.zeros(image.shape, bool), 180),
        boundary_cost(image),
    )
    drawn = new_crack(kind, 60, np.full(20, 2.0), where, rng, branches=branches)
    assert drawn.branches == branches
    assert 45 < drawn.lines[0].length < 90
    if kind == "in_grain":
        assert drawn.lines[0].length == pytest.approx(60)
    assert drawn.area <= 2.0 * drawn.length + 4 * (branches + 1)
    assert all(fits(line.points, where.room) for line in drawn.lines)
    assert where.room[drawn.cover > 0].min() > CLEAR - 4


def test_auc_known_answers():
    truth = np.array([False, False, True, True])
    assert auc(np.array([1.0, 2.0, 3.0, 4.0]), truth) == 1
    assert auc(np.array([4.0, 3.0, 2.0, 1.0]), truth) == 0
    assert auc(np.zeros(4), truth) == 0.5


def test_classifier_sees_a_real_difference_and_invents_none():
    pytest.importorskip("torch")
    rng = np.random.default_rng(5)

    def squares(width):
        x = []
        for _ in range(120):
            points, image = drawn_gap(width, rng, rng.uniform(0, 30))
            y, c = points[70].astype(int)
            x.append(image[y - 24 : y + 24, c - 24 : c + 24])
        return {"x": np.array(x), "fold": np.arange(120) % 2}

    thin, same, wide = squares(2.0), squares(2.0), squares(5.0)
    truth = np.r_[np.zeros(120, bool), np.ones(120, bool)]
    assert auc(classify(thin, wide, seeds=1), truth) > 0.95
    assert 0.3 < auc(classify(thin, same, seeds=1), truth) < 0.7
