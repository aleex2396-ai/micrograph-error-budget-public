"""Choose crack-free places and draw cracks there.

A place is crack-free only if it is far from every label *and* from everything dark, because
the labels miss cracks. Three kinds are drawn:

* in_grain: a nearly straight run at a random angle;
* hairline: along visible grain boundaries, with the gap widths of real hairline cracks;
* open: along visible grain boundaries, with the gap widths of real open cracks.

Widths along a drawn crack are lifted from a real crack of the same kind, so they vary as real
ones do, and can be scaled to any wanted mean.
"""

from dataclasses import dataclass

import numpy as np
from scipy import ndimage

from errorbudget import cracks
from errorbudget.appearance import Trace
from errorbudget.cracks import Tile
from errorbudget.implant import Drawn, Line, boundary_cost, boundary_line, draw, straight_line

CLEAR = 8
"""Least distance in pixels from a drawn centre line to any label or dark spot."""
DARK = 0.6
"""A pixel is dark below this share of the section's usual particle brightness."""


@dataclass(frozen=True)
class Place:
    """One tile with the distance of every pixel to the nearest label or dark spot."""

    tile: Tile
    image: np.ndarray
    room: np.ndarray
    cost: np.ndarray


def particle_level(section: str) -> float:
    """Usual brightness of particles: the upper quartile of the panorama."""
    return float(np.percentile(cracks.panorama(section)[::9, ::9], 75))


def room_around(image: np.ndarray, labels: np.ndarray, level: float) -> np.ndarray:
    dark = ndimage.gaussian_filter(image.astype(np.float32), 0.7) < DARK * level
    return ndimage.distance_transform_edt(~(dark | labels))


def place(tile: Tile) -> Place:
    image = cracks.tile_image(tile)
    labels = cracks.tile_mask(tile).any(0)
    room = room_around(image, labels, particle_level(tile.section))
    return Place(tile, image, room, boundary_cost(image))


def real_widths(trace: Trace) -> np.ndarray:
    """Gap widths along a real crack, gaps in the record filled and pixel noise smoothed."""
    known = np.flatnonzero(np.isfinite(trace.gap))
    filled = np.interp(np.arange(len(trace.gap)), known, trace.gap[known])
    return np.maximum(ndimage.gaussian_filter1d(filled, 1.5), 0.05)


def fits(points: np.ndarray, room: np.ndarray) -> bool:
    at = np.rint(points).astype(int)
    inside = (at >= 40).all() and (at < np.array(room.shape) - 40).all()
    return bool(inside and (room[at[:, 0], at[:, 1]] >= CLEAR).all())


def with_widths(points: np.ndarray, widths: np.ndarray, mean: float | None = None) -> Line:
    """Stretch a record of widths along a line; `mean` rescales them to a wanted mean width."""
    steps = np.r_[0, np.hypot(*np.diff(points, axis=0).T).cumsum()]
    spread = np.interp(steps / steps[-1], np.linspace(0, 1, len(widths)), widths)
    if mean is not None:
        share = np.diff(steps) / steps[-1]
        spread = spread * mean / float(((spread[1:] + spread[:-1]) / 2 * share).sum())
    return Line(points, spread)


def copy_of(trace: Trace, where: Place, rng: np.random.Generator, tries: int = 300) -> Drawn | None:
    """A real crack's path and widths, turned and moved to a crack-free place."""
    middle = trace.points.mean(0)
    for _ in range(tries):
        t = rng.uniform(0, 2 * np.pi)
        turn = np.array([[np.cos(t), np.sin(t)], [-np.sin(t), np.cos(t)]])
        points = (trace.points - middle) @ turn + rng.uniform(40, cracks.TILE - 40, 2)
        if fits(points, where.room):
            return draw([Line(points, real_widths(trace))], where.image.shape)
    return None


def new_crack(
    kind: str,
    length: float,
    widths: np.ndarray,
    where: Place,
    rng: np.random.Generator,
    mean_width: float | None = None,
    branches: int = 0,
    tries: int = 300,
) -> Drawn | None:
    """A crack of the wanted kind, length, widths and number of branches, or None if no room.

    Along grain boundaries the length cannot be set exactly; `Drawn.length` records it.
    """
    for _ in range(tries):
        start = rng.uniform(40, cracks.TILE - 40, 2)
        if where.room[tuple(start.astype(int))] < CLEAR:
            continue
        points = _path(kind, start, length, where, rng)
        if points is None or not fits(points, where.room):
            continue
        lines = [with_widths(points, widths, mean_width)]
        for _ in range(branches):
            for _ in range(40):
                root = points[int(len(points) * rng.uniform(0.25, 0.75))]
                side = _path(kind, root, length * rng.uniform(0.3, 0.6), where, rng)
                if side is None or not fits(side, where.room):
                    continue
                if _leaves(side, points):
                    lines.append(with_widths(side, widths, mean_width))
                    break
        if len(lines) == branches + 1:
            return draw(lines, where.image.shape)
    return None


def _leaves(side: np.ndarray, trunk: np.ndarray) -> bool:
    """Whether a branch really departs: all but its first fifth is 6 px clear of the trunk."""
    far = side[len(side) // 5 + 4 :]
    gaps = np.hypot(*(far[:, None] - trunk[None]).transpose(2, 0, 1))
    return len(far) > 2 and bool(gaps.min() > 4 and gaps[-1].min() > 6)


def _path(
    kind: str, start: np.ndarray, length: float, where: Place, rng: np.random.Generator
) -> np.ndarray | None:
    angle = rng.uniform(0, 360)
    if kind == "in_grain":
        return straight_line(start, angle, length, 0.02 * length, rng)
    t = np.deg2rad(angle)
    end = start + 0.93 * length * np.array([-np.sin(t), np.cos(t)])
    low = np.floor(np.minimum(start, end) - 20).astype(int)
    high = np.ceil(np.maximum(start, end) + 20).astype(int)
    if (low < 0).any() or (high >= cracks.TILE).any():
        return None
    box = (slice(low[0], high[0]), slice(low[1], high[1]))
    if where.room[tuple(end.astype(int))] < CLEAR:
        return None
    cost = np.where(where.room[box] >= CLEAR, where.cost[box], np.inf)
    a, b = (tuple((p - low).astype(int)) for p in (start, end))
    path = boundary_line(cost, a, b)
    return None if path is None else path + low
