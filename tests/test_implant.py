"""Known answers for drawn cracks: the geometry asked for is the geometry painted."""

import numpy as np
import pytest

from errorbudget.appearance import Blur, Look
from errorbudget.implant import (
    Line,
    boundary_cost,
    boundary_line,
    draw,
    implant,
    straight_line,
    tapered,
)
from errorbudget.measure import measure

SHAPE = (256, 256)
SHARP = Blur(1.0, 1.0, 0.0)


def level(length=160.0, width=6.0, degrees=0.0, tip=0.0):
    start = np.array([128.0, 128.0]) - length / 2 * np.array(
        [-np.sin(np.deg2rad(degrees)), np.cos(np.deg2rad(degrees))]
    )
    points = straight_line(start, degrees, length, 0.0, np.random.default_rng(0))
    return tapered(points, width, tip)


@pytest.mark.parametrize("degrees", [0, 20, 45, 70, 90])
@pytest.mark.parametrize("width", [1.0, 2.5, 4.3, 8.0])
def test_painted_area_is_length_times_width_plus_round_ends(degrees, width):
    drawn = draw([level(width=width, degrees=degrees)], SHAPE)
    assert drawn.length == pytest.approx(160)
    assert drawn.area == pytest.approx(160 * width + np.pi * width**2 / 4, rel=0.015)


def test_requested_length_is_kept_when_the_line_wobbles():
    rng = np.random.default_rng(1)
    points = straight_line(np.array([40.0, 40.0]), 30, 150, 4.0, rng)
    assert Line(points, np.ones(len(points))).length == pytest.approx(150)


def test_a_branch_adds_its_length_once_and_its_overlap_never():
    trunk = level(width=5)
    branch = tapered(np.array([[128.0, 128.0], [78.0, 128.0]]), 5, 0)
    drawn = draw([trunk, branch], SHAPE)
    separate = draw([trunk], SHAPE).area + draw([branch], SHAPE).area
    assert drawn.branches == 1
    assert drawn.length == pytest.approx(210)
    assert drawn.area < separate


def test_measuring_a_wide_drawn_crack_returns_what_was_drawn():
    drawn = draw([level(width=8, degrees=33)], SHAPE)
    found = measure(drawn.mask)
    assert found.count == 1
    assert found.area == pytest.approx(drawn.area, rel=0.03)
    assert found.length == pytest.approx(drawn.length, rel=0.08)


def test_implant_reaches_black_and_leaves_the_rest_alone():
    rng = np.random.default_rng(2)
    image = np.clip(rng.normal(170, 6, SHAPE), 0, 255).astype(np.uint8)
    image[:10] = 0
    drawn = draw([level(width=12)], SHAPE)
    out = implant(image, drawn, Look(SHARP, -0.3), rng)
    core = drawn.cover == 1
    inner = core & np.roll(core, 4, 0) & np.roll(core, -4, 0)
    assert out[inner].max() == 0
    far = np.ones(SHAPE, bool)
    far[110:146] = False
    assert np.array_equal(out[far], image[far])


def test_implant_uses_only_grey_levels_the_image_has():
    rng = np.random.default_rng(7)
    image = (rng.integers(0, 60, SHAPE) * 3).astype(np.uint8)
    out = implant(image, draw([level(width=4)], SHAPE), Look(SHARP, 0.0), rng)
    assert set(np.unique(out)) <= set(np.unique(image))
    assert not np.array_equal(out, image)


def test_blur_keeps_the_total_darkness():
    """A hairline narrower than the blur goes pale but removes the same total brightness."""
    image = np.full(SHAPE, 200, np.uint8)
    image[:20, :256] = np.arange(256)
    drawn = draw([level(width=1.5)], SHAPE)
    rng = np.random.default_rng(3)
    out = implant(image, drawn, Look(Blur(1.0, 2.0, 0.3), 0.25), rng, ragged=0)[20:]
    assert out.min() > 80
    assert (200.0 - out).sum() == pytest.approx(150 * drawn.area, rel=0.03)


def test_boundary_line_follows_a_visible_boundary():
    image = np.full(SHAPE, 180, np.uint8)
    columns = np.arange(256)
    bend = (128 + 30 * np.sin(columns / 40)).astype(int)
    for c, r in zip(columns, bend, strict=True):
        image[r:, c] = 130
    path = boundary_line(boundary_cost(image), (bend[10], 10), (bend[240], 240))
    off = np.abs(path[:, 0] - np.interp(path[:, 1], columns, bend))
    assert np.median(off) < 2


def test_boundary_line_will_not_cross_a_barrier():
    cost = np.ones((50, 50))
    cost[:, 25] = np.inf
    assert boundary_line(cost, (10, 5), (10, 45)) is None
