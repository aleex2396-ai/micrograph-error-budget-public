"""Move the edges of a label by a fraction of a pixel, and measure what changes.

Labels of narrow cracks are about four pixels wide, so where the edge of a label is drawn
matters: half a pixel too far out on each side adds a quarter to the area of such a crack. The
edge line says how much the area, the length and the count of each crack type move when every
label edge is moved by half a pixel and by one pixel, outwards and inwards.

Method. A label is a picture of whole pixels, so an edge can only be moved by less than a pixel
by working on the outline of the label instead of on its pixels. One rule is applied in every
place, whatever the width of the crack there:

1. The outline is the half level of the label with linear interpolation between pixel centres
   (marching squares). It keeps a line one pixel wide at one pixel, a row or column edge where
   the pixels end, and a staircase edge as a zigzag.
2. The outline is smoothed along its length with a filter that does not shrink round shapes
   (a Gaussian of `SIGMA` pixels, applied as 2G - G*G), which takes the zigzag of a slope out.
3. The signed distance of points to the outline is taken exactly, to the line and not to the
   pixels, at `SAMPLES` (16) points spread evenly in every pixel, positive inside.
4. A point is covered once the edge has moved out far enough to reach it, or while the edge
   is still further in than that: its distance is at least minus the shift. The share of a
   pixel is the fraction of its points covered, between 0 and 1.

Area at a shift is the sum of the shares, so half a pixel is a real half pixel and not a
rounding. Length and count are measured, with `measure.py` unchanged, on the pixels at least
half covered, the same rule `implant.Drawn.mask` uses for the ideal label. The length is measured
the way `edge_line(..., length=...)` names (`measure.LENGTHS`, by default the earlier one), for
the label's own pixels, the re-drawn label and every shifted picture alike. Only pixels near an
outline are worked on, so a picture with a few hundred small cracks is quick.

Which ratio answers which question. Every shifted picture is the label re-drawn (traced,
smoothed and cut at half coverage) and then moved, while the unshifted value is measured on the
label's own pixels. So `edge_line` also measures the label re-drawn with a shift of exactly 0,
and gives each shifted picture two ratios:

- the ratio to the re-drawn label (`area_ratio_to_redrawn`, `length_ratio_to_redrawn`,
  `count_ratio_to_redrawn`) answers "what does the measurement do when the edge is moved": the
  move alone. Use this one for the effect of an edge that is drawn too far out or too far in.
- the ratio to the unshifted label (`area_ratio`, `length_ratio`, `count_ratio`, the names and
  meaning of the earlier results files) holds the move and the re-drawing together. Its length
  and count cannot be read as the effect of moving an edge: a jagged outline is smoother once
  re-drawn, and the length of a smoother shape is shorter, so the length is below 1 even for an
  edge moved out.
- `redrawing` (redrawn over unshifted, for area, length and count) answers "what does the
  re-drawing alone do to this label"; it is the bias that the first ratio leaves out and the
  second one contains.

On a straight strip four pixels wide and at least 100 pixels long the re-drawing leaves the
area and the length as they were within 0.2%. A strip 4 pixels wide and 120 pixels long with
one-pixel teeth on both sides, which the re-drawing smooths, loses about 1% to 5% of its length to
it (depending on how the teeth sit); the move alone leaves that length within 3%, and the ratio
to the unshifted label is below 1 at a shift of +0.5. What the re-drawing does to the labels of a
real section is a separate, recorded measurement.

How exact it is. The errors are measured by `tests/test_edges.py` on shapes drawn from exact
geometry (16 x 16 points in every pixel, cut at half coverage), against two references: the
width the label itself has (its area plus or minus the shift on both sides: the error of the
shift alone) and the width that was drawn (which adds what cutting the drawing into pixels
lost, up to 12% of a 4 px width at the worst angle, before any shift). Worst error of the area
after a shift over the four shifts, strips at 0, 10, 20, 30 and 45 degrees, at 3 sub-pixel
positions (strips) and 4 (discs):

    width     shift alone     against the drawn width
    2 px      7%              56%
    3 px      4%              17%
    4 px      2%              23%
    6 px      1%              10%

and discs: radius 3 px, 9.5% and 25%; radius 5, 2.6% and 10%; radius 10, 1% and 2.5%; radius
20, 0.3% and 1%. The error of a disc is always on the low side. A strip two pixels wide or less is
removed by a shift of -1, which is the measurement and not an error. Parts of a crack thinner
than the shift are removed by a shift in, and are kept and widened by a shift out.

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
from errorbudget.measure import DEFAULT_LENGTH, LENGTHS, measure

SAMPLES = 16
SIGMA = 1.0
STEP = 0.05
MARGIN = 4
"""Pixels of the picture's border repeated beyond reach, so the outline's smoothing meets no end."""
SHIFTS = (-1, -0.5, 0.5, 1)
_EIGHT = np.ones((3, 3), dtype=bool)
_ALPHA = np.array([0.7548776662466927, 0.5698402909980532])
OFFSETS = (np.arange(1, SAMPLES + 1)[:, None] * _ALPHA) % 1.0 - 0.5
"""Where the sample points lie in a pixel, from a sequence that never lines up with a slope."""


def _smoothed(loop: np.ndarray) -> np.ndarray:
    """Points `STEP` apart along a closed outline, smoothed without shrinking round shapes."""
    points = loop[:-1]
    closed = np.vstack([points, points[:1]])
    along = np.r_[0, np.cumsum(np.hypot(*np.diff(closed, axis=0).T))]
    n = max(int(np.ceil(along[-1] / STEP)), 8)
    where = np.arange(n) * along[-1] / n
    line = np.c_[np.interp(where, along, closed[:, 0]), np.interp(where, along, closed[:, 1])]
    # A small outline is smoothed less, so that a dot or a short end is not smoothed away.
    sigma = min(SIGMA, along[-1] / (8 * np.pi)) * n / along[-1]

    def blur(a):
        return ndimage.gaussian_filter1d(a, sigma, axis=0, mode="wrap")

    once = blur(line)
    return 2 * once - blur(once)


def _outline(block: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Points on the smoothed outline of a picture, and the unit direction of the line there."""
    lines = [
        _smoothed(line) - 1 for line in find_contours(np.pad(block, 1), 0.5, fully_connected="high")
    ]
    points = np.concatenate(lines)
    along = np.concatenate([np.roll(line, -1, axis=0) - np.roll(line, 1, axis=0) for line in lines])
    return points, along / np.maximum(np.hypot(*along.T), 1e-12)[:, None]


def _window(block: np.ndarray, reach: int):
    """The base share of every pixel of a block, and the signed distance at the sample points of
    those within `reach` pixels of an edge. The outline has high values on its right, so the
    inside lies where the cross product of the line direction and the offset is negative."""
    block = block.astype(np.float32)
    base = (block >= 0.5).astype(np.float32)
    if not base.any():
        return base, np.empty((0, 2), int), np.empty((0, SAMPLES), np.float32)
    points, along = _outline(block)
    binary = base.astype(bool)
    ring = ndimage.binary_dilation(binary, structure=_EIGHT) ^ ndimage.binary_erosion(
        binary, structure=_EIGHT, border_value=1
    )
    near = np.argwhere(ndimage.binary_dilation(ring, structure=_EIGHT, iterations=reach))
    at = (near[:, None, :] + OFFSETS[None]).reshape(-1, 2)
    distance, nearest = cKDTree(points).query(at)
    offset = at - points[nearest]
    cross = along[nearest, 0] * offset[:, 1] - along[nearest, 1] * offset[:, 0]
    signed = np.where(cross < 0, distance, -distance).astype(np.float32)
    return base, near, signed.reshape(-1, SAMPLES)


def _fields(mask: np.ndarray, reach: int) -> tuple[np.ndarray, list]:
    """Everything needed to cut a label at any shift up to `reach` pixels, worked out once.

    Only the neighbourhoods of the labels are worked on, one window for each group of labels
    that lie within reach of each other.
    """
    padded = np.pad(mask, reach + 1 + MARGIN, mode="edge")
    near = ndimage.binary_dilation(padded > 0, structure=_EIGHT, iterations=reach + 1)
    labelled, _ = ndimage.label(near, structure=_EIGHT)
    windows = []
    for index, box in enumerate(ndimage.find_objects(labelled), start=1):
        windows.append((box, labelled[box] == index, *_window(padded[box], reach)))
    return padded, windows


def _cut(padded: np.ndarray, windows: list, by: float, reach: int) -> np.ndarray:
    """The share of every pixel covered when the edges have moved `by` pixels."""
    out = np.zeros(padded.shape, dtype=np.float32)
    for box, mine, base, near, signed in windows:
        share = base.copy()
        share[near[:, 0], near[:, 1]] = (signed >= -by).mean(1)
        window = out[box]
        window[mine] = share[mine]
    edge = reach + 1 + MARGIN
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
    `by` is positive for edges further out and negative for edges further in, in pixels. The
    result is float32 between 0 and 1. A shift of zero returns the input as it is, as float32.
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


def shifted_shares(mask: np.ndarray, shifts) -> dict[float, np.ndarray]:
    """The share of each pixel covered at each of several shifts, from one `_fields` call.

    `mask` is one boolean class picture and `shifts` the shifts asked, in pixels (positive for
    edges further out). The result maps each shift to the picture of covered shares, float32 between
    0 and 1, **and a shift of 0 is the label re-drawn** (`_cut(padded, windows, 0, reach)`, exactly
    what `edge_line` calls `redrawn`), not the label as it is: `shift_edges(mask, 0)` returns the
    label unchanged, and so must not be used as the base of a shifted picture. At every other shift
    the picture is what `shift_edges(mask, by)` gives.
    """
    mask = np.asarray(mask)
    if mask.ndim != 2:
        raise ValueError(f"a label picture is two-dimensional, got shape {mask.shape}")
    asked = list(shifts)
    reach = _reach(asked)
    padded, windows = _fields(mask.astype(bool), reach)
    return {by: _cut(padded, windows, by, reach) for by in asked}


def _ratio(found: float, before: float) -> float | None:
    return None if before == 0 else float(found / before)


def _read(share: np.ndarray, length: str = DEFAULT_LENGTH) -> dict:
    """Area, length, count and pixels of a picture of shares, as `edge_line` reports them. The
    length is measured the way `length` names (`measure.LENGTHS`)."""
    cut = share >= 0.5
    now = measure(cut, length=length)
    return {
        "area": float(share.sum(dtype=np.float64)),
        "length": float(now.length),
        "count": int(now.count),
        "pixels": int(cut.sum()),
    }


def edge_line(
    labels: np.ndarray,
    shifts=SHIFTS,
    names: tuple[str, ...] = CLASSES,
    length: str = DEFAULT_LENGTH,
) -> dict:
    """Area, length and count of every class at every shift, and each against two references.

    `labels` is a stack of boolean class pictures, one per name, in the order of `names` (by
    default `cracks.CLASSES`). Every class is shifted on its own. The result is plain numbers
    and lists, ready for `record.recorded`:

        {"shifts": [...], "classes": {name: {"unshifted": {area, length, count},
                                             "redrawn": {area, length, count, pixels},
                                             "redrawing": {area, length, count},
                                             "shifts": [{shift, area, length, count, pixels,
                                                         area_ratio, length_ratio, count_ratio,
                                                         area_ratio_to_redrawn,
                                                         length_ratio_to_redrawn,
                                                         count_ratio_to_redrawn,
                                                         removed}, ...]}}}

    Area at a shift is the sum of the shares of the pixels covered (`shift_edges`). Length,
    count and `pixels` come from `measure.py` and from the pixels at least half covered.

    `length` names how every length of the line is measured, one of `measure.LENGTHS`; anything
    else is refused. It is the length of the label's own pixels (`unshifted`), of the label
    re-drawn at zero shift (`redrawn`) and of every shifted picture alike, so that a ratio of two
    lengths compares like with like. With the default every figure is what the line gave before
    it took a name; area, count, `pixels` and `removed` do not depend on it.

    Which ratio answers which question. `unshifted` is the label's own pixels. `redrawn` is the
    same label traced, smoothed and cut at half coverage, as every shifted picture is, with a
    shift of exactly 0. A shifted picture is therefore the label re-drawn and moved, and:

    - `area_ratio`, `length_ratio` and `count_ratio` are to the unshifted label. They hold the
      effect of moving the edge and the effect of the re-drawing together. The names and the
      meaning are those of the earlier results files.
    - `area_ratio_to_redrawn`, `length_ratio_to_redrawn` and `count_ratio_to_redrawn` are to the
      re-drawn label: the effect of moving the edge alone. This is the ratio that answers
      "what does the measurement do when the edge is moved".
    - `redrawing` is redrawn over unshifted for area, length and count: what the re-drawing
      alone does to a label, with no shift at all.

    A ratio is None when what it is over is 0. `removed` is the number of cracks of the
    unshifted label (as `measure.py` counts them) left with no pixel at least half covered. A
    shift of exactly 0 in `shifts` is the unshifted label itself, not the re-drawn one, so its
    ratios to the re-drawn label are the inverse of `redrawing`.
    """
    if length not in LENGTHS:
        raise ValueError(f"length must be one of {LENGTHS}, not {length!r}")
    labels = np.asarray(labels)
    if labels.ndim != 3 or labels.shape[0] != len(names):
        raise ValueError(f"expected three label pictures, one per class, got shape {labels.shape}")
    reach = _reach(shifts)
    classes = {}
    for name, mask in zip(names, labels.astype(bool), strict=True):
        before = measure(mask, length=length)
        original, number = ndimage.label(mask, structure=_EIGHT)
        padded, windows = _fields(mask, reach)
        redrawn = _read(_cut(padded, windows, 0, reach), length)
        rows = []
        for by in shifts:
            share = mask.astype(np.float32) if by == 0 else _cut(padded, windows, by, reach)
            found = _read(share, length)
            left = np.bincount(original[share >= 0.5], minlength=number + 1)[1:]
            rows.append(
                {
                    "shift": by,
                    **found,
                    "area_ratio": _ratio(found["area"], before.area),
                    "length_ratio": _ratio(found["length"], before.length),
                    "count_ratio": _ratio(found["count"], before.count),
                    "area_ratio_to_redrawn": _ratio(found["area"], redrawn["area"]),
                    "length_ratio_to_redrawn": _ratio(found["length"], redrawn["length"]),
                    "count_ratio_to_redrawn": _ratio(found["count"], redrawn["count"]),
                    "removed": int((left == 0).sum()),
                }
            )
        classes[name] = {
            "unshifted": {
                "area": float(before.area),
                "length": float(before.length),
                "count": int(before.count),
            },
            "redrawn": redrawn,
            "redrawing": {
                "area": _ratio(redrawn["area"], before.area),
                "length": _ratio(redrawn["length"], before.length),
                "count": _ratio(redrawn["count"], before.count),
            },
            "shifts": rows,
        }
    return {"shifts": list(shifts), "classes": classes}
