"""Coarser pixels: what an image or a label looks like at a larger pixel size.

Two ways to make a pixel larger, both by any real factor of 1 or more:

- "average": a larger pixel collects everything that falls on it. Output pixel j covers the input
  interval [j * factor, (j + 1) * factor) along each axis and takes the area-weighted mean of the
  input pixels under it, a part-covered pixel counting by the fraction covered.
- "sample": a scanning beam visits one point per pixel. Output pixel j takes the value of the input
  pixel with index floor((j + 0.5) * factor), the pixel under the centre.

Either way the output has floor(n / factor) pixels along each of the last two axes; the edge that
does not fill a whole larger pixel is dropped. This is software coarsening of an existing image,
not a picture taken with a coarser microscope.
"""

import numpy as np

from errorbudget import cracks
from errorbudget.measure import measure

PIXEL_NM = (32, 45, 64, 90, 128, 180)
WAYS = ("average", "sample")
LEVELS = ("count", "length", "area")


def _size(n: int, factor: float) -> int:
    return int(np.floor(n / factor))


def _weights(n: int, factor: float) -> np.ndarray:
    """Matrix (m, n): row j holds the share of each input pixel in output pixel j; rows sum to 1."""
    m = _size(n, factor)
    low = np.arange(m)[:, None] * factor
    high = low + factor
    start = np.arange(n)[None, :]
    covered = np.clip(np.minimum(high, start + 1) - np.maximum(low, start), 0.0, 1.0)
    return covered / factor


def coarsen(image: np.ndarray, factor: float, how: str = "average") -> np.ndarray:
    """The image at pixels `factor` times larger, as floats. Axes before the last two are kept."""
    if how not in WAYS:
        raise ValueError(f"how must be one of {WAYS}, not {how!r}")
    if not factor >= 1:
        raise ValueError(f"factor must be at least 1, not {factor!r}")
    image = np.asarray(image, dtype=float)
    rows, cols = image.shape[-2:]
    if how == "average":
        return _weights(rows, factor) @ image @ _weights(cols, factor).T
    pick_rows = np.minimum(np.floor((np.arange(_size(rows, factor)) + 0.5) * factor), rows - 1)
    pick_cols = np.minimum(np.floor((np.arange(_size(cols, factor)) + 0.5) * factor), cols - 1)
    return image[..., pick_rows.astype(int)[:, None], pick_cols.astype(int)[None, :]]


def coarsen_mask(mask: np.ndarray, factor: float, how: str = "average") -> np.ndarray:
    """A label at larger pixels: marked when at least half covered (average) or when the centre
    pixel is marked (sample)."""
    return coarsen(np.asarray(mask, dtype=float), factor, how) >= 0.5


def _quartiles(ratios: list[float]) -> dict:
    low, middle, high = (float(v) for v in np.percentile(ratios, [25, 50, 75]))
    return {"tiles": len(ratios), "lower_quartile": low, "median": middle, "upper_quartile": high}


def _ratio(found: float, full: float) -> float | None:
    return float(found / full) if full > 0 else None


def labels_against_themselves(section: str, pixel_nm=PIXEL_NM) -> dict:
    """Measure the section's published labels at coarser pixels against the same labels sharp.

    Only the labelled tiles that do not overlap are used (the rule `train.score` uses). Each class
    and the union of the three ("any") is coarsened both ways to each pixel size, measured, and
    converted to nanometres: length times the pixel size, area times its square. Count, length and
    area are summed over tiles and reported with their ratio to the sum at full sharpness, and the
    spread of the per-tile ratios over tiles that have any of that quantity at full sharpness.
    `width_px` is the typical crack width, in pixels of that size, taken from the sharp labels.
    """
    native = cracks.SECTIONS[section].nm_per_px
    names = (*cracks.CLASSES, "any")
    sizes = [float(p) for p in pixel_nm]
    # per[(name, how or None, size or None)] -> per-tile (count, length_nm, area_nm2)
    per: dict[tuple, list[tuple[float, float, float]]] = {}

    def add(key: tuple, crack, nm: float) -> None:
        per.setdefault(key, []).append((crack.count, crack.length * nm, crack.area * nm**2))

    tiles = [t for t in cracks.tiles(section) if t.row % 2 == 0 and t.col % 2 == 0]
    for tile in tiles:
        masks = cracks.tile_mask(tile)
        planes = np.concatenate([masks, masks.any(axis=0)[None]])
        for name, plane in zip(names, planes, strict=True):
            add((name, None, None), measure(plane), native)
        for size in sizes:
            factor = size / native
            for how in WAYS:
                for name, plane in zip(names, coarsen_mask(planes, factor, how), strict=True):
                    add((name, how, size), measure(plane), size)

    def total(rows: list[tuple[float, float, float]]) -> list[float | int]:
        return [int(sum(r[0] for r in rows))] + [float(sum(r[i] for r in rows)) for i in (1, 2)]

    full = {name: total(per[(name, None, None)]) for name in names}
    classes: dict = {}
    for name in names:
        sharp = per[(name, None, None)]
        width_nm = full[name][2] / full[name][1] if full[name][1] > 0 else None
        classes[name] = {}
        for how in WAYS:
            classes[name][how] = {}
            for size in sizes:
                rows = per[(name, how, size)]
                sums = total(rows)
                entry: dict = {
                    "factor": size / native,
                    "count": sums[0],
                    "length_nm": sums[1],
                    "area_nm2": sums[2],
                    "width_px": None if width_nm is None else width_nm / size,
                }
                for i, level in enumerate(LEVELS):
                    entry[f"{level}_ratio"] = _ratio(sums[i], full[name][i])
                    kept = [r[i] / s[i] for r, s in zip(rows, sharp, strict=True) if s[i] > 0]
                    entry[f"{level}_per_tile"] = _quartiles(kept) if kept else None
                classes[name][how][f"{size:g}"] = entry
    return {
        "section": section,
        "nm_per_px": native,
        "pixel_nm": sizes,
        "tiles_used": len(tiles),
        "full_sharpness": {
            name: {"count": v[0], "length_nm": v[1], "area_nm2": v[2]} for name, v in full.items()
        },
        "classes": classes,
    }


def table(found: dict) -> str:
    """The ratios of one section's result as a short table, one block per crack class."""
    lines = [f"{found['section']}: {found['tiles_used']} tiles that do not overlap"]
    for name, ways in found["classes"].items():
        lines.append(f"\n{name}: ratio to full sharpness (count / length / area), width in pixels")
        lines.append(f"{'pixel nm':>9}  {'width px':>8}  {'averaging':^22}  {'sampling':^22}")

        def cell(entry: dict) -> str:
            ratios = (entry[f"{level}_ratio"] for level in LEVELS)
            return " ".join("   n/a" if r is None else f"{r:6.2f}" for r in ratios)

        for size, average in ways["average"].items():
            width = average["width_px"]
            shown = "n/a" if width is None else f"{width:.1f}"
            lines.append(
                f"{size:>9}  {shown:>8}  {cell(average):^22}  {cell(ways['sample'][size]):^22}"
            )
    return "\n".join(lines)


# --- other ways an image falls short (empty for now: the tests are written first) -----------

STREAK_LENGTH = 32
STRIPE_SMOOTHING = 16


def blur(image, sigma, *, count=False):
    return (image, 0.0) if count else image


def noise(image, sigma, rng=0, *, count=False):
    return (image, 0.0) if count else image


def low_contrast(image, share, *, count=False):
    return (image, 0.0) if count else image


def streaks(image, strength, *, count=False):
    return (image, 0.0) if count else image


def stripes(image, strength, rng=0, *, count=False):
    return (image, 0.0) if count else image


def conditions():
    return ()


def apply(image, condition, seed, nm_per_px=None, *, count=False):
    return (image, ()) if count else image


def _streaks_values(image, strength):
    return np.asarray(image, float)


def _stripe_pattern(width, strength, rng):
    return np.zeros(width)


def fitted_multiple(sigma, look):
    return 0.0
