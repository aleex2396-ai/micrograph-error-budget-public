"""How much the length of the published labels changes with the way the skeleton is made.

Every crack length reported before 20 Dec 2026 was measured with the thinning named
"2026-12-18", which is still what `measure.measure` does unless told otherwise; "2026-12-20" is the
alternative (see `measure.LENGTHS` and the module text of `measure`). This module measures the same
labels both ways, on the tiles of a section that do not overlap, and says how far apart the two
readings are.
It reads labels only: no image, no model.

A crack is a connected set of marked pixels (eight neighbours), as `measure` counts them. Each is
thinned alone, in a box of its own with background all round, so its length is what `measure`
would give if it were the only mark in the tile; the lengths of a tile's cracks add up to
`measure`'s length for the whole tile (tests/test_length_check.py).
"""

import numpy as np
from scipy import ndimage

from errorbudget import cracks
from errorbudget.measure import LENGTHS, skeleton, skeleton_length

OLD, NEW = LENGTHS
DIFFERENT = 0.10
"""Two lengths of one crack differ when they are more than this share of the old one apart."""
WORST_TILES = 5
"""How many tiles are listed per class: those whose old and new lengths are furthest apart."""
NAMES = (*cracks.CLASSES, "any")
_EIGHT = np.ones((3, 3), dtype=bool)


def crack_lengths(mask: np.ndarray, length: str) -> np.ndarray:
    """The length of each crack of a mask, in pixels, in the order of `ndimage.label`."""
    labelled, count = ndimage.label(mask.astype(bool), structure=_EIGHT)
    found = np.zeros(count)
    for number, box in enumerate(ndimage.find_objects(labelled)):
        alone = np.pad(labelled[box] == number + 1, 1)
        found[number] = skeleton_length(skeleton(alone, length))
    return found


def differ(old: np.ndarray, new: np.ndarray) -> np.ndarray:
    """Which cracks have two lengths that are more than `DIFFERENT` of the old one apart."""
    return np.abs(new - old) > DIFFERENT * old


def _share(part: float, whole: float) -> float | None:
    return float(part / whole) if whole > 0 else None


def _summary(old: np.ndarray, new: np.ndarray, nm: float) -> dict:
    """Totals of one set of cracks (a class, or one tile's part of it), lengths in nanometres."""
    far = differ(old, new)
    total_old, total_new = float(old.sum()) * nm, float(new.sum()) * nm
    return {
        "cracks": int(len(old)),
        "length_nm": {OLD: total_old, NEW: total_new},
        "ratio": _share(total_new, total_old),
        "cracks_that_differ": int(far.sum()),
        "their_share_of_length": {
            OLD: _share(float(old[far].sum()) * nm, total_old),
            NEW: _share(float(new[far].sum()) * nm, total_new),
        },
    }


def compare(section: str) -> dict:
    """The labels of a section's separate tiles measured both ways, per crack class and "any".

    Per class: the number of cracks, the total length by each name (nanometres: pixels times the
    section's pixel size), their ratio (new over old; None when the old total is zero), the number
    of cracks whose two lengths differ by more than `DIFFERENT` of the old one, and the share of
    the class's old and of its new total length that those cracks carry. Then the same for each of
    the `WORST_TILES` tiles whose old and new totals of the class are furthest apart in
    nanometres (the tile with the lower number first among equals).
    """
    native = cracks.SECTIONS[section].nm_per_px
    tiles = [t for t in cracks.tiles(section) if t.row % 2 == 0 and t.col % 2 == 0]
    old: dict[str, list[np.ndarray]] = {name: [] for name in NAMES}
    new: dict[str, list[np.ndarray]] = {name: [] for name in NAMES}
    for tile in tiles:
        masks = cracks.tile_mask(tile)
        for name, plane in zip(NAMES, [*masks, masks.any(axis=0)], strict=True):
            old[name].append(crack_lengths(plane, OLD))
            new[name].append(crack_lengths(plane, NEW))
    classes = {}
    for name in NAMES:
        everything = _summary(np.concatenate(old[name]), np.concatenate(new[name]), native)
        apart = [
            abs(float(n.sum()) - float(o.sum())) for o, n in zip(old[name], new[name], strict=True)
        ]
        worst = sorted(range(len(tiles)), key=lambda i: (-apart[i], tiles[i].number))
        everything["tiles_that_differ_most"] = [
            {"tile": tiles[i].number} | _summary(old[name][i], new[name][i], native)
            for i in worst[:WORST_TILES]
            if apart[i] > 0
        ]
        classes[name] = everything
    return {
        "section": section,
        "nm_per_px": native,
        "tiles_used": len(tiles),
        "lengths": list(LENGTHS),
        "different_if_more_than": DIFFERENT,
        "classes": classes,
    }


def table(found: dict) -> str:
    """One section's result as a short table, one line per crack class."""
    lines = [
        f"{found['section']}: {found['tiles_used']} tiles that do not overlap; lengths in "
        f"micrometres, a crack differs when its two lengths are more than "
        f"{found['different_if_more_than']:.0%} of the old one apart",
        f"{'class':<10} {'cracks':>7} {'old':>10} {'new':>10} {'new/old':>8} "
        f"{'differ':>7} {'old share':>10} {'new share':>10}",
    ]

    def percent(value: float | None) -> str:
        return "n/a" if value is None else f"{value:.1%}"

    for name, entry in found["classes"].items():
        ratio = entry["ratio"]
        lines.append(
            f"{name:<10} {entry['cracks']:>7} "
            f"{entry['length_nm'][OLD] / 1000:>10.1f} {entry['length_nm'][NEW] / 1000:>10.1f} "
            f"{'n/a' if ratio is None else f'{ratio:.3f}':>8} {entry['cracks_that_differ']:>7} "
            f"{percent(entry['their_share_of_length'][OLD]):>10} "
            f"{percent(entry['their_share_of_length'][NEW]):>10}"
        )
    return "\n".join(lines)
