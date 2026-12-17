"""Choose crack-free places and draw cracks there.

A place is crack-free only if it is far from every label *and* from everything dark, because
the labels miss cracks. Three kinds are drawn:

* in_grain: a nearly straight run at a random angle;
* hairline: along visible grain boundaries, with the gap widths of real hairline cracks;
* open: along visible grain boundaries, with the gap widths of real open cracks.

Widths along a drawn crack are lifted from a real crack of the same kind, so they vary as real
ones do, and can be scaled to any wanted mean.
"""

from dataclasses import dataclass, replace
from functools import cache

import numpy as np
from scipy import ndimage, optimize
from skimage.graph import MCP_Geometric

from errorbudget import cracks
from errorbudget.appearance import Blur, Look, Trace, across, summed_darkness
from errorbudget.cracks import Tile
from errorbudget.implant import (
    Drawn,
    Line,
    boundary_cost,
    boundary_line,
    draw,
    implant,
    straight_line,
)

CLEAR = 8
"""Least distance in pixels from a drawn centre line to any label or dark spot."""
REACH = 75
"""How far, in pixels, a rooted crack may look for a dark spot to end at."""
STRAIGHT = 1.0
PLAIN = 0.6
DARK = 0.6
"""A pixel is dark below this share of the section's usual particle brightness."""


@dataclass(frozen=True)
class Place:
    """One tile with the distance of every pixel to the nearest label or dark spot."""

    tile: Tile
    image: np.ndarray
    room: np.ndarray
    cost: np.ndarray


@cache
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
    """Gap widths along a real crack, gaps in the record filled and pixel noise smoothed.

    The last 5 px at either end are left out: there the reading takes in the pore or the other
    crack that this one runs into.
    """
    known = np.flatnonzero(np.isfinite(trace.gap))
    filled = np.interp(np.arange(len(trace.gap)), known, trace.gap[known])
    return np.maximum(ndimage.gaussian_filter1d(filled, 0.7), 0.05)[5:-5]


def fits(points: np.ndarray, room: np.ndarray, middle: int | None = None) -> bool:
    """Whether a line, or only the points within `middle` of its centre, has clear room."""
    at = np.rint(points).astype(int)
    if not ((at >= 40).all() and (at < np.array(room.shape) - 40).all()):
        return False
    if middle is not None:
        at = at[max(len(at) // 2 - middle, 0) : len(at) // 2 + middle]
    return bool((room[at[:, 0], at[:, 1]] >= CLEAR).all())


def with_widths(points: np.ndarray, widths: np.ndarray, mean: float | None = None) -> Line:
    """Stretch a record of widths along a line; `mean` rescales them to a wanted mean width."""
    steps = np.r_[0, np.hypot(*np.diff(points, axis=0).T).cumsum()]
    spread = np.interp(steps / steps[-1], np.linspace(0, 1, len(widths)), widths)
    if mean is not None:
        share = np.diff(steps) / steps[-1]
        spread = spread * mean / float(((spread[1:] + spread[:-1]) / 2 * share).sum())
    return Line(points, spread)


def copy_of(
    trace: Trace,
    where: Place,
    rng: np.random.Generator,
    middle: int | None = None,
    tries: int = 300,
) -> Drawn | None:
    """A real crack's path and widths, turned and moved to a crack-free place."""
    centre = trace.points.mean(0)
    for _ in range(tries):
        t = rng.uniform(0, 2 * np.pi)
        turn = np.array([[np.cos(t), np.sin(t)], [-np.sin(t), np.cos(t)]])
        points = (trace.points - centre) @ turn + rng.uniform(40, cracks.TILE - 40, 2)
        if fits(points, where.room, middle):
            return draw([with_widths(points, real_widths(trace))], where.image.shape)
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


def rooted_crack(
    kind: str,
    widths: np.ndarray,
    where: Place,
    rng: np.random.Generator,
    mean_width: float | None = None,
    tries: int = 300,
) -> Drawn | None:
    """A crack that starts and ends where most real ones do: at a pore, a gap or another crack.

    In-grain cracks stop inside the grain half of the time, narrowing to a point. The length is
    what the grain allows; `Drawn.length` counts only the part over clear material.
    """
    for _ in range(tries):
        seed = rng.integers(REACH + 1, cracks.TILE - REACH - 1, 2)
        if not CLEAR <= where.room[tuple(seed)] <= REACH:
            continue
        points = _through(seed, where, rng) if kind == "in_grain" else _along(seed, where)
        if points is None:
            continue
        run = np.hypot(*np.diff(points, axis=0).T).sum()
        if not 15 <= run <= 150:
            continue
        line = with_widths(points, widths, mean_width)
        if kind == "in_grain" and rng.integers(2):
            stop = max(int(len(points) * rng.uniform(0.5, 0.9)), 8)
            shape = np.sqrt(np.clip((stop - 1 - np.arange(stop)) / (0.4 * stop), 0, 1))
            line = Line(points[:stop], line.widths[:stop] * shape)
        return draw([line], where.image.shape)
    return None


def is_plain(image: np.ndarray, points: np.ndarray) -> bool:
    """Whether most of a crack has bright, even, similar sides: the rule for measuring one."""
    return bool(np.isfinite(summed_darkness(across(image, points))).mean() >= PLAIN)


def match_look(found: list[Trace], look: Look, seed: int = 0, most: int = 200) -> Look:
    """Adjust the look until painted cracks, read back, have the cross-section of real ones.

    Real cracks are copied to clear places, painted, read with the same code and compared, in
    four groups from faint to dark. This uses the images of the section, never a classifier.
    """
    rng = np.random.default_rng(seed)
    places: dict[Tile, Place] = {}
    jobs = []
    for i in rng.permutation(len(found)):
        t = found[i]
        if len(jobs) == most:
            break
        if len(t.points) < 26 or np.isfinite(t.gap).mean() < 0.8:
            continue
        where = places.get(t.tile) or places.setdefault(t.tile, place(t.tile))
        drawn = copy_of(t, where, rng, 10)
        if drawn is not None and is_plain(where.image, drawn.lines[0].points):
            points = drawn.lines[0].points
            low = np.maximum(points.min(0).astype(int) - 36, 0)
            high = points.max(0).astype(int) + 37
            cut = where.image[low[0] : high[0], low[1] : high[1]]
            jobs.append((t, cut, points - low, np.unique(where.image)))

    def even(read):
        read = read[6:-6]
        # A few points may cross a pore, where both sides are black.
        level = np.maximum((read[:, :10].mean(1) + read[:, -10:].mean(1)) / 2, 1)
        return (read / level[:, None]).mean(0)

    real = np.array([even(t.profiles) for t, *_ in jobs])
    group = np.argsort(np.argsort(real.min(1))) * 4 // len(jobs)

    def painted(v):
        trial = Look(Blur(abs(v[0]), abs(v[1]), float(np.clip(v[2], 0, 0.9))), v[3])
        same = np.random.default_rng(seed)
        out = []
        for t, cut, points, levels in jobs:
            widths = real_widths(replace(t, gap=trial.width(t.dark)))
            drawn = draw([with_widths(points, widths)], cut.shape)
            made = implant(cut, drawn, trial, same, levels=levels)
            out.append(even(across(made, points)))
        return trial, np.array(out)

    def miss(v):
        out = painted(v)[1]
        gaps = [(out[group == g].mean(0) - real[group == g].mean(0)) for g in range(4)]
        return float(np.sqrt(np.mean(np.square(gaps))))

    start = [look.blur.narrow, look.blur.wide, look.blur.tail, look.black]
    best = optimize.minimize(miss, start, method="Nelder-Mead", options={"maxfev": 120})
    if not np.isfinite(best.fun):
        raise ValueError("the look could not be matched to this section")
    return replace(painted(best.x)[0], misfit=float(best.fun))


def _through(seed: np.ndarray, where: Place, rng: np.random.Generator) -> np.ndarray | None:
    """A nearly straight run through the seed, both ways until something dark or labelled."""
    span = straight_line(np.zeros(2), rng.uniform(0, 360), 2.0 * REACH, 2.0, rng)
    span = span - span[len(span) // 2]
    fine = np.linspace(0, len(span) - 1, 2 * REACH)
    span = seed + np.c_[[np.interp(fine, np.arange(len(span)), v) for v in span.T]].T
    at = np.clip(np.rint(span).astype(int), 0, cracks.TILE - 1)
    blocked = where.room[at[:, 0], at[:, 1]] == 0
    before, after = np.flatnonzero(blocked[:REACH]), np.flatnonzero(blocked[REACH:])
    if not len(before) or not len(after):
        return None
    line = span[before[-1] : REACH + after[0] + 1]
    return line[::-1] if rng.integers(2) else line


def _along(seed: np.ndarray, where: Place) -> np.ndarray | None:
    """The easiest way along grain boundaries from the seed to dark spots on opposite sides."""
    corner = seed - REACH
    box = tuple(slice(c, c + 2 * REACH + 1) for c in corner)
    # The added constant is a price on length: without it the path wanders after noise.
    cost, blocked = where.cost[box] + STRAIGHT, where.room[box] == 0
    finder = MCP_Geometric(cost)
    total, _ = finder.find_costs([(REACH, REACH)])
    ends = np.argwhere(blocked)
    if len(ends) < 2:
        return None
    price = total[ends[:, 0], ends[:, 1]]
    away = ends - REACH
    away = away / np.maximum(np.hypot(*away.T), 1)[:, None]
    first = price.argmin()
    opposite = away @ away[first] < -0.3
    if not opposite.any():
        return None
    second = np.where(opposite, price, np.inf).argmin()
    ways = []
    for end in (first, second):
        way = np.array(finder.traceback(tuple(ends[end])))
        stop = np.flatnonzero(blocked[way[:, 0], way[:, 1]])[0]
        ways.append(way[: stop + 1].astype(float))
    path = np.concatenate([ways[0][::-1], ways[1][1:]])
    return ndimage.gaussian_filter1d(path, 1.2, axis=0, mode="nearest") + corner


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
