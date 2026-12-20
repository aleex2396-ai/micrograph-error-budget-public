"""A section's crops, with the published labels read over them, as a population to draw from.

Analysis plan, sections 5 and 7. The population of one section is the set of its crops that
`crops.frame(section, 256, coatings=("top",))` gives and that

1. lie wholly within rows `ROW_FIRST` to `ROW_STOP` (320 to 1,536: the rows of the top coating that
   are labelled in all three sections, the same rows the error budget's layout uses on the plan's
   page), and
2. a labelled tile holds whole: the first tile of `cracks.tiles(section)` (the published labels,
   "assisted", in the order of the tile numbers) that holds the crop wholly is the one read.

For each crop of the set, per class (`in_grain`, `hairline`, `open`, and `any`, which is every class
together):

- its label: the pixels the published labels mark as that class in the crop (for `any`, the pixels
  marked as any class);
- its model value: the share the section's seed-0 model marks as that class, from the section's map
  file `results/map-<section>.json`, times the pixels of a crop;
- its score: the share the same model marks as any crack, whatever the class, from the same map.
  The groups of a guided choice are cut on the score.

What is read, and why. The published labels of all three sections are read here, the stored
section's too: its error budget, Prediction 3 and the corrected totals of section 7 are the three
things the analysis plan (section 2) lets its published labels be read for, and nothing else.
`plan.PUBLISHED_SECTIONS`, and the sentence of `plan.published_areas` that says the stored
section's labels are never read, are about the sampling plan and stay true of it: that plan never
saw them. The
truth in these populations is the published labels over the same crops, not the cracks themselves; a
number made from them is corrected towards the published labels. Nothing is tuned on any of this.

A population is what `coverage.read_population` returns for a plain table (`coverage.Population`),
so the existing draw and count code takes it unchanged; here it also carries the crops, and the
area of the set in pixels and in square micrometres. A map file whose crops do not hold every crop
of the set, whose crop size is another, or whose model is not the seed-0 model of the section is
refused with a sentence. The module does not import PyTorch.
"""

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from errorbudget import coverage, cracks, paths
from errorbudget.crops import SCORE_NAMES, Crop, _file_hash, frame, read_map

ROW_FIRST = 320
ROW_STOP = 1536
COATING = "top"
SIZE = 256
CLASSES = SCORE_NAMES  # in_grain, hairline, open and any
SEED = 0

UNITS = (
    "pixels: label = pixels the published labels mark as the class in the crop, model = the share "
    "the section's seed-0 model marks as the class times the pixels of the crop, score = the share "
    "the model marks as any crack"
)


@dataclass(frozen=True)
class PublishedPopulation(coverage.Population):
    """A `coverage.Population` that also knows its crops and the area of its set."""

    crops: tuple = ()
    area_px: int = 0
    area_um2: float = 0.0


@dataclass(frozen=True)
class PublishedSet:
    """What is read for one section: the crops of the set, and per class the label and the model
    value of each crop, and the score of each."""

    section: str
    crops: list[Crop]
    label: dict[str, np.ndarray]
    model: dict[str, np.ndarray]
    score: np.ndarray
    size: int
    map: dict = field(default_factory=dict)

    @property
    def area_px(self) -> int:
        return len(self.crops) * self.size**2

    @property
    def area_um2(self) -> float:
        nm = cracks.SECTIONS[self.section].nm_per_px
        return self.area_px * nm**2 / 1e6

    def values_ok(self) -> bool:
        """Is every label and model value a finite number at or above zero?"""
        every = [*self.label.values(), *self.model.values(), self.score]
        return all(bool(np.isfinite(v).all() and (v >= 0).all()) for v in every)

    def population(self, crack_class: str) -> PublishedPopulation:
        if crack_class not in CLASSES:
            raise ValueError(f"not a crack class: {crack_class!r}; use one of {', '.join(CLASSES)}")
        if not self.values_ok():
            raise ValueError(
                f"the {self.section} section's labels and the map's shares must each be a finite "
                "number at or above zero"
            )
        source = {
            "kind": "published labels over the crops of the set",
            "section": self.section,
            "class": crack_class,
            "crops": len(self.crops),
            "rows": [ROW_FIRST, ROW_STOP],
            "coating": COATING,
            "map": self.map,
        }
        return PublishedPopulation(
            self.label[crack_class].copy(),
            self.model[crack_class].copy(),
            self.score.copy(),
            source,
            UNITS,
            tuple(self.crops),
            self.area_px,
            self.area_um2,
        )


# ---- the crops of the set ------------------------------------------------------------------------


def _inside(crop: Crop, tile: cracks.Tile) -> bool:
    rows, cols = tile.box
    return (
        rows.start <= crop.row
        and crop.row + crop.size <= rows.stop
        and cols.start <= crop.col
        and crop.col + crop.size <= cols.stop
    )


def holding_tiles(section: str, crops: list[Crop]) -> list[cracks.Tile | None]:
    """For each crop, the first labelled tile of the section that holds it whole, or None. The
    tiles are taken in the order `cracks.tiles` lists them."""
    found: list[cracks.Tile | None] = [None] * len(crops)
    for tile in cracks.tiles(section):
        for i, crop in enumerate(crops):
            if found[i] is None and _inside(crop, tile):
                found[i] = tile
    return found


def crop_set(section: str, size: int = SIZE) -> list[Crop]:
    """The crops of the set (see the module's docstring), in the order of `crops.frame`."""
    inside = [
        c
        for c in frame(section, size, coatings=(COATING,))
        if c.row >= ROW_FIRST and c.row + c.size <= ROW_STOP
    ]
    held = holding_tiles(section, inside)
    return [c for c, tile in zip(inside, held, strict=True) if tile is not None]


# ---- reading the labels and the map --------------------------------------------------------------


def _labels(section: str, crops: list[Crop]) -> dict[str, np.ndarray]:
    """The label of each crop for each class: the pixels the published labels mark. Each tile that
    is some crop's first holder is read once."""
    held = holding_tiles(section, crops)
    counts = {name: np.zeros(len(crops)) for name in CLASSES}
    order = sorted({t.number for t in held if t is not None})
    for tile in (t for t in cracks.tiles(section) if t.number in order):
        mine = [i for i, t in enumerate(held) if t is not None and t.number == tile.number]
        if not mine:
            continue
        mask = np.asarray(cracks.tile_mask(tile))
        if mask.shape != (len(cracks.CLASSES), cracks.TILE, cracks.TILE):
            raise ValueError(f"a label tile has shape {mask.shape}, not (3, 1024, 1024)")
        rows, cols = tile.box
        for i in mine:
            c = crops[i]
            part = mask[
                :,
                c.row - rows.start : c.row - rows.start + c.size,
                c.col - cols.start : c.col - cols.start + c.size,
            ]
            for name, layer in zip(CLASSES, [*part, part.any(0)], strict=True):
                counts[name][i] = float(layer.sum())
    return counts


SHIFTED_SECTIONS = ("initial", "cycled")
AS_PUBLISHED = "as_published"


def shifted_labels(section: str, crops: list[Crop], shifts) -> dict:
    """The label of each crop with every label edge of its tile moved, for each class.

    The result maps the key `AS_PUBLISHED` to what `_labels` gives (the pixels the published labels
    mark, per crop and class), the shift 0 to the label **re-drawn** at zero shift, and each shift
    of `shifts` to the sum of the covered shares inside the crop (`edges.shifted_shares`); each
    value is `{class: array with one number per crop}`. A crop is read from the first tile that
    holds it whole, as `_labels` reads it, and each such tile is read once, for all of it.

    **Each whole tile is shifted, then cut into crops**, so that a crack that crosses a crop's
    border is moved as the crack it is and not cut at the border; the tile's own border is
    `edges`' rule (the border pixels are repeated). Each class is shifted on its own; for `any` the
    union of the three classes is shifted as one label (as `coarsen` treats `any`), not the sum of
    the three shifted classes, which would count an overlap twice.

    Only the initial and the cycled section are read: the analysis plan (section 2) lets the stored
    section's published labels be read for its error budget, Prediction 3 and the corrected totals,
    "and for nothing else new", and a verdict on moved labels is a new use. The stored section, or
    any other name, is refused with a sentence.
    """
    from errorbudget import edges

    if section not in SHIFTED_SECTIONS:
        raise ValueError(
            f"the {section} section is not read for moved labels: the analysis plan (section 2) "
            "lets the stored section's published labels be read for its error budget, "
            "Prediction 3 and the corrected totals, and for nothing else new"
        )
    asked = [float(by) for by in shifts]
    if 0 in asked:
        raise ValueError("a shift of 0 is always included, as the re-drawn label: leave it out")
    if len(set(asked)) != len(asked):
        raise ValueError(f"a shift is named once, not {asked}")
    held = holding_tiles(section, crops)
    found: dict = {
        AS_PUBLISHED: {name: np.zeros(len(crops)) for name in CLASSES},
        **{by: {name: np.zeros(len(crops)) for name in CLASSES} for by in (0.0, *asked)},
    }
    order = sorted({t.number for t in held if t is not None})
    for tile in (t for t in cracks.tiles(section) if t.number in order):
        mine = [i for i, t in enumerate(held) if t is not None and t.number == tile.number]
        if not mine:
            continue
        mask = np.asarray(cracks.tile_mask(tile))
        if mask.shape != (len(cracks.CLASSES), cracks.TILE, cracks.TILE):
            raise ValueError(f"a label tile has shape {mask.shape}, not (3, 1024, 1024)")
        rows, cols = tile.box
        pictures = dict(zip(CLASSES, [*mask, mask.any(0)], strict=True))
        moved = {
            name: edges.shifted_shares(picture, (0.0, *asked)) for name, picture in pictures.items()
        }
        for i in mine:
            c = crops[i]
            inside = (
                slice(c.row - rows.start, c.row - rows.start + c.size),
                slice(c.col - cols.start, c.col - cols.start + c.size),
            )
            for name, picture in pictures.items():
                found[AS_PUBLISHED][name][i] = float(picture[inside].sum())
                for by, share in moved[name].items():
                    found[by][name][i] = float(share[inside].sum(dtype=np.float64))
    return found


def _read_map_for(section: str, crops: list[Crop], size: int, results) -> tuple[dict, dict]:
    """The shares of each crop of the set and what the map file is, after refusing a map that is not
    the section's seed-0 model's, not for this crop size, or that lacks a crop of the set."""
    folder = paths.RESULTS if results is None else Path(results)
    file, mapped = read_map(folder, section)
    wanted = paths.model_file(section, SEED, results=folder).name
    read_by = mapped.get("model", {}).get("file")
    if read_by != wanted:
        raise ValueError(
            f"{file.name} was made by the model {read_by!r}, not by the seed-0 model of the "
            f"{section} section ({wanted}); the population is read from that model alone"
        )
    model = paths.model_file(section, SEED, results=folder)
    if not model.is_file():
        raise ValueError(
            f"the seed-0 model of the {section} section ({wanted}) is not in {model.parent}; the "
            f"hash {file.name} records for it cannot be checked"
        )
    recorded_hash = mapped["model"].get("sha256")
    if recorded_hash != _file_hash(model):
        raise ValueError(
            f"{file.name} records the hash {recorded_hash!r} for {wanted}, which is not the hash "
            f"of the file {model}: the map was made by another model"
        )
    if mapped.get("section", section) != section:
        raise ValueError(f"{file.name} is the map of the {mapped['section']} section")
    if mapped["size"] != size:
        raise ValueError(f"{file.name} is for crops of size {mapped['size']}, not {size}")
    place = {(c["coating"], c["row"], c["col"]): c for c in mapped["crops"]}
    missing = [c for c in crops if (c.coating, c.row, c.col) not in place]
    if missing:
        first = missing[0]
        raise ValueError(
            f"{file.name} does not hold {len(missing)} of the {len(crops)} crops of the set (the "
            f"first is the {first.coating} crop at row {first.row}, column {first.col})"
        )
    found = {n: [] for n in CLASSES}
    for c in crops:
        for name in CLASSES:
            found[name].append(float(place[(c.coating, c.row, c.col)][name]))
    about = {"file": file.name, "sha256": _file_hash(file), "model": read_by}
    return {n: np.array(v) for n, v in found.items()}, about


def read_set(section: str, results=None, size: int = SIZE) -> PublishedSet:
    """Read the crops, labels and map of one section (any of the three)."""
    crops = crop_set(section, size)
    if not crops:
        raise ValueError(f"no crop of the {section} section is in the set")
    shares, about = _read_map_for(section, crops, size, results)
    pixels = float(size) ** 2
    return PublishedSet(
        section,
        crops,
        _labels(section, crops),
        {name: shares[name] * pixels for name in CLASSES},
        shares["any"],
        size,
        about,
    )


def population(
    section: str, crack_class: str, results=None, size: int = SIZE
) -> PublishedPopulation:
    """The population of one section and class (`CLASSES`); see the module's docstring."""
    if crack_class not in CLASSES:
        raise ValueError(f"not a crack class: {crack_class!r}; use one of {', '.join(CLASSES)}")
    return read_set(section, results, size).population(crack_class)
