"""Count, length, area and width of cracks in a binary mask.

Length has to survive diagonal cracks. Counting skeleton pixels reads a line at 45 degrees as
1/sqrt(2) of its length, 29% short. Here each skeleton step is weighted by its direction with
the constants of Kulpa (1977), 0.948 for a step along a pixel row or column and 1.340 for a
diagonal one, which keep the error of a long straight line within a few per cent at any angle.

Width has two estimators. `distance_width` is twice the distance from the skeleton to the nearest
background pixel, the rule used by the crack dataset's authors. On straight cracks 2 to 10 pixels
wide it reads between 0.15 pixels narrow and 0.5 pixels wide, depending on the width, because the
distance can only take certain values. `mean_width`, area over length, stays within 0.1 pixels on
the same cracks (tests/test_measure.py).
"""

from dataclasses import dataclass

import numpy as np
from scipy import ndimage
from skimage.morphology import skeletonize

STRAIGHT_STEP = 0.948
DIAGONAL_STEP = 1.340
_EIGHT = np.ones((3, 3), dtype=bool)


@dataclass(frozen=True)
class Crack:
    """All measurements in pixels."""

    count: int
    length: float
    area: float
    pixel_count_length: int

    @property
    def mean_width(self) -> float:
        return self.area / self.length if self.length else float("nan")


def skeleton_length(skeleton: np.ndarray) -> float:
    """Length of a one-pixel-wide skeleton, with steps weighted by direction."""
    s = skeleton.astype(bool)
    horizontal = s[:, :-1] & s[:, 1:]
    vertical = s[:-1] & s[1:]
    # A diagonal step counts only where no row or column neighbour already makes the link.
    falling = s[:-1, :-1] & s[1:, 1:] & ~s[:-1, 1:] & ~s[1:, :-1]
    rising = s[:-1, 1:] & s[1:, :-1] & ~s[:-1, :-1] & ~s[1:, 1:]
    straight = int(horizontal.sum() + vertical.sum())
    diagonal = int(falling.sum() + rising.sum())
    return STRAIGHT_STEP * straight + DIAGONAL_STEP * diagonal


def measure(mask: np.ndarray, min_area: int = 0) -> Crack:
    """Measure every crack in a mask, ignoring components smaller than `min_area` pixels."""
    mask = mask.astype(bool)
    labelled, count = ndimage.label(mask, structure=_EIGHT)
    if min_area > 1 and count:
        sizes = np.bincount(labelled.ravel())
        keep = sizes >= min_area
        keep[0] = False
        mask = keep[labelled]
        count = int(keep.sum())
    skeleton = skeletonize(mask)
    return Crack(count, skeleton_length(skeleton), float(mask.sum()), int(skeleton.sum()))


def distance_width(mask: np.ndarray) -> np.ndarray:
    """Width at every skeleton pixel: twice the distance to the nearest background pixel."""
    mask = np.pad(mask.astype(bool), 1)
    return 2 * ndimage.distance_transform_edt(mask)[skeletonize(mask)]
