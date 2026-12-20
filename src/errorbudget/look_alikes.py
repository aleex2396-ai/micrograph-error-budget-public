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

What the rule does not do. It has no smallest size: a sliver one pixel wide at the corner of a
wide dark region, or in a notch of a particle's edge, is counted, as a dead end. A feature cut by
the edge of the picture (a tile) is sorted by the part inside it. Nothing here is checked by a
person: **sorted by a rule, not checked by a person**.
"""

import contextlib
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

_EIGHT = np.ones((3, 3), dtype=bool)
_FOUR = ndimage.generate_binary_structure(2, 1)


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


def look_alikes(image: np.ndarray, labels: np.ndarray, near: float = NEAR) -> Found:
    """The look-alikes of one picture and its labels, sorted by the rule of this module.

    `image` is a grey picture; `labels` the labelled cracks as a boolean array of three planes (one
    for each crack type) or of one plane, of the picture's shape.
    """
    image = np.asarray(image)
    marked = _marked(labels, image.shape)
    closed, thin = checks.solid_and_thin(image)
    wide = ~closed
    close_to_a_label = ndimage.binary_dilation(marked, structure=_disk(near))

    pieces, many = ndimage.label(thin, structure=_EIGHT)
    size = np.bincount(pieces.ravel(), minlength=many + 1)
    touches = thin & ndimage.binary_dilation(wide, structure=_FOUR)
    places = _places(touches, pieces, many)
    near_piece = np.zeros(many + 1, dtype=bool)
    if many:
        found = ndimage.maximum(close_to_a_label, pieces, index=np.arange(1, many + 1))
        near_piece[1:] = np.asarray(found, dtype=bool)
    kind_of = np.full(many + 1, -1, dtype=np.int64)  # an index into KINDS, or -1: not a look-alike
    for number in range(1, many + 1):
        if near_piece[number]:
            continue
        kind_of[number] = (
            KINDS.index(GAP)
            if places[number] >= 2
            else KINDS.index(DEAD_END)
            if places[number] == 1
            else KINDS.index(ENCLOSED)
        )

    holes, number_of_holes = ndimage.label(wide, structure=_EIGHT)
    edge = np.unique(np.concatenate([holes[0], holes[-1], holes[:, 0], holes[:, -1]]))
    hole_size = np.bincount(holes.ravel(), minlength=number_of_holes + 1)
    enclosed = np.ones(number_of_holes + 1, dtype=bool)
    enclosed[edge] = False
    enclosed[0] = False
    near_hole = np.zeros(number_of_holes + 1, dtype=bool)
    if number_of_holes:
        got = ndimage.maximum(close_to_a_label, holes, index=np.arange(1, number_of_holes + 1))
        near_hole[1:] = np.asarray(got, dtype=bool)
    wide_kind = np.full(number_of_holes + 1, -1, dtype=np.int64)
    wide_kind[enclosed & ~near_hole] = KINDS.index(WIDE)

    masks = {kind: np.zeros(image.shape, dtype=bool) for kind in KINDS}
    count = dict.fromkeys(KINDS, 0)
    area = dict.fromkeys(KINDS, 0)
    for k, kind in enumerate(KINDS):
        for owner, of_piece in ((kind_of, pieces), (wide_kind, holes)):
            here = owner == k
            masks[kind] |= here[of_piece]
        count[kind] = int((kind_of == k).sum() + (wide_kind == k).sum())
        area[kind] = int(masks[kind].sum())
    skipped = near_piece[1:].sum() + (enclosed & near_hole)[1:].sum()
    skipped_area = size[near_piece].sum() + hole_size[enclosed & near_hole].sum()
    return Found(masks, count, area, {"count": int(skipped), "area_px": int(skipped_area)})


# ---------------------------------------------------------------- the sections


def _refuse_stored(section: str) -> None:
    if section == REFUSED:
        raise ValueError(
            f"the {REFUSED} section is not read for look-alikes: it sets no limit, and its "
            "published labels may be read only for its error budget, Prediction 3 and the "
            "corrected totals (docs/analysis-plan.md, section 2)"
        )


def tile_kinds(tile: cracks.Tile, image: np.ndarray) -> dict[str, np.ndarray]:
    """The pixels of each kind of look-alike of one tile, from its image and its own labels."""
    _refuse_stored(tile.section)
    return look_alikes(image, cracks.tile_mask(tile)).masks


def read_section(section: str) -> dict:
    """The look-alikes of one section, over its labelled tiles that do not overlap.

    For each kind the number of features and their area in pixels and in square nanometres of the
    section's own pixel; and the features the 3-pixel rule left out. Images and labels only: no
    model. The stored section is refused before any tile is opened.
    """
    _refuse_stored(section)
    native = cracks.SECTIONS[section].nm_per_px
    tiles = coarse_reading._not_overlapping(section)
    count = dict.fromkeys(KINDS, 0)
    area = dict.fromkeys(KINDS, 0)
    left_out = {"count": 0, "area_px": 0}
    for tile in tiles:
        found = look_alikes(cracks.tile_image(tile), cracks.tile_mask(tile))
        for kind in KINDS:
            count[kind] += found.count[kind]
            area[kind] += found.area_px[kind]
        for key in left_out:
            left_out[key] += found.near_a_label[key]
    return {
        "nm_per_px": native,
        "tiles_used": len(tiles),
        "near": NEAR,
        "kinds": {
            kind: {"count": count[kind], "area_px": area[kind], "area_nm2": area[kind] * native**2}
            for kind in KINDS
        },
        "near_a_label": left_out,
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
            "near_a_label": {
                key: sum(p["near_a_label"][key] for p in parts) for key in ("count", "area_px")
            },
        },
    }


def table(found: dict) -> str:
    """The counts and areas of each kind, for each section and over the sections named."""
    lines = [
        f"Look-alikes: dark features that are not labelled cracks, {RULE_WORDS}.",
        f"A feature within {NEAR} pixels of a labelled crack is not one. Images and labels only.",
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
