"""A stand-in for the three files of the second electrode image, built by hand for the tests.

No real image is read. `discs` draws bright and middle-grey discs on a dark ground, so the drawn
share of each class is known exactly. `lay` writes the three files under the published names,
the segmentation in three colours whose own brightness is not the order of the greys in the
image (so a rule that read the colours' brightness would fail), and returns the `Published` values
the loader is then told to expect for them (their real MD5s, shapes and types).
"""

import math
from pathlib import Path

import numpy as np
import tifffile
from PIL import Image
from scipy import ndimage

from errorbudget import fetch, nmc811

GROUND, MIDDLE, BRIGHT = 40, 120, 210
"""The grey of the dark ground (the pore), of the middle discs and of the bright discs."""
COLOURS = {  # the colour the stand-in segmentation gives each class
    "pore": (250, 220, 20),
    "dim": (10, 60, 200),
    "bright": (180, 20, 90),
}


def discs(
    size: int = 96, per_side: int = 3, two_levels: bool = False
) -> tuple[np.ndarray, np.ndarray, int]:
    """Discs on a grid, none touching: a middle one and a bright one alternately (all bright with
    `two_levels`).

    Returns the image (8 bits, blurred by 1 pixel and with noise of 4 grey levels, as a real image
    is: a histogram of three bare levels has no one Otsu threshold), the class of each pixel as it
    was drawn (0 ground, 1 middle disc, 2 bright disc) and the sum of the discs' circumferences in
    pixels.
    """
    cell = size // per_side
    radius = cell * 0.3
    yy, xx = np.mgrid[0:size, 0:size]
    drawn = np.zeros((size, size), np.uint8)
    for row in range(per_side):
        for col in range(per_side):
            inside = (yy - (row + 0.5) * cell) ** 2 + (xx - (col + 0.5) * cell) ** 2 <= radius**2
            drawn[inside] = 2 if two_levels else 1 + (row + col) % 2
    field = np.select([drawn == 0, drawn == 1], [GROUND, MIDDLE], BRIGHT).astype(float)
    field = ndimage.gaussian_filter(field, 1.0) + np.random.default_rng(1).normal(0, 4, field.shape)
    image = np.clip(np.floor(field + 0.5), 0, 255).astype(np.uint8)
    return image, drawn, round(per_side**2 * 2 * math.pi * radius)


def ground_share(drawn: np.ndarray) -> float:
    return float((drawn == 0).mean())


def lay(folder: Path, size: int = 96) -> dict[str, nmc811.Published]:
    """Write the three files into `folder`; return what the loader is to expect of them."""
    folder.mkdir(parents=True, exist_ok=True)
    image, drawn, _ = discs(size)
    names = {s.name: s for s in fetch.SOURCES if s.dataset == "nmc811"}
    tifffile.imwrite(folder / nmc811.IMAGE_FILE, image)
    other = np.full((size // 2 + 7, size // 2 + 3), 90, np.uint8)
    tifffile.imwrite(folder / nmc811.DECURTAINED_FILE, other)
    palette = np.array([COLOURS["pore"], COLOURS["dim"], COLOURS["bright"]], np.uint8)
    Image.fromarray(palette[drawn], "RGB").save(folder / nmc811.SEGMENTATION_FILE)
    assert set(names) == {nmc811.IMAGE_FILE, nmc811.DECURTAINED_FILE, nmc811.SEGMENTATION_FILE}
    return {
        nmc811.IMAGE_FILE: nmc811.Published(
            fetch.md5sum(folder / nmc811.IMAGE_FILE), image.shape, "uint8"
        ),
        nmc811.DECURTAINED_FILE: nmc811.Published(
            fetch.md5sum(folder / nmc811.DECURTAINED_FILE), other.shape, "uint8"
        ),
        nmc811.SEGMENTATION_FILE: nmc811.Published(
            fetch.md5sum(folder / nmc811.SEGMENTATION_FILE), image.shape, "RGB"
        ),
    }
