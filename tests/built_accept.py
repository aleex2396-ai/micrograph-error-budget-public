"""Images built by hand for the tests of `accept`; none reads a real image, a label or a model.

`image` makes bright discs on a dark ground, each of a known grey level, with a known blur and a
known noise. Sharp edges are blurred by a Gaussian of `blur` pixels, noise of `noise` grey levels is
added and the result is rounded to 8 bits, so the image's own blur is `blur`, its own noise is the
root of `noise` squared and 1/12 (rounding) and its contrast is the difference of the two levels.
"""

import math

import numpy as np
from scipy import ndimage

SOLID, PORE = 180, 60
BLUR, NOISE = 1.0, 4.0


def own_noise(noise: float = NOISE) -> float:
    """The noise the image holds: what was added and what rounding to 8 bits adds (1/12)."""
    return math.sqrt(noise**2 + 1 / 12)


def image(
    size: int = 512,
    seed: int = 1,
    blur: float = BLUR,
    noise: float = NOISE,
    solid: float = SOLID,
    pore: float = PORE,
    discs: int | None = None,
    radius: tuple[float, float] = (14, 40),
) -> np.ndarray:
    """Bright discs (radius `radius` pixels, grey level `solid`) on a dark ground (`pore`).

    A `pore` below 0 is cut off at 0 once the blur and the noise are added, as the published images
    have about 29% of their pixels at exactly 0 (`image(size, pore=-4)` has 28% to 34%)."""
    rng = np.random.default_rng(seed)
    field = np.full((size, size), float(pore))
    for _ in range(discs if discs is not None else max(4, int(size * size / 4000))):
        y, x = rng.uniform(0, size, 2)
        size_of_disc = rng.uniform(*radius)
        top, left = max(0, math.floor(y - size_of_disc)), max(0, math.floor(x - size_of_disc))
        bottom, right = math.ceil(y + size_of_disc) + 1, math.ceil(x + size_of_disc) + 1
        rows, cols = np.ogrid[top:bottom, left:right]  # only the square the disc can touch
        inside = (rows - y) ** 2 + (cols - x) ** 2 <= size_of_disc**2
        field[top:bottom, left:right][inside[: size - top, : size - left]] = solid
    if blur:
        field = ndimage.gaussian_filter(field, blur, mode="reflect")
    if noise:
        field = field + rng.normal(0.0, noise, field.shape)
    return np.clip(np.floor(field + 0.5), 0, 255).astype(np.uint8)
