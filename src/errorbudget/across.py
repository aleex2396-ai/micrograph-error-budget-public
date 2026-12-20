"""Each limit for imaging as pixels across a typical crack, so that it carries over to another
microscope.

A limit in nanometres of pixel size is a limit on one microscope's pixels. Over the width of a
typical crack it becomes a number of pixels across the crack, which another microscope can ask for.
Nothing is read by a model here and no image is opened: every function is a pure function of results
files already recorded, and the tables are made from them by `errorbudget result-tables`.

The typical width of a crack type is its area over its length at full sharpness, in nanometres, from
a table of totals; the totals of two sections are added first and the ratio made on the sums, never
the mean of the sections' widths. Two sources, both recorded:

* the published labels of the initial and the cycled section (`coarsen-initial.json` and
  `coarsen-cycled.json`, `result.full_sharpness`): the headline, because it does not depend on a
  model;
* the model's reading at full sharpness (`coarsen-read.json`, `result.sections.<section>
  .full_sharpness`), beside it; for the stored section only this one, shown beside. **The stored
  section's published labels are never read here** (docs/analysis-plan.md, section 2: they may be
  read only for its error budget, Prediction 3 and the corrected totals).

A limit "below the weakest size read" says only that a crack must be *more than* its width over that
size across; one "at least the strongest size read" says that *at most* its width over that size
across was enough (nothing failed, so nothing coarser than was read can be named).
"""

from collections.abc import Mapping, Sequence
from typing import NamedTuple

from errorbudget import cracks, limits
from errorbudget.coarse_reading import (
    MEASURE_WORDS,
    MEASURES,
    TOGETHER,
    TYPE_NAMES,
    _rounded,
    _table,
)
from errorbudget.limits import AT, AT_LEAST, BELOW, NONE, PIXEL, Limit
from errorbudget.measure import DEFAULT_LENGTH

LABEL_SECTIONS = TOGETHER
"""The sections whose published labels are read: the initial and the cycled. Never the stored."""
BLUR = "blur"
"""The kind of fault of `limits` whose strength is in pixels of the section's own grid, and so can
be given over the width of a crack in pixels."""

TABLE_ACROSS = "limits in pixels across the crack"
TABLE_WIDTHS = "typical crack width, each section"
TABLES = (TABLE_ACROSS, TABLE_WIDTHS)
"""The tables this module makes, by the names the page marks them with."""

MORE_THAN, AT_MOST = "more than", "at most"
BELOW_WORD, AT_LEAST_WORD = "below", "at least"
N_A = "n/a"


class Bounded(NamedTuple):
    """A figure with the word that says how far it is known: none, or one of the four bounds."""

    word: str
    """"" for the figure itself, else "more than", "at most", "below" or "at least"."""
    value: float | None
    """None where there is no figure (no limit, or a type with no length)."""

    def shown(self, places: int) -> str:
        """As a table shows it: n/a, the figure, or the word and the figure; half away from zero."""
        if self.value is None:
            return N_A
        figure = _rounded(self.value, places)
        return f"{self.word} {figure}" if self.word else figure


# ---------------------------------------------------------------- a typical width


def _quantities(totals: Mapping, where: str) -> dict[str, tuple[float, float]]:
    """(length in nm, area in nm squared) of each crack type, refused if one is missing."""
    out = {}
    for crack in cracks.CLASSES:
        if crack not in totals:
            raise ValueError(f"{where} has no totals for {crack}")
        for key in ("length_nm", "area_nm2"):
            if key not in totals[crack]:
                raise ValueError(f"{where} has no {key} for {crack}")
        out[crack] = (float(totals[crack]["length_nm"]), float(totals[crack]["area_nm2"]))
    return out


def _width(length: float, area: float) -> float | None:
    return area / length if length > 0 else None


def typical_width(totals: Mapping) -> dict[str, float | None]:
    """A typical crack's width in nanometres for each type: its area over its length, from a table
    of totals at full sharpness (`totals[crack type]["length_nm"]` and `["area_nm2"]`). A type with
    no length has no width (None), never zero."""
    return {
        crack: _width(length, area)
        for crack, (length, area) in _quantities(totals, "the totals").items()
    }


def typical_width_over(parts: Sequence[Mapping]) -> dict[str, float | None]:
    """The same for several sections together: their lengths and their areas are added first and
    the ratio is made on the sums, never the mean of the sections' widths."""
    if not len(parts):
        raise ValueError("give the totals of at least one section")
    rows = [_quantities(part, "the totals") for part in parts]
    return {
        crack: _width(sum(r[crack][0] for r in rows), sum(r[crack][1] for r in rows))
        for crack in cracks.CLASSES
    }


def checked_length(result: Mapping, name: str) -> None:
    """Refuse a results file made with a length other than the default one: the width is an area
    over a length, so the length must be the one the limits are made with. A file that records no
    length is of the default, as the earlier files are."""
    length = result.get("length")
    if length is not None and length != DEFAULT_LENGTH:
        raise ValueError(
            f"{name} was made with the length {length}; the widths are made with the length of "
            f"{DEFAULT_LENGTH}"
        )


# ---------------------------------------------------------------- pixels across


def pixels_across(width_nm: float, pixel_nm: float) -> float:
    """How many pixels of `pixel_nm` lie across a crack `width_nm` wide: the width over the size."""
    if not pixel_nm > 0:
        raise ValueError(f"the pixel size must be above 0, not {pixel_nm!r}")
    return width_nm / pixel_nm


def _size_at(found: Limit, grid: Sequence[float]) -> float | None:
    """The size or strength of a limit on `grid`, refused if the limit was read on another grid."""
    if found.status == NONE:
        return None
    if not len(grid):
        raise ValueError("give the sizes the limit was read on")
    if found.status == BELOW:
        return grid[0]
    last = len(grid) - 1
    if (
        found.index is None
        or (found.status == AT_LEAST and found.index != last)
        or (found.status == AT and not found.index < last)
    ):
        raise ValueError("give one size for each ratio the limit was read from")
    return grid[found.index]


def across_at_limit(width_nm: float | None, found: Limit, sizes: Sequence[float]) -> Bounded:
    """Pixels across a typical crack at a pixel-size limit, on the grid `sizes` (nanometres,
    finest first).

    A limit at a size gives the width over that size. "Below the weakest size read" gives "more
    than" the value at the finest size read; "at least the strongest" gives "at most" the value at
    the coarsest size read. No limit, or no width, gives no figure.
    """
    size = _size_at(found, sizes)
    if size is None or width_nm is None:
        return Bounded("", None)
    word = {BELOW: MORE_THAN, AT_LEAST: AT_MOST}.get(found.status, "")
    return Bounded(word, pixels_across(width_nm, size))


def blur_over_width(
    width_nm: float | None, nm_per_px: float, found: Limit, strengths: Sequence[float]
) -> Bounded:
    """Blur at its limit (pixels of extra blur) as a share of the crack's width in pixels.

    The width in pixels is the width over the section's pixel size; the word is that of the limit
    ("below" the weakest strength read, "at least" the strongest). Noise, contrast, streaks and
    stripes are in grey levels, not in pixels, and are not converted.
    """
    strength = _size_at(found, strengths)
    if strength is None or width_nm is None:
        return Bounded("", None)
    word = {BELOW: BELOW_WORD, AT_LEAST: AT_LEAST_WORD}.get(found.status, "")
    return Bounded(word, strength / pixels_across(width_nm, nm_per_px))


# ---------------------------------------------------------------- what the tables hold


def _label_totals(labels: Mapping, section: str) -> Mapping:
    """The published labels' totals at full sharpness of one section that may be read."""
    if section not in LABEL_SECTIONS:
        raise ValueError(f"the published labels of the {section} section are not read here")
    try:
        file = labels[section]
    except KeyError:
        raise ValueError(f"no label file for the {section} section") from None
    checked_length(file, f"coarsen-{section}.json")
    return file["full_sharpness"]


def widths(found: dict, labels: Mapping) -> dict:
    """Typical widths for each crack type, in nanometres, by the labels and by the model.

    `found` is `{"conditions": ..., "pixel": ...}` as `limits.load` gives it; `labels` maps the
    section to the `result` of its `coarsen` file, of which only the initial and the cycled are
    asked for. The result has `labels` and `model`, each with the sections and `together`; the
    model also has `stored`, shown beside (its labels are not read).
    """
    pixel = found["pixel"]["sections"]
    mine = {s: typical_width(pixel[s]["full_sharpness"]) for s in cracks.SECTIONS}
    mine["together"] = typical_width_over([pixel[s]["full_sharpness"] for s in LABEL_SECTIONS])
    theirs = {s: typical_width(_label_totals(labels, s)) for s in LABEL_SECTIONS}
    theirs["together"] = typical_width_over([_label_totals(labels, s) for s in LABEL_SECTIONS])
    return {"labels": theirs, "model": mine}


def pixel_nm(found: dict) -> float:
    """The pixel size the blur is given over: the mean of the two sections' (from the reading)."""
    pixel = found["pixel"]["sections"]
    return sum(float(pixel[s]["nm_per_px"]) for s in LABEL_SECTIONS) / len(LABEL_SECTIONS)


def rows(found: dict, labels: Mapping) -> list[dict]:
    """One row for each crack type and measure, with every figure of the first table."""
    limits.check_readings(found)
    table = limits.limits(found, TOGETHER)
    made = widths(found, labels)
    size, strengths = table["strengths"][PIXEL], table["strengths"][BLUR]
    native = pixel_nm(found)
    out = []
    for crack in cracks.CLASSES:
        theirs, mine = made["labels"]["together"][crack], made["model"]["together"][crack]
        for m in MEASURES:
            fixed = Limit(**table["cells"][PIXEL][crack][m]["limit"])
            blur = Limit(**table["cells"][BLUR][crack][m]["limit"])
            out.append(
                {
                    "crack": crack,
                    "measure": m,
                    "limit": fixed,
                    "width_labels_nm": theirs,
                    "width_model_nm": mine,
                    "across_labels": across_at_limit(theirs, fixed, size),
                    "across_model": across_at_limit(mine, fixed, size),
                    "blur_limit": blur,
                    "blur_share_labels": blur_over_width(theirs, native, blur, strengths),
                    "blur_share_model": blur_over_width(mine, native, blur, strengths),
                }
            )
    return out


# ---------------------------------------------------------------- the tables as Markdown


def _nm(value: float | None) -> str:
    return N_A if value is None else _rounded(value, 1)


def across_markdown(found: dict, labels: Mapping) -> str:
    """The first table: for each crack type and measure the pixel-size limit in nanometres, the
    typical width by the labels (the headline) and by the model, the pixels across a typical crack
    at the limit by each, and blur at its limit as a share of the width by each.

    The widths are those of the initial and cycled sections together (sums first). The figures are
    to one decimal (widths in nanometres, pixels across) and two (the share), half away from zero.
    """
    table = limits.limits(found, TOGETHER)
    size, strengths = table["strengths"][PIXEL], table["strengths"][BLUR]
    head = [
        "Crack type",
        "Measure",
        "Pixel-size limit (nm)",
        "Typical width by labels (nm)",
        "Typical width by model (nm)",
        "Pixels across at the limit, by labels",
        "Pixels across at the limit, by model",
        "Blur limit (pixels of extra blur)",
        "Blur at the limit, share of the width by labels",
        "Blur at the limit, share of the width by model",
    ]
    body = []
    for row in rows(found, labels):
        body.append(
            [
                TYPE_NAMES[row["crack"]],
                MEASURE_WORDS[row["measure"]],
                limits.words(row["limit"], size),
                _nm(row["width_labels_nm"]),
                _nm(row["width_model_nm"]),
                row["across_labels"].shown(1),
                row["across_model"].shown(1),
                limits.words(row["blur_limit"], strengths),
                row["blur_share_labels"].shown(2),
                row["blur_share_model"].shown(2),
            ]
        )
    return _table(head, body)


def widths_markdown(found: dict, labels: Mapping) -> str:
    """The second table: the typical width of each crack type in nanometres, by the labels and by
    the model, for the initial section, the cycled section and the two together, and by the model
    for the stored section, shown beside (its labels are not read)."""
    made = widths(found, labels)
    sections = (*LABEL_SECTIONS, "together")
    head = [
        "Crack type",
        *(f"Labels, {s} (nm)" for s in sections),
        *(f"Model, {s} (nm)" for s in sections),
        "Model, stored (shown beside; its labels are not read) (nm)",
    ]
    body = [
        [
            TYPE_NAMES[crack],
            *(_nm(made["labels"][s][crack]) for s in sections),
            *(_nm(made["model"][s][crack]) for s in sections),
            _nm(made["model"]["stored"][crack]),
        ]
        for crack in cracks.CLASSES
    ]
    return _table(head, body)


def tables(found: dict, labels: Mapping) -> dict[str, str]:
    """The two tables, by name, after the readings are checked. `labels` maps a section to the
    `result` of its `coarsen` file; only the initial's and the cycled's are asked for."""
    limits.check_readings(found)
    return {
        TABLE_ACROSS: across_markdown(found, labels),
        TABLE_WIDTHS: widths_markdown(found, labels),
    }
