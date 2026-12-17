"""The cathode crack dataset: sections, tile grid, images and labels.

Names. The dataset calls the three sections initial, cycled-aged and calendar-aged; here they
are "initial", "cycled" and "stored". Its three crack classes are "intragranular",
"intergranular_early" and "intergranular_late"; here they are "in_grain", "hairline" (a
grain-boundary crack whose faces touch) and "open" (a grain-boundary crack with a visible gap).

Tile names end in a running number, not in a row and a column as the dataset's README says:
tiles are 1,024 px squares every 512 px, counted along the section in rows of 32.
"""

from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np
import tifffile
from PIL import Image

from errorbudget.paths import DATA

CLASSES = ("in_grain", "hairline", "open")
TILE = 1024
STRIDE = 512
COLUMNS = 32


@dataclass(frozen=True)
class Section:
    name: str
    folder: str
    prefix: str
    nm_per_px: float
    """Pixel size from the paper's supplement; the files themselves are marked 22.3 nm."""
    coatings: tuple[tuple[int, int], tuple[int, int]]
    """Rows spanned by the top and the bottom coating, from the authors' code release."""


SECTIONS = {
    s.name: s
    for s in (
        Section("initial", "initial", "init", 22.28, ((64, 3072), (3520, 6400))),
        Section("cycled", "cycled_aged", "100", 22.29, ((320, 3072), (3584, 6080))),
        Section("stored", "calendar_aged", "187", 22.38, ((320, 3136), (3648, 6400))),
    )
}


@dataclass(frozen=True)
class Tile:
    section: str
    number: int

    @property
    def row(self) -> int:
        return self.number // COLUMNS

    @property
    def col(self) -> int:
        return self.number % COLUMNS

    @property
    def box(self) -> tuple[slice, slice]:
        """Where the tile sits in its panorama, as (rows, columns)."""
        y, x = self.row * STRIDE, self.col * STRIDE
        return slice(y, y + TILE), slice(x, x + TILE)

    @property
    def stem(self) -> str:
        return f"{SECTIONS[self.section].prefix}_0000_{self.number:05d}"


def root() -> Path:
    """The folder that holds annotated_tiles/, wherever the archive put it."""
    found = sorted((DATA / "cracks").glob("**/annotated_tiles"))
    if not found:
        raise FileNotFoundError("no crack images under data/: run `errorbudget fetch` first")
    return found[0].parent


def tiles(section: str, labels: str = "assisted") -> list[Tile]:
    """Tiles that carry labels: "assisted" (corrected drafts) or "manual" (first hand labels)."""
    folder = root() / "annotated_tiles" / labels / SECTIONS[section].folder / "images"
    prefix = SECTIONS[section].prefix + "_"
    names = sorted(p.stem for p in folder.glob("*.png"))
    if any(not n.startswith(prefix) for n in names):
        raise ValueError(f"{folder}: a tile does not start with {prefix}")
    return [Tile(section, int(n.rsplit("_", 1)[1])) for n in names]


def tile_image(tile: Tile, labels: str = "assisted") -> np.ndarray:
    folder = root() / "annotated_tiles" / labels / SECTIONS[tile.section].folder / "images"
    with Image.open(folder / f"{tile.stem}.png") as image:
        return np.asarray(image)


def tile_mask(tile: Tile, labels: str = "assisted") -> np.ndarray:
    """Boolean array (3, 1024, 1024) in the order of CLASSES."""
    folder = root() / "annotated_tiles" / labels / SECTIONS[tile.section].folder / "masks"
    stack = tifffile.imread(folder / f"{tile.stem}_mask.tif")
    return _channels_first(stack) > 0


def _channels_first(stack: np.ndarray) -> np.ndarray:
    if stack.ndim != 3:
        raise ValueError(f"expected three label pages, got shape {stack.shape}")
    return np.moveaxis(stack, -1, 0) if stack.shape[-1] == 3 else stack


@cache
def panorama(section: str) -> np.ndarray:
    image = tifffile.imread(root() / "sem_images" / f"{SECTIONS[section].folder}.tif")
    image.setflags(write=False)
    return image
