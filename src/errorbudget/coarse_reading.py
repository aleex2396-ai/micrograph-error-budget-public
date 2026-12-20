"""Prediction 2: a model reads coarsened images, and the reading is scored.

Each section is read by the one model trained with that section held out (seed 0), on the
section's labelled tiles that do not overlap. A tile is read at full sharpness, and at each larger
pixel size after it was coarsened with `degrade` (averaging and sampling) and enlarged back to the
full-sharpness grid. Count, length and area of what the model marks are measured with `measure`,
per crack class, in nanometres on the section's own pixel size (the enlarged image is on the
full-sharpness grid), and summed over tiles and then over the three sections.

Enlarging, fixed before any run: bilinear interpolation to exactly the tile's shape. Output pixel i
sits at coarse coordinate (i + 0.5) / factor - 0.5, clamped to the coarse image, so the edge that
coarsening dropped is filled by the nearest coarse values. Every output value is a weighted mean of
two coarse values on each axis, so none lies outside the range of the coarse image. At factor 1 the
image is handed to the model unchanged.

Beside the scored reading, and not scoring, models retrained at coarser pixels (`run_retrained`)
read the coarse image itself, on its own grid, and what they find is measured there and converted
back to full-sharpness pixels, to be set against the full-sharpness reading in the same ratios. See
docs/image-quality.md ("Retrained at coarser pixels", under the choices fixed in advance).

Scoring is a pure function of a table of totals; its rule is in docs/image-quality.md ("How
Prediction 2 is scored") and is repeated here only as comments. This module does not import PyTorch;
only `load_reader`, which builds the model, does, inside itself.
"""

import json
from collections.abc import Callable, Sequence
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import numpy as np

from errorbudget import cracks, degrade, paths
from errorbudget.crops import _file_hash
from errorbudget.degrade import PIXEL_NM, WAYS, coarsen
from errorbudget.measure import DEFAULT_LENGTH, measure

SEED = 0
BAND = (0.75, 1.25)  # a ratio on either edge holds
STEPS_APART = 2  # grid steps by which length's limit must lie beyond area's
TYPES_NEEDED = 2  # of the three crack types
QUANTITIES = ("length", "area")
KEYS = {"length": "length_nm", "area": "area_nm2"}
SCORING_WAY = "average"  # sampling is shown beside it, never scored
GRID_FIRST = "full sharpness"

Reader = Callable[[np.ndarray], np.ndarray]
"""A model's reading: an image in, a boolean array (3, rows, columns) out, as CLASSES."""


# ---------------------------------------------------------------- the score


def limit(values: list[float]) -> int | None:
    """Index of the limit on a grid whose first entry is full sharpness; None if that total is 0.

    The limit is the last size before the first failure: 0 (full sharpness) if the first larger
    size already fails, the last index if none fails. Failure is looked for from the first larger
    size upward; a ratio back inside the band later does not move the limit. A ratio on either edge
    of the band holds. Ratios are compared as computed.
    """
    full = values[0]
    if not full > 0:
        return None
    for k in range(1, len(values)):
        if not BAND[0] <= values[k] / full <= BAND[1]:
            return k - 1
    return len(values) - 1


def score_type(values: dict[str, list[float]]) -> dict:
    """One crack type: `values[quantity]` is the total at full sharpness, then at each size."""
    sizes = len(values[QUANTITIES[0]])
    if any(len(values[q]) != sizes for q in QUANTITIES) or sizes < 2:
        raise ValueError("length and area need the same grid, of at least two entries")
    limits = {q: limit(values[q]) for q in QUANTITIES}
    out: dict = {
        "ratios": {
            q: [None if not values[q][0] > 0 else v / values[q][0] for v in values[q]]
            for q in QUANTITIES
        },
        "limit_index": limits,
        "steps_beyond_area": None,
        "passes": False,
    }
    zero = [q for q in QUANTITIES if limits[q] is None]
    if zero:
        out["reason"] = f"the total for {' and '.join(zero)} is zero at full sharpness"
    elif limits["area"] == sizes - 1:
        out["reason"] = "area never fails on the grid"
    else:
        out["steps_beyond_area"] = limits["length"] - limits["area"]
        out["passes"] = out["steps_beyond_area"] >= STEPS_APART
        out["reason"] = (
            f"length's limit is {out['steps_beyond_area']} grid steps beyond area's "
            f"(at least {STEPS_APART} needed)"
        )
    return out


def score(totals: dict[str, dict[str, list[float]]]) -> dict:
    """Prediction 2 on one table: `totals[crack type][quantity]` as in `score_type`."""
    types = {name: score_type(totals[name]) for name in cracks.CLASSES}
    passing = sum(t["passes"] for t in types.values())
    return {"types": types, "types_passing": passing, "prediction_met": passing >= TYPES_NEEDED}


def score_both(by_way: dict[str, dict[str, dict[str, list[float]]]]) -> dict:
    """Averaging scores the prediction; sampling is scored the same way and shown beside it."""
    scored = {how: score(by_way[how]) for how in WAYS}
    return {
        "scored_by": SCORING_WAY,
        "types_passing": scored[SCORING_WAY]["types_passing"],
        "prediction_met": scored[SCORING_WAY]["prediction_met"],
        **scored,
    }


def grid_table(full: dict, coarse: dict) -> dict[str, dict[str, list[float]]]:
    """Totals as `score` takes them: full sharpness first, then the sizes in the order given."""
    return {
        name: {q: [full[name][KEYS[q]], *(per[name][KEYS[q]] for per in coarse.values())]
               for q in QUANTITIES}
        for name in cracks.CLASSES
    }  # fmt: skip


# ---------------------------------------------------------------- the reading


def _weights(n: int, m: int, factor: float) -> np.ndarray:
    """Matrix (n, m): row i holds the two linear weights of output pixel i on the coarse pixels."""
    where = np.clip((np.arange(n) + 0.5) / factor - 0.5, 0.0, m - 1.0)
    low = np.minimum(np.floor(where).astype(int), m - 1)
    high = np.minimum(low + 1, m - 1)
    share = where - low
    rows = np.arange(n)
    out = np.zeros((n, m))
    out[rows, low] += 1.0 - share
    out[rows, high] += share
    return out


def enlarge(coarse: np.ndarray, shape: tuple[int, int], factor: float) -> np.ndarray:
    """Bilinear interpolation of a coarsened image back to exactly `shape`."""
    rows, cols = coarse.shape
    if rows < 1 or cols < 1:
        raise ValueError(f"nothing left to enlarge: coarse shape {coarse.shape}")
    out = _weights(shape[0], rows, factor) @ coarse @ _weights(shape[1], cols, factor).T
    return np.clip(out, coarse.min(), coarse.max())  # rounding may not leave the range


def at_pixel_size(image: np.ndarray, factor: float, how: str) -> np.ndarray:
    """What the model is handed: the image coarsened and enlarged back; at factor 1 the image."""
    if factor == 1:
        return image
    return enlarge(coarsen(image, factor, how), image.shape, factor)


def _add(into: dict, found: np.ndarray, nm: float, length: str) -> None:
    for name, plane in zip(cracks.CLASSES, found, strict=True):
        crack = measure(plane, length=length)
        here = into.setdefault(name, {"count": 0, "length_nm": 0.0, "area_nm2": 0.0})
        here["count"] += crack.count
        here["length_nm"] += crack.length * nm
        here["area_nm2"] += crack.area * nm**2


def _not_overlapping(section: str) -> list[cracks.Tile]:
    """The section's labelled tiles that do not overlap: even row and even column."""
    return [t for t in cracks.tiles(section) if t.row % 2 == 0 and t.col % 2 == 0]


def _checked(mark: Reader, shape: tuple[int, int]) -> Reader:
    """The reader, refused if it does not give one plane of the tile's shape for each class."""

    def read(handed: np.ndarray) -> np.ndarray:
        found = np.asarray(mark(handed))
        if found.shape != (len(cracks.CLASSES), *shape):
            raise ValueError(f"the reader gave shape {found.shape} for an image {shape}")
        return found

    return read


def _zero_totals(*totals: dict) -> None:
    """A class with no crack still has its zero totals."""
    for name in cracks.CLASSES:
        for into in totals:
            into.setdefault(name, {"count": 0, "length_nm": 0.0, "area_nm2": 0.0})


def read_section(
    section: str, mark: Reader, pixel_nm=PIXEL_NM, length: str = DEFAULT_LENGTH
) -> dict:
    """One section read by `mark`: totals over its tiles that do not overlap, in nanometres.

    `length` names how the length is measured (`measure.LENGTHS`).
    """
    native = cracks.SECTIONS[section].nm_per_px
    tiles = _not_overlapping(section)
    sizes = [float(p) for p in pixel_nm]
    full: dict = {}
    coarse: dict = {how: {f"{s:g}": {} for s in sizes} for how in WAYS}
    for tile in tiles:
        image = cracks.tile_image(tile)
        read = _checked(mark, image.shape)
        _add(full, read(at_pixel_size(image, 1, "average")), native, length)
        for size in sizes:
            for how in WAYS:
                handed = at_pixel_size(image, size / native, how)
                _add(coarse[how][f"{size:g}"], read(handed), native, length)
    _zero_totals(full, *(per for ways in coarse.values() for per in ways.values()))
    return {
        "nm_per_px": native,
        "tiles_used": len(tiles),
        "full_sharpness": full,
        "coarsened": coarse,
    }


def _sum(parts: list[dict]) -> dict:
    return {
        name: {k: sum(p[name][k] for p in parts) for k in ("count", "length_nm", "area_nm2")}
        for name in cracks.CLASSES
    }


def combine(read: dict[str, dict]) -> dict:
    """Totals over the sections, in the order of SECTIONS: the same layout as one section's."""
    ordered = [read[s] for s in cracks.SECTIONS if s in read]
    first = ordered[0]["coarsened"]
    return {
        "full_sharpness": _sum([r["full_sharpness"] for r in ordered]),
        "coarsened": {
            how: {size: _sum([r["coarsened"][how][size] for r in ordered]) for size in first[how]}
            for how in first
        },
    }


def load_reader(section: str, file: Path) -> Reader:
    """The model saved in `file`, as a reader marking a class where its probability exceeds 0.5."""
    import torch

    from errorbudget.train import UNet, predict

    device = "cuda" if torch.cuda.is_available() else "cpu"
    net = UNet(pretrained=False).to(device)
    net.load_state_dict(torch.load(file, device))
    return lambda image: predict(net, image, section) > 0.5


def model_file(section: str, results: Path | None = None, pixel_nm: float | None = None) -> Path:
    """The model trained with this section held out: the only one that may read it.

    Without `pixel_nm` the model trained at full sharpness, whose file name carries no pixel size;
    with it the one trained at that coarser size, whose name does (`paths.model_file`).
    """
    return paths.model_file(section, SEED, pixel_nm, results)


def run(
    sections: list[str],
    results: Path | None = None,
    load: Callable[[str, Path], Reader] = load_reader,
    pixel_nm=PIXEL_NM,
    length: str = DEFAULT_LENGTH,
) -> dict:
    """Read every section with its own model, total over the sections and score Prediction 2.

    `length` names how the length is measured (`measure.LENGTHS`).
    """
    if sorted(sections) != sorted(cracks.SECTIONS):
        raise ValueError(
            f"Prediction 2 is scored over all of {list(cracks.SECTIONS)}, not {sections}"
        )
    read: dict[str, dict] = {}
    for section in cracks.SECTIONS:
        file = model_file(section, results)
        about = {"model": {"file": file.name, "sha256": _file_hash(file)}}
        read[section] = about | read_section(section, load(section, file), pixel_nm, length)
    totals = combine(read)
    by_way = {how: grid_table(totals["full_sharpness"], totals["coarsened"][how]) for how in WAYS}
    return {
        "seed": SEED,
        "pixel_nm": [float(p) for p in pixel_nm],
        "grid": [GRID_FIRST, *(f"{float(p):g}" for p in pixel_nm)],
        "sections": read,
        "totals": totals,
        "score": score_both(by_way),
    }


# ---------------------------------------------------------------- the reading under conditions

MEASURES = ("count", "length_nm", "area_nm2")


def tile_seed(seed: int, tile: cracks.Tile) -> int:
    """The seed `degrade.apply` is given for one tile: from the command's seed and the tile alone.

    The same tile of the same section gets the same noise whichever other tiles are read with it
    and in whatever order; two tiles, or one tile number in two sections, get different noise.
    """
    entropy = [seed, tile.number, *tile.section.encode("ascii")]
    high, low = (int(v) for v in np.random.SeedSequence(entropy).generate_state(2, np.uint64))
    return high << 64 | low


def _holds(ratio: float) -> bool:
    return BAND[0] <= ratio <= BAND[1]  # a ratio on either edge holds; nothing is rounded


def against_full_sharpness(full: dict, found: dict) -> dict:
    """For each class and measure, the ratio of `found` to `full` and whether it is in the band.

    Both are totals as `read_section` makes them. If the total at full sharpness is zero there is
    no ratio (None) and the quantity does not hold, as in the rule for Prediction 2.
    """
    return {
        name: {
            m: {
                "ratio": None if not full[name][m] > 0 else found[name][m] / full[name][m],
                "holds": bool(full[name][m] > 0 and _holds(found[name][m] / full[name][m])),
            }
            for m in MEASURES
        }
        for name in cracks.CLASSES
    }


def _under(
    image: np.ndarray, condition: degrade.Condition, seed: int, nm: float
) -> tuple[np.ndarray, tuple[float, ...]]:
    """The tile under one condition, on the tile's own grid, and the share cut off at each step."""
    handed, shares = degrade.apply(image, condition, seed, nm, count=True)
    factors = [s.strength / nm for s in condition.steps if s.function == degrade.COARSEN]
    if len(factors) > 1:
        raise ValueError(f"{condition.name} coarsens more than once")
    if factors:  # brought back to the full grid before it is read, as Prediction 2 does
        handed = enlarge(handed, image.shape, factors[0])
    return handed, shares


def read_conditions(
    section: str,
    mark: Reader,
    conditions: Sequence[degrade.Condition],
    seed: int,
    length: str = DEFAULT_LENGTH,
) -> dict:
    """One section read by `mark` under each condition: totals over its tiles that do not overlap.

    Each tile is read once at full sharpness and once under each condition, with the same tiles,
    the same measuring and the same totals as `read_section`. A condition that makes the pixels
    larger is enlarged back to the tile's shape before it is read. Per condition the result has
    the totals, each class's and measure's ratio to full sharpness and whether it holds
    (`against_full_sharpness`), and the share of pixels cut off at black or white at each step: the
    mean over the tiles, which are all of one size, of `degrade`'s own count. No limit is derived.
    `length` names how the length is measured (`measure.LENGTHS`).
    """
    names = [c.name for c in conditions]
    if len(set(names)) != len(names):
        raise ValueError("each condition is read once: two have one name")
    if not isinstance(seed, int) or seed < 0:
        raise ValueError(f"the seed must be a whole number of 0 or more, not {seed!r}")
    native = cracks.SECTIONS[section].nm_per_px
    tiles = _not_overlapping(section)
    full: dict = {}
    under: dict = {c.name: {} for c in conditions}
    cut: dict = {c.name: [0.0] * len(c.steps) for c in conditions}
    shape = None
    for tile in tiles:
        image = cracks.tile_image(tile)
        if shape not in (None, image.shape):
            raise ValueError(f"the tiles of {section} are not all of one size")
        shape = image.shape
        read = _checked(mark, image.shape)
        _add(full, read(image), native, length)
        for condition in conditions:
            handed, shares = _under(image, condition, tile_seed(seed, tile), native)
            _add(under[condition.name], read(handed), native, length)
            cut[condition.name] = [a + b for a, b in zip(cut[condition.name], shares, strict=True)]
    _zero_totals(full, *under.values())
    return {
        "seed": seed,
        "nm_per_px": native,
        "tiles_used": len(tiles),
        "full_sharpness": full,
        "conditions": {
            c.name: {
                "steps": [{"function": s.function, "strength": s.strength} for s in c.steps],
                "totals": under[c.name],
                "against_full_sharpness": against_full_sharpness(full, under[c.name]),
                "share_cut_off": [total / len(tiles) if tiles else 0.0 for total in cut[c.name]],
            }
            for c in conditions
        },
    }


def run_conditions(
    sections: Sequence[str],
    seed: int,
    results: Path | None = None,
    load: Callable[[str, Path], Reader] = load_reader,
    conditions: Sequence[degrade.Condition] | None = None,
    length: str = DEFAULT_LENGTH,
) -> dict:
    """Read the named sections, each with its own model, under every condition of the fixed list.

    The sections are read in the order of SECTIONS; their totals are also added over the sections
    named, and the ratios made on those sums, as Prediction 2 does. No limit is derived.
    `length` names how the length is measured (`measure.LENGTHS`).
    """
    named = list(sections)
    if not named or len(set(named)) != len(named) or not set(named) <= set(cracks.SECTIONS):
        raise ValueError(f"name each section of {list(cracks.SECTIONS)} once, not {named}")
    if not isinstance(seed, int) or seed < 0:
        raise ValueError(f"the seed must be a whole number of 0 or more, not {seed!r}")
    listed = tuple(degrade.conditions() if conditions is None else conditions)
    read: dict[str, dict] = {}
    for section in cracks.SECTIONS:
        if section not in named:
            continue
        file = model_file(section, results)
        about = {"model": {"file": file.name, "sha256": _file_hash(file)}}
        read[section] = about | read_conditions(section, load(section, file), listed, seed, length)
    ordered = list(read.values())
    full = _sum([r["full_sharpness"] for r in ordered])
    over = {
        c.name: {"totals": _sum([r["conditions"][c.name]["totals"] for r in ordered])}
        for c in listed
    }
    for entry in over.values():
        entry["against_full_sharpness"] = against_full_sharpness(full, entry["totals"])
    return {
        "seed": seed,
        "conditions_read": [c.name for c in listed],
        "sections": read,
        "over_sections": {"sections": list(read), "full_sharpness": full, "conditions": over},
    }


def _cell(entry: dict, measure: str) -> str:
    ratio = entry[measure]["ratio"]
    if ratio is None:
        return "   n/a"
    return f"{ratio:5.2f}{' ' if entry[measure]['holds'] else '*'}"


def conditions_table(found: dict) -> str:
    """Per condition and crack class the ratios of count, length and area to full sharpness.

    A star marks a ratio outside the band; the conditions are in the order of the fixed list, not
    ordered by anything found, and no limit is derived.
    """
    lines = [
        "A model reads each section under the fixed list of conditions; ratios to full sharpness "
        f"(count, length, area), seed {found['seed']}.",
        "A star marks a ratio outside 0.75 to 1.25 and n/a a zero total at full sharpness. "
        "The conditions are in the order of the list; no limit is derived here.",
    ]
    where = found["sections"]
    if "over_sections" in found:
        where = {"all named": found["over_sections"]["conditions"]} | {
            k: v["conditions"] for k, v in where.items()
        }
    else:
        where = {k: v["conditions"] for k, v in where.items()}
    for label, conditions in where.items():
        lines.append(f"\n{label}")
        for name, entry in conditions.items():
            cells = []
            for crack in cracks.CLASSES:
                ratios = entry["against_full_sharpness"][crack]
                cells.append(f"{crack} " + " ".join(_cell(ratios, m) for m in MEASURES))
            share = entry.get("share_cut_off")
            cut = "" if share is None else f"  cut off {max(share) * 100:4.1f}%"
            lines.append(f"  {name:<22} " + " | ".join(cells) + cut)
    return "\n".join(lines)


# ---------------------------------------------------------------- the retrained reading

NO_MODEL = {"status": "no model"}
"""What is reported for a section and size that has no retrained model: not zero, nothing read."""


def retrained_model(
    section: str, pixel_nm: float, results: Path | None = None
) -> tuple[Path, dict] | None:
    """The model trained with this section held out at this pixel size, and its description.

    None if there is no such model: the stored section has none by design, and a size or a file
    that is not there has none. A file that is there is taken only if the description beside it
    (`<name>.json`, written when it was trained) says it is that model, with that section held out
    and that pixel size; a file whose description is missing or says otherwise is refused.
    """
    if pixel_nm not in paths.RETRAINED_NM:
        raise ValueError(f"the sizes retrained at are fixed: {paths.RETRAINED_NM}, not {pixel_nm}")
    if section not in paths.RETRAINED_SECTIONS:
        return None
    file = model_file(section, results, pixel_nm)
    if not file.exists():
        return None
    description = file.with_suffix(".json")
    try:
        about = json.loads(description.read_text(encoding="utf-8"))
        says = (about["held_out"], about["seed"], float(about["pixel_nm"]))
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise ValueError(
            f"{file.name} has no usable description {description.name} that says its pixel size"
            f" ({type(error).__name__}: {error})"
        ) from error
    if says != (section, SEED, float(pixel_nm)):
        raise ValueError(
            f"the description {description.name} says held out, seed and pixel size {says}, "
            f"not {(section, SEED, float(pixel_nm))}"
        )
    return file, about


def _add_coarse(
    into: dict, raw: dict, found: np.ndarray, native: float, factor: float, length: str
) -> None:
    """Measure what was found on the coarse grid, and add it up in two ways.

    `raw` keeps the sums as measured, in coarse pixels. `into` holds them in nanometres of the
    section's own pixel, converted to full-sharpness pixels first: the length times the factor, the
    area times its square, the count as it is.
    """
    for name, plane in zip(cracks.CLASSES, found, strict=True):
        crack = measure(plane, length=length)
        here = raw.setdefault(name, {"count": 0, "length_px": 0.0, "area_px": 0.0})
        here["count"] += crack.count
        here["length_px"] += crack.length
        here["area_px"] += crack.area
        sharp = into.setdefault(name, {"count": 0, "length_nm": 0.0, "area_nm2": 0.0})
        sharp["count"] += crack.count
        sharp["length_nm"] += crack.length * factor * native
        sharp["area_nm2"] += crack.area * factor**2 * native**2


def read_retrained(
    section: str, mark: Reader, pixel_nm: float, length: str = DEFAULT_LENGTH
) -> dict:
    """One section read by a model retrained at `pixel_nm`, on the coarse grid itself.

    The section's tiles that do not overlap are made coarser by averaging, as `degrade.coarsen`
    does, and handed to `mark` at their coarse size, with no enlarging back. Count, length and area
    are measured on that grid and converted to full-sharpness pixels (`_add_coarse`), so that the
    totals are in the units of `read_section`'s. A smallest-object rule is not applied, here or
    there: a crack one coarse pixel wide is at the limit of what the measurement can read.
    """
    native = cracks.SECTIONS[section].nm_per_px
    factor = pixel_nm / native
    tiles = _not_overlapping(section)
    totals: dict = {}
    raw: dict = {}
    for tile in tiles:
        coarse = coarsen(cracks.tile_image(tile), factor, "average")
        _add_coarse(totals, raw, _checked(mark, coarse.shape)(coarse), native, factor, length)
    _zero_totals(totals)
    for name in cracks.CLASSES:
        raw.setdefault(name, {"count": 0, "length_px": 0.0, "area_px": 0.0})
    return {
        "pixel_nm": float(pixel_nm),
        "factor": factor,
        "tiles_used": len(tiles),
        "on_the_coarse_grid": raw,
        "totals": totals,
    }


def retrained_models(
    sections: Sequence[str], results: Path | None = None, pixel_nm=paths.RETRAINED_NM
) -> dict[str, dict[str, tuple[Path, dict] | None]]:
    """For each named section and size, its retrained model and description, or None."""
    named = list(sections)
    if not named or len(set(named)) != len(named) or not set(named) <= set(cracks.SECTIONS):
        raise ValueError(f"name each section of {list(cracks.SECTIONS)} once, not {named}")
    return {
        section: {f"{float(p):g}": retrained_model(section, p, results) for p in pixel_nm}
        for section in cracks.SECTIONS
        if section in named
    }


def run_retrained(
    sections: Sequence[str],
    scored: dict,
    results: Path | None = None,
    load: Callable[[str, Path], Reader] = load_reader,
    pixel_nm=paths.RETRAINED_NM,
    length: str = DEFAULT_LENGTH,
) -> dict:
    """The retrained models read the named sections, beside the scored reading and not scoring it.

    For each named section and each size at which a retrained model of that section exists, the
    model reads the section on the coarse grid (`read_retrained`), and its totals are set against
    the full-sharpness totals of the same section in `scored`, the result of `run` (the
    full-sharpness model's reading), by the same ratios and the same band
    (`against_full_sharpness`). A section and size with no model is reported as no model, never as
    zero. Over the sections the totals are added over those that have a model at that size, the
    full-sharpness totals over the same sections. No limit is derived and nothing is scored.
    """
    models = retrained_models(sections, results, pixel_nm)
    out: dict = {}
    for section, by_size in models.items():
        out[section] = {}
        full = scored["sections"][section]["full_sharpness"]
        for key, found in by_size.items():
            if found is None:
                out[section][key] = dict(NO_MODEL)
                continue
            file, _ = found
            got = read_retrained(section, load(section, file), float(key), length)
            out[section][key] = {
                "status": "read",
                "model": {"file": file.name, "sha256": _file_hash(file)},
                **got,
                "against_full_sharpness": against_full_sharpness(full, got["totals"]),
            }
    over: dict = {}
    for p in pixel_nm:
        key = f"{float(p):g}"
        read = [s for s in out if out[s][key]["status"] == "read"]
        if not read:
            over[key] = dict(NO_MODEL)
            continue
        sharp = _sum([scored["sections"][s]["full_sharpness"] for s in read])
        mine = _sum([out[s][key]["totals"] for s in read])
        over[key] = {
            "status": "read",
            "sections": read,
            "full_sharpness": sharp,
            "totals": mine,
            "against_full_sharpness": against_full_sharpness(sharp, mine),
        }
    return {
        "seed": SEED,
        "pixel_nm": [float(p) for p in pixel_nm],
        "sections": out,
        "over_sections": over,
    }


def retrained_table(found: dict) -> str:
    """Per section and size, and over the sections, the ratios to full sharpness of what the
    retrained models read, as `conditions_table` shows them: a star marks one outside the band."""
    lines = [
        "\nBeside it, not scoring: models retrained at coarser pixels read the coarse image;",
        "ratios to full sharpness (count, length, area), measured on the coarse grid and converted "
        f"to full-sharpness pixels, seed {found['seed']}.",
        "A star marks a ratio outside 0.75 to 1.25 and n/a a zero total at full sharpness; "
        "no model means none was trained, which is not a zero. No limit is derived here.",
    ]
    where = {
        f"{section} at {size} nm": entry
        for section, sizes in found["sections"].items()
        for size, entry in sizes.items()
    }
    where |= {
        f"over the sections with a model, at {s} nm": e for s, e in found["over_sections"].items()
    }
    for label, entry in where.items():
        if entry["status"] != "read":
            lines.append(f"  {label:<46} no model")
            continue
        cells = []
        for crack in cracks.CLASSES:
            ratios = entry["against_full_sharpness"][crack]
            cells.append(f"{crack} " + " ".join(_cell(ratios, m) for m in MEASURES))
        lines.append(f"  {label:<46} " + " | ".join(cells))
    return "\n".join(lines)


# ---------------------------------------------------------------- the printed table


def table(found: dict) -> str:
    """The score as a short table: per crack type, the ratios of length and area, and the limits."""
    grid = found["grid"]
    score_ = found["score"]
    head = "".join(f"{g.replace(GRID_FIRST, 'full'):>7}" for g in grid)
    lines = [
        "Prediction 2: a model reads the coarsened images; ratios to full sharpness by size (nm)",
        "averaging scores it; sampling is shown beside it and is not scored",
    ]
    for name in cracks.CLASSES:
        lines.append(f"\n{name}{'':<14}{head}   limit (nm)")
        for how in WAYS:
            mine = score_[how]["types"][name]
            for q in QUANTITIES:
                ratios = "".join(
                    f"{'n/a':>7}" if r is None else f"{r:7.2f}" for r in mine["ratios"][q]
                )
                at = mine["limit_index"][q]
                shown = "n/a" if at is None else grid[at].replace(GRID_FIRST, "full")
                lines.append(f"  {how:<9} {q:<7}{ratios}   {shown:>5}")
            verdict = "passes" if mine["passes"] else "does not pass"
            lines.append(f"  {how:<9} {verdict}: {mine['reason']}")
    lines.append(
        f"\nScored on averaging: {score_['types_passing']} of {len(cracks.CLASSES)} types pass; "
        f"Prediction 2 is {'met' if score_['prediction_met'] else 'not met'} "
        f"({TYPES_NEEDED} needed)."
    )
    return "\n".join(lines)


# ---------------------------------------------------------------- the tables as Markdown

TYPE_NAMES = {"in_grain": "in-grain", "hairline": "hairline", "open": "open"}
"""The three crack types as the page writes them."""
MEASURE_WORDS = {"count": "count", "length_nm": "length", "area_nm2": "area"}

TABLE_NAMES = (
    "prediction 2, scored, averaging",
    "prediction 2, beside, sampling",
    "labels against themselves, averaging",
    "labels against themselves, sampling",
    "retrained, beside the scored reading",
    "conditions, initial and cycled",
    "conditions, initial",
    "conditions, cycled",
    "conditions, stored",
    "conditions, corrected length compared",
    "limits, initial and cycled",
    "limits, each section's own",
    "limits, disagreements",
    "limits in pixels across the crack",
    "typical crack width, each section",
)
"""The tables the command makes, in the order of the page; each is marked with its name there."""

CONDITIONS_FILE = "conditions-read.json"
CONDITIONS_CORRECTED_FILE = "conditions-read-length-2026-12-20.json"
SCORED_FILE = "coarsen-read.json"
RETRAINED_FILE = "coarsen-read-retrained.json"
TOGETHER = ("initial", "cycled")
"""The two sections the limits of the conditions reading are read from; the stored one sets none."""


def _rounded(value: float, places: int) -> str:
    """Rounded to `places` decimals, half away from zero, from the number as it is stored."""
    return str(Decimal(value).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def two(value: float) -> str:
    """A figure of a table: two decimals, half away from zero (the page says so)."""
    return _rounded(value, 2)


def _mark(entry: dict) -> str:
    """A ratio as a table shows it: n/a for none, a star after one outside the band."""
    if entry["ratio"] is None:
        return "n/a"
    return two(entry["ratio"]) + ("" if entry["holds"] else "*")


def _table(head: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    def line(cells: Sequence[str]) -> str:
        return "| " + " | ".join(cells) + " |"

    return "\n".join([line(head), line(["---"] * len(head)), *(line(r) for r in rows)])


def _named(sections: Sequence[str], found: Sequence[str]) -> list[str]:
    """The sections asked for, each once and each in `found`, in the order of the project."""
    named = list(sections)
    if not named or len(set(named)) != len(named) or not set(named) <= set(found):
        raise ValueError(f"name each section of {list(found)} once, not {named}")
    return [s for s in cracks.SECTIONS if s in named]


def conditions_over(found: dict, sections: Sequence[str]) -> dict:
    """The conditions reading added over the named sections, from each section's own totals.

    The totals of the sections are summed first, at full sharpness and under each condition, and
    the ratios are made on the sums: never the mean of the sections' ratios. The total the file
    holds over all the sections it names is not used.
    """
    named = _named(sections, found["sections"])
    parts = [found["sections"][s] for s in named]
    full = _sum([r["full_sharpness"] for r in parts])
    over = {
        name: {"totals": _sum([r["conditions"][name]["totals"] for r in parts])}
        for name in parts[0]["conditions"]
    }
    for entry in over.values():
        entry["against_full_sharpness"] = against_full_sharpness(full, entry["totals"])
    return {"sections": named, "full_sharpness": full, "conditions": over}


def _ratio_cells(ratios: dict) -> list[str]:
    return [_mark(ratios[crack][m]) for crack in cracks.CLASSES for m in MEASURES]


def _share(shares: Sequence[float]) -> str:
    return " / ".join(_rounded(share * 100, 1) + "%" for share in shares)


def conditions_markdown(entries: dict) -> str:
    """One row per condition: the ratios of count, length and area of each crack type to full
    sharpness, a star after one outside 0.75 to 1.25, and, where the entries have it, the share of
    pixels cut off at black or white at each step. The conditions are in the order given."""
    cut = any("share_cut_off" in entry for entry in entries.values())
    head = [
        "Condition",
        *(f"{TYPE_NAMES[crack]} {MEASURE_WORDS[m]}" for crack in cracks.CLASSES for m in MEASURES),
        *(["Cut off at black or white, per step"] if cut else []),
    ]
    rows = []
    for name, entry in entries.items():
        extra = [_share(entry.get("share_cut_off", []))] if cut else []
        rows.append([f"`{name}`", *_ratio_cells(entry["against_full_sharpness"]), *extra])
    return _table(head, rows)


def scored_markdown(types: dict, grid: Sequence[str]) -> str:
    """The table of one way of scoring Prediction 2: `types` is `score.<way>.types` of the result.

    Per crack type and quantity the ratios at each pixel size (full sharpness, which is 1, is
    left out), the limit, and on the area row how many steps length's limit lies beyond area's and
    whether the type passes. No ratio, no limit or no count of steps is n/a.
    """
    head = [
        "Crack type",
        "Quantity",
        *grid[1:],
        "Limit (nm)",
        "Length's limit beyond area's, in steps",
        "Passes",
    ]
    rows = []
    for name in cracks.CLASSES:
        mine = types[name]
        for q in QUANTITIES:
            ratios = ["n/a" if r is None else two(r) for r in mine["ratios"][q][1:]]
            at = mine["limit_index"][q]
            limit_ = "n/a" if at is None else grid[at]
            if q == "length":
                tail = ["", ""]
            else:
                steps = mine["steps_beyond_area"]
                tail = ["n/a" if steps is None else str(steps), "yes" if mine["passes"] else "no"]
            rows.append([TYPE_NAMES[name], q, *ratios, limit_, *tail])
    return _table(head, rows)


def labels_markdown(files: dict[str, dict], way: str) -> str:
    """The published labels coarsened against themselves, added over the sections in `files`.

    `files` holds the `result` of each section's file (`errorbudget coarsen`). For each crack type
    and quantity the total over the sections at each pixel size, divided by the total over the
    sections at full sharpness: a ratio of sums, not a mean of the sections' ratios. The limit is
    that of `limit` on those ratios, with full sharpness first.
    """
    if way not in WAYS:
        raise ValueError(f"way must be one of {WAYS}, not {way!r}")
    parts = [files[s] for s in cracks.SECTIONS if s in files]
    sizes = [f"{float(p):g}" for p in parts[0]["pixel_nm"]]
    if any([f"{float(p):g}" for p in part["pixel_nm"]] != sizes for part in parts):
        raise ValueError("the sections were not coarsened to the same pixel sizes")
    grid = [GRID_FIRST, *sizes]
    rows = []
    for name in cracks.CLASSES:
        for q in QUANTITIES:
            key = KEYS[q]
            full = sum(part["full_sharpness"][name][key] for part in parts)
            values = [full, *(sum(p["classes"][name][way][s][key] for p in parts) for s in sizes)]
            ratios = ["n/a" if not full > 0 else two(v / full) for v in values[1:]]
            at = limit(values)
            rows.append([TYPE_NAMES[name], q, *ratios, "n/a" if at is None else grid[at]])
    return _table(["Crack type", "Quantity", *sizes, "Limit (nm)"], rows)


def _sections_in_words(sections: Sequence[str]) -> str:
    named = [s for s in cracks.SECTIONS if s in sections]
    if named == list(cracks.SECTIONS):
        return "all three sections"
    return " and ".join(named) if len(named) < 3 else f"{', '.join(named[:-1])} and {named[-1]}"


RETRAINED_READING = "Retrained"
SCORED_READING = "Scored reading, enlarged back"


def retrained_markdown(found: dict) -> str:
    """The models retrained at coarser pixels, each row beside the scored reading it is set against.

    `found` is the `result` of `coarsen-read ... --retrained`. For each pixel size, and for each
    section and the sections that have a model together, a row for the retrained reading and a
    row of the scored reading's totals (averaging, the image enlarged back) added over the same
    sections; then the scored reading over all the sections. A section with no model has a row
    that says so, which is not a zero. Both use one band and mark a ratio outside it with a star.
    """
    beside = found["retrained"]
    head = [
        "Reading",
        "Sections",
        "Pixel size (nm)",
        *(f"{TYPE_NAMES[c]} {MEASURE_WORDS[m]}" for c in cracks.CLASSES for m in MEASURES),
    ]

    def scored(sections: Sequence[str], size: str) -> dict:
        parts = [found["sections"][s] for s in cracks.SECTIONS if s in sections]
        full = _sum([p["full_sharpness"] for p in parts])
        return against_full_sharpness(full, _sum([p["coarsened"]["average"][size] for p in parts]))

    rows = []
    for key in (f"{float(p):g}" for p in beside["pixel_nm"]):

        def retrained(label: str, entry: dict, key=key) -> list[str]:
            if entry["status"] != "read":
                return [RETRAINED_READING, label, key, "no model", *[""] * 8]
            return [RETRAINED_READING, label, key, *_ratio_cells(entry["against_full_sharpness"])]

        def beside_it(sections: Sequence[str], key=key) -> list[str]:
            label = _sections_in_words(sections)
            return [SCORED_READING, label, key, *_ratio_cells(scored(sections, key))]

        for section in (s for s in cracks.SECTIONS if s in beside["sections"]):
            rows.append(retrained(section, beside["sections"][section][key]))
            rows.append(beside_it([section]))
        over = beside["over_sections"][key]
        together = over.get("sections", [])
        rows.append(retrained(_sections_in_words(together) if together else "no section", over))
        if together:
            rows.append(beside_it(together))
        if set(together) != set(cracks.SECTIONS):
            rows.append(beside_it(list(cracks.SECTIONS)))
    return _table(head, rows)


def _kind(path: list) -> str:
    """What an entry is, from its place in the file: its last name, a `ratio` or `holds` with the
    measure it belongs to, and a list's entries with `[]` after the name of the list."""
    names = [p for p in path if isinstance(p, str)]
    kind = names[-1]
    if kind in ("ratio", "holds"):
        kind = f"{kind} of {names[-2]}"
    return kind + ("[]" if isinstance(path[-1], int) else "")


def _walk(first, second, path: list, differing: set) -> None:
    if isinstance(first, dict) and isinstance(second, dict):
        if first.keys() != second.keys():
            raise ValueError(f"the two readings are not laid out alike at {path}")
        for key in first:
            _walk(first[key], second[key], [*path, key], differing)
    elif isinstance(first, list) and isinstance(second, list):
        if len(first) != len(second):
            raise ValueError(f"the two readings are not laid out alike at {path}")
        for i, (a, b) in enumerate(zip(first, second, strict=True)):
            _walk(a, b, [*path, i], differing)
    elif first != second:
        differing.add(_kind(path))


def _scopes(found: dict) -> dict[str, dict]:
    """The conditions of each section, then of the initial and cycled sections together: the
    places a ratio is read from. The total over every section the file names is not one."""
    scopes = {s: found["sections"][s]["conditions"] for s in found["sections"]}
    if set(TOGETHER) <= set(found["sections"]):
        scopes[_sections_in_words(TOGETHER)] = conditions_over(found, TOGETHER)["conditions"]
    return scopes


def compare_conditions(first: dict, second: dict) -> dict:
    """What differs between two readings of the conditions made with the same files and seed.

    `differing` names the kinds of entry that differ anywhere in the two results (a total's
    length, a ratio of a length); `only_in_first` and `only_in_second` the names a result alone
    holds at its top. Of the ratios, which are those of each section and of the initial and
    cycled sections together (never the total over every section the file names): how many are
    compared, how many differ, the largest change (the difference of the two ratios, taken
    positive) with its place, and each ratio that moves from inside the band to outside or back.
    """
    differing: set = set()
    shared = first.keys() & second.keys()
    for key in shared:
        _walk(first[key], second[key], [key], differing)
    largest = {"change": 0.0, "from": None, "to": None, "section": None, "condition": None,
               "crack": None, "measure": None}  # fmt: skip
    compared = differ = 0
    crossings = []
    where_second = _scopes(second)
    for section, entries in _scopes(first).items():
        for name, entry in entries.items():
            for crack in cracks.CLASSES:
                for m in MEASURES:
                    a = entry["against_full_sharpness"][crack][m]
                    b = where_second[section][name]["against_full_sharpness"][crack][m]
                    if (a["ratio"] is None) != (b["ratio"] is None):
                        raise ValueError(f"a ratio exists in one reading only: {section} {name}")
                    if a["ratio"] is None:
                        continue
                    compared += 1
                    if a["ratio"] == b["ratio"]:
                        continue
                    differ += 1
                    at = {"section": section, "condition": name, "crack": crack, "measure": m}
                    change = abs(b["ratio"] - a["ratio"])
                    if change > largest["change"]:
                        largest = {"change": change, "from": a["ratio"], "to": b["ratio"], **at}
                    if a["holds"] != b["holds"]:
                        crossings.append({**at, "from": a["ratio"], "to": b["ratio"]})
    return {
        "differing": sorted(differing),
        "only_in_first": sorted(first.keys() - second.keys()),
        "only_in_second": sorted(second.keys() - first.keys()),
        "ratios_compared": compared,
        "ratios_differ": differ,
        "largest": largest,
        "crossings": crossings,
    }


def _place(found: dict) -> str:
    section = found["section"]
    where = f"{section} sections" if " and " in section else f"{section} section"
    crack = TYPE_NAMES[found["crack"]]
    return f"{where}, `{found['condition']}`, {crack}, {MEASURE_WORDS[found['measure']]}"


def comparison_markdown(facts: dict) -> str:
    """The comparison of two readings, as the table of its facts."""

    def names(kinds: Sequence[str]) -> str:
        return "; ".join(f"`{k}`" for k in kinds) or "none"

    largest = facts["largest"]
    if largest["from"] is None:
        biggest = _rounded(largest["change"], 3)
    else:
        biggest = (
            f"{_rounded(largest['change'], 3)}, from {two(largest['from'])} to "
            f"{two(largest['to'])}: {_place(largest)}"
        )
    crossed = "; ".join(
        f"{_place(c)}, from {two(c['from'])} to {two(c['to'])}" for c in facts["crossings"]
    )
    alone = facts["only_in_first"] + facts["only_in_second"]
    rows = [
        ["Entries that differ", names(facts["differing"])],
        ["Entries in one file only", names(sorted(alone))],
        ["Ratios compared", str(facts["ratios_compared"])],
        ["Ratios that differ", str(facts["ratios_differ"])],
        ["Largest change of a ratio", biggest],
        ["Ratios that move across the band", crossed or "none"],
    ]  # fmt: skip
    return _table(["What was compared", "Result"], rows)


def _results_file(folder: Path, name: str) -> dict:
    return json.loads((folder / name).read_text(encoding="utf-8"))["result"]


def result_files() -> list[str]:
    """The names of the results files the tables are made from."""
    return [
        CONDITIONS_FILE,
        CONDITIONS_CORRECTED_FILE,
        SCORED_FILE,
        RETRAINED_FILE,
        *(f"coarsen-{section}.json" for section in cracks.SECTIONS),
    ]


def result_tables(results: Path | None = None) -> dict[str, str]:
    """Every table of the results pages, by name (`TABLE_NAMES`), made from the results files.

    Reads the files and nothing else, and writes nothing. If a file is missing none is made and
    the error names each one that is.
    """
    from errorbudget import across, limits  # here, not above: both import this module

    folder = paths.RESULTS if results is None else Path(results)
    missing = [name for name in result_files() if not (folder / name).is_file()]
    if missing:
        raise FileNotFoundError(f"no results file {', '.join(missing)} in {folder}")
    conditions = _results_file(folder, CONDITIONS_FILE)
    corrected = _results_file(folder, CONDITIONS_CORRECTED_FILE)
    scored_file = _results_file(folder, SCORED_FILE)
    scored, grid = scored_file["score"], scored_file["grid"]
    labels = {s: _results_file(folder, f"coarsen-{s}.json") for s in cracks.SECTIONS}
    made = {
        "conditions, initial and cycled": conditions_markdown(
            conditions_over(conditions, TOGETHER)["conditions"]
        ),
        **{
            f"conditions, {s}": conditions_markdown(conditions["sections"][s]["conditions"])
            for s in cracks.SECTIONS
        },
        "conditions, corrected length compared": comparison_markdown(
            compare_conditions(conditions, corrected)
        ),
        "prediction 2, scored, averaging": scored_markdown(scored["average"]["types"], grid),
        "prediction 2, beside, sampling": scored_markdown(scored["sample"]["types"], grid),
        "labels against themselves, averaging": labels_markdown(labels, "average"),
        "labels against themselves, sampling": labels_markdown(labels, "sample"),
        "retrained, beside the scored reading": retrained_markdown(
            _results_file(folder, RETRAINED_FILE)
        ),
        **limits.tables({"conditions": conditions, "pixel": scored_file}),
        # the labels of the initial and cycled sections only: the stored section's are not read here
        **across.tables(
            {"conditions": conditions, "pixel": scored_file},
            {s: labels[s] for s in across.LABEL_SECTIONS},
        ),
    }
    return {name: made[name] for name in TABLE_NAMES}


def marked(tables: dict[str, str]) -> str:
    """The tables as they are pasted into a page: each between a comment with its name and one
    that ends it, a blank line between them."""
    return (
        "\n\n".join(
            f"<!-- table: {name} -->\n{text}\n<!-- end table -->" for name, text in tables.items()
        )
        + "\n"
    )
