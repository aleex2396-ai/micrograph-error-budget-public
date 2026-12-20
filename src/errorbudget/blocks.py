"""A section's labels as one picture, measured in separate blocks.

The labelled tiles of a section overlap by half, so they are not independent samples of it. To
ask how much a crack count, length or area depends on which part of the section was imaged, the
labels are put together as one picture in the section's own pixel grid (`label_picture`, or
`marks_picture` for what a reader marks), and that picture is measured in blocks that do not
overlap (`layout`, `measure_blocks`), whose spread is `spread`.

Where a pixel lies under more than one tile, the tile that comes first in the list given wins,
as `checks.depth` has always done. A pixel no tile covers is "not labelled", which is not "no
crack": it is held in its own picture and no block share, count, length or area is taken from it
as if it were crack-free.

A crack (an eight-neighbour part of a class plane, as `measure` counts) that crosses a block edge
is counted once, in the block that holds the larger part of its pixels; with equal parts, in the
left block (the smaller column), then the upper. Areas are exact pixel counts of the block. A
length is the sum of the direction-weighted steps of the centre line `measure` would draw on the
whole picture (so it does not depend on where the blocks are cut), and a step between two pixels
belongs to the block that holds its upper end (its left end if it runs along a row): the lengths
of blocks that tile the picture add up to the length of the whole, up to rounding of the sum.
A crack with no pixel in any block is in no block.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np
from scipy import ndimage

from errorbudget import cracks
from errorbudget.cracks import CLASSES, TILE, Tile
from errorbudget.measure import (
    DEFAULT_LENGTH,
    DIAGONAL_STEP,
    LENGTHS,
    STRAIGHT_STEP,
    skeleton,
)

_EIGHT = np.ones((3, 3), dtype=bool)


@dataclass(frozen=True)
class Block:
    """Rows `top` to `bottom` and columns `left` to `right` (the last of each is not in it), and,
    where a layout made it, the share of its pixels that are labelled."""

    top: int
    bottom: int
    left: int
    right: int
    share: float | None = None

    @property
    def box(self) -> tuple[slice, slice]:
        return slice(self.top, self.bottom), slice(self.left, self.right)


@dataclass(frozen=True)
class Layout:
    """The blocks kept, the blocks laid but dropped for too small a labelled share, the columns
    (`left` to `right`) between the first and last labelled column in the rows asked for, and the
    number of columns beyond the last whole block."""

    blocks: tuple[Block, ...]
    dropped: tuple[Block, ...]
    left: int
    right: int
    leftover: int


@dataclass(frozen=True)
class LabelPicture:
    """`classes` (3, rows, columns) in the order of `cracks.CLASSES`, `labelled` (rows, columns),
    the number of pixels under more than one tile, and of those, the number where a later tile
    gave a label (in any class) that differs from the first tile's."""

    classes: np.ndarray
    labelled: np.ndarray
    covered_more_than_once: int
    labels_differ: int


@dataclass(frozen=True)
class Spread:
    """Over the blocks. `sd` is the standard deviation with n - 1, `sd_over_root_n` that over the
    root of n, `share_of_mean` the latter over the mean. Where a figure cannot be given it is None
    and `why` says so."""

    blocks: int
    mean: float | None
    sd: float | None
    sd_over_root_n: float | None
    share_of_mean: float | None
    why: str | None


# ------------------------------------------------------------------ the picture


def _checked(masks, what: str) -> np.ndarray:
    found = np.asarray(masks)
    if found.shape != (len(CLASSES), TILE, TILE):
        raise ValueError(f"{what} gave shape {found.shape}, not {(len(CLASSES), TILE, TILE)}")
    if found.dtype != bool:
        raise ValueError(f"{what} gave a {found.dtype} array, not a boolean one")
    return found


def _mosaic(
    tiles: Sequence[Tile], masks: Callable[[Tile], np.ndarray], shape: tuple[int, int] | None
) -> LabelPicture:
    tiles = list(tiles)
    if len({t.section for t in tiles}) > 1:
        raise ValueError("the tiles are of more than one section")
    extent = (
        (max(t.box[0].stop for t in tiles), max(t.box[1].stop for t in tiles)) if tiles else (0, 0)
    )
    if shape is None:
        shape = extent
    elif extent[0] > shape[0] or extent[1] > shape[1]:
        raise ValueError(f"a tile reaches row {extent[0]}, column {extent[1]}, beyond {shape}")
    classes = np.zeros((len(CLASSES), *shape), dtype=bool)
    labelled = np.zeros(shape, dtype=bool)
    again = np.zeros(shape, dtype=bool)
    differ = np.zeros(shape, dtype=bool)
    for tile in tiles:
        found = _checked(masks(tile), f"the masks of tile {tile.number}")
        box, place = tile.box, (slice(None), *tile.box)
        before = labelled[box]
        again[box] |= before
        differ[box] |= before & (found != classes[place]).any(0)
        classes[place] |= found & ~before
        labelled[box] = True
    return LabelPicture(classes, labelled, int(again.sum()), int(differ.sum()))


def label_picture(
    tiles: Sequence[Tile],
    mask_of: Callable[[Tile], np.ndarray] | None = None,
    shape: tuple[int, int] | None = None,
) -> LabelPicture:
    """One boolean picture per class of the labels of `tiles`, put where `Tile.box` puts them, and
    a picture of which pixels are labelled at all.

    `mask_of` gives a tile's labels, a boolean array (3, 1024, 1024) in the order of `CLASSES`
    (default `cracks.tile_mask`, the corrected labels; use `functools.partial` for the first hand
    ones). `shape` is the size of the picture, the section's panorama for a real section; without
    it the picture reaches as far as the farthest tile. All tiles must be of one section. Where
    tiles overlap, the label of the first in `tiles` is used.
    """
    return _mosaic(tiles, mask_of or cracks.tile_mask, shape)


def marks_picture(
    tiles: Sequence[Tile],
    reader: Callable[[np.ndarray], np.ndarray],
    image_of: Callable[[Tile], np.ndarray] | None = None,
    shape: tuple[int, int] | None = None,
) -> LabelPicture:
    """The same picture from what `reader` marks on each tile's image: a function from an image
    to a boolean array (3, 1024, 1024) as in `coarse_reading`. `image_of` gives a tile's image
    (default `cracks.tile_image`). The rule where tiles overlap is that of `label_picture`."""
    image_of = image_of or cracks.tile_image
    return _mosaic(tiles, lambda tile: reader(image_of(tile)), shape)


# ------------------------------------------------------------------ the blocks


def layout(labelled: np.ndarray, width: int, top: int, bottom: int, min_share: float) -> Layout:
    """Blocks `width` pixels wide between rows `top` and `bottom`, side by side from the left edge
    of the labelled area, which is the first column with a labelled pixel between those rows. As
    many whole blocks are laid as fit before the last such column; the columns beyond are the
    `leftover`. A block is kept only if at least `min_share` of its pixels are labelled, and each
    block carries its share. Only the labelled picture is looked at. No argument has a default."""
    labelled = np.asarray(labelled)
    if labelled.ndim != 2:
        raise ValueError(f"labelled must be one plane (rows, columns), not shape {labelled.shape}")
    rows = labelled.shape[0]
    if width < 1:
        raise ValueError(f"width must be at least 1, not {width}")
    if not 0 <= top < bottom <= rows:
        raise ValueError(f"rows {top} to {bottom} do not lie in a picture of {rows} rows")
    if not 0 <= min_share <= 1:
        raise ValueError(f"the share must be between 0 and 1, not {min_share}")
    band = labelled[top:bottom].astype(bool)
    columns = np.flatnonzero(band.any(0))
    if not len(columns):
        return Layout((), (), 0, 0, 0)
    left, right = int(columns[0]), int(columns[-1]) + 1
    whole = (right - left) // width
    kept, dropped = [], []
    for k in range(whole):
        a = left + k * width
        share = float(band[:, a : a + width].sum() / (band.shape[0] * width))
        (kept if share >= min_share else dropped).append(Block(top, bottom, a, a + width, share))
    return Layout(tuple(kept), tuple(dropped), left, right, right - left - whole * width)


def _check_blocks(blocks: Sequence[Block], shape: tuple[int, int]) -> None:
    for b in blocks:
        if not (0 <= b.top < b.bottom <= shape[0] and 0 <= b.left < b.right <= shape[1]):
            raise ValueError(f"block {b} lies outside a picture of shape {shape}")
    for i, a in enumerate(blocks):
        for b in blocks[i + 1 :]:
            if a.top < b.bottom and b.top < a.bottom and a.left < b.right and b.left < a.right:
                raise ValueError(f"blocks {a} and {b} overlap")


def _block_length(skel: np.ndarray, block: Block) -> float:
    """Length of the steps of a skeleton that belong to `block`: those whose upper end (left end,
    along a row) is in it, weighted as `measure.skeleton_length` weights them."""
    h, w = block.bottom - block.top, block.right - block.left
    oc = 1 if block.left > 0 else 0  # one column to the left, for steps rising to the right
    s = skel[block.top : block.bottom + 1, block.left - oc : block.right + 1]
    inside = slice(oc, oc + w)
    horizontal = s[:, :-1] & s[:, 1:]
    vertical = s[:-1] & s[1:]
    falling = s[:-1, :-1] & s[1:, 1:] & ~s[:-1, 1:] & ~s[1:, :-1]
    rising = s[:-1, 1:] & s[1:, :-1] & ~s[:-1, :-1] & ~s[1:, 1:]
    straight = int(horizontal[:h, inside].sum() + vertical[:h, inside].sum())
    diagonal = int(falling[:h, inside].sum() + rising[:h, max(oc - 1, 0) : oc + w - 1].sum())
    return STRAIGHT_STEP * straight + DIAGONAL_STEP * diagonal


def measure_blocks(
    picture: "np.ndarray | LabelPicture",
    blocks: Sequence[Block],
    nm_per_px: float,
    length: str = DEFAULT_LENGTH,
) -> dict:
    """Count, length and area of every class in every block, in nanometres.

    `picture` is a `LabelPicture` or its class planes, a boolean array (3, rows, columns). The
    blocks must lie in it and must not overlap. `length` names how the centre line is made, as in
    `measure.measure` (same default), and is recorded in the result. Returns
    `{"length", "nm_per_px", "blocks": [...]}` with one entry per block in the order given: its
    `top`, `bottom`, `left`, `right`, `share`, and `classes`, each class's `count`, `length_nm`
    and `area_nm2`. How a crack on a block edge is counted: see the text of this module.
    """
    if length not in LENGTHS:
        raise ValueError(f"length must be one of {LENGTHS}, not {length!r}")
    planes = picture.classes if isinstance(picture, LabelPicture) else np.asarray(picture)
    if planes.ndim != 3 or planes.shape[0] != len(CLASSES):
        raise ValueError(f"expected one plane per class, got shape {planes.shape}")
    blocks = list(blocks)
    _check_blocks(blocks, planes.shape[1:])
    found = [
        {
            "top": b.top,
            "bottom": b.bottom,
            "left": b.left,
            "right": b.right,
            "share": b.share,
            "classes": {},
        }
        for b in blocks
    ]
    # Left before right, then upper before lower: the first of equal parts wins an argmax.
    order = sorted(range(len(blocks)), key=lambda i: (blocks[i].left, blocks[i].top))
    for index, name in enumerate(CLASSES):
        plane = planes[index].astype(bool)
        counts = np.zeros(len(blocks), dtype=int)
        skel = None
        if blocks and plane.any():
            labelled, total = ndimage.label(plane, structure=_EIGHT)
            parts = np.array(
                [np.bincount(labelled[blocks[i].box].ravel(), minlength=total + 1) for i in order]
            )[:, 1:]
            winner = parts.argmax(0)
            counts_in_order = np.bincount(winner[parts.max(0) > 0], minlength=len(blocks))
            counts[order] = counts_in_order
            skel = skeleton(plane, length)
        for i, block in enumerate(blocks):
            here = plane[block.box]
            long = _block_length(skel, block) if skel is not None and here.any() else 0.0
            found[i]["classes"][name] = {
                "count": int(counts[i]),
                "length_nm": long * nm_per_px,
                "area_nm2": float(here.sum()) * nm_per_px**2,
            }
    return {"length": length, "nm_per_px": nm_per_px, "blocks": found}


def column(result: dict, name: str, quantity: str) -> list[float]:
    """One quantity ("count", "length_nm" or "area_nm2") of one class over the blocks of a
    `measure_blocks` result, in the order of its blocks: the input of `spread`."""
    return [b["classes"][name][quantity] for b in result["blocks"]]


def spread(values: Sequence[float]) -> Spread:
    """How much one measure of one class varies from block to block: the number of blocks, the
    mean, the standard deviation between blocks (n - 1), and that over the root of n, also as a
    share of the mean. Fewer than two blocks give no spread; a mean of zero gives no share. A value
    that is not finite is refused."""
    x = np.asarray(values, dtype=float)
    if not np.isfinite(x).all():
        raise ValueError("values must be finite")
    n = len(x)
    if n < 2:
        return Spread(n, float(x.mean()) if n else None, None, None, None, "fewer than two blocks")
    mean = float(x.mean())
    sd = float(x.std(ddof=1))
    root = sd / float(np.sqrt(n))
    if mean == 0:
        return Spread(n, mean, sd, root, None, "the mean is zero, so no share of it")
    return Spread(n, mean, sd, root, root / mean, None)
