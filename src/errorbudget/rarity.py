"""Draw cracks into a section at a set share of its area, and keep the truth, crop by crop.

Prediction 1 asks how often a corrected range holds the true crack total, on a population where
the truth is known for every crop. This module builds that population and scores nothing.

The frame is the 256 px crops (as `crops.frame` lays them) that lie wholly inside one of the
section's separate labelled tiles, the tiles that do not overlap. Into those tiles cracks are
drawn with the functions of `place.py`, `implant.py` and `appearance.py`, until the area drawn
reaches the asked share of the frame's area or there is no room. A crack is drawn only where the
existing rules allow (clear of labels and dark spots) and clear of every crack already drawn, and
only where all of it lies inside the crops of the frame, so the crops hold all of what is drawn.

For every crop the table keeps:

* the truth: the area of the drawn cracks inside it, cut exactly at its edges, and the length of
  their centre lines inside it, in all and for each kind;
* the reading: the area a model marks in it before the drawing, after it, and the difference.

Each tile is drawn once and read twice, by a reader given as an argument: a function from an image
to a boolean array of shape (3, rows, columns), as in `coarse_reading`. Tests give stand-ins. This
module does not import PyTorch; only `run`, when it is given no reader, loads the held-out model
through `coarse_reading.load_reader`, the one way a trained model is loaded.

Lengths and areas are in pixels (the pixel size is written into the result of `run`). A pixel
(r, c) has its centre at (r, c) and so spans r - 0.5 to r + 0.5, as in `implant.paint`.
"""

from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field, replace
from typing import NamedTuple

import numpy as np
from scipy import ndimage

from errorbudget import cracks, crops
from errorbudget.appearance import traces
from errorbudget.cracks import Tile
from errorbudget.crops import Crop
from errorbudget.implant import Drawn, implant
from errorbudget.place import CLEAR, Place, match_look, new_crack, real_widths
from errorbudget.place import place as place_tile

SIZE = 256
"""Side of a crop, in pixels."""
TRIES = 100
"""How many starting points `new_crack` tries for one sampled crack."""
GIVE_UP = 40
"""A tile has no room left after this many sampled cracks in a row that could not be placed."""
APART = 2.0
"""Least distance in pixels between the edges of a drawn crack and a label, a dark spot or another
drawn crack. The centre line is kept CLEAR from them; a crack is at most 12 px wide."""

Reader = Callable[[np.ndarray], np.ndarray]
"""A model's reading: an image in, a boolean array (3, rows, columns) out, as `cracks.CLASSES`."""
Painter = Callable[[np.ndarray, Drawn, np.random.Generator, np.ndarray], np.ndarray]
"""Paint one drawn crack into an image: (image, drawn, rng, grey levels in use) to a new image."""


class Pattern(NamedTuple):
    """What to draw: a kind, a centre-line length and the widths along it (a real crack's)."""

    kind: str
    length: float
    widths: np.ndarray


@dataclass(frozen=True)
class Crack:
    """One crack that was drawn."""

    kind: str
    drawn: Drawn


@dataclass(frozen=True)
class Field:
    """One separate labelled tile, with the crops of the frame that lie in it.

    `place()` loads the tile, its labels and the room around them; it is called once, when the
    tile is drawn, so that only one tile is in memory at a time.
    """

    tile: Tile
    crops: tuple[Crop, ...]
    place: Callable[[], Place]

    @property
    def origin(self) -> tuple[int, int]:
        return self.tile.row * cracks.STRIDE, self.tile.col * cracks.STRIDE


@dataclass(frozen=True)
class Inputs:
    """Everything a section supplies: its tiles, the cracks to sample and the way to paint."""

    section: str
    fields: Sequence[Field]
    patterns: Sequence[Pattern]
    painter: Painter
    about: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Made:
    """The cracks drawn in one tile, and how it went."""

    cracks: list[Crack]
    area: float
    ran_out: bool
    tried: dict[str, int]
    placed: dict[str, int]
    clear: dict[str, float | None]
    """Smallest distance in pixels from a drawn crack's edge to a label or dark spot, and to
    another drawn crack (None if the tile holds fewer than two). The second is measured only up
    to CLEAR + 2 px from an earlier crack, and is given as that if every pair is farther apart."""


# ---- truth ------------------------------------------------------------------------------------


def length_in_box(points: np.ndarray, row: int, col: int, size: int) -> float:
    """Length of the polyline `points` (row, column) inside the square of pixels from (row, col).

    The square spans row - 0.5 to row + size - 0.5, and likewise for columns. Every segment is cut
    exactly at the edges. A segment that runs along an edge, at a fixed row or column, belongs to
    the square that starts at that edge and not to the one that ends there, so a centre line lying
    exactly on the edge between two crops is counted once.
    """
    low = np.array([row, col], float) - 0.5
    high = low + size
    start, end = points[:-1], points[1:]
    step = end - start
    first, last = np.zeros(len(step)), np.ones(len(step))
    for axis in (0, 1):
        d = step[:, axis]
        moving = d != 0
        with np.errstate(divide="ignore", invalid="ignore"):
            a = (low[axis] - start[:, axis]) / d
            b = (high[axis] - start[:, axis]) / d
        near, far = np.where(moving, np.minimum(a, b), 0.0), np.where(moving, np.maximum(a, b), 1.0)
        out = ~moving & ((start[:, axis] < low[axis]) | (start[:, axis] >= high[axis]))
        first, last = np.maximum(first, near), np.minimum(last, far)
        last = np.where(out, -1.0, last)
    return float((np.maximum(last - first, 0) * np.hypot(*step.T)).sum())


def crop_truth(made: Sequence[Crack], row: int, col: int, size: int) -> dict:
    """The drawn area and length inside one crop (`row`, `col` in the tile's own pixels).

    The area is the sum of the drawn share of every pixel of the crop. The crop's edges lie on
    pixel edges, so this is the drawn area cut exactly there.
    """
    area = dict.fromkeys(cracks.CLASSES, 0.0)
    length = dict.fromkeys(cracks.CLASSES, 0.0)
    for crack in made:
        area[crack.kind] += float(
            crack.drawn.cover[row : row + size, col : col + size].sum(dtype=float)
        )
        for line in crack.drawn.lines:
            length[crack.kind] += length_in_box(line.points, row, col, size)
    return {
        "area_px": sum(area.values()),
        "length_px": sum(length.values()),
        "area_px_by_kind": area,
        "length_px_by_kind": length,
    }


# ---- drawing ----------------------------------------------------------------------------------


def draw_in_tile(
    where: Place,
    patterns: Sequence[Pattern],
    target: float,
    inside: np.ndarray,
    rng: np.random.Generator,
    tries: int = TRIES,
    give_up: int = GIVE_UP,
) -> Made:
    """Draw cracks into one tile until their area reaches `target` pixels or there is no room.

    Each sampled pattern is placed by `place.new_crack`, which keeps its centre line CLEAR from
    every label and dark spot. After a crack is placed, the room around it is taken away, so no
    later crack comes near it. A crack is kept only if all of it lies where `inside` is true, its
    edges are APART from labels, dark spots and earlier cracks, and it has area. Placing fails
    `give_up` times in a row when there is no room left.
    """
    room = where.room.copy()
    here = replace(where, room=room)
    apart = np.full(room.shape, np.inf)
    pad = int(CLEAR) + 2
    made: list[Crack] = []
    tried = dict.fromkeys(cracks.CLASSES, 0)
    placed = dict.fromkeys(cracks.CLASSES, 0)
    area, failed = 0.0, 0
    to_label = np.inf
    between = np.inf
    while area < target and failed < give_up:
        kind, length, widths = patterns[int(rng.integers(len(patterns)))]
        tried[kind] += 1
        drawn = new_crack(kind, length, widths, here, rng, tries=tries)
        support = None if drawn is None else drawn.cover > 0
        if (
            drawn is None
            or drawn.area <= 0
            or (support & ~inside).any()
            or where.room[support].min() < APART
            or apart[support].min() < APART
        ):
            failed += 1
            continue
        failed = 0
        placed[kind] += 1
        to_label = min(to_label, float(where.room[support].min()))
        between = min(between, float(apart[support].min()), float(pad))
        rows, columns = np.nonzero(support.any(1))[0], np.nonzero(support.any(0))[0]
        box = (
            slice(max(rows[0] - pad, 0), rows[-1] + pad + 1),
            slice(max(columns[0] - pad, 0), columns[-1] + pad + 1),
        )
        near = ndimage.distance_transform_edt(~support[box])
        room[box] = np.minimum(room[box], near)
        apart[box] = np.minimum(apart[box], near)
        made.append(Crack(kind, drawn))
        area += drawn.area
    clear = {
        "to_label_or_dark": None if not made else to_label,
        "between_cracks": None if len(made) < 2 else between,
    }
    return Made(made, area, area < target, tried, placed, clear)


def _inside(tile_field: Field) -> np.ndarray:
    """A mask of the pixels of the tile that lie in a crop of the frame."""
    y, x = tile_field.origin
    mask = np.zeros((cracks.TILE, cracks.TILE), bool)
    for c in tile_field.crops:
        mask[c.row - y : c.row - y + c.size, c.col - x : c.col - x + c.size] = True
    return mask


def _marked(reader: Reader, image: np.ndarray) -> np.ndarray:
    marked = np.asarray(reader(image))
    if marked.shape != (len(cracks.CLASSES), *image.shape):
        raise ValueError(
            f"the reader gave an array of shape {marked.shape}, not {(3, *image.shape)}"
        )
    return marked.astype(bool).any(0)


def _count(mask: np.ndarray, row: int, col: int, size: int) -> int:
    return int(mask[row : row + size, col : col + size].sum())


def draw_map(inputs: Inputs, share: float, seed: int, reader: Reader) -> dict:
    """Draw cracks to `share` of the frame's area and give the table, crop by crop.

    `share` is a fraction (0.01 is 1%). The tiles are taken in an order set by the seed. Each tile
    is asked for its part of what is still missing, in proportion to its share of the frame still
    to be drawn, so that a tile that overshoots or falls short is made good by the tiles after it.
    A tile is drawn once and read twice: before, and after the cracks are painted in. A tile that
    got no crack is read once, since nothing in it changed.
    """
    if not 0 < share <= 1:
        raise ValueError(f"the share must be above 0 and at most 1 (a fraction), not {share}")
    rng = np.random.default_rng(seed)
    fields = list(inputs.fields)
    frame_area = float(sum(c.size**2 for f in fields for c in f.crops))
    asked = share * frame_area
    order = [int(i) for i in rng.permutation(len(fields))]
    still = frame_area
    drawn_area = 0.0
    rows: dict[Crop, dict] = {}
    cracks_out: list[dict] = []
    tiles_out: list[dict] = []
    tried = dict.fromkeys(cracks.CLASSES, 0)
    placed = dict.fromkeys(cracks.CLASSES, 0)
    clears: list[tuple[float | None, float | None]] = []
    largest = 0.0
    for i in order:
        f = fields[i]
        area_here = float(sum(c.size**2 for c in f.crops))
        target = max(asked - drawn_area, 0.0) * area_here / still
        still -= area_here
        where = f.place()
        made = (
            draw_in_tile(where, inputs.patterns, target, _inside(f), rng)
            if target > 0
            else Made([], 0.0, False, {}, {}, {})
        )
        before = _marked(reader, where.image)
        image = where.image
        if made.cracks:
            levels = np.unique(where.image)
            paint = np.random.default_rng([seed, f.tile.number])
            for crack in made.cracks:
                image = inputs.painter(image, crack.drawn, paint, levels)
            after = _marked(reader, image)
        else:
            after = before
        y, x = f.origin
        for c in f.crops:
            r, k = c.row - y, c.col - x
            before_px, after_px = _count(before, r, k, c.size), _count(after, r, k, c.size)
            rows[c] = {
                **asdict(c),
                "tile": f.tile.number,
                **{f"truth_{key}": v for key, v in crop_truth(made.cracks, r, k, c.size).items()},
                "marked_before_px": before_px,
                "marked_after_px": after_px,
                "marked_difference_px": after_px - before_px,
            }
        for crack in made.cracks:
            widths = np.concatenate([line.widths for line in crack.drawn.lines])
            largest = max(largest, crack.drawn.area)
            cracks_out.append(
                {
                    "tile": f.tile.number,
                    "kind": crack.kind,
                    "length_px": float(crack.drawn.length),
                    "area_px": float(crack.drawn.area),
                    "mean_width_px": float(widths.mean()),
                }
            )
        for kind in cracks.CLASSES:
            tried[kind] += made.tried.get(kind, 0)
            placed[kind] += made.placed.get(kind, 0)
        if made.cracks:
            clears.append((made.clear["to_label_or_dark"], made.clear["between_cracks"]))
        drawn_area += made.area
        tiles_out.append(
            {
                "tile": f.tile.number,
                "target_px": target,
                "drawn_px": made.area,
                "cracks": len(made.cracks),
                "ran_out_of_room": made.ran_out,
            }
        )
    table = [rows[c] for f in fields for c in f.crops]
    by_kind = {
        kind: {
            "cracks": sum(c["kind"] == kind for c in cracks_out),
            "area_px": sum(c["area_px"] for c in cracks_out if c["kind"] == kind),
            "length_px": sum(c["length_px"] for c in cracks_out if c["kind"] == kind),
        }
        for kind in cracks.CLASSES
    }
    total_area = sum(c["area_px"] for c in cracks_out)
    reached = total_area / frame_area if frame_area else 0.0
    short = total_area < asked
    between = [b for _, b in clears if b is not None]
    to_label = [t for t, _ in clears if t is not None]
    return {
        "section": inputs.section,
        "seed": seed,
        "share_asked": share,
        "share_reached": reached,
        "shortfall": short,
        "shortfall_note": (
            f"asked {share:.4g} of the frame's area, reached {reached:.4g}: "
            f"the tiles drawn last stopped after {GIVE_UP} cracks in a row could not be placed; "
            "tiles already drawn are not revisited"
            if short
            else None
        ),
        "crop_size": SIZE,
        "frame": {"tiles": len(fields), "crops": len(table), "area_px": frame_area},
        "drawn": {
            "cracks": len(cracks_out),
            "area_px": total_area,
            "area_in_crops_px": sum(r["truth_area_px"] for r in table),
            "length_px": sum(c["length_px"] for c in cracks_out),
            "length_in_crops_px": sum(r["truth_length_px"] for r in table),
            "by_kind": by_kind,
            "largest_crack_area_px": largest,
            "smallest_clear_px": {
                "to_label_or_dark": min(to_label, default=None),
                "between_cracks": min(between, default=None),
            },
        },
        "attempts": {k: {"tried": tried[k], "placed": placed[k]} for k in cracks.CLASSES},
        "tiles": sorted(tiles_out, key=lambda t: t["tile"]),
        "cracks": cracks_out,
        "crops": table,
    }


# ---- one section ------------------------------------------------------------------------------


KEPT_ASIDE = "stored"


def refuse_kept_aside(section: str) -> None:
    """Refuse the stored section: it is kept aside, with no way round this."""
    if section == KEPT_ASIDE:
        raise ValueError(
            f"the {KEPT_ASIDE} section is kept aside: drawing into it is not done until the "
            "project's owner has said so"
        )


def fields_of(section: str, size: int = SIZE) -> list[Field]:
    """The section's separate labelled tiles that hold crops of the frame, in frame order."""
    refuse_kept_aside(section)
    tiles = {(t.row // 2, t.col // 2): t for t in cracks.tiles(section) if not (t.row | t.col) % 2}
    held: dict[Tile, list[Crop]] = {}
    for c in crops.frame(section, size):
        last = (c.row + size - 1, c.col + size - 1)
        key = (c.row // cracks.TILE, c.col // cracks.TILE)
        if key != (last[0] // cracks.TILE, last[1] // cracks.TILE) or key not in tiles:
            continue
        held.setdefault(tiles[key], []).append(c)
    return [Field(t, tuple(c), lambda t=t: place_tile(t)) for t, c in held.items()]


def painter_for(look) -> Painter:
    """Paint a drawn crack with the section's fitted look (`implant.implant`)."""
    return lambda image, drawn, rng, levels: implant(image, drawn, look, rng, levels=levels)


def real_inputs(section: str) -> Inputs:
    """The section's tiles, the real cracks to sample, and its look, fitted as `detect` fits it.

    Kinds and widths are those of the real cracks the detection test uses: the labelled crack runs
    of at least 26 points whose width is known at 60% of them; each is one sample, with its length
    along the centre line and the gap widths along it.
    """
    refuse_kept_aside(section)
    found, look = traces(section)
    look = match_look(found, look)
    patterns = []
    for t in found:
        gap = look.width(t.dark)
        if np.isfinite(gap).mean() >= 0.6 and len(t.points) >= 26:
            length = float(np.hypot(*np.diff(t.points, axis=0).T).sum())
            patterns.append(Pattern(t.kind, length, real_widths(replace(t, gap=gap))))
    return Inputs(
        section,
        fields_of(section),
        patterns,
        painter_for(look),
        {"look": asdict(look), "real_cracks_to_sample": len(patterns)},
    )


def name_of(section: str, share: float, seed: int) -> str:
    return f"draw-map-{section}-{format(share, 'g')}-seed{seed}"


def run(
    section: str,
    share: float,
    seed: int,
    results=None,
    reader: Reader | None = None,
    inputs: Inputs | None = None,
) -> dict:
    """Draw to `share`, read before and after, and write the results file `draw-map-<section>-...`.

    Without a `reader` the section's held-out model is loaded the one existing way. Without
    `inputs` they are made from the section's published labels and images.
    """
    from errorbudget import coarse_reading
    from errorbudget.record import recorded

    refuse_kept_aside(section)
    if not 0 < share <= 1:
        raise ValueError(f"the share must be above 0 and at most 1 (a fraction), not {share}")

    def work() -> dict:
        about: dict = {"reader": "supplied by the caller"}
        read = reader
        if read is None:
            file = coarse_reading.model_file(section)
            about = {"model": {"file": file.name, "sha256": crops._file_hash(file)}}
            read = coarse_reading.load_reader(section, file)
        made = inputs if inputs is not None else real_inputs(section)
        result = draw_map(made, share, seed, read)
        result["pixel_nm"] = cracks.SECTIONS[section].nm_per_px
        return {**result, **about, **made.about}

    argv = ["errorbudget", "draw-map", section, "--share", str(share), "--seed", str(seed)]
    return recorded(name_of(section, share, seed), argv, work, results)


def summary(found: dict) -> str:
    """Two lines for the screen: the share asked and reached, and what was drawn."""
    drawn = found["drawn"]
    kinds = ", ".join(f"{k}: {v['cracks']}" for k, v in drawn["by_kind"].items())
    lines = [
        f"share of the frame's area: asked {found['share_asked']:.4g}, "
        f"reached {found['share_reached']:.4g}",
        f"{drawn['cracks']} cracks in {found['frame']['crops']} crops of "
        f"{found['frame']['tiles']} tiles ({kinds})",
    ]
    if found["shortfall"]:
        lines.insert(1, f"shortfall: {found['shortfall_note']}")
    return "\n".join(lines)
