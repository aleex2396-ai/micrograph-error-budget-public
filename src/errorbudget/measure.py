"""Count, length, area and width of cracks in a binary mask.

Length has to survive diagonal cracks. Counting skeleton pixels reads a line at 45 degrees as
1/sqrt(2) of its length, 29% short. Here each skeleton step is weighted by its direction with
the constants of Kulpa (1977), 0.948 for a step along a pixel row or column and 1.340 for a
diagonal one, which keep the error of a long straight line within a few per cent at any angle.
(A line along a pixel row, a column or a diagonal reads 5.2% short, one at 20 to 25 degrees 2.5%
long; the constants are not changed here.)

Two lengths. `skimage.morphology.skeletonize` thins a straight band at 45 degrees whose width is
an even number of pixel diagonals (1.41, 2.83 or 4.24 pixels) from one end to a single pixel, so
the band reads full, half or no length depending only on where it is cut and where it lies on
the pixel grid. Every length measured up to 20 Dec 2026 was made that way. It stays callable as
`length="2026-12-18"`, bit for bit, so that those results can be reproduced. The default,
`length="2026-12-20"`, is the same except for a crack that `skeletonize` has collapsed, one it
reads shorter than 0.75 of what `skeletonize(method="lee")` reads, which it measures with `lee`.
Every other crack keeps exactly its earlier length.

How it was judged (tests/test_measure.py). Straight bands about 100 pixels long, drawn by
sampling the exact shape at 16 x 16 points a pixel and marking a pixel when at least half of it is
inside, at widths of 1, 1.2, 1.41, 1.5, 2, 2.2, 2.5, 2.83, 3, 3.5, 4, 4.24, 5 and 6 pixels, every 5
degrees from 0 to 90, at four places on the pixel grid and with the ends cut three ways (square to
the band, along a pixel row or column, along a diagonal): 3,192 bands. The error is the length
read over the drawn length, less 1. It is the raw one: it includes the skeleton stopping about
half a width short of each end (one width in all, 1% of the band for each pixel of width, more
for an oblique cut), which is not the fault.

Worst error short, worst error long and mean signed error per width, for the length of
"2026-12-20" over the 228 bands of each width. No band is more than 25% off.

    width px   short    long    mean
    1          -8.0%   +2.4%   -1.9%
    1.2        -8.0%   +2.4%   -1.8%
    1.41       -8.2%   +2.4%   -2.0%
    1.5        -9.6%   +2.4%   -2.0%
    2          -8.0%   +2.4%   -2.0%
    2.2        -8.0%   +2.7%   -2.0%
    2.5        -8.9%   +2.7%   -2.1%
    2.83       -8.9%   +2.7%   -2.5%
    3          -8.9%   +2.8%   -2.3%
    3.5        -8.9%   +3.1%   -2.1%
    4         -10.2%   +3.5%   -2.3%
    4.24      -11.9%   +3.5%   -2.1%
    5         -10.2%   +6.5%   -1.6%
    6         -11.8%   +9.5%   -1.2%

The worst error short is 8.0% to 9.6% up to 3.5 pixels wide, 10.2% to 11.9% at 4 pixels and over;
about one width of it is the skeleton stopping short of the ends, and the direction weights alone
read a line along a row or a diagonal 5.2% short and one at 20 to 25 degrees 2.5% long.

What else was tried, on the same bands (worst error short, worst long, bands more than 25% off):

    skeletonize (2026-12-18)       -100%, +9.5%, 29 bands, all at 45 degrees
    skeletonize, method="lee"      -18.5%, +2.4%, none; its centre line can zigzag (below)
    thin                           -11.0%, +10.2%, none
    medial axis                    -12.0%, +22.3%, none; reads long at most widths
    skeletonize or thin, mask padded: as without padding; the image border is not the cause
    skeletonize, lee or thin, mask doubled in size and length halved: -11.4% to +13.7%
    longer of skeletonize and lee  -11.8%, +9.5%, none: but reads long where lee zigzags
    longer of skeletonize and thin -11.0%, +10.2%, none
    skeletonize, lee where under 0.75 of lee   -11.9%, +9.5%, none: the length of "2026-12-20"

The longer of `skeletonize` and `lee` was the default for a day: a crack 1.2 pixels wide and 80
long, widened by half a pixel as tests/test_edges.py does, read 8% to 12% long, because the `lee`
centre line jogs (37 diagonal steps where the other thinnings have 13). `thin` alone reads a
straight strip 8 pixels wide and 300 long 7.7% short, past the 7% that tests/test_degrade.py allows
for it, and takes 3 to 25 times as long as `lee`; the longer of `skeletonize` and `thin` is as exact
as the kept one to within a point, reads 10% long at 5 pixels, and is slower.

Width has two estimators. `distance_width` is twice the distance from the skeleton to the nearest
background pixel, the rule used by the crack dataset's authors, at the skeleton of the length
named. On straight cracks 2 to 10 pixels wide it reads between 0.15 pixels narrow and 0.5 pixels
wide, depending on the width, because the distance can only take certain values. `mean_width`,
area over length, stays within 0.1 pixels on the same cracks (tests/test_measure.py).
"""

from dataclasses import dataclass

import numpy as np
from scipy import ndimage
from skimage.morphology import skeletonize, thin

STRAIGHT_STEP = 0.948
DIAGONAL_STEP = 1.340
_EIGHT = np.ones((3, 3), dtype=bool)

LENGTHS = ("2026-12-18", "2026-12-20")
"""The two ways the length is measured, each named by the day it was made.

"2026-12-18" is the thinning every length measured up to 20 Dec 2026 used,
`skimage.morphology.skeletonize`, kept exactly so that those results can be reproduced.
"2026-12-20" is the same except for a crack that `skeletonize` has collapsed, which it measures with
`skeletonize(method="lee")` (see `skeleton`). The default is the last."""
DEFAULT_LENGTH = LENGTHS[-1]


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


def _crack_lengths(skeleton: np.ndarray, labelled: np.ndarray, count: int) -> np.ndarray:
    """`skeleton_length` of each crack's own part of a skeleton, as an array of `count` + 1
    numbers; index 0 (the background) is always 0. Every step joins two pixels of one crack."""
    s = skeleton.astype(bool)
    horizontal = s[:, :-1] & s[:, 1:]
    vertical = s[:-1] & s[1:]
    falling = s[:-1, :-1] & s[1:, 1:] & ~s[:-1, 1:] & ~s[1:, :-1]
    rising = s[:-1, 1:] & s[1:, :-1] & ~s[:-1, :-1] & ~s[1:, 1:]

    def steps(found: np.ndarray, corner: np.ndarray) -> np.ndarray:
        return np.bincount(corner[found], minlength=count + 1)

    straight = steps(horizontal, labelled[:, :-1]) + steps(vertical, labelled[:-1])
    diagonal = steps(falling, labelled[:-1, :-1]) + steps(rising, labelled[:-1, 1:])
    return STRAIGHT_STEP * straight + DIAGONAL_STEP * diagonal


SCREEN = 0.95
"""A crack is screened when its `skeletonize` length is under this share of its
`skeletonize(method="lee")` length (see `skeleton`). Fixed before any real section was measured."""
MARGIN = 2
"""Pixels of background kept round a screened crack when it is thinned alone, so that the result
cannot depend on another crack and the border of the crop is no border of the crack."""


def skeleton(mask: np.ndarray, length: str = DEFAULT_LENGTH) -> np.ndarray:
    """The one-pixel-wide skeleton of a mask, made the way `length` names (see `LENGTHS`).

    "2026-12-18" is `skeletonize` alone. "2026-12-20" is `skeletonize` for every crack (eight
    neighbours) that it reads at `SCREEN` or more of what `skeletonize(method="lee")` reads, so
    those keep exactly their earlier length. Each other crack, one `skeletonize` may have partly or
    wholly lost, is thinned alone with `skimage.morphology.thin`, and the longer of the two
    skeletons by `skeleton_length` is taken (`skeletonize` where they are equal). The `lee`
    skeleton is only the screen, never the answer: it can jog and read 10% long.
    """
    if length == "2026-12-18":
        return skeletonize(mask)
    if length != "2026-12-20":
        raise ValueError(f"length must be one of {LENGTHS}, not {length!r}")
    mask = mask.astype(bool)
    labelled, count = ndimage.label(mask, structure=_EIGHT)
    first = skeletonize(mask)
    if not count:
        return first
    screen = SCREEN * _crack_lengths(skeletonize(mask, method="lee"), labelled, count)[1:]
    own = _crack_lengths(first, labelled, count)
    boxes = ndimage.find_objects(labelled)
    result = first  # changed in place, crack by crack
    for number in np.flatnonzero(own[1:] < screen) + 1:
        rows, cols = boxes[number - 1]
        box = (
            slice(max(rows.start - MARGIN, 0), rows.stop + MARGIN),
            slice(max(cols.start - MARGIN, 0), cols.stop + MARGIN),
        )
        crack = labelled[box] == number
        thinned = thin(crack)
        if skeleton_length(thinned) > own[number]:
            result[box][crack] = thinned[crack]
    return result


def measure(mask: np.ndarray, min_area: int = 0, length: str = DEFAULT_LENGTH) -> Crack:
    """Measure every crack in a mask, ignoring components smaller than `min_area` pixels.

    `length` names how the skeleton, and so the length, is made: one of `LENGTHS`. Anything else
    is refused, also for a mask with no crack in it.
    """
    if length not in LENGTHS:
        raise ValueError(f"length must be one of {LENGTHS}, not {length!r}")
    mask = mask.astype(bool)
    labelled, count = ndimage.label(mask, structure=_EIGHT)
    if min_area > 1 and count:
        sizes = np.bincount(labelled.ravel())
        keep = sizes >= min_area
        keep[0] = False
        mask = keep[labelled]
        count = int(keep.sum())
    thinned = skeleton(mask, length)
    return Crack(count, skeleton_length(thinned), float(mask.sum()), int(thinned.sum()))


def distance_width(mask: np.ndarray, length: str = DEFAULT_LENGTH) -> np.ndarray:
    """Width at every skeleton pixel: twice the distance to the nearest background pixel.

    The skeleton is the one `length` names, as in `measure`.
    """
    mask = np.pad(mask.astype(bool), 1)
    return 2 * ndimage.distance_transform_edt(mask)[skeleton(mask, length)]
