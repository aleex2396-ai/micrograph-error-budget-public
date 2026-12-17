"""How real cracks look in these images: blur, floor, and gap width along each crack.

Across a narrow crack the image is the gap blurred by the microscope. Blurring spreads the
darkness but does not change its total, so the darkness summed across a crack gives the gap
width even when the gap is narrower than the blur. That is how drawn cracks get the widths of
real ones without trusting the width of a painted label.
"""

from dataclasses import dataclass

import numpy as np
from scipy import ndimage, optimize
from scipy.special import erf
from skimage.measure import label as components
from skimage.morphology import skeletonize

from errorbudget import cracks
from errorbudget.cracks import Tile

REACH = np.arange(-12, 12.01, 0.5)
"""Distances across a crack at which the grey level is read, in pixels."""
DEPTHS = ((0.7, 0.85), (0.5, 0.7), (0.3, 0.5), (0.1, 0.3), (0.0, 0.1))


@dataclass(frozen=True)
class Blur:
    """Two Gaussians: most of the light in a narrow one, the share `tail` in a wide one."""

    narrow: float
    wide: float
    tail: float

    def spread(self, image: np.ndarray) -> np.ndarray:
        image = image.astype(np.float32)
        return (1 - self.tail) * ndimage.gaussian_filter(
            image, self.narrow
        ) + self.tail * ndimage.gaussian_filter(image, self.wide)

    def profile(self, width: float, across: np.ndarray = REACH) -> np.ndarray:
        """Darkness (0 to 1) across a straight gap of this width."""

        def one(sigma):
            scale = sigma * np.sqrt(2)
            return (erf((across + width / 2) / scale) - erf((across - width / 2) / scale)) / 2

        return (1 - self.tail) * one(self.narrow) + self.tail * one(self.wide)


@dataclass(frozen=True)
class Trace:
    """One real crack, followed along its centre line at one-pixel steps."""

    tile: Tile
    kind: str
    points: np.ndarray
    gap: np.ndarray
    """Gap width in pixels from summed darkness; NaN where a side is not plain particle."""
    profiles: np.ndarray


def across(image: np.ndarray, points: np.ndarray, step: int = 4) -> np.ndarray:
    """Grey levels across a line at every point, centred on the darkest spot within 3 px."""
    back = np.clip(np.arange(len(points)) - step, 0, None)
    ahead = np.clip(np.arange(len(points)) + step, None, len(points) - 1)
    along = points[ahead] - points[back]
    along = along / np.maximum(np.hypot(*along.T), 1e-9)[:, None]
    normal = np.c_[-along[:, 1], along[:, 0]]
    reach = np.arange(-15, 15.01, 0.5)
    at = points[:, None, :] + reach[None, :, None] * normal[:, None, :]
    read = ndimage.map_coordinates(image.astype(np.float32), at.transpose(2, 0, 1), order=1)
    middle = read[:, 24:37].argmin(1)
    return np.take_along_axis(read, middle[:, None] + np.arange(len(REACH))[None], 1)


def gap_width(profiles: np.ndarray) -> np.ndarray:
    """Summed darkness in pixels; NaN unless both sides are bright, even and alike."""
    left, right = profiles[:, :10], profiles[:, -10:]
    level = (left.mean(1) + right.mean(1)) / 2
    plain = (
        (np.abs(left.mean(1) - right.mean(1)) < 20)
        & (left.std(1) < 14)
        & (right.std(1) < 14)
        & (np.minimum(left.mean(1), right.mean(1)) > 100)
    )
    dark = (1 - profiles / np.maximum(level, 1)[:, None]).sum(1) * (REACH[1] - REACH[0])
    return np.where(plain, np.maximum(dark, 0), np.nan)


def follow(skeleton: np.ndarray) -> list[np.ndarray]:
    """Unbranched runs of a skeleton as ordered pixel paths."""
    neighbours = ndimage.convolve(skeleton.astype(int), np.ones((3, 3), int), mode="constant") - 1
    runs, _ = components(skeleton & (neighbours <= 2), connectivity=2, return_num=True)
    paths = []
    for box_label, box in enumerate(ndimage.find_objects(runs), 1):
        inside = {tuple(p) for p in np.argwhere(runs[box] == box_label)}

        def near(p, left):
            steps = ((0, 1), (1, 0), (0, -1), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1))
            return [q for s in steps if (q := (p[0] + s[0], p[1] + s[1])) in left]

        start = min(inside, key=lambda p: len(near(p, inside)))
        path, left = [start], inside - {start}
        while following := near(path[-1], left):
            path.append(following[0])
            left = left - {following[0]}
        paths.append(np.array(path, float) + [box[0].start, box[1].start])
    return paths


def traces(section: str, shortest: int = 15) -> list[Trace]:
    """Every labelled crack run in tiles that do not overlap."""
    found = []
    for tile in cracks.tiles(section):
        if tile.row % 2 or tile.col % 2:
            continue
        image, mask = cracks.tile_image(tile), cracks.tile_mask(tile)
        for kind, layer in zip(cracks.CLASSES, mask, strict=True):
            for path in follow(skeletonize(layer)):
                if len(path) < shortest:
                    continue
                smooth = ndimage.gaussian_filter1d(path, 2, axis=0, mode="nearest")
                profiles = across(image, smooth)
                found.append(Trace(tile, kind, smooth, gap_width(profiles), profiles))
    return found


def fit_blur(found: list[Trace]) -> tuple[Blur, float]:
    """The blur that best explains the median profile of faint to black cracks, and the misfit."""
    keep = [t.profiles[np.isfinite(t.gap)] for t in found]
    read = np.concatenate(keep)
    read = read / ((read[:, :10].mean(1) + read[:, -10:].mean(1)) / 2)[:, None]
    depth = read.min(1)
    typical = [np.median(read[(depth >= a) & (depth < b)], 0) for a, b in DEPTHS]

    def misfit(v):
        blur = Blur(*v[:3])
        pairs = zip(v[3:], typical, strict=True)
        return np.concatenate([1 - blur.profile(width) - seen for width, seen in pairs])

    start = [1.1, 3.0, 0.2, 0.7, 1.3, 2.0, 3.0, 5.0]
    low, high = [0.5, 1.8, 0.0] + [0.05] * 5, [2.5, 10.0, 0.6] + [15.0] * 5
    best = optimize.least_squares(misfit, start, bounds=(low, high))
    return Blur(*best.x[:3]), float(np.sqrt(np.mean(best.fun**2)))
