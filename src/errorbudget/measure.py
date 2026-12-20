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
the pixel grid; a tapered crack, an L or a Y can lose a quarter to a third in the same way. Every
length measured up to 20 Dec 2026 was made that way. It is `length="2026-12-18"`, the default, bit
for bit what `main` measured, so that those results can be reproduced and no result changes.
`length="2026-12-20"` is the alternative, chosen with `--length 2026-12-20` on a command. It
screens each crack (eight-neighbour part) with a second thinning, `skeletonize(method="lee")`:
where the `skeletonize` length is at least `SCREEN` = 0.95 of the `lee` length it keeps it
exactly. Where it is under, that crack alone is thinned with `skimage.morphology.thin` and the
longer of the `skeletonize` and the `thin` length is taken. The `lee` length is never the answer:
its centre line can jog and read up to 10% long on a healthy crack. The two numbers were fixed
before any real section was measured.

Why the earlier length remains the default: no thinning measured here is right everywhere, each
change of the default trades one error for another, and the earlier one is what every earlier
result used. "2026-12-20" exists to measure how much the fault matters on real sections
(`errorbudget length-check`, and a second reading shown beside the first) and to be available for
later runs.

How it was judged (tests/test_measure.py). Straight bands 100 pixels long, ends square, drawn by
sampling the exact shape at 16 x 16 points a pixel and marking a pixel when at least half of it is
inside. The error is the length read over the drawn length, less 1. The worst error short, the
worst long and the mean, raw and with one width added to the length for the ends (a skeleton
stops about half a width short of each end), over this sweep, for "2026-12-20" (19 angles, every
5 degrees from 0 to 90, 20 seeded places on the pixel grid and one more, a band along a pixel
column whose edges lie on pixel centres, 399 bands a width):

    width px   short    long    mean  |  short    long    mean (left raw, right with a width added)
    1           -9.0%   +1.8%   -1.9%  |   -8.0%   +2.8%   -0.9%
    1.2         -9.0%   +1.8%   -2.0%  |   -7.8%   +3.0%   -0.8%
    1.41        -9.0%   +1.9%   -2.2%  |   -7.6%   +3.3%   -0.8%
    2           -9.9%   +1.8%   -2.4%  |   -7.9%   +3.8%   -0.4%
    2.5         -8.0%   +2.5%   -2.3%  |   -5.5%   +5.0%   +0.2%
    2.83        -8.6%   +2.8%   -2.7%  |   -5.8%   +5.7%   +0.1%
    3           -9.9%   +2.8%   -2.7%  |   -6.9%   +5.8%   +0.3%
    4           -9.7%   +3.1%   -3.1%  |   -5.7%   +7.1%   +0.9%
    4.24       -11.8%   +4.8%   -3.0%  |   -7.6%   +9.0%   +1.2%
    5          -11.4%   +6.5%   -2.9%  |   -6.4%  +11.5%   +2.1%
    6          -12.4%  +10.8%   -2.5%  |   -6.4%  +16.8%   +3.5%

The mean error of every width is short, raw, by 1.9% to 3.1%. The suite runs the same sweep with 5
seeded places and the one more, because the full one takes about a minute, and asserts its own
table to a point either way and that it is no worse than the table above; the table above was made
by the same code with 20 seeded places and the one more. Adding a width overshoots for the wide
bands, up to 16.8% long at 6 pixels. The direction weights alone read a line along a row or a
diagonal 5.2% short and one at 20 to 25 degrees 2.5% long. The place that was added is where the
worst short error at 2 pixels (9.9%, not 8.0%) and at 6 pixels (12.4%, not 11.6%) occurs; no
figure of the table fell by adding it, except that the mean at 5 pixels is 2.9% short where 20
places alone gave 3.0%.

Shapes that taper, bend or branch (the same drawing): a crack 60 px long widening from 1.5 to 5 px
at 45 degrees, an L and a Y, which "2026-12-18" reads up to 33%, 30% and 25% short, read 6% to
11% short at every one of eight places with "2026-12-20"; 200 tapered cracks at 45 and 135
degrees read 5.0% to 18.7% short, none more. 300 straight or gently bent cracks away from 45 and
135 degrees read as before.

Limits of "2026-12-20", all measured on drawn shapes:

- Short, wide cracks near 45 degrees, about 4.5 to 6 px wide and under 45 px long, can still read
  up to 28% short (28.1% at 46.5 degrees in a second check, a band 5.4 px wide and 35 px long; 5
  of 1,000 bands beyond 25%). `skeletonize` and `lee` are both short on them, so the screen does
  not fire. In the suite's own 1,000 seeded bands (30 to 45 px long, 4.5 to 6 px wide, angles over
  0 to 180 degrees) the worst reads 25.7% short and 2 are beyond 25%; "2026-12-18" reads 16
  beyond 25%, the worst 59% short. The same short, wide bands can also read up to 18% long, under
  both names.
- On fields of very small blobs (a few pixels across) its total is above the earlier one, because
  the earlier skeleton of a blob that changes is often a single pixel (4 in 10 on 60 of the
  fields): 0.6% above at the median and 3.2% at the largest on 300 fields of smoothed noise
  (sigma 2 to 3 pixels, cut at 0.8 of its standard deviation), and about 4% at the median for
  sigma 1.5 cut at 1.5. A 2 x 2 and a 3 x 3 square read the same under both names. On the labels
  of 12 tiles of the initial and of the cycled section (a first look, not recorded) it reads 0%
  to 0.15% more length per class.
- What it costs, `measure` on one 1,024 px mask, the median of seven runs on this laptop with no
  other job running: 0.02 s under "2026-12-18" and 0.07 s under "2026-12-20" for a mask of about
  300 separate cracks; 0.02 s and 0.15 s for a mask of 3,100 dense blobs; 0.02 s and 0.12 s for
  6,700 very small blobs. Thinning all the screened cracks of a mask in one call instead of one
  at a time gave the same skeleton and took 0.2 s instead of 0.05 s on the first of those masks,
  so each is thinned alone, in a box of its own.

What else was tried on straight bands: `skeletonize` alone loses 100% of a band at 45 degrees at
several widths; the longer of `skeletonize` and `lee` reads a crack 1.2 pixels wide, widened by half
a pixel as tests/test_edges.py does, 8% to 12% long; `lee` where `skeletonize` is under 0.75 of it
leaves a crack that loses a quarter to a third at 25% to 33% short; `thin` alone reads a strip 8
pixels wide 7.7% short, past the 7% tests/test_degrade.py allows, and is slower; the medial axis
reads up to 22% long.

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
"2026-12-20" keeps every crack that `skeletonize` reads at 0.95 or more of the `lee` thinning, and
reads any other with the longer of `skeletonize` and `thin` (see `skeleton`). The default is the
first: no thinning measured is right everywhere, and the first is what every earlier result used
(see the text of this module for the limits of the other)."""
DEFAULT_LENGTH = LENGTHS[0]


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
