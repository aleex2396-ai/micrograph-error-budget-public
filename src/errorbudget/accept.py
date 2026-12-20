"""Accept or return an incoming image, from properties measured on the image alone.

No label and no model is read: every function here is a pure function of one 8-bit image (the
pixel size is the one exception: it is read from the file or given). Each property recovers the
matching dial of `degrade.py` on built images (the tolerances are in `tests/test_accept.py` and
docs/image-quality.md, "Accepting or returning an image"), so that a limit set in a dial's own
units can be checked on a real image. Every estimator carries a version in `VERSIONS`; a change of
estimator changes its version.

The limits are the simulated ones of `limits.py`; this module only turns them into limits on what
is measured (`property_limits`) and sets a measurement against them (`verdict`).
"""

import json
import math
import warnings
from pathlib import Path

import numpy as np
import tifffile
from PIL import Image
from scipy import ndimage, optimize, signal, special

from errorbudget import checks, coarse_reading, cracks, degrade, paths

VERSIONS = {
    "pixel_size": "tiff-tags-1",
    "sharpness": "edge-erf-1",
    "noise": "flat-residual-1",
    "contrast": "class-medians-1",
    "grey_levels": "shared-with-checks-1",
    "stripes": "class-column-profile-2",
    "streaks": "inverse-trail-2",
}

# What each measured property is called, the kind of fault of `limits.KINDS` whose dial it
# recovers (None: it is tied to no dial), which way a limit points, and its unit.
PROPERTIES = {
    "pixel_size_nm": ("pixel size", "most", "nm"),
    "sharpness_px": ("blur", "most", "pixels"),
    "noise_grey": ("noise", "most", "grey levels"),
    "contrast_grey": ("low_contrast", "least", "grey levels"),
    "stripes_grey": ("stripes", "most", "grey levels"),
    "streaks_grey": ("streaks", "most", "grey levels"),
    "grey_levels_used": (None, "least", "levels"),
    "share_at_0": (None, "most", "of the pixels"),
    "share_at_255": (None, "most", "of the pixels"),
}
NAMES = {
    "pixel_size_nm": "pixel size",
    "sharpness_px": "sharpness (blur of the edges)",
    "noise_grey": "noise",
    "contrast_grey": "contrast",
    "stripes_grey": "stripes",
    "streaks_grey": "streaks",
    "grey_levels_used": "grey levels used",
    "share_at_0": "share of pixels at 0",
    "share_at_255": "share of pixels at 255",
}

# ---------------------------------------------------------------- A1. the pixel size

_UNIT_NM = {
    "nm": 1.0,
    "nanometer": 1.0,
    "nanometre": 1.0,
    "um": 1e3,
    "µm": 1e3,
    "\\u00b5m": 1e3,
    "micron": 1e3,
    "micrometer": 1e3,
    "micrometre": 1e3,
    "mm": 1e6,
    "cm": 1e7,
    "m": 1e9,
    "inch": 25.4e6,
    "in": 25.4e6,
}
_RESOLUTION_UNIT_NM = {2: 25.4e6, 3: 1e7}  # TIFF ResolutionUnit: 2 inch, 3 centimetre
_SAME_PIXEL = 1e-3  # sizes along the two axes that differ by more than this share are refused


def _rational(value) -> float | None:
    """A TIFF rational (numerator, denominator) or a plain number as a float."""
    if value is None:
        return None
    if isinstance(value, tuple | list):
        top, bottom = value
        return None if not bottom else float(top) / float(bottom)
    return float(value)


def pixel_size(path, given: float | None = None) -> float | None:
    """The pixel size in nanometres: `given` if given, else the file's own tags, else None.

    The tags are the TIFF `XResolution` and `YResolution` (pixels per unit) with the
    `ResolutionUnit` (inch or centimetre), or, for a file written by ImageJ, the same resolution
    with the `unit` its description holds (nm, um, mm ...). A file that says nothing, a unit that
    is not a length, and a file that is not a TIFF all give None. Sizes along the two axes that
    differ by more than one part in a thousand are refused with a ValueError that says both.
    (The `spacing` of an ImageJ description is the distance between slices of a stack, not the size
    of a pixel, and is not read.)
    """
    if given is not None:
        if not (math.isfinite(given) and given > 0):
            raise ValueError(f"the pixel size given must be more than 0 nm, not {given!r}")
        return float(given)
    try:
        with tifffile.TiffFile(path) as tif:
            page = tif.pages[0]
            tags = page.tags
            x = _rational(tags["XResolution"].value) if "XResolution" in tags else None
            y = _rational(tags["YResolution"].value) if "YResolution" in tags else None
            code = tags["ResolutionUnit"].value if "ResolutionUnit" in tags else 2
            unit = int(getattr(code, "value", code))
            made = tif.imagej_metadata or {}
    except (OSError, ValueError, tifffile.TiffFileError):
        return None
    ij_unit = str(made.get("unit", "")).strip()
    if ij_unit.lower() in _UNIT_NM or ij_unit in _UNIT_NM:
        per = _UNIT_NM.get(ij_unit, _UNIT_NM.get(ij_unit.lower()))
    elif unit in _RESOLUTION_UNIT_NM:
        per = _RESOLUTION_UNIT_NM[unit]
    else:
        return None
    if not x or not y or x <= 0 or y <= 0:
        return None
    along_x, along_y = per / x, per / y
    if abs(along_x - along_y) > _SAME_PIXEL * max(along_x, along_y):
        raise ValueError(
            f"the file gives unequal pixel sizes: {along_x:g} nm along x and {along_y:g} nm "
            "along y; give one with --nm-per-px"
        )
    return float(along_x)


# ---------------------------------------------------------------- the reading of an image


def _plane(image) -> np.ndarray:
    image = np.asarray(image)
    if image.ndim != 2 or image.dtype != np.uint8:
        raise ValueError(
            f"an 8-bit image of one plane is needed, not {image.dtype} with shape {image.shape}"
        )
    return image


def read_image(path) -> np.ndarray:
    """One 8-bit plane from a file (a TIFF or any format Pillow reads); anything else refused."""
    path = Path(path)
    if path.suffix.lower() in (".tif", ".tiff"):
        image = tifffile.imread(path)
    else:
        with Image.open(path) as opened:
            image = np.asarray(opened)
    return _plane(image)


# ---------------------------------------------------------------- A2. sharpness

EDGE_MARGIN = 10  # pixels kept clear of the image border for a profile
EDGE_HALF = 8.0  # a profile runs this many pixels to each side of the edge
EDGE_STEP = 0.5
EDGE_BLOCK = 8  # the steepest edge point of each block of this many pixels is kept
EDGE_REACH = 6.0  # an edge is as strong as the step in grey between points this far to either side
EDGE_MOST = 200  # the strongest this many are fitted
EDGE_SIDEWAYS = 4  # a profile is the mean of lines this many pixels either side, along the edge
EDGE_FEW = 10  # fewer edges than this: no sharpness


def _erf_edge(t, low, high, centre, sigma):
    return low + (high - low) * 0.5 * (1.0 + special.erf((t - centre) / (sigma * math.sqrt(2.0))))


def sharpness(image: np.ndarray) -> dict:
    """The standard deviation, in pixels, of the Gaussian blur at the edges between solid and pore.

    Solid and pore are split as `checks.bright_solid` splits them (Otsu). The edge points are the
    boundary pixels of the solid; the strongest point of each block of `EDGE_BLOCK` pixels is kept
    (the gradient is that of the image smoothed by 2 pixels) and the `EDGE_MOST` strongest of those
    are used. At each, a profile is read across the boundary along the grey-level gradient (cubic
    interpolation, the mean of 2 * EDGE_SIDEWAYS + 1 lines along the edge), and an error function
    is fitted to it; a fit that fails, hits its bounds or leaves a large residual is dropped. The
    median width of the fits is the sharpness. Returns `value` (None when fewer than `EDGE_FEW`
    edges were fitted, with the `reason`) and `edges`, the number used.
    """
    image = _plane(image)
    values = image.astype(float)
    solid = checks.bright_solid(image)
    smooth = ndimage.gaussian_filter(values, 2.0)
    gy, gx = np.gradient(smooth)
    strength = np.hypot(gx, gy)
    boundary = solid & ~ndimage.binary_erosion(solid)
    rows, cols = np.nonzero(boundary)
    keep = (
        (rows >= EDGE_MARGIN)
        & (rows < image.shape[0] - EDGE_MARGIN)
        & (cols >= EDGE_MARGIN)
        & (cols < image.shape[1] - EDGE_MARGIN)
    )
    rows, cols = rows[keep], cols[keep]
    if not len(rows):
        return {"value": None, "edges": 0, "reason": "no edge between solid and pore was found"}
    power = strength[rows, cols]
    block = (rows // EDGE_BLOCK) * (image.shape[1] // EDGE_BLOCK + 1) + cols // EDGE_BLOCK
    order = np.lexsort((-power, block))
    first = np.ones(len(order), bool)
    first[1:] = block[order][1:] != block[order][:-1]
    best = order[first]
    unit = np.stack([gy[rows[best], cols[best]], gx[rows[best], cols[best]]]) / power[best]
    reach = np.stack([rows[best] + EDGE_REACH * unit[0], cols[best] + EDGE_REACH * unit[1]])
    back = np.stack([rows[best] - EDGE_REACH * unit[0], cols[best] - EDGE_REACH * unit[1]])
    step = np.abs(
        ndimage.map_coordinates(smooth, reach, order=1, mode="nearest")
        - ndimage.map_coordinates(smooth, back, order=1, mode="nearest")
    )
    best = best[np.argsort(-step, kind="stable")][:EDGE_MOST]
    spline = ndimage.spline_filter(values, order=3, mode="nearest")
    t = np.arange(-EDGE_HALF, EDGE_HALF + EDGE_STEP / 2, EDGE_STEP)
    side = np.arange(-EDGE_SIDEWAYS, EDGE_SIDEWAYS + 1.0)
    found = []
    for k in best:
        y, x = float(rows[k]), float(cols[k])
        norm = float(power[k])
        if norm <= 0:
            continue
        ny, nx = gy[rows[k], cols[k]] / norm, gx[rows[k], cols[k]] / norm
        yy = y + ny * t[None, :] + nx * side[:, None]
        xx = x + nx * t[None, :] - ny * side[:, None]
        profile = ndimage.map_coordinates(
            spline, [yy, xx], order=3, mode="nearest", prefilter=False
        ).mean(0)
        fit = _fit_edge(t, profile)
        if fit is not None:
            found.append(fit)
    if len(found) < EDGE_FEW:
        return {
            "value": None,
            "edges": len(found),
            "reason": "no edge between solid and pore could be fitted"
            if not found
            else f"only {len(found)} edges could be fitted",
        }
    return {"value": float(np.median(found)), "edges": len(found)}


def _fit_edge(t: np.ndarray, profile: np.ndarray) -> float | None:
    """The width of the error function fitted to one profile, or None when the fit is not sound."""
    ends = (profile[:4].mean(), profile[-4:].mean())
    step = ends[1] - ends[0]
    if abs(step) < 8:
        return None
    start = (ends[0], ends[1], float(t[np.argmax(np.abs(np.gradient(profile)))]), 1.5)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", optimize.OptimizeWarning)
            popt, _ = optimize.curve_fit(_erf_edge, t, profile, p0=start, method="lm", maxfev=400)
    except (RuntimeError, ValueError):
        return None
    sigma = abs(float(popt[3]))
    if not 0.15 < sigma < 6.0 or abs(popt[2]) > 3.0:
        return None
    return sigma


# ---------------------------------------------------------------- A3. noise

NOISE_SMOOTHING = 1.0  # standard deviation of the fixed Gaussian, in pixels
NOISE_FLAT_SHARE = 0.4  # the flattest this share of the usable pixels is read
NOISE_SATURATION_REACH = 4  # pixels around one at 0 or 255 that are not read
NOISE_MOST_FRACTION = 0.01  # fewer usable pixels than this share of the image: no noise


def _residual_gain(sigma: float) -> float:
    """What the residual after a Gaussian smoothing of `sigma` keeps of white noise: the root of
    the sum of squares of the kernel (a one-pixel impulse less its smoothing)."""
    size = int(6 * sigma) | 1
    impulse = np.zeros((size, size))
    impulse[size // 2, size // 2] = 1.0
    kernel = impulse - ndimage.gaussian_filter(impulse, sigma, mode="constant")
    return float(np.sqrt((kernel**2).sum()))


def _unsaturated(image: np.ndarray, reach: int) -> np.ndarray:
    """Pixels with no pixel at 0 or at 255 within `reach` pixels (a square)."""
    cut = (image == 0) | (image == 255)
    return ~ndimage.binary_dilation(cut, structure=np.ones((3, 3), bool), iterations=reach)


def noise(image: np.ndarray) -> dict:
    """The standard deviation of independent noise, in grey levels (the dial of `degrade.noise`).

    The estimator is the robust residual method: the residual of the image after a Gaussian
    smoothing of `NOISE_SMOOTHING` pixels is, where the image is flat, the noise less what the
    smoothing took (`_residual_gain`); its spread is read as 1.4826 times the median absolute
    deviation (Hampel 1974), which one stray edge pixel does not move, and divided by that gain.
    Flat areas are the flattest `NOISE_FLAT_SHARE` of the pixels by the gradient of the image
    smoothed by 2 pixels, and only where no pixel within `NOISE_SATURATION_REACH` pixels is at 0 or
    255 (cut off, so that its noise is not the noise of the image). Noise that is correlated from
    pixel to pixel, as a microscope's often is, is read low. Returns `value` (None with a `reason`
    when too little is left to read) and `pixels`, the number read.
    """
    image = _plane(image)
    values = image.astype(float)
    usable = _unsaturated(image, NOISE_SATURATION_REACH)
    if usable.sum() < NOISE_MOST_FRACTION * image.size:
        return {
            "value": None,
            "pixels": 0,
            "reason": "no area is free of pixels at 0 and 255",
        }
    gy, gx = np.gradient(ndimage.gaussian_filter(values, 2.0))
    steep = np.hypot(gx, gy)
    flat = usable & (steep <= np.quantile(steep[usable], NOISE_FLAT_SHARE))
    flat &= ndimage.binary_erosion(usable, iterations=1)
    residual = (values - ndimage.gaussian_filter(values, NOISE_SMOOTHING))[flat]
    spread = 1.4826 * float(np.median(np.abs(residual - np.median(residual))))
    return {"value": spread / _residual_gain(NOISE_SMOOTHING), "pixels": int(flat.sum())}


# ---------------------------------------------------------------- A4. contrast


def contrast(image: np.ndarray, noise_grey: float | None = None) -> dict:
    """The median grey of solid less the median grey of pore, in grey levels (the split of
    `sharpness`), and `contrast_to_noise`: that over the noise of `noise_grey` (the reading of
    `noise` if not given; None if there is none)."""
    image = _plane(image)
    solid = checks.bright_solid(image)
    if not solid.any() or solid.all():
        return {
            "value": None,
            "contrast_to_noise": None,
            "reason": "the image has no solid, or no pore, to set against each other",
        }
    value = float(np.median(image[solid]) - np.median(image[~solid]))
    if noise_grey is None:
        noise_grey = noise(image)["value"]
    ratio = None if not noise_grey else value / noise_grey
    return {"value": value, "contrast_to_noise": ratio}


# ---------------------------------------------------------------- A5. grey levels


def grey_levels(image: np.ndarray) -> dict:
    """The number of grey levels used (by the rule of `checks.used_levels`) and the shares of the
    pixels at exactly 0 and at exactly 255."""
    image = _plane(image)
    counted = np.bincount(image.ravel(), minlength=256)
    return {
        "levels_used": int(checks.used_levels(counted).sum()),
        "share_at_0": float(counted[0] / counted.sum()),
        "share_at_255": float(counted[255] / counted.sum()),
    }


# ---------------------------------------------------------------- A6. stripes

STRIPE_READ = 4.0  # standard deviation, in columns, of the smoothing of the column profile
STRIPE_MOST_FRACTION = 0.5  # fewer columns than this share with usable rows: no stripes
STRIPE_CLASS_FRACTION = 0.9  # a class is read only if this share of the columns has rows of it
STRIPE_FEW_ROWS = 20  # a class gives a column's value only from this many rows


def _edge_clear(sigma: float | None) -> int:
    """Pixels to keep clear of an edge whose blur is `sigma`: three standard deviations and two
    more (2 pixels where the blur is not known)."""
    return 6 if sigma is None else int(min(14, max(3, math.ceil(3.0 * sigma) + 2)))


def _smoothing_gains(sigma: float) -> tuple[float, float]:
    """For a Gaussian smoothing along one axis: the sum of squares of the kernel, and the sum of
    squares of what the residual after it keeps (an impulse less the smoothing)."""
    size = int(8 * sigma) | 1
    impulse = np.zeros(size)
    impulse[size // 2] = 1.0
    kernel = ndimage.gaussian_filter1d(impulse, sigma, mode="constant")
    return float((kernel**2).sum()), float(((impulse - kernel) ** 2).sum())


def _flat_rows(solid: np.ndarray, reach: int, readable: np.ndarray) -> list[np.ndarray]:
    """The pixels of solid and of pore that lie `reach` pixels clear of the other class and are
    `readable` (clear of the cut-off at 0 and 255), the two classes in that order."""
    return [
        ndimage.binary_erosion(mask, iterations=reach, border_value=1) & readable
        for mask in (solid, ~solid)
    ]


def _column_profile(values: np.ndarray, flat: list[np.ndarray]) -> np.ndarray | None:
    """One value per column: how far the flat rows of solid and of pore (`_flat_rows`) in that
    column lie from their means over all columns, the two classes' deviations weighted by their
    rows. None when fewer than `STRIPE_MOST_FRACTION` of the columns have enough flat rows."""
    totals = np.zeros(values.shape[1])
    weights = np.zeros(values.shape[1])
    for inside in flat:
        rows = inside.sum(0)
        sums = (values * inside).sum(0)
        usable = rows >= STRIPE_FEW_ROWS
        if usable.sum() < STRIPE_CLASS_FRACTION * values.shape[1]:
            continue  # a class read in some columns only is set against a mean of its own, and
            # which columns it is read in can depend on the stripes (the cut-off at 0 does)
        mean = sums[usable].sum() / rows[usable].sum()
        deviation = sums / np.maximum(rows, 1) - mean
        totals += np.where(usable, rows * deviation, 0.0)
        weights += np.where(usable, rows, 0.0)
    have = weights > 0
    if have.sum() < STRIPE_MOST_FRACTION * values.shape[1]:
        return None
    profile = np.zeros(values.shape[1])
    profile[have] = totals[have] / weights[have]
    columns = np.arange(values.shape[1])
    return np.interp(columns, columns[have], profile[have])


def stripes(image: np.ndarray, edge_blur: float | None = None) -> dict:
    """The standard deviation across columns of the stripes, in grey levels (the dial of
    `degrade.stripes`: the same change down each whole column, smooth over about 16 columns).

    The image's own structure is taken out by reading each column only inside solid and inside pore
    (each eroded by the width an edge of blur `edge_blur` spreads over), and by setting each class
    against its own mean over all columns: a stripe moves every pixel of a column alike, structure
    does not (`_column_profile`). The profile is smoothed over `STRIPE_READ` columns (a stripe
    smooth over 16 keeps 98.5% of its spread, which is put back). What is left of high-frequency
    scatter, estimated from the part the smoothing took off, is subtracted as a variance, so that
    noise and fine structure do not read as stripes. Returns `value` (None, with a `reason`, when
    too few columns have flat rows).
    """
    image = _plane(image)
    flat = _flat_rows(
        checks.bright_solid(image),
        _edge_clear(edge_blur),
        _unsaturated(image, NOISE_SATURATION_REACH),
    )
    profile = _column_profile(image.astype(float), flat)
    if profile is None:
        return {"value": None, "reason": "too few columns hold flat rows of solid or of pore"}
    smooth = ndimage.gaussian_filter1d(profile, STRIPE_READ, mode="reflect")
    kept, left = _smoothing_gains(STRIPE_READ)
    scatter = float(np.var(profile - smooth)) / left  # the variance of what has no stripes
    spread = float(np.var(smooth)) - scatter * kept
    keeps = math.sqrt(degrade.STRIPE_SMOOTHING**2 / (degrade.STRIPE_SMOOTHING**2 + STRIPE_READ**2))
    return {"value": math.sqrt(max(spread, 0.0)) / math.sqrt(keeps)}


# ---------------------------------------------------------------- A7. streaks

STREAK_FEW_PIXELS = 8  # a run along a row counts only from this many pixels clear of its ends
STREAK_STARTING = 6  # the trail at the start of a run is the mean of its first this many pixels
STREAK_ROUNDS = 3  # rounds of putting the streak back and reading it again
STREAK_REWEIGHTS = 3  # fits made, each leaving out the pixels the one before could not explain
STREAK_OUTLIER = 4.0  # such a pixel lies this many robust standard deviations from the fit
STREAK_MOST = 100.0  # the strongest streak looked for, in grey levels


def _trail(image: np.ndarray, strength: float) -> tuple[np.ndarray, np.ndarray]:
    """The image with a streak of `strength` grey levels taken out, and the trail of that image:
    the exact inverse, row by row, of `degrade.streaks` before rounding, where `T[k] = d T[k-1] +
    step[k]`, `step[k]` is the pixel less the one before it and `Y = X + (strength / 255) T`."""
    b = strength / 255.0
    decay = math.exp(-1.0 / degrade.STREAK_LENGTH)
    step = np.zeros_like(image)
    step[:, 1:] = np.diff(image, axis=1)
    trail = signal.lfilter([1.0 / (1.0 + b)], [1.0, -(decay + b) / (1.0 + b)], step, axis=1)
    return image - b * trail, trail


def streaks(image: np.ndarray, edge_blur: float | None = None) -> dict:
    """The strength of the charging streaks, in grey levels (the dial of `degrade.streaks`).

    **Not used** by `measure` or the verdict while `STREAKS_MEASURED` is False (see there for why).

    A streak is a trail along the row after every step, by a known law. Inside a run of one class
    (solid or pore) along a row, at least `edge_clear` pixels from its ends, the true image is flat,
    so what the run holds above its own mean is the trail of the steps before it, dying away as
    `exp(-1 / STREAK_LENGTH)` for each pixel. The strength is the least-squares slope of the runs'
    deviations on that decay, started from the trail at the first pixels of each run. The trail is
    that of the image with the streak put back by the exact inverse of the law at the strength so
    far, and the reading is repeated `STREAK_ROUNDS` times. The trail is never read at the pixel
    it explains, so the image's own noise does not move it. The column profile of the stripes is
    taken off first, because a stripe is smooth along a row and would read as a trail. A negative
    reading is 0. Returns
    `value` (None with a `reason` when no run is long enough).
    """
    image = _plane(image)
    values = image.astype(float)
    solid = checks.bright_solid(image)
    reach = _edge_clear(edge_blur)
    change = solid[:, 1:] != solid[:, :-1]
    near = np.zeros(image.shape, bool)
    near[:, 1:] |= change
    near[:, :-1] |= change
    near = ndimage.binary_dilation(near, structure=np.ones((1, 3), bool), iterations=reach)
    run = np.zeros(image.shape, np.int64)
    run[:, 1:] = np.cumsum(change, axis=1)
    run += np.arange(image.shape[0])[:, None] * (image.shape[1] + 1)
    readable = _unsaturated(image, NOISE_SATURATION_REACH)
    inside = ~near & readable
    labels, columns = run[inside], np.nonzero(inside)[1]
    sizes = np.bincount(labels, minlength=run.max() + 1)
    long_enough = sizes[labels] >= STREAK_FEW_PIXELS
    if long_enough.sum() < 0.01 * image.size:
        return {"value": None, "reason": "no run of solid or of pore along a row is long enough"}
    wanted = inside.copy()
    wanted[inside] = long_enough
    labels, columns = labels[long_enough], columns[long_enough]
    # the pixels of a run follow one another, so a run is a segment of `labels`
    begins = np.flatnonzero(np.r_[True, labels[1:] != labels[:-1]])
    lengths = np.diff(np.r_[begins, len(labels)])
    decay = math.exp(-1.0 / degrade.STREAK_LENGTH)
    to_start = columns - np.repeat(columns[begins], lengths)  # pixels from the run's first pixel
    at = np.arange(len(labels)) - np.repeat(begins, lengths)  # place in the run, from 0
    tail = decay**to_start  # each run's tail, from its first pixel on
    early = np.where(at < STREAK_STARTING, decay ** (-to_start), 0.0)

    def about_run_mean(found: np.ndarray, weight: np.ndarray) -> np.ndarray:
        """`found` less the mean of its run, each pixel counted by `weight`."""
        total = np.add.reduceat(weight, begins)
        means = np.add.reduceat(weight * found, begins) / np.maximum(total, 1e-12)
        return found - np.repeat(means, lengths)

    flat = _flat_rows(solid, reach, readable)

    def stripes_of(clean: np.ndarray) -> np.ndarray:
        profile = _column_profile(clean, flat)
        if profile is None:
            return np.zeros(image.shape[1])
        return ndimage.gaussian_filter1d(profile, STRIPE_READ, mode="reflect")

    # a stripe is the same in every row and smooth along it, so it would read as a trail: the
    # stripes are read first from the image, then from the image less the trail found, and taken off
    stripe = stripes_of(values)
    strength = 0.0
    for _ in range(STREAK_ROUNDS):
        free = values - stripe
        trail = _trail(free, strength)[1][wanted]
        start = np.add.reduceat(trail * early, begins) / STREAK_STARTING
        shape = np.repeat(start, lengths) * tail
        seen = free[wanted]
        weight = np.ones(len(labels))
        for _ in range(STREAK_REWEIGHTS):
            shape_gap = about_run_mean(shape, weight)
            room = float((weight * shape_gap**2).sum())
            if room <= 1e-9:
                return {"value": None, "reason": "no step along the rows leaves a trail to read"}
            seen_gap = about_run_mean(seen, weight)
            slope = float((weight * seen_gap * shape_gap).sum()) / room
            left = seen_gap - slope * shape_gap
            reach_of_noise = STREAK_OUTLIER * 1.4826 * float(np.median(np.abs(left)))
            weight = (np.abs(left) <= max(reach_of_noise, 1e-9)).astype(float)
        strength = float(min(max(255.0 * slope, 0.0), STREAK_MOST))
        stripe = stripes_of(values - strength / 255.0 * _trail(free, strength)[1])
    return {"value": strength}


# ---------------------------------------------------------------- A8. everything measured at once

STREAKS_MEASURED = False
"""Streaks are not measured. The estimator `streaks` stays in the module, **unused by `measure`, the
verdict and the baseline**: on built images it did not hold its tolerance (under 2 grey levels with
no streak, within 25% with one) on denser, blurrier or low-contrast images (docs/image-quality.md,
"Accepting or returning an image"). The result says "streaks: not measured", the verdict lists them
apart as not checked and gives no streak reason, and the limits file's streak entry is never a limit
checked; only setting this to True (as the tests do, to show it) brings the reading back."""
STREAKS_WHY = (
    "the reading did not hold its tolerance on denser, blurrier or low-contrast built images"
)


def _versions() -> dict:
    """The version of each estimator that is used."""
    return {k: v for k, v in VERSIONS.items() if k != "streaks" or STREAKS_MEASURED}


def measure(image: np.ndarray, nm_per_px: float | None = None) -> dict:
    """Every property of one 8-bit image, with the version of each estimator.

    `nm_per_px` is the pixel size in nanometres (`pixel_size`), None if it is not known. Each
    property is `{"value": number or None, ...}`; a value of None comes with a `reason`. The keys
    are those of `PROPERTIES`, and `contrast_to_noise`, which is tied to no limit.
    """
    image = _plane(image)
    edges = sharpness(image)
    grain = noise(image)
    levels = grey_levels(image)
    hold = contrast(image, grain["value"])
    blur = edges["value"]
    out = {
        "pixel_size_nm": (
            {"value": float(nm_per_px)}
            if nm_per_px is not None
            else {"value": None, "reason": "pixel size not given"}
        ),
        "sharpness_px": edges,
        "noise_grey": grain,
        "contrast_grey": {k: v for k, v in hold.items() if k != "contrast_to_noise"},
        "contrast_to_noise": {"value": hold["contrast_to_noise"]},
        "stripes_grey": stripes(image, blur),
        "streaks_grey": (
            streaks(image, blur) if STREAKS_MEASURED else {"value": None, "reason": "not measured"}
        ),
        "grey_levels_used": {"value": levels["levels_used"]},
        "share_at_0": {"value": levels["share_at_0"]},
        "share_at_255": {"value": levels["share_at_255"]},
    }
    if hold["value"] is None:
        out["contrast_to_noise"]["reason"] = hold["reason"]
    elif hold["contrast_to_noise"] is None:
        out["contrast_to_noise"]["reason"] = "the noise could not be measured"
    out["versions"] = _versions()
    return out


# ---------------------------------------------------------------- C. limits on what is measured

LIMIT_SECTIONS = ("initial", "cycled")
"""The sections that set a limit (docs/analysis-plan.md, section 2); the stored one sets none."""
BASELINE_FILE = "accept-baseline"
LIMITS_FILE = "limits"
DATA_CHECKS_FILE = "data-checks"


def _dial_strength(entry: dict | None) -> float | None:
    """The dial strength a limits-file entry allows: the strength it names; 0 where even the weakest
    strength read failed (`below`: nothing weaker was read, so no more of the fault than the
    published images hold); None where the file has no entry or no limit."""
    if not entry:
        return None
    status = entry["asked"]["status"]
    if status == "none":
        return None
    if status == "below":
        return 0.0
    return float(entry["asked"]["strength"])


def _published(baseline: dict | None, prop: str, how) -> float | None:
    """The reference value of a property among the published sections of `baseline`: the least
    faulty of them (`how` is `min` or `max` of their medians)."""
    if not baseline:
        return None
    values = [
        baseline["sections"][s]["properties"][prop]["median"]
        for s in LIMIT_SECTIONS
        if s in baseline["sections"]
        and baseline["sections"][s]["properties"].get(prop, {}).get("median") is not None
    ]
    return how(values) if values else None


def property_limits(kinds: dict, baseline: dict | None, data_checks: dict | None) -> dict:
    """Limits on what is measured, from the limits file's `kinds`, a recorded baseline and the
    data checks. A property with no entry here is not checked.

    A limit in dial units becomes a limit on the property by measuring the published images
    themselves (`baseline`, from the initial and cycled sections only, the least faulty of the two):
    blur and noise are the root of (the published value squared plus the dial limit squared);
    contrast is the published contrast times (1 - the contrast limit); stripes and streaks are the
    dial limit itself; the pixel size is the limit itself in nanometres. Where the file says
    `below` (even the weakest strength read failed) the dial limit is 0, so a limit is the published
    value itself (for stripes, streaks and pixel size too). Grey levels used and the shares at 0 are
    worse-than-every-published-section limits from `data_checks` (the initial and cycled sections);
    the share at 255, which the data checks do not hold, is the largest mean share of the baseline.
    """
    out: dict = {}

    def put(prop: str, limit: float, dial, rule: str) -> None:
        kind, way, unit = PROPERTIES[prop]
        out[prop] = {
            "limit": float(limit),
            "direction": way,
            "kind": kind,
            "unit": unit,
            "dial": dial,
            "rule": rule,
        }

    def published(prop: str, kind: str, how) -> float | None:
        """The published value, None with no baseline at all; a baseline that holds none for a
        property whose limit needs it is an error, never a limit left out."""
        found = _published(baseline, prop, how)
        if baseline is not None and found is None:
            raise ValueError(
                f"{BASELINE_FILE}.json gives no published {NAMES[prop]}: the limit on {kind} "
                "cannot be applied"
            )
        return found

    for prop, (kind, _, _) in PROPERTIES.items():
        if kind is None:
            continue
        dial = _dial_strength(kinds.get(kind))
        if dial is None or (prop == "streaks_grey" and not STREAKS_MEASURED):
            continue
        below = kinds[kind]["asked"]["status"] == "below"
        if prop == "pixel_size_nm":
            if below:
                native = published(prop, kind, min)
                if native is not None:
                    put(prop, native, 0.0, "the published pixel size; the file says below")
            else:
                put(prop, dial, dial, "the limit itself")
        elif prop in ("sharpness_px", "noise_grey"):
            ref = published(prop, kind, min)
            if ref is not None:
                put(
                    prop,
                    math.hypot(ref, dial),
                    dial,
                    f"the root of (the published {ref:.3g} squared plus {dial:g} squared)",
                )
        elif prop == "contrast_grey":
            ref = published(prop, kind, max)
            if ref is not None:
                put(prop, ref * (1.0 - dial), dial, f"the published {ref:.3g} times (1 - {dial:g})")
        else:  # stripes, streaks
            if below:
                ref = published(prop, kind, min)
                if ref is not None:
                    put(prop, ref, 0.0, "the published value; the file says below")
            else:
                put(prop, dial, dial, "the limit itself")
    if data_checks:
        read = [
            data_checks["grey_levels"][s]
            for s in LIMIT_SECTIONS
            if s in data_checks.get("grey_levels", {})
        ]
        if read:
            put(
                "grey_levels_used",
                min(r["levels_used"] for r in read),
                None,
                "the fewest grey levels any published section uses (data-checks)",
            )
            put(
                "share_at_0",
                max(r["share_at_0"] for r in read),
                None,
                "the largest share at 0 of any published section (data-checks)",
            )
    cut = _published_mean(baseline, "share_at_255")
    if cut is not None:
        put(
            "share_at_255",
            cut,
            None,
            "the largest mean share at 255 of any published section (baseline)",
        )
    return out


def _published_mean(baseline: dict | None, prop: str) -> float | None:
    if not baseline:
        return None
    values = [
        baseline["sections"][s]["properties"][prop]["mean"]
        for s in LIMIT_SECTIONS
        if s in baseline["sections"]
        and baseline["sections"][s]["properties"].get(prop, {}).get("mean") is not None
    ]
    return max(values) if values else None


# ---------------------------------------------------------------- C13. the verdict


def _figure(value: float) -> str:
    return f"{value:.3g}"


STRIPES_MOVE = ("sharpness_px", "contrast_grey")
STRIPES_MOVE_AT = 10.0  # grey levels of stripes from which they are said to move those readings
STRIPES_WARNING = (
    " Stripes of this image also move this reading (by up to 13% at 20 grey levels of stripes)."
)
"""On built images stripes of 20 grey levels moved the sharpness read by 13% and the contrast by
4% (tests/test_accept.py, the pairs not asserted)."""


def verdict(measured: dict, limits: dict) -> dict:
    """Accept an image when every property is within its limit; otherwise return it, with one
    reason (a sentence) for each broken limit.

    `measured` is `measure`'s result and `limits` is `property_limits`'s. No pixel size is a
    reason to return. A property that has a limit but that the image cannot give is a reason to
    return, never a pass. A property with no limit is listed in `not_checked`, apart, and is never
    counted as within its limit; an image for which no property could be checked at all is
    returned. Returns `verdict` ("accepted" or "returned"), `reasons`, `within`, `not_checked`.
    """
    reasons: list[str] = []
    within: list[str] = []
    not_checked: list[dict] = []
    checked = 0
    if measured["pixel_size_nm"]["value"] is None:
        reasons.append(
            "Pixel size not given: pass it with --nm-per-px or use a file that holds it, "
            "because every limit is in nanometres or in pixels of a known size."
        )
    for prop, (_, way, unit) in PROPERTIES.items():
        entry = limits.get(prop)
        found = measured[prop]
        if entry is None or (prop == "streaks_grey" and not STREAKS_MEASURED):
            why = found.get("reason") if found["value"] is None else None
            not_checked.append(
                {"property": prop, "why": why or "the limits file gives no limit for it"}
            )
            continue
        checked += 1
        name = NAMES[prop]
        value = found["value"]
        fault = entry["kind"] or "a property tied to no dial"
        if value is None:
            if prop != "pixel_size_nm":
                reasons.append(
                    f"{name.capitalize()} could not be measured ({found['reason']}); the limit "
                    f"is {_figure(entry['limit'])} {unit} ({fault}), and an image that cannot give "
                    "it is returned."
                )
            continue
        broken = value > entry["limit"] if way == "most" else value < entry["limit"]
        if broken:
            reason = (
                f"{name.capitalize()} is {_figure(value)} {unit}, "
                f"{'above' if way == 'most' else 'below'} the limit of {_figure(entry['limit'])} "
                f"{unit} (a limit on {fault}: {entry['rule']})."
            )
            stripes_read = measured["stripes_grey"]["value"]
            if (
                prop in STRIPES_MOVE
                and stripes_read is not None
                and stripes_read >= STRIPES_MOVE_AT
            ):
                reason += STRIPES_WARNING
            reasons.append(reason)
        else:
            within.append(prop)
    if checked == 0:
        reasons.append("No limit could be checked: the limits file gave none for this image.")
    return {
        "verdict": "returned" if reasons else "accepted",
        "reasons": reasons,
        "within": within,
        "not_checked": not_checked,
    }


# ---------------------------------------------------------------- D. the commands


def read_limits(path=None) -> dict:
    """The limits on what is measured, for the limits file at `path` (default: `limits.json` in the
    results folder) and, in its folder, `accept-baseline.json` and `data-checks.json`. A file that
    is not there is not an error: its properties are not checked. A limits file that is not the
    record of a finished run is refused (ValueError), and so is one that gives a dial limit when
    the baseline that turns it into a limit on what is measured is not there: nothing is judged
    on limits that cannot be applied."""
    file = Path(paths.RESULTS / f"{LIMITS_FILE}.json" if path is None else path)

    def load(name: str, unwrap: bool) -> dict | None:
        target = file.parent / f"{name}.json"
        if not target.is_file():
            return None
        found = json.loads(target.read_text(encoding="utf-8"))
        if unwrap:
            if found.get("exit_code", 0) != 0 or found.get("result") is None:
                raise ValueError(f"{target.name} is not the record of a finished run")
            return found["result"]
        return found

    if not file.is_file():
        return {}
    record = json.loads(file.read_text(encoding="utf-8"))
    if record.get("exit_code", 0) != 0 or record.get("result") is None:
        raise ValueError(f"{file.name} is not the record of a finished run")
    kinds = record["result"]["kinds"]
    baseline = load(BASELINE_FILE, True)
    if baseline is None and any(_dial_strength(kind) is not None for kind in kinds.values()):
        raise ValueError(
            f"{file.name} is here but {BASELINE_FILE}.json is not: the limits cannot be turned "
            "into limits on what is measured; run accept-baseline first"
        )
    return property_limits(kinds, baseline, load(DATA_CHECKS_FILE, False))


def check_image(path, nm_per_px: float | None = None, limits_path=None) -> dict:
    """Read one image file, measure it and set it against the limits. Writes nothing."""
    image = read_image(path)
    size = pixel_size(path, nm_per_px)
    measured = measure(image, size)
    limits = read_limits(limits_path)
    return {
        "image": Path(path).name,
        "measured": measured,
        "limits": limits,
        **verdict(measured, limits),
    }


def report(result: dict) -> str:
    """What `errorbudget accept` prints: each measurement beside its limit, then the verdict."""
    lines = [f"Image {result['image']}"]
    for prop, found in result["measured"].items():
        if prop == "versions":
            continue
        name = NAMES.get(prop, prop.replace("_", " "))
        if prop == "streaks_grey" and not STREAKS_MEASURED:
            lines.append(f"  {name}: not measured ({STREAKS_WHY})")
            continue
        shown = (
            "could not be measured: " + found["reason"]
            if found["value"] is None
            else (_figure(found["value"]))
        )
        entry = result["limits"].get(prop)
        limit = (
            "no limit (not checked)"
            if entry is None
            else f"limit {'at most' if entry['direction'] == 'most' else 'at least'} "
            f"{_figure(entry['limit'])}"
        )
        lines.append(f"  {name:<32} {shown:<24} {limit}")
    lines.append(f"Verdict: {result['verdict']}")
    lines += [f"  - {reason}" for reason in result["reasons"]]
    for item in result["not_checked"]:
        lines.append(f"  not checked: {NAMES[item['property']]} ({item['why']})")
    return "\n".join(lines)


def baseline(sections: list[str]) -> dict:
    """Measure the non-overlapping tiles of the named sections (images only: no label is read) and
    summarize each property of each section by its median, mean, least and most over the tiles.

    The stored section sets no limit (docs/analysis-plan.md, section 2) and is refused before
    anything is read. The tiles are `coarse_reading._not_overlapping`'s.
    """
    refused = [s for s in sections if s not in LIMIT_SECTIONS]
    if refused:
        raise ValueError(
            f"{', '.join(refused)}: only {' and '.join(LIMIT_SECTIONS)} set a limit for imaging "
            "(docs/analysis-plan.md, section 2); the stored section sets none"
        )
    out: dict = {}
    for section in sections:
        native = cracks.SECTIONS[section].nm_per_px
        tiles = coarse_reading._not_overlapping(section)
        rows = [measure(cracks.tile_image(tile), native) for tile in tiles]
        properties: dict = {}
        for prop in rows[0]:
            if prop == "versions":
                continue
            got = [r[prop]["value"] for r in rows if r[prop]["value"] is not None]
            properties[prop] = {
                "measured_tiles": len(got),
                "median": float(np.median(got)) if got else None,
                "mean": float(np.mean(got)) if got else None,
                "least": float(np.min(got)) if got else None,
                "most": float(np.max(got)) if got else None,
            }
        out[section] = {"nm_per_px": native, "tiles": len(tiles), "properties": properties}
    return {"sections": out, "versions": _versions()}
