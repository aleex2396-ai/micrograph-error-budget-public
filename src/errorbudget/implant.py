"""Draw cracks of known geometry into real images.

A drawn crack is a set of centre lines with a width at every point. It is painted at eight
times the pixel grid, so its area is known to a small fraction of a pixel, then blurred like
the microscope blurs, darkened to the level of real crack floors and given noise taken from
the image itself. What is known exactly is the drawn geometry: length along the centre lines,
area, width, number of branches. What is *not* known is whether real cracks look the same;
`realism.py` tests that.
"""

from dataclasses import dataclass, field

import numpy as np
from scipy import ndimage
from skimage.graph import MCP_Geometric

from errorbudget.appearance import Blur

SUPER = 8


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


@dataclass(frozen=True)
class Optics:
    """How a crack of this section looks: the blur, and floor and noise in grey levels."""

    blur: Blur
    floor: float = 0.0
    floor_noise: float = 2.0


def tapered(points: np.ndarray, width: float, tip: float = 0.12) -> Line:
    """A line of constant width that narrows to a point over the last `tip` of each end."""
    steps = np.r_[0, np.hypot(*np.diff(points, axis=0).T).cumsum()]
    place = steps / steps[-1]
    shape = np.clip(np.minimum(place, 1 - place) / tip, 0, 1) if tip else np.ones_like(place)
    return Line(points, width * np.sqrt(shape))


def paint(lines: list[Line] | tuple[Line, ...], shape: tuple[int, int]) -> np.ndarray:
    """Share of every pixel covered by the union of the lines."""
    fine = np.zeros((shape[0] * SUPER, shape[1] * SUPER), dtype=np.float32)
    for line in lines:
        # Pixel (r, c) has its centre at (r, c), so its first sub-pixel centre lies at
        # r - 0.5 + 0.5 / SUPER.
        points = (line.points + 0.5) * SUPER - 0.5
        half = line.widths * SUPER / 2
        for a, b, ra, rb in zip(points[:-1], points[1:], half[:-1], half[1:], strict=True):
            _capsule(fine, a, b, ra, rb)
    return fine.reshape(shape[0], SUPER, shape[1], SUPER).mean((1, 3))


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
    image: np.ndarray, drawn: Drawn, optics: Optics, rng: np.random.Generator
) -> np.ndarray:
    """Blend a drawn crack into an image.

    The image is already blurred and noisy, so only the crack's own share is blurred here. The
    noise on the crack floor is the image's own noise, shifted elsewhere and scaled to the spread
    measured on real crack floors, so its grain matches.
    """
    image = image.astype(np.float32)
    share = optics.blur.spread(drawn.cover)
    grain = image - ndimage.gaussian_filter(image, 2.0)
    spread = 1.4826 * np.median(np.abs(grain - np.median(grain))) or 1.0
    shift = rng.integers(16, np.array(image.shape) - 16)
    noise = np.clip(np.roll(grain, shift, (0, 1)) / spread, -3, 3) * optics.floor_noise
    mixed = image + share * (optics.floor + noise - image)
    return np.clip(np.rint(mixed), 0, 255).astype(np.uint8)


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
