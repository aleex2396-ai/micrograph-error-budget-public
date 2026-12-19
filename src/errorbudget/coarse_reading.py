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

Scoring is a pure function of a table of totals; its rule is in docs/image-quality.md ("How
Prediction 2 is scored") and is repeated here only as comments. This module does not import PyTorch;
only `load_reader`, which builds the model, does, inside itself.
"""

from collections.abc import Callable
from pathlib import Path

import numpy as np

from errorbudget import cracks, paths
from errorbudget.crops import _file_hash
from errorbudget.degrade import PIXEL_NM, WAYS, coarsen
from errorbudget.measure import measure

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


def _add(into: dict, found: np.ndarray, nm: float) -> None:
    for name, plane in zip(cracks.CLASSES, found, strict=True):
        crack = measure(plane)
        here = into.setdefault(name, {"count": 0, "length_nm": 0.0, "area_nm2": 0.0})
        here["count"] += crack.count
        here["length_nm"] += crack.length * nm
        here["area_nm2"] += crack.area * nm**2


def read_section(section: str, mark: Reader, pixel_nm=PIXEL_NM) -> dict:
    """One section read by `mark`: totals over its tiles that do not overlap, in nanometres."""
    native = cracks.SECTIONS[section].nm_per_px
    tiles = [t for t in cracks.tiles(section) if t.row % 2 == 0 and t.col % 2 == 0]
    sizes = [float(p) for p in pixel_nm]
    full: dict = {}
    coarse: dict = {how: {f"{s:g}": {} for s in sizes} for how in WAYS}
    for tile in tiles:
        image = cracks.tile_image(tile)

        def read(handed: np.ndarray, image=image) -> np.ndarray:
            found = np.asarray(mark(handed))
            if found.shape != (len(cracks.CLASSES), *image.shape):
                raise ValueError(f"the reader gave shape {found.shape} for an image {image.shape}")
            return found

        _add(full, read(at_pixel_size(image, 1, "average")), native)
        for size in sizes:
            for how in WAYS:
                handed = at_pixel_size(image, size / native, how)
                _add(coarse[how][f"{size:g}"], read(handed), native)
    for name in cracks.CLASSES:  # a class with no crack still has its zero totals
        for into in (full, *(per for ways in coarse.values() for per in ways.values())):
            into.setdefault(name, {"count": 0, "length_nm": 0.0, "area_nm2": 0.0})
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


def model_file(section: str, results: Path | None = None) -> Path:
    """The model trained with this section held out: the only one that may read it."""
    folder = paths.RESULTS if results is None else Path(results)
    return folder / "models" / f"{section}-seed{SEED}.pt"


def run(
    sections: list[str],
    results: Path | None = None,
    load: Callable[[str, Path], Reader] = load_reader,
    pixel_nm=PIXEL_NM,
) -> dict:
    """Read every section with its own model, total over the sections and score Prediction 2."""
    if sorted(sections) != sorted(cracks.SECTIONS):
        raise ValueError(
            f"Prediction 2 is scored over all of {list(cracks.SECTIONS)}, not {sections}"
        )
    read: dict[str, dict] = {}
    for section in cracks.SECTIONS:
        file = model_file(section, results)
        about = {"model": {"file": file.name, "sha256": _file_hash(file)}}
        read[section] = about | read_section(section, load(section, file), pixel_nm)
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


def tile_seed(seed: int, tile: cracks.Tile) -> int:
    raise NotImplementedError


def against_full_sharpness(full: dict, found: dict) -> dict:
    raise NotImplementedError


def read_conditions(section: str, mark: Reader, conditions, seed: int) -> dict:
    raise NotImplementedError


def run_conditions(sections, seed, results=None, load=load_reader, conditions=None) -> dict:
    raise NotImplementedError


def conditions_table(found: dict) -> str:
    raise NotImplementedError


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
