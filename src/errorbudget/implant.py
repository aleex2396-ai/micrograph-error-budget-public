"""Draw cracks of known geometry into real images.

A drawn crack is a set of centre lines with a width at every point. It is painted at eight
times the pixel grid, so its area is known to a small fraction of a pixel, then blurred like
the microscope blurs, darkened to black and given noise taken from the image itself. What is
known exactly is the drawn geometry: length along the centre lines, area, width, number of
branches. What is *not* known is whether real cracks look the same; `realism.py` tests that.
"""

from dataclasses import dataclass, field

import numpy as np
from scipy import ndimage
from skimage.graph import MCP_Geometric

from errorbudget.appearance import Look

SUPER = 8
RAGGED = 0.25
"""Random displacement of crack edges in pixels, set so that grey levels jump from pixel to
pixel along drawn edges about as much as along real ones."""


@dataclass(frozen=True)
class Line:
    """One centre line: points (row, column) in pixels, and the full width at each."""

    points: np.ndarray
    widths: np.ndarray

    @property
    def length(self) -> float:
        return float(np.hypot(*np.diff(self.points, axis=0).T).sum())


@dataclass(frozen=True)
class Drawn:
    """What was drawn, in pixels. `cover` is the share of each pixel that is crack."""

    lines: tuple[Line, ...]
    cover: np.ndarray = field(repr=False)

    @property
    def length(self) -> float:
        return sum(line.length for line in self.lines)

    @property
    def area(self) -> float:
        return float(self.cover.sum())

    @property
    def branches(self) -> int:
        return len(self.lines) - 1

    @property
    def mask(self) -> np.ndarray:
        """Pixels at least half covered: the ideal label."""
        return self.cover >= 0.5


def tapered(points: np.ndarray, width: float, tip: float = 0.12) -> Line:
    """A line of constant width that narrows to a point over the last `tip` of each end."""
    steps = np.r_[0, np.hypot(*np.diff(points, axis=0).T).cumsum()]
    place = steps / steps[-1]
    shape = np.clip(np.minimum(place, 1 - place) / tip, 0, 1) if tip else np.ones_like(place)
    return Line(points, width * np.sqrt(shape))


def paint(lines: list[Line] | tuple[Line, ...], shape: tuple[int, int]) -> np.ndarray:
    """Share of every pixel covered by the union of the lines."""
    cover = np.zeros(shape, dtype=np.float32)
    reach = max(line.widths.max() for line in lines) / 2 + 2
    every = np.concatenate([line.points for line in lines])
    low = np.clip(np.floor(every.min(0) - reach).astype(int), 0, shape)
    high = np.clip(np.ceil(every.max(0) + reach).astype(int) + 1, 0, shape)
    size = high - low
    if (size <= 0).any():
        return cover
    fine = np.zeros(size * SUPER, dtype=np.float32)
    for line in lines:
        # Pixel (r, c) has its centre at (r, c), so its first sub-pixel centre lies at
        # r - 0.5 + 0.5 / SUPER.
        points = (line.points - low + 0.5) * SUPER - 0.5
        half = line.widths * SUPER / 2
        for a, b, ra, rb in zip(points[:-1], points[1:], half[:-1], half[1:], strict=True):
            _capsule(fine, a, b, ra, rb)
    small = fine.reshape(size[0], SUPER, size[1], SUPER).mean((1, 3))
    cover[low[0] : high[0], low[1] : high[1]] = small
    return cover


def _capsule(fine: np.ndarray, a: np.ndarray, b: np.ndarray, ra: float, rb: float) -> None:
    reach = max(ra, rb) + 1
    low = np.maximum(np.floor(np.minimum(a, b) - reach).astype(int), 0)
    high = np.minimum(np.ceil(np.maximum(a, b) + reach).astype(int) + 1, fine.shape)
    if np.any(low >= high):
        return
    r, c = np.ogrid[low[0] : high[0], low[1] : high[1]]
    along = b - a
    squared = float(along @ along)
    t = ((r - a[0]) * along[0] + (c - a[1]) * along[1]) / squared if squared else 0.0
    t = np.clip(t, 0, 1)
    distance = np.hypot(r - a[0] - t * along[0], c - a[1] - t * along[1])
    # Sub-pixels on the edge count in part, so a line along the grid keeps its exact width.
    inside = np.clip(ra + t * (rb - ra) - distance + 0.5, 0, 1)
    window = fine[low[0] : high[0], low[1] : high[1]]
    np.maximum(window, inside, out=window)


def draw(lines: list[Line], shape: tuple[int, int]) -> Drawn:
    return Drawn(tuple(lines), paint(lines, shape))


def implant(
    image: np.ndarray,
    drawn: Drawn,
    look: Look,
    rng: np.random.Generator,
    ragged: float = RAGGED,
    levels: np.ndarray | None = None,
) -> np.ndarray:
    """Blend a drawn crack into an image.

    The image is split into smooth brightness and grain. The crack takes brightness away, down
    to a black level that may lie below 0; the grain stays, as noise from the detector does.
    The result is cut off at 0 and set to the grey levels the image already uses, since a
    stretched image leaves many of the 256 unused and any other value would give the crack away.
    """
    out = image.copy()
    rows, columns = np.nonzero(drawn.cover.any(1))[0], np.nonzero(drawn.cover.any(0))[0]
    if not len(rows):
        return out
    pad = int(np.ceil(4 * look.blur.wide)) + 4
    box = tuple(slice(max(i[0] - pad, 0), i[-1] + pad + 1) for i in (rows, columns))
    here = image[box].astype(np.float32)
    share = look.blur.spread(drawn.cover[box])
    if ragged:
        steps = ndimage.gaussian_filter(rng.normal(size=(2, *share.shape)), (0, 0.5, 0.5))
        at = np.indices(share.shape) + steps * ragged / steps.std()
        share = ndimage.map_coordinates(share, at, order=1, mode="nearest")
    smooth = ndimage.gaussian_filter(here, 1.5)
    made = smooth * (1 - (1 - look.black) * share) + here - smooth
    levels = (np.unique(image) if levels is None else levels).astype(np.float32)
    nearest = np.searchsorted((levels[1:] + levels[:-1]) / 2, np.clip(made, 0, 255))
    touched = share > 0.002
    out[box] = np.where(touched, levels[nearest], here).astype(np.uint8)
    return out


# --- centre lines -------------------------------------------------------------------------


def straight_line(
    start: np.ndarray, degrees: float, length: float, wobble: float, rng: np.random.Generator
) -> np.ndarray:
    """A nearly straight run through a grain, rescaled so its length is exactly `length`."""
    n = max(int(length / 3), 8)
    along = np.linspace(0, length, n)
    across = ndimage.gaussian_filter1d(rng.normal(size=n), max(n / 8, 1))
    across = (across - np.linspace(across[0], across[-1], n)) * wobble / (across.std() + 1e-9)
    path = np.c_[across, along]
    run = np.hypot(*np.diff(path, axis=0).T).sum()
    path *= length / run
    t = np.deg2rad(degrees)
    turn = np.array([[np.cos(t), np.sin(t)], [-np.sin(t), np.cos(t)]])
    return start + path @ turn


def boundary_cost(image: np.ndarray) -> np.ndarray:
    """Low along visible grain boundaries, where the grey level changes or dips."""
    smooth = ndimage.gaussian_filter(image.astype(np.float32), 1.5)
    edge = ndimage.gaussian_gradient_magnitude(image.astype(np.float32), 1.5)
    valley = ndimage.gaussian_filter(smooth, 6) - smooth
    signal = edge / (edge.mean() + 1e-6) + np.clip(valley, 0, None) / (np.abs(valley).mean() + 1e-6)
    return 1.0 / (0.15 + signal)


def boundary_line(
    cost: np.ndarray, start: tuple[int, int], end: tuple[int, int], smooth: float = 2.0
) -> np.ndarray | None:
    """The cheapest path between two points, smoothed; None when it must cross a barrier."""
    finder = MCP_Geometric(cost)
    total, _ = finder.find_costs([start], [end])
    if not np.isfinite(total[end]):
        return None
    path = np.array(finder.traceback(end), float)
    if len(path) < 6:
        return None
    if smooth:
        path = ndimage.gaussian_filter1d(path, smooth, axis=0, mode="nearest")
    return path[:: max(len(path) // 200, 1)] if len(path) > 400 else path
