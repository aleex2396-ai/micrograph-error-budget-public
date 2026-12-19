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
`length="2026-12-20"`, thins each crack with `skeletonize` and with `skeletonize(method="lee")`
and keeps the longer: the fault only ever takes length away, and the `lee` thinning did not show
it on any band. What was tried and what it gave is below.

How it was judged (tests/test_measure.py). Straight bands about 100 pixels long, drawn by
sampling the exact shape at 16 x 16 points a pixel and marking a pixel when at least half of it is
inside, at widths of 1, 1.41, 2, 2.83, 3, 4, 4.24 and 6 pixels, every 5 degrees from 0 to 90, at
four places on the pixel grid and with the ends cut three ways (square to the band, along a pixel
row or column, along a diagonal): 1,824 bands. The error is the length read over the drawn length,
less 1. It is the raw one: it includes the skeleton stopping about half a width short of each end
(one width in all, 1% of the band for each pixel of width, more for an oblique cut), which is not
the fault. Adding one width back moves the worst error at 6 pixels from -11.8% to +15.5%.

Worst error (the one of largest size), then mean signed error, per width, for the length of
"2026-12-20" over the 228 bands of each width. No band is more than 25% off.

    width px     1      1.41    2      2.83    3       4      4.24     6
    worst      -8.0%   -8.0%  -8.0%  -8.9%  -8.9%  -10.2%  -10.2%  -11.8%
    mean       -1.8%   -1.8%  -2.0%  -2.2%  -2.0%   -2.2%   -2.0%   -1.2%

The worst raw error is 8.0% at 1 to 2 pixels, 8.9% at 2.83 and 3, 10.2% at 4 and 4.24 and 11.8% at
6; about one width of it is the skeleton stopping short of the ends, and the direction weights alone
read a line along a row or a diagonal 5.2% short and one at 20 to 25 degrees 2.5% long.

Other ways of making the skeleton, on the same bands, each with the same direction weights:

    skeletonize (2026-12-18)       -100% worst, 19 bands more than 25% off, all at 45 degrees
    skeletonize, method="lee"      -18.5% worst, mean -3.9%
    thin                           -11.0% worst, mean -1.6%
    medial axis                    +22.3% worst, mean +4.3%
    skeletonize, mask padded       as skeletonize: the image border is not the cause
    thin, mask padded              as thin
    skeletonize, mask doubled      +13.7% worst, mean +0.4% (twice the pixels, length halved)
    thin, mask doubled             -11.3% worst, mean -1.0%
    skeletonize lee, mask doubled  +11.7% worst, mean -0.5%
    longer of skeletonize and thin -11.0% worst, mean -1.3%
    longer of skeletonize and lee  -11.8% worst, mean -1.9%: the length of "2026-12-20"

The longer of `skeletonize` and `thin` is the more exact of the two pairs by about one point of
the worst error, but `thin` took 3 to 25 times as long as `lee` on the masks tried, which made
the tests that read a real tile under every image condition four times slower.

`thin` alone, the best single thinning, reads a straight strip 8 pixels wide and 300 long 7.7%
short, past the 7% that tests/test_degrade.py allows for it; `lee` reads it 7.4% short,
`skeletonize` 7.0% short and the medial axis 16% long. Taking `skeletonize` wherever it is not
shorter keeps its reading of every crack it reads well.

Width has two estimators. `distance_width` is twice the distance from the skeleton to the nearest
background pixel, the rule used by the crack dataset's authors, at the skeleton of the length
named. On straight cracks 2 to 10 pixels wide it reads between 0.15 pixels narrow and 0.5 pixels
wide, depending on the width, because the distance can only take certain values. `mean_width`,
area over length, stays within 0.1 pixels on the same cracks (tests/test_measure.py).
"""

from dataclasses import dataclass

import numpy as np
from scipy import ndimage
from skimage.morphology import skeletonize

STRAIGHT_STEP = 0.948
DIAGONAL_STEP = 1.340
_EIGHT = np.ones((3, 3), dtype=bool)

LENGTHS = ("2026-12-18", "2026-12-20")
"""The two ways the length is measured, each named by the day it was made.

"2026-12-18" is the thinning every length measured up to 20 Dec 2026 used,
`skimage.morphology.skeletonize`, kept exactly so that those results can be reproduced.
"2026-12-20" thins each crack twice, with `skeletonize` and with `skeletonize(method="lee")`, and
keeps the longer skeleton of the two (see `skeleton`). The default is the last."""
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


def skeleton(mask: np.ndarray, length: str = DEFAULT_LENGTH) -> np.ndarray:
    """The one-pixel-wide skeleton of a mask, made the way `length` names (see `LENGTHS`).

    "2026-12-18" is `skeletonize` alone. "2026-12-20" takes, for each crack of the mask (eight
    neighbours) separately, whichever of the `skeletonize` and the `skeletonize(method="lee")`
    skeletons is longer by `skeleton_length`, and the `lee` one when they are equal. The fault
    only ever takes length away, so the longer one is the one that did not suffer it, and where
    `skeletonize` is the longer its reading is kept. Cracks do not touch each other, so each is
    thinned as it would be alone.
    """
    if length == "2026-12-18":
        return skeletonize(mask)
    if length != "2026-12-20":
        raise ValueError(f"length must be one of {LENGTHS}, not {length!r}")
    mask = mask.astype(bool)
    labelled, count = ndimage.label(mask, structure=_EIGHT)
    first, second = skeletonize(mask), skeletonize(mask, method="lee")
    first_wins = _crack_lengths(first, labelled, count) > _crack_lengths(second, labelled, count)
    return np.where(first_wins[labelled], first, second)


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
