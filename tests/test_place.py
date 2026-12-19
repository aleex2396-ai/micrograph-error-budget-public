"""Known answers for measuring how cracks look, for choosing places, and for the realism score."""

import numpy as np
import pytest

from errorbudget.appearance import Blur, Look, across, fit_look, follow, summed_darkness
from errorbudget.cracks import Tile
from errorbudget.implant import boundary_cost, draw, implant, tapered
from errorbudget.place import (
    CLEAR,
    Place,
    fits,
    new_crack,
    room_around,
    rooted_crack,
    with_widths,
)
from errorbudget.realism import auc, classify

LOOK = Look(Blur(0.9, 2.2, 0.4), -0.28)


def grey(rng, shape=(300, 300), level=180.0, noise=4.0):
    return np.clip(rng.normal(level, noise, shape), 0, 255).astype(np.uint8)


def drawn_gap(width, rng, degrees=20.0):
    t = np.deg2rad(degrees)
    points = np.array([150.0, 60.0]) + np.linspace(0, 170, 171)[:, None] * [np.sin(t), np.cos(t)]
    drawn = draw([tapered(points, width, 0)], (300, 300))
    plain = grey(rng)
    plain[0, :256] = np.arange(256)
    image = implant(plain, drawn, LOOK, rng)
    return points[8:-8], image


@pytest.mark.parametrize("width", [0.5, 1.0, 2.0, 4.0, 6.0])
def test_gap_width_is_recovered_below_the_blur_and_past_the_cut_off(width):
    points, image = drawn_gap(width, np.random.default_rng(0))
    read = LOOK.width(summed_darkness(across(image, points)))
    assert np.nanmedian(read) == pytest.approx(width, abs=0.25)


def test_widths_read_with_a_fitted_look_are_within_a_fifth():
    """Blur and black level trade off in the fit, but widths read back within a fifth."""
    rng = np.random.default_rng(1)
    read = {}
    for width in (0.4, 0.6, 0.8, 1.0, 1.2, 1.5, 1.8, 2.2, 2.6, 3.2, 4.5, 5.5):
        points, image = drawn_gap(width, rng)
        read[width] = across(image, points)
    look = fit_look(list(read.values()))
    assert look.misfit < 0.03
    for width, profiles in read.items():
        found = np.nanmedian(look.width(summed_darkness(profiles)))
        assert found == pytest.approx(width, rel=0.2)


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


def test_a_path_that_runs_into_a_dark_spot_is_refused():
    """A hand-built room, all clear but for one small dark patch past the middle of a path."""
    room = np.full((300, 300), 50.0)
    room[148:152, 200:204] = 0.0  # a dark spot: distance 0, below CLEAR

    def along(row, first, last):
        return np.c_[np.full(last - first + 1, float(row)), np.arange(first, last + 1.0)]

    clear = along(100, 60, 240)  # stays in clear ground
    crossing = along(150, 60, 240)  # 181 points; the patch, columns 200-203, is in the last third
    assert fits(clear, room)
    assert not fits(crossing, room)
    assert not fits(along(100, 20, 120), room)  # starts inside the 40 px margin
    assert not fits(along(100, 60, 270), room)  # ends inside the margin
    # `middle` reads only the points within that many of the centre (column 150): not the patch.
    assert fits(crossing, room, middle=10)
    assert not fits(crossing, room, middle=60)  # reaches column 210, which takes in the patch


@pytest.mark.parametrize("kind", ["in_grain", "open"])
def test_rooted_cracks_run_between_dark_spots(kind):
    rng = np.random.default_rng(6)
    image = grey(rng, (1024, 1024))
    image[:, ::90] = 10
    room = room_around(image, np.zeros(image.shape, bool), 180)
    where = Place(Tile("cycled", 0), image, room, boundary_cost(image))
    for _ in range(5):
        line = rooted_crack(kind, np.full(20, 2.0), where, rng).lines[0]
        at = np.rint(line.points).astype(int)
        ends = room[at[[0, -1], 0], at[[0, -1], 1]]
        assert ends.min() <= 3
        if kind == "open":
            assert ends.max() <= 3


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
