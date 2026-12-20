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

Below `coarsen` are five other ways an image falls short, each a function from an image to an 8-bit
image of the same shape with one dial (see "Other ways an image falls short" in
docs/image-quality.md): `blur`, `noise`, `low_contrast`, `streaks` and `stripes`. All five are
simulations: nothing here is a measurement of a microscope.
"""

from typing import NamedTuple

import numpy as np
from scipy import ndimage, signal

from errorbudget import cracks
from errorbudget.measure import DEFAULT_LENGTH, measure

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


def labels_against_themselves(
    section: str, pixel_nm=PIXEL_NM, length: str = DEFAULT_LENGTH
) -> dict:
    """Measure the section's published labels at coarser pixels against the same labels sharp.

    Only the labelled tiles that do not overlap are used (the rule `train.score` uses). Each class
    and the union of the three ("any") is coarsened both ways to each pixel size, measured, and
    converted to nanometres: length times the pixel size, area times its square. Count, length and
    area are summed over tiles and reported with their ratio to the sum at full sharpness, and the
    spread of the per-tile ratios over tiles that have any of that quantity at full sharpness.
    `width_px` is the typical crack width, in pixels of that size, taken from the sharp labels.
    `length` names how the length is measured (`measure.LENGTHS`).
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
            add((name, None, None), measure(plane, length=length), native)
        for size in sizes:
            factor = size / native
            for how in WAYS:
                for name, plane in zip(names, coarsen_mask(planes, factor, how), strict=True):
                    add((name, how, size), measure(plane, length=length), size)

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


# --- other ways an image falls short ---------------------------------------------------------
#
# Each function works in floating point and rounds half away from zero at the end, then keeps the
# result within 0 to 255. With count=True it returns (image, share) where share is the share of
# pixels the keeping-within-range changed (their rounded value was below 0 or above 255). A dial of
# zero returns a copy of the input as it is (same type, bit for bit) and a share of 0.

STREAK_LENGTH = 32
"""How far a streak's trail reaches: it falls to 1/e of its start over this many pixels."""
STRIPE_SMOOTHING = 16
"""Width in columns of the smoothing of the stripe pattern (a Gaussian's standard deviation)."""


def _plane(image: np.ndarray) -> np.ndarray:
    image = np.asarray(image)
    if image.ndim != 2:
        raise ValueError(f"an image has two axes, not {image.ndim}")
    return image


def _dial(value: float, name: str, top: float | None = None) -> float:
    if not value >= 0 or (top is not None and value > top):
        limit = "0 or more" if top is None else f"between 0 and {top:g}"
        raise ValueError(f"{name} must be {limit}, not {value!r}")
    return float(value)


def _finish(values: np.ndarray, count: bool):
    """Round half away from zero, keep within 0 to 255; with `count`, also the share cut off."""
    rounded = np.sign(values) * np.floor(np.abs(values) + 0.5)
    out = np.clip(rounded, 0, 255).astype(np.uint8)
    if not count:
        return out
    return out, float(np.mean((rounded < 0) | (rounded > 255)))


def _untouched(image: np.ndarray, count: bool):
    return (image.copy(), 0.0) if count else image.copy()


def blur(image: np.ndarray, sigma: float, *, count: bool = False):
    """The image blurred by a further Gaussian of standard deviation `sigma` pixels.

    Borders reflect (the edge pixel is repeated outward). Blurring by a, then by b, is blurring by
    sqrt(a^2 + b^2). Blurring never leaves the range of the image, so nothing is cut off.
    """
    image = _plane(image)
    if not _dial(sigma, "sigma"):
        return _untouched(image, count)
    return _finish(ndimage.gaussian_filter(image.astype(float), sigma, mode="reflect"), count)


def noise(image: np.ndarray, sigma: float, rng: np.random.Generator | int = 0, *, count=False):
    """The image plus independent Gaussian noise of standard deviation `sigma` grey levels.

    `rng` is a NumPy generator, used as it is (so it moves on), or a seed. One draw is made,
    `rng.normal(0, sigma, image.shape)`, row by row. Where the image is already black, half of the
    noise falls below 0 and is cut off; `count` says how much.
    """
    image = _plane(image)
    if not _dial(sigma, "sigma"):
        return _untouched(image, count)
    rng = rng if isinstance(rng, np.random.Generator) else np.random.default_rng(rng)
    return _finish(image + rng.normal(0.0, sigma, image.shape), count)


def low_contrast(image: np.ndarray, share: float, *, count: bool = False):
    """Every grey level pulled towards the image's mean by `share` (0 to 1) of its distance.

    The mean is kept, and a difference between two levels shrinks to (1 - share) of itself.
    Nothing leaves the range of the image, so nothing is cut off.
    """
    image = _plane(image)
    if not _dial(share, "share", top=1):
        return _untouched(image, count)
    values = image.astype(float)
    mean = values.mean()
    return _finish(mean + (1 - share) * (values - mean), count)


def _streaks_values(image: np.ndarray, strength: float) -> np.ndarray:
    """The image plus its streaks, before rounding and before being kept within 0 to 255."""
    values = np.asarray(image, float)
    step = np.zeros_like(values)
    step[:, 1:] = np.diff(values, axis=1)  # step[:, j]: pixel j less the pixel before it
    # trail[k] = sum over j <= k of strength * step[j] / 255 * exp(-(k - j) / LENGTH), as a filter
    # that only looks backwards along the row: trail[k] = trail[k - 1] * exp(-1 / LENGTH) + a[k].
    decay = np.exp(-1.0 / STREAK_LENGTH)
    trail = signal.lfilter([1.0], [1.0, -decay], strength * step / 255.0, axis=1)
    return values + trail


def streaks(image: np.ndarray, strength: float, *, count: bool = False):
    """Charging streaks along each scan row, in grey levels.

    At every pixel the step is its grey level less that of the pixel before it, in the same row. A
    step leaves a trail from the pixel after it onward, along the row: `strength` times the step's
    height as a share of 255, dying away as exp(-distance / STREAK_LENGTH). A rise leaves a bright
    trail, a fall a dark one, and the trails of all earlier steps in the row add. A pixel before
    every step of its row, and every pixel of a row without a step, is not changed.
    """
    image = _plane(image)
    if not _dial(strength, "strength"):
        return _untouched(image, count)
    return _finish(_streaks_values(image, strength), count)


def _stripe_pattern(width: int, strength: float, rng: np.random.Generator) -> np.ndarray:
    """One value per column: seeded white noise smoothed along the columns, with mean 0 and a
    standard deviation across the columns of `strength`."""
    pattern = ndimage.gaussian_filter1d(rng.normal(size=width), STRIPE_SMOOTHING, mode="reflect")
    pattern = pattern - pattern.mean()
    spread = pattern.std()
    return pattern * (strength / spread) if spread > 0 else np.zeros(width)


def stripes(
    image: np.ndarray, strength: float, rng: np.random.Generator | int = 0, *, count: bool = False
):
    """Ion-milling stripes: the same change down each whole column, in grey levels.

    The column-to-column pattern is seeded white noise smoothed over STRIPE_SMOOTHING columns, set
    to mean 0 and to a standard deviation across columns of exactly `strength` before rounding.
    An image narrower than two columns has no spread across columns and is refused.
    """
    image = _plane(image)
    if image.shape[1] < 2:
        raise ValueError(f"stripes need at least two columns, not {image.shape[1]}")
    if not _dial(strength, "strength"):
        return _untouched(image, count)
    rng = rng if isinstance(rng, np.random.Generator) else np.random.default_rng(rng)
    pattern = _stripe_pattern(image.shape[1], strength, rng)
    return _finish(image + pattern[None, :], count)


def fitted_multiple(sigma: float, look) -> float:
    """A blur of `sigma` pixels as a multiple of the section's fitted blur.

    The fitted blur is `look.blur.narrow` (from `appearance.fit_look`): the standard deviation, in
    pixels of the section's own grid, of the narrow Gaussian that carries most of the microscope's
    blur. The wide part of the fit, which carries the share `look.blur.tail`, is not counted.
    """
    return float(sigma) / look.blur.narrow


# --- the list of conditions --------------------------------------------------------------------


class Step(NamedTuple):
    function: str
    """One of COARSEN, or the name of a function above."""
    strength: float


class Condition(NamedTuple):
    name: str
    steps: tuple[Step, ...]
    """Applied in this order, each to the result of the one before."""


COARSEN = "coarsen"
FUNCTIONS = {
    "blur": blur,
    "noise": noise,
    "low_contrast": low_contrast,
    "streaks": streaks,
    "stripes": stripes,
}
STRENGTHS = {
    "blur": (0.5, 1, 2),
    "noise": (5, 10, 20),
    "low_contrast": (0.25, 0.5, 0.75),
    "streaks": (10, 20, 40),
    "stripes": (5, 10, 20),
}
"""The three strengths of each, in the function's own units. Fixed before any model read a degraded
image: blur in pixels, noise, streaks and stripes in grey levels, low contrast as a share."""
PAIRS = (
    ((COARSEN, 45), ("noise", 10)),
    ((COARSEN, 45), ("blur", 1)),
    (("streaks", 20), ("noise", 10)),
)
"""Pairs, in the order applied: coarser pixels with noise, coarser pixels with blur, streaks with
noise. A step after coarsening works on the coarsened grid, in its pixels."""


def _name(steps: tuple[Step, ...]) -> str:
    return "+".join(f"{s.function.replace('_', '-')}-{s.strength:g}" for s in steps)


def _condition(*steps: tuple[str, float]) -> Condition:
    made = tuple(Step(function, strength) for function, strength in steps)
    return Condition(_name(made), made)


def conditions() -> tuple[Condition, ...]:
    """The fixed list: three strengths of each of the five, then the three pairs."""
    singles = [_condition((f, s)) for f, strengths in STRENGTHS.items() for s in strengths]
    return tuple(singles + [_condition(*pair) for pair in PAIRS])


def apply(
    image: np.ndarray,
    condition: Condition,
    seed: int,
    nm_per_px: float | None = None,
    *,
    count: bool = False,
):
    """The image under one condition, step by step. The same seed gives the same image.

    Each step that draws random numbers has a generator of its own, made from `seed` and the step's
    place, so changing one step does not change another's draw. A coarsening step needs the pixel
    size of the image, `nm_per_px`, to turn nanometres into a factor; it makes the image smaller and
    leaves it unrounded, and the step after it rounds. With `count` the result is (image, shares),
    one share cut off per step in order (0.0 for coarsening).
    """
    generators = [
        np.random.default_rng(child)
        for child in np.random.SeedSequence(seed).spawn(len(condition.steps))
    ]
    shares = []
    for step, rng in zip(condition.steps, generators, strict=True):
        if step.function == COARSEN:
            if nm_per_px is None:
                raise ValueError(f"{condition.name} coarsens: give the pixel size in nm_per_px")
            image = coarsen(image, step.strength / nm_per_px)
            shares.append(0.0)
            continue
        function = FUNCTIONS[step.function]
        extra = (rng,) if step.function in ("noise", "stripes") else ()
        image, share = function(image, step.strength, *extra, count=True)
        shares.append(share)
    return (image, tuple(shares)) if count else image
