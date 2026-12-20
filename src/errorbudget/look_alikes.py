"""Look-alikes: dark features that are not labelled cracks, counted apart by one stated rule.

Gaps between touching particles, pores and grains pulled out in polishing look like thin cracks.
This module needs only images and labels: no model, no graphics card. The labels of the **stored
section are never read** (docs/analysis-plan.md, section 2: they may be read only for its error
budget, Prediction 3 and the corrected totals); `errorbudget look-alikes` refuses it.

The rule (the project's own choice; the alternative is to count unlabelled thin dark features as
one group). Take the dark features of `checks.solid_and_thin`: dark, narrower than about nine pixels
(a disk of nine pixels across does not fit in them), inside the solid, which is the bright solid
with such narrow dark places filled in ("the closed solid"). Each connected piece (eight
neighbours) is a candidate. The piece is *not* a look-alike if any of its pixels lies within `NEAR`
= 3 pixels (a disk of that radius around each labelled crack pixel of any of the three classes) of a
labelled crack. Each piece left is sorted by where it touches the edge of the solid, which is
where its pixels have a neighbour (up, down, left or right) in the dark that is wider than nine
pixels:

* in two or more separate places: **gap between particles**;
* in no place: **enclosed: pore or pulled-out grain, not told apart**;
* in one place: **dead end**.

Dark regions wider than that, inside the solid (a piece of the wide dark that does not reach the
edge of the picture) are counted as **wide enclosed dark region**, by the same 3-pixel rule.

Size bands, not a smallest size. Nothing is left out of the count: every kind is recorded, in
count and in area, in four bands of the feature's size in pixels (`BANDS`: under 5; 5 to 19; 20 to
99; 100 and more) and in total. The total is the figure; the bands are beside it, so that a reader
may set specks aside without a second run and without a size chosen after the result. The rule
has no smallest size and the project applies none.

One dark/bright split for each section. The split is made once, on the section's whole picture
(`cracks.panorama`), as `checks.depth` and `checks.evenness` make it, and each tile's own box is
cut out of it. The features are then found and sorted on the whole picture, over the labelled tiles
that do not overlap (the part of the picture they cover), so a feature that crosses the edge
between two such tiles is sorted by its whole shape, not as two. A feature that reaches a place no
such tile covers, or the edge of the picture, is sorted by the part inside it. Nothing here is
checked by a person: **sorted by a rule, not checked by a person**.
"""

import contextlib
import time
from collections.abc import Sequence
from typing import NamedTuple

import numpy as np
from scipy import ndimage

from errorbudget import checks, coarse_reading, cracks
from errorbudget.coarse_reading import REFUSED

GAP, ENCLOSED, DEAD_END, WIDE = (
    "gap_between_particles",
    "enclosed",
    "dead_end",
    "wide_enclosed",
)
KINDS = (GAP, ENCLOSED, DEAD_END, WIDE)
WORDS = {
    GAP: "gap between particles",
    ENCLOSED: "enclosed: pore or pulled-out grain, not told apart",
    DEAD_END: "dead end",
    WIDE: "wide enclosed dark region",
}
NEAR = 3
"""Pixels: a feature this close to a labelled crack (a distance of `NEAR` or less) is not one."""
RULE_WORDS = "sorted by a rule, not checked by a person"

BANDS = ("under_5", "5_to_19", "20_to_99", "100_and_more")
"""The four bands of a feature's size in pixels, fixed before any real section is counted."""
BAND_UPPER = (5, 20, 100)
"""A feature of fewer pixels than the first is in the first band, and so on; 100 or more is the
last."""
BAND_WORDS = {
    "under_5": "under 5 pixels",
    "5_to_19": "5 to 19 pixels",
    "20_to_99": "20 to 99 pixels",
    "100_and_more": "100 pixels and more",
}

_EIGHT = np.ones((3, 3), dtype=bool)
_FOUR = ndimage.generate_binary_structure(2, 1)


def _band_place(size: int | np.ndarray) -> int | np.ndarray:
    """The place in `BANDS` of a feature of `size` pixels (or, of an array of sizes, of each): the
    one way a band is found, by `band_of` and by the count (`_sort`)."""
    return np.searchsorted(BAND_UPPER, size, side="right")


def band_of(size: int) -> str:
    """The band of a feature of `size` pixels."""
    return BANDS[int(_band_place(size))]


class Found(NamedTuple):
    """What the rule found in one picture."""

    masks: dict[str, np.ndarray]
    """For each kind, the pixels of the features of that kind, as a boolean array."""
    count: dict[str, int]
    """For each kind, the number of features."""
    area_px: dict[str, int]
    """For each kind, the number of pixels of its features."""
    near_a_label: dict[str, int]
    """The features the 3-pixel rule left out: how many (`count`) and their pixels (`area_px`)."""
    bands: dict[str, dict[str, dict[str, int]]]
    """For each kind and each band of `BANDS`, `count` and `area_px`; the bands add to the total."""


class Masks(dict):
    """The pixels of each kind of look-alike of one tile, by kind name (a boolean array of the
    tile's shape each), with `bands`: for each kind and each band, the pixels of its features of
    that size (the type-change reading counts the model's marks on these too)."""

    bands: dict[str, dict[str, np.ndarray]]


class Sorted(NamedTuple):
    """The rule's result on a picture, as a map and its tallies (`_sort`)."""

    code: np.ndarray
    """0 where a pixel is not in a look-alike, else 1 + 4 * (the kind's place in `KINDS`) + the
    band's place in `BANDS`."""
    bands: dict[str, dict[str, dict[str, int]]]
    near_a_label: dict[str, int]


def _disk(radius: float) -> np.ndarray:
    span = int(np.floor(radius))
    return np.hypot(*np.mgrid[-span : span + 1, -span : span + 1]) <= radius


def _marked(labels: np.ndarray, shape: tuple[int, ...]) -> np.ndarray:
    """The pixels labelled as a crack of any class."""
    labels = np.asarray(labels, dtype=bool)
    marked = labels.any(axis=0) if labels.ndim == 3 else labels
    if marked.shape != shape:
        raise ValueError(f"the labels have the shape {labels.shape}, the image {shape}")
    return marked


def _places(touch: np.ndarray, pieces: np.ndarray, count: int) -> np.ndarray:
    """For each piece (1 to `count`), the number of separate places where it touches the edge."""
    groups, many = ndimage.label(touch, structure=_EIGHT)
    if not many:
        return np.zeros(count + 1, dtype=np.int64)
    owner = np.asarray(ndimage.maximum(pieces, groups, index=np.arange(1, many + 1)), dtype=int)
    return np.bincount(owner, minlength=count + 1)


def _at_the_edge(holes: np.ndarray, domain: np.ndarray | None) -> np.ndarray:
    """The labels of the wide dark regions that reach the edge of the picture, or, with a `domain`,
    the edge of the part of the picture it covers (where a pixel has a neighbour, diagonal ones
    included, outside it)."""
    if domain is None:
        return np.unique(np.concatenate([holes[0], holes[-1], holes[:, 0], holes[:, -1]]))
    inner = domain & ~ndimage.binary_erosion(domain, structure=_EIGHT, border_value=0)
    return np.unique(holes[inner])


def _tally(code_of: np.ndarray, size: np.ndarray, into: np.ndarray, area: np.ndarray) -> None:
    """Add the features whose code is not 0 to `into` (their number) and `area` (their pixels), one
    place for each kind and band."""
    kept = code_of[1:] > 0
    place = code_of[1:][kept] - 1
    into += np.bincount(place, minlength=into.size)
    area += np.bincount(place, weights=size[1:][kept], minlength=area.size).astype(np.int64)


def _sort(
    closed: np.ndarray,
    thin: np.ndarray,
    marked: np.ndarray,
    near: float = NEAR,
    domain: np.ndarray | None = None,
) -> Sorted:
    """The rule on a picture whose dark/bright split is given: `closed` the closed solid, `thin`
    the narrow dark places in it, `marked` the labelled crack pixels. With a `domain` (a boolean
    array of the picture's shape) only the features inside it are found; a feature that reaches
    its edge is sorted by the part inside."""
    wide = ~closed
    if domain is not None:
        thin = thin & domain
        wide_here = wide & domain
    else:
        wide_here = wide
    close_to_a_label = ndimage.binary_dilation(marked, structure=_disk(near))

    pieces, many = ndimage.label(thin, structure=_EIGHT)
    size = np.bincount(pieces.ravel(), minlength=many + 1)
    touches = thin & ndimage.binary_dilation(wide, structure=_FOUR)
    places = _places(touches, pieces, many)
    near_piece = np.zeros(many + 1, dtype=bool)
    near_piece[pieces[close_to_a_label & thin]] = True
    kind_of = np.where(
        places >= 2, KINDS.index(GAP), np.where(places == 1, KINDS.index(DEAD_END), 0)
    )
    kind_of[places == 0] = KINDS.index(ENCLOSED)
    in_piece = np.where(near_piece, 0, 1 + len(BANDS) * kind_of + _band_place(size)).astype(
        np.uint8
    )
    in_piece[0] = 0

    holes, number_of_holes = ndimage.label(wide_here, structure=_EIGHT)
    hole_size = np.bincount(holes.ravel(), minlength=number_of_holes + 1)
    enclosed = np.ones(number_of_holes + 1, dtype=bool)
    enclosed[_at_the_edge(holes, domain)] = False
    enclosed[0] = False
    near_hole = np.zeros(number_of_holes + 1, dtype=bool)
    near_hole[holes[close_to_a_label & wide_here]] = True
    in_hole = np.where(
        enclosed & ~near_hole,
        1 + len(BANDS) * KINDS.index(WIDE) + _band_place(hole_size),
        0,
    ).astype(np.uint8)

    code = in_piece[pieces]
    np.maximum(code, in_hole[holes], out=code)  # a pixel is in a piece or in a hole, not both
    number = np.zeros(len(KINDS) * len(BANDS), dtype=np.int64)
    area = np.zeros(len(KINDS) * len(BANDS), dtype=np.int64)
    _tally(in_piece, size, number, area)
    _tally(in_hole, hole_size, number, area)
    bands = {
        kind: {
            band: {
                "count": int(number[k * len(BANDS) + b]),
                "area_px": int(area[k * len(BANDS) + b]),
            }
            for b, band in enumerate(BANDS)
        }
        for k, kind in enumerate(KINDS)
    }
    skipped = near_piece[1:].sum() + (enclosed & near_hole)[1:].sum()
    skipped_area = size[near_piece].sum() + hole_size[enclosed & near_hole].sum()
    return Sorted(code, bands, {"count": int(skipped), "area_px": int(skipped_area)})


def _totals(bands: dict[str, dict[str, dict[str, int]]]) -> tuple[dict[str, int], dict[str, int]]:
    """For each kind, the count and the area over its bands."""
    count = {kind: sum(cell["count"] for cell in bands[kind].values()) for kind in KINDS}
    area = {kind: sum(cell["area_px"] for cell in bands[kind].values()) for kind in KINDS}
    return count, area


def _kind_masks(code: np.ndarray) -> dict[str, np.ndarray]:
    return {
        kind: (code > k * len(BANDS)) & (code <= (k + 1) * len(BANDS))
        for k, kind in enumerate(KINDS)
    }


def _band_masks(code: np.ndarray) -> dict[str, dict[str, np.ndarray]]:
    return {
        kind: {band: code == 1 + k * len(BANDS) + b for b, band in enumerate(BANDS)}
        for k, kind in enumerate(KINDS)
    }


def look_alikes(
    image: np.ndarray,
    labels: np.ndarray,
    near: float = NEAR,
    split: tuple[np.ndarray, np.ndarray] | None = None,
) -> Found:
    """The look-alikes of one picture and its labels, sorted by the rule of this module.

    `image` is a grey picture; `labels` the labelled cracks as a boolean array of three planes (one
    for each crack type) or of one plane, of the picture's shape. The dark/bright split is the
    picture's own (`checks.solid_and_thin`) unless `split` gives one, as the closed solid and the
    narrow dark places in it, each of the picture's shape (a section gives its own, made once on its
    whole picture, and a tile cuts its box out of it).
    """
    image = np.asarray(image)
    marked = _marked(labels, image.shape)
    closed, thin = checks.solid_and_thin(image) if split is None else split
    if np.shape(closed) != image.shape or np.shape(thin) != image.shape:
        raise ValueError(f"the split is not of the picture's shape {image.shape}")
    done = _sort(np.asarray(closed, bool), np.asarray(thin, bool), marked, near)
    count, area = _totals(done.bands)
    return Found(_kind_masks(done.code), count, area, done.near_a_label, done.bands)


# ---------------------------------------------------------------- the sections


def _refuse_stored(section: str) -> None:
    if section == REFUSED:
        raise ValueError(
            f"the {REFUSED} section is not read for look-alikes: it sets no limit, and its "
            "published labels may be read only for its error budget, Prediction 3 and the "
            "corrected totals (docs/analysis-plan.md, section 2)"
        )


class _Section(NamedTuple):
    """One section's look-alikes, found once on its whole picture."""

    sorted: Sorted
    origin: tuple[int, int]
    """Where the part of the picture that `sorted.code` covers starts (row, column)."""
    tiles: tuple[int, ...]
    """The numbers of the tiles that do not overlap, whose labels were read."""


def _spans(tile: cracks.Tile, shape: tuple[int, ...]) -> tuple[int, int, int, int]:
    rows, cols = tile.box
    r0, r1, _ = rows.indices(shape[0])
    c0, c1, _ = cols.indices(shape[1])
    return r0, r1, c0, c1


def _sort_section(section: str) -> _Section:
    """The rule on one section: the dark/bright split made once on its whole picture, and the
    features found and sorted on that picture, over the labelled tiles that do not overlap.

    The picture is cut to what those tiles cover (and one pixel more, which the rule looks at); the
    split is not remade on the cut. No tile's image is read: a tile is an exact cut of the picture
    (`checks.positions`). The labels of each tile are read once.
    """
    _refuse_stored(section)
    tiles = coarse_reading._not_overlapping(section)
    whole = cracks.panorama(section)
    closed, thin = checks.solid_and_thin(whole)  # the one split of the section
    if not tiles:
        empty = _sort(closed[:0, :0], thin[:0, :0], np.zeros((0, 0), bool))
        return _Section(empty, (0, 0), ())
    spans = [_spans(tile, whole.shape) for tile in tiles]
    top = max(min(s[0] for s in spans) - 1, 0)
    bottom = min(max(s[1] for s in spans) + 1, whole.shape[0])
    left = max(min(s[2] for s in spans) - 1, 0)
    right = min(max(s[3] for s in spans) + 1, whole.shape[1])
    domain = np.zeros((bottom - top, right - left), dtype=bool)
    marked = np.zeros_like(domain)
    for tile, (r0, r1, c0, c1) in zip(tiles, spans, strict=True):
        here = (slice(r0 - top, r1 - top), slice(c0 - left, c1 - left))
        domain[here] = True
        marked[here] |= _marked(cracks.tile_mask(tile), (r1 - r0, c1 - c0))
    cut = (slice(top, bottom), slice(left, right))
    done = _sort(closed[cut], thin[cut], marked, NEAR, domain)
    return _Section(done, (top, left), tuple(t.number for t in tiles))


_kept: tuple[object, object, str, _Section] | None = None


def _section_for_tiles(section: str) -> _Section:
    """`_sort_section`, kept for the one section last asked for, so that the type-change reading,
    which asks tile by tile, sorts a section once. It is made again if the picture or the label
    reader is not the one it was made from."""
    global _kept
    whole, reader = cracks.panorama(section), cracks.tile_mask
    if _kept is None or _kept[0] is not whole or _kept[1] is not reader or _kept[2] != section:
        _kept = None  # let go of the earlier section before the next is made
        _kept = (whole, reader, section, _sort_section(section))
    return _kept[3]


def tile_kinds(tile: cracks.Tile, image: np.ndarray) -> Masks:
    """The pixels of each kind of look-alike of one tile, cut from its section's sorting.

    `tile` is one of the section's tiles that do not overlap, and `image` its picture (only its
    shape is used). The result is the dict of kinds, with the pixels of each size band in `bands`.
    """
    _refuse_stored(tile.section)
    found = _section_for_tiles(tile.section)
    if tile.number not in found.tiles:
        raise ValueError(f"tile {tile.number} of {tile.section} is not one that does not overlap")
    r0, r1, c0, c1 = _spans(tile, cracks.panorama(tile.section).shape)
    if np.shape(image) != (r1 - r0, c1 - c0):
        raise ValueError(
            f"the image has the shape {np.shape(image)}, the tile {(r1 - r0, c1 - c0)}"
        )
    top, left = found.origin
    code = found.sorted.code[r0 - top : r1 - top, c0 - left : c1 - left]
    masks = Masks(_kind_masks(code))
    masks.bands = _band_masks(code)
    return masks


def _band_cells(cell: dict, native: float) -> dict:
    return {
        "count": cell["count"],
        "area_px": cell["area_px"],
        "area_nm2": cell["area_px"] * native**2,
    }


def read_section(section: str) -> dict:
    """The look-alikes of one section, over its labelled tiles that do not overlap.

    For each kind the number of features and their area in pixels and in square nanometres of the
    section's own pixel, in total (`kinds`) and in each of the four size bands (`bands`); and the
    features the 3-pixel rule left out. The dark/bright split is the section's own, made once on its
    whole picture. Images and labels only: no model. The stored section is refused before any tile
    is opened.
    """
    _refuse_stored(section)
    native = cracks.SECTIONS[section].nm_per_px
    found = _sort_section(section)
    count, area = _totals(found.sorted.bands)
    return {
        "nm_per_px": native,
        "tiles_used": len(found.tiles),
        "near": NEAR,
        "kinds": {
            kind: {"count": count[kind], "area_px": area[kind], "area_nm2": area[kind] * native**2}
            for kind in KINDS
        },
        "bands": {
            kind: {
                band: _band_cells(cell, native) for band, cell in found.sorted.bands[kind].items()
            }
            for kind in KINDS
        },
        "near_a_label": found.sorted.near_a_label,
    }


def run(sections: Sequence[str]) -> dict:
    """The named sections, each read (`read_section`) and the counts added over them."""
    named = list(sections)
    if not named or len(set(named)) != len(named) or not set(named) <= set(cracks.SECTIONS):
        raise ValueError(f"name each section of {list(cracks.SECTIONS)} once, not {named}")
    for section in named:
        _refuse_stored(section)
    read = {s: read_section(s) for s in cracks.SECTIONS if s in named}
    parts = list(read.values())
    return {
        "rule": RULE_WORDS,
        "sections": read,
        "over_sections": {
            "sections": list(read),
            "kinds": {
                kind: {
                    key: sum(p["kinds"][kind][key] for p in parts)
                    for key in ("count", "area_px", "area_nm2")
                }
                for kind in KINDS
            },
            "bands": {
                kind: {
                    band: {
                        key: sum(p["bands"][kind][band][key] for p in parts)
                        for key in ("count", "area_px", "area_nm2")
                    }
                    for band in BANDS
                }
                for kind in KINDS
            },
            "near_a_label": {
                key: sum(p["near_a_label"][key] for p in parts) for key in ("count", "area_px")
            },
        },
    }


def table(found: dict) -> str:
    """The counts and areas of each kind, for each section and over the sections named.

    Each kind is given as a total, with its four size bands beneath it. The total is the figure;
    no band is set aside.
    """
    lines = [
        f"Look-alikes: dark features that are not labelled cracks, {RULE_WORDS}.",
        f"A feature within {NEAR} pixels of a labelled crack is not one. Images and labels only.",
        "Each kind is the total, with the four size bands of a feature (in pixels) beneath it; "
        "the bands add to the total, and none is left out.",
    ]
    where = {"all named": found["over_sections"]} | found["sections"]
    for label, entry in where.items():
        lines.append(f"\n{label}")
        for kind in KINDS:
            cell = entry["kinds"][kind]
            lines.append(
                f"  {WORDS[kind]:<52} {cell['count']:>8} features {cell['area_px']:>10} pixels "
                f"{cell['area_nm2']:>16.0f} nm2"
            )
            for band in BANDS:
                part = entry["bands"][kind][band]
                lines.append(
                    f"    {BAND_WORDS[band]:<50} {part['count']:>8} features "
                    f"{part['area_px']:>10} pixels {part['area_nm2']:>16.0f} nm2"
                )
        left = entry["near_a_label"]
        lines.append(
            f"  {'left out: within ' + str(NEAR) + ' pixels of a labelled crack':<52} "
            f"{left['count']:>8} features {left['area_px']:>10} pixels"
        )
    return "\n".join(lines)


# ---------------------------------------------------------------- the layout


def layout(section: str) -> dict:
    """What `read_section` would read, as counts only: the tiles that do not overlap, and how many
    of their images and of their labels load (are read without an error, with the shape of a tile
    and of three label planes). No count of any feature, area or value is computed."""
    _refuse_stored(section)
    tiles = coarse_reading._not_overlapping(section)
    shape = (cracks.TILE, cracks.TILE)
    images = labels = 0
    for tile in tiles:
        with contextlib.suppress(
            Exception
        ):  # whatever stops a file from loading, it is not counted
            images += np.asarray(cracks.tile_image(tile)).shape == shape
        with contextlib.suppress(Exception):
            labels += np.asarray(cracks.tile_mask(tile)).shape == (len(cracks.CLASSES), *shape)
    return {"section": section, "tiles": len(tiles), "images_load": images, "labels_load": labels}


def layout_lines(found: dict) -> list[str]:
    """The layout as text: counts, and nothing else."""
    n = found["tiles"]
    return [
        f"{found['section']}: {n} tile{'' if n == 1 else 's'} that do{'es' if n == 1 else ''} not "
        "overlap",
        f"images that load: {found['images_load']} of {n}",
        f"labels that load: {found['labels_load']} of {n}",
    ]


def whole_picture(section: str) -> dict:
    """Does the section's whole picture load, and how long does its one dark/bright split take?

    The split is made once, as `read_section` makes it, and nothing of it is kept or reported but
    the seconds it took: no feature is found and no label is read.
    """
    _refuse_stored(section)
    whole = cracks.panorama(section)
    start = time.perf_counter()
    checks.solid_and_thin(whole)
    return {
        "section": section,
        "rows": int(whole.shape[0]),
        "columns": int(whole.shape[1]),
        "split_seconds": time.perf_counter() - start,
    }


def whole_picture_lines(found: dict) -> list[str]:
    """The whole picture's size, as text; the seconds of the split are not in it (`split_words`)."""
    return [f"the whole picture loads: {found['rows']} rows by {found['columns']} columns"]


def split_words(found: dict) -> str:
    return (
        f"the one dark/bright split of the whole picture took {found['split_seconds']:.1f} seconds"
    )
