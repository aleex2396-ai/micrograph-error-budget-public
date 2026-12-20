"""Checks of the crack data, each returning plain numbers that docs/data.md quotes.

Run with `errorbudget check`. Nothing here needs a model.
"""

import json
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import ndimage
from skimage.filters import threshold_otsu

from errorbudget import blocks, cracks, paths
from errorbudget.cli import file_name
from errorbudget.cracks import CLASSES, COLUMNS, SECTIONS, STRIDE, TILE, Tile
from errorbudget.measure import DEFAULT_LENGTH, distance_width

PAPER_TILES = {"initial": 162, "cycled": 160, "stored": 81}
PAPER_SIZES = {"initial": (7015, 17137), "cycled": (6595, 17088), "stored": (6848, 17017)}
_CSV_CLASSES = ("intragranular", "intergranular early", "intergranular late")


def dice(a: np.ndarray, b: np.ndarray) -> float:
    total = int(a.sum()) + int(b.sum())
    return 2 * int((a & b).sum()) / total if total else float("nan")


def _ratio(part: np.ndarray, whole: np.ndarray) -> np.ndarray:
    """Element by element, with no number where a class has no pixels."""
    return np.divide(part, whole, out=np.full(len(part), np.nan), where=whole > 0)


def counts() -> dict:
    """Are the tiles and panoramas as many and as large as the paper says?"""
    found = {s: len(cracks.tiles(s)) for s in SECTIONS}
    return {
        "corrected": found,
        "first_hand_labels": len(cracks.tiles("cycled", "manual")),
        "as_paper": found == PAPER_TILES,
        "panorama_sizes": {s: list(cracks.panorama(s).shape) for s in SECTIONS},
        "panorama_sizes_as_paper": all(
            cracks.panorama(s).shape == PAPER_SIZES[s] for s in SECTIONS
        ),
    }


def positions() -> dict:
    """Is every tile an exact cut of its panorama at the place its number implies?"""
    result = {}
    for section in SECTIONS:
        whole = cracks.panorama(section)
        exact = [np.array_equal(cracks.tile_image(t), whole[t.box]) for t in cracks.tiles(section)]
        result[section] = {"tiles": len(exact), "exact": int(sum(exact))}
    return result


def coverage() -> dict:
    """Which part of each section carries labels, and was it picked or filled in order?"""
    result = {}
    for section, about in SECTIONS.items():
        numbers = [t.number for t in cracks.tiles(section)]
        seen = np.zeros(cracks.panorama(section).shape, dtype=np.uint8)
        for tile in cracks.tiles(section):
            seen[tile.box] += 1
        # Columns beyond the 32nd stop short of the right edge of the panorama.
        shares = {
            side: float((seen[top:bottom] > 0).mean())
            for side, (top, bottom) in zip(("top", "bottom"), about.coatings, strict=True)
        }
        times = np.bincount(seen[seen > 0], minlength=5)[1:5]
        result[section] = {
            "unbroken_from_first": numbers == list(range(len(numbers))),
            "full_rows": len(numbers) // COLUMNS,
            "tiles_in_last_row": len(numbers) % COLUMNS,
            "lowest_labelled_row_px": max(t.row for t in cracks.tiles(section)) * STRIDE + TILE,
            "coating_share": shares,
            "pixels_seen_1_2_3_4_times": (times / times.sum()).round(4).tolist(),
            "separate_tiles": len(_separate(cracks.tiles(section))),
        }
    return result


def _separate(tiles: list[Tile]) -> list[Tile]:
    """Every second tile in both directions, so that no two share a pixel."""
    return [t for t in tiles if t.row % 2 == 0 and t.col % 2 == 0]


def seeds() -> dict:
    """The 79 tiles with both a first hand label and a corrected one."""
    hand, fixed = np.zeros(3, int), np.zeros(3, int)
    both = np.zeros(3, int)
    same_image = different_mask = 0
    tiles = cracks.tiles("cycled", "manual")
    for tile in tiles:
        same_image += np.array_equal(cracks.tile_image(tile, "manual"), cracks.tile_image(tile))
        first, last = cracks.tile_mask(tile, "manual"), cracks.tile_mask(tile)
        different_mask += not np.array_equal(first, last)
        hand += first.sum((1, 2))
        fixed += last.sum((1, 2))
        both += (first & last).sum((1, 2))
    agree = 2 * both / (hand + fixed)
    return {
        "tiles": len(tiles),
        "same_image": int(same_image),
        "different_mask": int(different_mask),
        "hand_pixels": dict(zip(CLASSES, hand.tolist(), strict=True)),
        "corrected_pixels": dict(zip(CLASSES, fixed.tolist(), strict=True)),
        "corrected_over_hand": dict(zip(CLASSES, (fixed / hand).round(3).tolist(), strict=True)),
        "dice": dict(zip(CLASSES, agree.round(3).tolist(), strict=True)),
        "dice_mean": round(float(agree.mean()), 3),
    }


def channels(length: str = DEFAULT_LENGTH) -> dict:
    """Do the three mask pages hold the classes in the stated order?

    The published score table names its classes and gives labelled pixels per tile, so the
    pages are matched to it. Widths are a second sign: open cracks should be the widest.
    The widths are read at the skeleton that `length` names (`measure.LENGTHS`), recorded as
    `skeleton`.
    """
    table = scores()
    table = table[table["first_version"] == 0]
    totals = {}
    widths: dict[str, list[np.ndarray]] = {name: [] for name in CLASSES}
    for section in SECTIONS:
        for tile in cracks.tiles(section):
            mask = cracks.tile_mask(tile)
            totals[f"{tile.stem}.png"] = mask.sum((1, 2))
            if tile in _separate(cracks.tiles(section)):
                for name, page in zip(CLASSES, mask, strict=True):
                    widths[name].append(distance_width(page, length))
    pages = np.array([totals[name] for name in table["image"]])
    published = table[[f"{c}_labelled" for c in _CSV_CLASSES]].to_numpy()
    match = [[int((pages[:, i] == published[:, j]).sum()) for j in range(3)] for i in range(3)]
    return {
        "skeleton": length,
        "tiles_whose_page_total_equals_the_published_class_total": match,
        "median_label_width_px": {
            name: float(np.median(np.concatenate(w))) for name, w in widths.items()
        },
    }


def scores() -> pd.DataFrame:
    """The published per-tile scores, with the repeated seed tiles marked."""
    table = pd.read_csv(cracks.root() / "validation_results" / "validation_metrics.csv")
    table = table[table["image"].astype(str).str.endswith(".png")].reset_index(drop=True)
    labelled = {f"{c}_labelled": table[f"{c}_TP"] + table[f"{c}_FN"] for c in _CSV_CLASSES}
    first = table["image"].duplicated(keep="last").astype(int)
    return pd.concat([table, pd.DataFrame(labelled | {"first_version": first})], axis=1)


def repeats() -> dict:
    """The seed tiles appear twice in the published table; which label does each copy use?"""
    table = scores()
    result = {"rows": len(table), "different_images": int(table["image"].nunique())}
    for flag, labels in ((1, "manual"), (0, "assisted")):
        part = table[table["first_version"] == flag].set_index("image")
        equal = 0
        tiles = cracks.tiles("cycled", "manual")
        for tile in tiles:
            row = part.loc[f"{tile.stem}.png", [f"{c}_labelled" for c in _CSV_CLASSES]]
            equal += np.array_equal(
                cracks.tile_mask(tile, labels).sum((1, 2)), row.to_numpy().astype(int)
            )
        name = "earlier_copy_is_hand_label" if flag else "later_copy_is_corrected_label"
        result[name] = int(equal)
    return result


def double_labels(tolerance: int = 3) -> dict:
    """Neighbouring tiles share half their pixels. Do they carry the same label there?

    The first hand labels were drawn tile by tile, so each overlap is one area labelled twice by
    hand. The corrected labels repeat too, but each pair starts from the same model's drawing.

    `dice` is pixel agreement, `found_nearby` the share of labelled crack pixels with a crack
    pixel of the other label within `tolerance` pixels, `scatter` the spread of one label's crack
    area over one overlap of 512 by 1,024 pixels, as a share of the mean area, and `total_ratio`
    the total crack area of the left or upper tiles over that of their neighbours.
    """
    disk = np.hypot(*np.mgrid[-tolerance : tolerance + 1, -tolerance : tolerance + 1]) <= tolerance
    result = {}
    for labels, section in [("manual", "cycled")] + [("assisted", s) for s in SECTIONS]:
        overlap, near, areas, identical = np.zeros(4), np.zeros(2), [], 0
        for a, b in _twice_labelled(section, labels):
            identical += np.array_equal(a, b)
            a, b = np.concatenate([a, a.any(0)[None]]), np.concatenate([b, b.any(0)[None]])
            overlap += (a & b).sum((1, 2))
            areas.append([a.sum((1, 2)), b.sum((1, 2))])
            near += [
                (a[3] & ndimage.binary_dilation(b[3], disk)).sum(),
                (b[3] & ndimage.binary_dilation(a[3], disk)).sum(),
            ]
        area = np.array(areas, float)  # overlap, which label, class
        names = (*CLASSES, "any_crack")
        first, second = area[:, 0].sum(0), area[:, 1].sum(0)
        spread = np.sqrt(np.mean((area[:, 0] - area[:, 1]) ** 2, 0) / 2)
        agree = _ratio(2 * overlap, first + second)
        scatter = _ratio(spread, area.mean((0, 1)))
        ratio = _ratio(first, second)
        key = f"{section}_corrected" if labels == "assisted" else "cycled_first_hand_labels"
        result[key] = {
            "overlaps": len(area),
            "identical": identical,
            "dice": dict(zip(names, agree.round(3).tolist(), strict=True)),
            "found_nearby": round(float(near.sum() / (first + second)[3]), 3),
            "scatter": dict(zip(names, scatter.round(2).tolist(), strict=True)),
            "total_ratio": dict(zip(names, ratio.round(3).tolist(), strict=True)),
        }
    return result


REPEAT_SECTION = "cycled"
REPEAT_LABELS = "manual"


def repeat_pairs() -> Iterator[tuple[np.ndarray, np.ndarray]]:
    """The places labelled twice that the error budget's line "labelling, the dataset's own
    repeat" is measured on: the cycled section's first hand labels, 123 overlaps. No other
    section and no other labels are read for that line."""
    return _twice_labelled(REPEAT_SECTION, REPEAT_LABELS)


def _twice_labelled(section: str, labels: str) -> Iterator[tuple[np.ndarray, np.ndarray]]:
    tiles = {t.number: t for t in cracks.tiles(section, labels)}
    # One row of masks at a time is enough: partners are to the right or one row below.
    kept: dict[int, np.ndarray] = {}

    def mask(number: int) -> np.ndarray:
        if number not in kept:
            kept[number] = cracks.tile_mask(tiles[number], labels)
        return kept[number]

    for n in sorted(tiles):
        if n + 1 in tiles and (n + 1) % COLUMNS:
            yield mask(n)[:, :, STRIDE:], mask(n + 1)[:, :, :STRIDE]
        if n + COLUMNS in tiles:
            yield mask(n)[:, STRIDE:], mask(n + COLUMNS)[:, :STRIDE]
        kept.pop(n - 1, None)


def depth() -> dict:
    """Does cracking change with depth? The stored section is labelled only near its surface.

    Share of solid pixels labelled as crack in the part of the top coating that is labelled in every
    section, and below it. Every pixel counts once, from the first tile that covers it.
    """
    result = {}
    shared = max(t.row for t in cracks.tiles("stored") if t.col == COLUMNS - 1) * STRIDE + TILE
    for section, about in SECTIONS.items():
        whole = cracks.panorama(section)
        picture = blocks.label_picture(cracks.tiles(section), shape=whole.shape)
        label, seen = picture.classes, picture.labelled
        solid, _ = solid_and_thin(whole)
        top, bottom = about.coatings[0]
        result[section] = {}
        for name, rows in (("outer", slice(top, shared)), ("inner", slice(shared, bottom))):
            here = seen[rows]
            if here.mean() < 0.9:
                continue
            body = (solid[rows] & here).sum()
            result[section][name] = {
                c: round(float((label[i][rows] & here).sum() / body), 5)
                for i, c in enumerate(CLASSES)
            }
    return {"outer_part_ends_at_row": shared, **result}


def shared_pixels() -> dict:
    """How often one pixel carries more than one class."""
    crack = several = 0
    for section in SECTIONS:
        for tile in cracks.tiles(section):
            stack = cracks.tile_mask(tile).sum(0)
            crack += int((stack > 0).sum())
            several += int((stack > 1).sum())
    return {"crack_pixels": crack, "in_several_classes": several, "share": several / crack}


def evenness() -> dict:
    """Does the labelled part look like the rest of the section?

    No labels exist outside it, so the comparison uses what needs none: the share of solid
    (bright) pixels, and the share of thin dark features inside the solid, which is a crude
    stand-in for cracks that also counts gaps between touching particles.
    """
    result = {}
    for section, about in SECTIONS.items():
        whole = cracks.panorama(section)
        seen = np.zeros(whole.shape, dtype=bool)
        for tile in cracks.tiles(section):
            seen[tile.box] = True
        solid, thin = solid_and_thin(whole)
        parts = {}
        for side, (top, bottom) in zip(("top", "bottom"), about.coatings, strict=True):
            for state in (True, False):
                here = seen[top:bottom] == state
                if here.mean() < 0.02:
                    continue
                body = solid[top:bottom][here]
                parts[f"{side}_{'labelled' if state else 'unlabelled'}"] = {
                    "share_of_coating": round(float(here.mean()), 3),
                    "solid": round(float(body.mean()), 4),
                    "thin_dark_per_solid": round(
                        float(thin[top:bottom][here].sum() / body.sum()), 5
                    ),
                }
        result[section] = parts
    return result


def used_levels(counted: np.ndarray) -> np.ndarray:
    """Which of the 256 grey levels count as used: a level counts when it holds more than 1 in
    100,000 of the pixels. `counted` is the histogram of an 8-bit image."""
    return counted > counted.sum() * 1e-5


def grey_levels() -> dict:
    """How many of the 256 grey levels are used, and how much of the image is cut off at 0."""
    out = {}
    for name in SECTIONS:
        counted = np.bincount(cracks.panorama(name)[::2, ::2].ravel(), minlength=256)
        often = used_levels(counted)
        out[name] = {
            "levels_used": int(often.sum()),
            "highest_used": int(np.flatnonzero(often).max()),
            "share_at_0": round(float(counted[0] / counted.sum()), 3),
        }
    return out


def bright_solid(image: np.ndarray) -> np.ndarray:
    """Bright solid against dark pore: the image smoothed by a Gaussian of 1 pixel, above Otsu's
    threshold of the image."""
    smooth = ndimage.gaussian_filter(image.astype(np.float32), 1.0)
    return smooth > threshold_otsu(image)


def solid_and_thin(image: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Bright solid, and dark features narrower than about nine pixels inside it."""
    solid = bright_solid(image)
    disk = np.hypot(*np.mgrid[-4:5, -4:5]) <= 4.5
    closed = ndimage.binary_closing(solid, disk)
    return closed, closed & ~solid


def write_report(report: dict, length: str = DEFAULT_LENGTH, folder: Path | None = None) -> Path:
    """Write the report of `run` as `data-checks.json` for the length of 2026-12-18, which the
    earlier report carries, and as `data-checks-length-<length>.json` for any other, as every
    command that measures length does (`cli.file_name`). Returns the path written."""
    folder = paths.RESULTS if folder is None else Path(folder)
    folder.mkdir(exist_ok=True)
    path = folder / f"{file_name('data-checks', length)}.json"
    path.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    return path


def run(length: str = DEFAULT_LENGTH, folder: Path | None = None) -> dict:
    """Every check, printed and written (to `folder`, else to the package's results folder, looked
    up when the report is written); the widths are read at the skeleton `length` names."""
    report = {}
    for check in (
        counts,
        positions,
        coverage,
        seeds,
        channels,
        repeats,
        double_labels,
        depth,
        shared_pixels,
        evenness,
        grey_levels,
    ):
        report[check.__name__] = check(length) if check is channels else check()
        print(f"== {check.__name__}: {check.__doc__.splitlines()[0] if check.__doc__ else ''}")
        print(json.dumps(report[check.__name__], indent=1))
    write_report(report, length, folder)
    return report
