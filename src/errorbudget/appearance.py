"""How real cracks look in these images: blur, black level, and gap width along each crack.

Across a narrow crack the image is the gap blurred by the microscope. Blurring spreads the
darkness but does not change its total, so the darkness summed across a crack gives the gap
width even when the gap is narrower than the blur. Two corrections are needed. The contrast of
the published images was stretched, so true black lies below grey level 0 and dark cracks are
cut off at 0; and wide, weak shading beside a crack is not part of the gap.
"""

from dataclasses import dataclass, replace

import numpy as np
from scipy import ndimage, optimize
from scipy.special import erf
from skimage.measure import label as components
from skimage.morphology import skeletonize

from errorbudget import cracks
from errorbudget.cracks import Tile

REACH = np.arange(-12, 12.01, 0.5)
"""Distances across a crack at which the grey level is read, in pixels."""
STEP = 0.5
NEAR = np.abs(REACH) <= 6
BESIDE = (np.abs(REACH) > 6) & (np.abs(REACH) <= 9)
READING = 1 / 6 + 1 / 12
"""Extra blur, as a variance in pixels, from reading between pixels and from pixel size."""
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
class Look:
    """What turns a gap into grey levels in one section."""

    blur: Blur
    black: float
    """True black as a share of particle brightness; negative when the image cuts it off."""
    misfit: float = 0.0

    def darkness(self, width: float, across: np.ndarray = REACH) -> np.ndarray:
        """Missing brightness (0 to 1) across a straight gap, cut off at grey level 0."""
        return np.minimum((1 - self.black) * self.blur.profile(width, across), 1)

    def width(self, summed: np.ndarray) -> np.ndarray:
        """Gap width in pixels from the darkness summed across a crack."""
        widths = np.linspace(0, 12, 121)
        near = REACH[NEAR]
        expected = [self.darkness(w, near).sum() * STEP for w in widths]
        return np.interp(summed, expected, widths)


@dataclass(frozen=True)
class Trace:
    """One real crack, followed along its centre line at one-pixel steps."""

    tile: Tile
    kind: str
    points: np.ndarray
    gap: np.ndarray
    """Gap width in pixels from summed darkness; NaN where a side is not plain particle."""
    profiles: np.ndarray
    dark: np.ndarray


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


def settle(image: np.ndarray, points: np.ndarray, reach: int = 3) -> np.ndarray:
    """Move a line from the middle of a painted label to the dark centre of the crack itself."""
    for _ in range(2):
        along = np.gradient(points, axis=0)
        along = along / np.maximum(np.hypot(*along.T), 1e-9)[:, None]
        normal = np.c_[-along[:, 1], along[:, 0]]
        steps = np.arange(-reach, reach + 0.1, 0.5)
        at = points[:, None, :] + steps[None, :, None] * normal[:, None, :]
        read = ndimage.map_coordinates(image.astype(np.float32), at.transpose(2, 0, 1), order=1)
        read = ndimage.gaussian_filter(read, (1.5, 1.0), mode="nearest")
        move = ndimage.gaussian_filter1d(steps[read.argmin(1)], 1.0, mode="nearest")
        points = points + move[:, None] * normal
    return np.clip(points, 0, np.array(image.shape) - 1)


def summed_darkness(profiles: np.ndarray) -> np.ndarray:
    """Missing brightness summed over the middle 12 px, against the level just outside them.

    NaN unless both sides are bright, even and alike.
    """
    left, right = profiles[:, :10], profiles[:, -10:]
    plain = (
        (np.abs(left.mean(1) - right.mean(1)) < 20)
        & (left.std(1) < 14)
        & (right.std(1) < 14)
        & (np.minimum(left.mean(1), right.mean(1)) > 100)
    )
    level = np.maximum(profiles[:, BESIDE].mean(1), 1)[:, None]
    dark = (1 - profiles[:, NEAR] / level).sum(1) * STEP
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


def traces(section: str, shortest: int = 15) -> tuple[list[Trace], Look]:
    """Every labelled crack run in tiles that do not overlap, and how the section looks."""
    found = []
    for tile in cracks.tiles(section):
        if tile.row % 2 or tile.col % 2:
            continue
        image, mask = cracks.tile_image(tile), cracks.tile_mask(tile)
        for kind, layer in zip(cracks.CLASSES, mask, strict=True):
            for path in follow(skeletonize(layer)):
                if len(path) < shortest:
                    continue
                smooth = settle(image, ndimage.gaussian_filter1d(path, 2, axis=0, mode="nearest"))
                profiles = across(image, smooth)
                dark = summed_darkness(profiles)
                found.append(Trace(tile, kind, smooth, dark, profiles, dark))
    look = fit_look([t.profiles[np.isfinite(t.gap)] for t in found])
    return [replace(t, gap=look.width(t.dark)) for t in found], look


def fit_look(read: list[np.ndarray]) -> Look:
    """The blur and black level that best explain the mean profiles of faint to black cracks.

    Reading a profile between pixels blurs it a little more, and painting does so again, so that
    part is taken out.
    """
    read = np.concatenate(read)
    read = read / ((read[:, :10].mean(1) + read[:, -10:].mean(1)) / 2)[:, None]
    depth = read.min(1)
    typical = [np.mean(read[(depth >= a) & (depth < b)], 0) for a, b in DEPTHS]

    def misfit(v):
        look = Look(Blur(*v[:3]), v[3])
        pairs = zip(v[4:], typical, strict=True)
        return np.concatenate([1 - look.darkness(width) - seen for width, seen in pairs])

    start = [1.0, 2.5, 0.2, -0.1, 0.7, 1.3, 2.0, 3.0, 5.0]
    low, high = [0.5, 1.5, 0.0, -1.0] + [0.05] * 5, [2.5, 10.0, 0.6, 0.2] + [15.0] * 5
    best = optimize.least_squares(misfit, start, bounds=(low, high))
    narrow, wide, tail, black = best.x[:4]
    blur = Blur(np.sqrt(max(narrow**2 - READING, 0.01)), np.sqrt(wide**2 - READING), tail)
    return Look(blur, float(black), float(np.sqrt(np.mean(best.fun**2))))
