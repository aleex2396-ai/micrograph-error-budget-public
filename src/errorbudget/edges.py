"""Move the edges of a label by a fraction of a pixel, and measure what changes.

Labels of narrow cracks are about four pixels wide, so where the edge of a label is drawn
matters: half a pixel too far out on each side adds a quarter to the area of such a crack. The
edge line says how much the area, the length and the count of each crack type move when every
label edge is moved by half a pixel and by one pixel, outwards and inwards.

Method. A label is a picture of whole pixels, so an edge can only be moved by less than a pixel
on a finer grid, with a cut on the distance to the edge:

1. The picture is enlarged to a grid `SCALE` (4) times finer by repeating each pixel, and
   smoothed with a Gaussian of `SIGMA` fine pixels (0.75 pixel). A raw pixel edge is a
   staircase, and the distance to a staircase is wrong on a slope: measured on a built crack
   4 px wide turned by 30 degrees, a plain distance to the fine pixels gave an area of 0.36
   instead of 0.50 of the original under an inward shift of one pixel. The 0.5 level of the
   smoothed picture is the edge, found to a fraction of a fine pixel (the smoothing leaves
   straight edges where they were and area unchanged to 1%, but takes the staircase out).
2. The signed distance of every fine pixel to that edge is taken (Euclidean, to the line and
   not to the pixels), positive inside.
3. The cut is at `by * SCALE` fine pixels: a fine pixel is covered once the edge has moved
   out to reach it, or stays covered while the edge is still further in than that.
4. 4 x 4 blocks of fine pixels are averaged back to the pixel grid: the share of each pixel
   covered, between 0 and 1.

Area at a shift is the sum of the shares, so half a pixel is a real half pixel and not a
rounding. Length and count are measured, with `measure.py` unchanged, on the pixels at least
half covered, the same rule `implant.Drawn.mask` uses for the ideal label.

How exact it is, measured on built pictures (`tests/test_edges.py`), as the area after the
shift over the area before, against the ideal ratio (1.25, 0.75, 1.5, 0.5 for a crack 4 px
wide at +0.5, -0.5, +1, -1; the squares of 1.05, 0.95, 1.1, 0.9 for a disc of radius 10 px):

    crack 4 px wide along a pixel row           within 1.0% of every ideal ratio
    the same turned by 30 degrees               within 1.7%
    the same at any angle, 0 to 90 in steps     within 2.7% (worst: -1 at 10 degrees)
    crack 6 px wide turned by 30 degrees        within 1.2%
    crack 2 px wide along a pixel row           within 1.0% at +-0.5 and +1; gone at -1
    disc of radius 10 px                        within 1.0%
    disc of radius 5 px                         within 4.5% (small round shapes lose a little
                                                to the smoothing; the error is on the low side)

A straight edge along a row or column moves by exactly the shift asked. On a slope or a curve
the shifted edge lies a few hundredths of a pixel off, which is what the errors above are. A
crack thinner than about a pixel is smoothed away before the edge is found; it is moved the
plain way instead (on the fine pixels, no smoothing) so that it is not lost under an outward
shift, and it goes under an inward one, which is where it belongs.

Three things the edge line decides, and a page that quotes it has to say so:

- Cracks that come to touch when the edges move out are counted as `measure.py` counts the
  half-covered picture: pixels that touch, side by side or at a corner, are one crack. A pixel
  half covered from each side counts as covered, so two cracks with two empty pixel rows
  between them become one under +0.5, and with three empty rows they stay two. Nothing keeps
  them apart.
- Each class is shifted on its own. A shift never joins two classes into one, though the class
  pictures of the public labels can overlap each other.
- The picture's border is not an edge: a label that runs off the picture is taken to continue
  beyond it (the border pixels are repeated), so it is not cut short or eroded there.

This module reads no label from disk. Running it on real labels is a separate, recorded step.
"""

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree
from skimage.measure import find_contours

from errorbudget.cracks import CLASSES
from errorbudget.measure import measure

SCALE = 4
SIGMA = 3.0
SHIFTS = (-1, -0.5, 0.5, 1)
_EIGHT = np.ones((3, 3), dtype=bool)


def _line_points(fine: np.ndarray) -> np.ndarray:
    """Points on the 0.5 level of a smoothed picture, spaced under a tenth of a fine pixel."""
    out = []
    for line in find_contours(fine, 0.5):
        steps = np.hypot(*np.diff(line, axis=0).T)
        count = np.maximum(np.ceil(steps * 8).astype(int), 1)
        for a, b, n in zip(line[:-1], line[1:], count, strict=True):
            out.append(a + (b - a) * (np.arange(n) / n)[:, None])
        out.append(line[-1:])
    return np.concatenate(out) if out else np.empty((0, 2))


def _distance_to_squares(there: np.ndarray) -> np.ndarray:
    """Distance from every pixel centre to the nearest unit square centred on a True pixel."""
    _, nearest = ndimage.distance_transform_edt(~there, return_indices=True)
    rows = np.abs(np.arange(there.shape[0])[:, None] - nearest[0])
    columns = np.abs(np.arange(there.shape[1])[None, :] - nearest[1])
    return np.hypot(np.maximum(rows - 0.5, 0), np.maximum(columns - 0.5, 0))


def _signed_distance(block: np.ndarray, clip: float) -> np.ndarray:
    """Signed distance in fine pixels to the edge of a block (positive inside), cut at `clip`.

    `block` is a picture of whole pixels or of shares; the result has `SCALE` times its size.
    """
    fine = np.repeat(np.repeat(block.astype(np.float32), SCALE, axis=0), SCALE, axis=1)
    smooth = ndimage.gaussian_filter(fine, SIGMA, mode="nearest")
    inside = smooth >= 0.5
    sign = np.where(inside, 1.0, -1.0).astype(np.float32)
    points = _line_points(smooth)
    signed = sign * clip
    if len(points):
        # Only the fine pixels near the edge need the exact distance; the rest are further than
        # any shift reaches. Distance between pixel centres is within one pixel of the true one.
        rough = np.where(
            inside, ndimage.distance_transform_edt(inside), ndimage.distance_transform_edt(~inside)
        )
        near = rough <= clip + 1
        exact = cKDTree(points).query(np.argwhere(near).astype(float))[0]
        signed[near] = np.clip(sign[near] * exact, -clip, clip)
    # A crack too thin to survive the smoothing keeps its plain, unsmoothed edge.
    whole, count = ndimage.label(block >= 0.5, structure=_EIGHT)
    if count:
        fine_labels = np.repeat(np.repeat(whole, SCALE, axis=0), SCALE, axis=1)
        survives = np.bincount(fine_labels[inside], minlength=count + 1) > 0
        lost = ~survives
        lost[0] = False
        if lost.any():
            there = lost[fine_labels]
            plain = np.where(there, 0.5, -np.minimum(_distance_to_squares(there), clip))
            signed = np.maximum(signed, plain.astype(np.float32))
    return signed


def _fields(mask: np.ndarray, reach: int) -> tuple[np.ndarray, list]:
    """Everything needed to cut a label at any shift up to `reach` pixels, worked out once.

    Only the neighbourhoods of the labels are worked on, one window for each group of labels
    that lie within reach of each other, so a picture with a few hundred small cracks is quick.
    """
    padded = np.pad(mask, reach + 1, mode="edge")
    near = ndimage.binary_dilation(padded, structure=_EIGHT, iterations=reach + 1)
    labelled, _ = ndimage.label(near, structure=_EIGHT)
    windows = []
    for index, box in enumerate(ndimage.find_objects(labelled), start=1):
        mine = labelled[box] == index
        windows.append((box, mine, _signed_distance(padded[box], SCALE * (reach + 1))))
    return padded, windows


def _cut(padded: np.ndarray, windows: list, by: float, reach: int) -> np.ndarray:
    """The share of every pixel covered when the edges have moved `by` pixels."""
    out = np.zeros(padded.shape, dtype=np.float32)
    for box, mine, signed in windows:
        covered = signed >= -by * SCALE
        h, w = mine.shape
        share = covered.reshape(h, SCALE, w, SCALE).mean((1, 3), dtype=np.float32)
        window = out[box]
        window[mine] = share[mine]
    edge = reach + 1
    return out[edge:-edge, edge:-edge]


def _reach(shifts) -> int:
    largest = max((abs(float(by)) for by in shifts), default=0.0)
    if not np.isfinite(largest):
        raise ValueError(f"a shift must be a finite number, not {largest!r}")
    return int(np.ceil(largest)) + 1


def shift_edges(mask: np.ndarray, by: float) -> np.ndarray:
    """The share of each pixel covered once the edges of a label move `by` pixels.

    `mask` is a two-dimensional picture of whole pixels (boolean) or of shares between 0 and 1,
    as this function returns, so that a shift out and a shift back in can follow each other.
    `by` is positive for edges further out and negative for edges further in. The result is
    float32 between 0 and 1. A shift of zero returns the input as it is, as float32.
    """
    mask = np.asarray(mask)
    if mask.ndim != 2:
        raise ValueError(f"a label picture is two-dimensional, got shape {mask.shape}")
    mask = mask.astype(bool) if mask.dtype == bool else mask.astype(np.float32)
    reach = _reach([by])
    if by == 0:
        return mask.astype(np.float32)
    padded, windows = _fields(mask, reach)
    return _cut(padded, windows, by, reach)


def _ratio(found: float, before: float) -> float | None:
    return None if before == 0 else float(found / before)


def edge_line(labels: np.ndarray, shifts=SHIFTS, names: tuple[str, ...] = CLASSES) -> dict:
    """Area, length and count of every class at every shift, and each against unshifted.

    `labels` is a stack of boolean class pictures, one per name, in the order of `names` (by
    default `cracks.CLASSES`). Every class is shifted on its own. The result is plain numbers
    and lists, ready for `record.recorded`:

        {"shifts": [...], "classes": {name: {"unshifted": {area, length, count},
                                             "shifts": [{shift, area, length, count, pixels,
                                                         area_ratio, length_ratio, count_ratio,
                                                         removed}, ...]}}}

    Area at a shift is the sum of the shares of the pixels covered (`shift_edges`). Length,
    count and `pixels` come from `measure.py` and from the pixels at least half covered. A ratio
    is to the unshifted value and is None when that is 0. `removed` is the number of cracks of
    the unshifted label (as `measure.py` counts them) left with no pixel at least half covered.
    """
    labels = np.asarray(labels)
    if labels.ndim != 3 or labels.shape[0] != len(names):
        raise ValueError(f"expected three label pictures, one per class, got shape {labels.shape}")
    reach = _reach(shifts)
    classes = {}
    for name, mask in zip(names, labels.astype(bool), strict=True):
        before = measure(mask)
        original, number = ndimage.label(mask, structure=_EIGHT)
        padded, windows = _fields(mask, reach)
        rows = []
        for by in shifts:
            share = mask.astype(np.float32) if by == 0 else _cut(padded, windows, by, reach)
            cut = share >= 0.5
            now = measure(cut)
            area = float(share.sum(dtype=np.float64))
            left = np.bincount(original[cut], minlength=number + 1)[1:]
            rows.append(
                {
                    "shift": by,
                    "area": area,
                    "length": float(now.length),
                    "count": int(now.count),
                    "pixels": int(cut.sum()),
                    "area_ratio": _ratio(area, before.area),
                    "length_ratio": _ratio(now.length, before.length),
                    "count_ratio": _ratio(now.count, before.count),
                    "removed": int((left == 0).sum()),
                }
            )
        classes[name] = {
            "unshifted": {
                "area": float(before.area),
                "length": float(before.length),
                "count": int(before.count),
            },
            "shifts": rows,
        }
    return {"shifts": list(shifts), "classes": classes}
