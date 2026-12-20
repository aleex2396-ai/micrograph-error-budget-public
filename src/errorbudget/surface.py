"""From crack length to exposed crack surface, by stereology, with its assumption stated.

A crack in a cross-section shows as a line; the cracks themselves are surfaces. For surfaces
oriented at random in three dimensions, cut by a plane section at random, the surface per unit
volume is

    S_V = (4 / pi) * L_A

where L_A is the length of the traces per unit area of the section (the standard relation of
stereology; the page `docs/failed-cell.md` gives where it is taken from).

THE ASSUMPTION. The cracks are taken as oriented at random (isotropic and uniform), and the section
as a plane cut at random through them. Grain-boundary cracks in a coating that has been rolled flat
may not be random in orientation, and the section was not cut at random with respect to the coating
(it is cut across it, in one direction). Where either fails the factor 4/pi is wrong by an amount
that is not known here. Nothing in this module measures that amount.

A crack has two faces, so the exposed surface is `faces` times S_V, with `faces` 2. Two bounds are
shown together, and neither is a measurement of what the electrolyte wets:

- upper: two faces of every crack class (in-grain, hairline and open);
- lower: two faces of the open cracks only (the faces of a hairline touch, and an in-grain crack
  may be closed, so the electrolyte may not reach them).

The classes are added as the files give them; a pixel that carries two classes (0.26% of the
labelled crack pixels) is counted in both, and the sum of the classes' lengths is therefore not the
length of their union.

The outer surface of the particles, which would let the crack surface be given as a share of it,
is not computed here: it needs a pass over the images.

Units. Lengths are read from the results files in nanometres and used in micrometres, areas in
square micrometres: L_A is in micrometres per square micrometre, S_V in square micrometres per
cubic micrometre (that is, per micrometre). S_V is a surface per volume of coating (pores and
cracks included, as the section shows it). Divided by the share of the section that is solid it is
a surface per volume of solid (the plane share of solid equals the volume share when the section is
at random). The solid share is read from the data checks and never typed.

Where the lengths come from (never an image, a label file of the stored section, or a model):

- the model's reading at full sharpness of every section, `result.sections.<s>.full_sharpness
  .<class>.length_nm` in `coarsen-read.json`, over the area of the tiles read (`tiles_used` tiles
  of 1,024 by 1,024 pixels at that section's pixel size);
- beside it, the published labels of the initial and cycled sections, `result.full_sharpness
  .<class>.length_nm` of `coarsen-initial.json` and `coarsen-cycled.json`. The stored section's
  published labels are not read: the analysis plan, section 2, allows them for three uses and this
  is not one of them;
- the solid share, `evenness.<s>.top_labelled.solid` in `data-checks.json`.

All lengths are those of `measure.DEFAULT_LENGTH` ("2026-12-18"); a file that says it was made
with another is refused.
"""

import json
import math
import numbers
from collections.abc import Mapping
from pathlib import Path

from errorbudget import cracks, paths
from errorbudget.coarse_reading import _rounded, _table, marked
from errorbudget.measure import DEFAULT_LENGTH
from errorbudget.record import output_hash

FACTOR = 4 / math.pi
"""S_V = FACTOR * L_A for surfaces and a section both at random."""
FACES = 2
"""A crack has two faces."""
CLASSES = cracks.CLASSES
OPEN = "open"
TILE_PX = cracks.TILE
"""The side of a tile, in pixels."""

READING_FILE = "coarsen-read.json"
LABEL_FILES = {"initial": "coarsen-initial.json", "cycled": "coarsen-cycled.json"}
DATA_FILE = "data-checks.json"
READ = (READING_FILE, *LABEL_FILES.values(), DATA_FILE)
"""The only four results files `run` opens, in this order."""
TABLE_NAMES = ("crack surface",)

ASSUMPTION = (
    "S_V = (4/pi) L_A holds for surfaces oriented at random in three dimensions (isotropic, "
    "uniform) cut by a plane section at random. Grain-boundary cracks in a coating rolled flat "
    "may not be random in orientation, and the section is cut in one direction across the "
    "coating; then the factor is wrong by an amount that is not known here."
)
NOT_BUILT = (
    "The outer surface of the particles, from the perimeter of the solid in a section, is not "
    "computed: it needs a pass over the images."
)


# ---------------------------------------------------------------- the formula


def _length(value, what: str = "a length per area") -> float:
    if isinstance(value, bool) or not isinstance(value, numbers.Real) or not math.isfinite(value):
        raise ValueError(f"{what} must be a finite number of 0 or more, not {value!r}")
    if value < 0:
        raise ValueError(f"{what} must be a finite number of 0 or more, not {value!r}")
    return float(value)


def surface_per_volume(length_per_area: float) -> float:
    """S_V = (4/pi) L_A: surface per unit volume from trace length per unit area of a section.

    For surfaces oriented at random in three dimensions and a plane section cut at random; see the
    text of this module for what that assumes. Any one unit of length for both: micrometres per
    square micrometre in, square micrometres per cubic micrometre out.
    """
    return FACTOR * _length(length_per_area)


def exposed(length_per_area: float, faces: int = FACES) -> float:
    """The surface the crack faces expose: `faces` times S_V, `faces` being 1 or 2."""
    if isinstance(faces, bool) or faces not in (1, 2):
        raise ValueError(f"faces must be 1 or 2, a crack has two, not {faces!r}")
    return faces * surface_per_volume(length_per_area)


def bounds(lengths: Mapping[str, float], faces: int = FACES) -> dict[str, float]:
    """The two bounds on the exposed surface, from each class's length per area.

    Upper: `faces` faces of every class. Lower: `faces` faces of the open cracks only. The three
    classes of `cracks.CLASSES` must be there, and nothing else.
    """
    extra = sorted(set(lengths) - set(CLASSES))
    if extra:
        raise ValueError(f"not a crack class: {extra}; the classes are {list(CLASSES)}")
    missing = [name for name in CLASSES if name not in lengths]
    if missing:
        raise ValueError(f"no length per area for {missing}; the classes are {list(CLASSES)}")
    every = sum(_length(lengths[name]) for name in CLASSES)
    return {"upper": exposed(every, faces), "lower": exposed(lengths[OPEN], faces)}


def per_solid(value: float, solid_share: float) -> float:
    """A surface per volume of coating, given per volume of solid: divided by the solid share."""
    if (
        isinstance(solid_share, bool)
        or not isinstance(solid_share, numbers.Real)
        or not 0 < solid_share <= 1
    ):
        raise ValueError(f"the solid share must be more than 0 and at most 1, not {solid_share!r}")
    return value / solid_share


def length_per_area(length_nm: float, tiles_used: int, nm_per_px: float) -> float:
    """Crack length per area, in micrometres per square micrometre.

    `length_nm` is the total length over `tiles_used` tiles of 1,024 by 1,024 pixels of
    `nm_per_px` nanometres a side, as the results files hold it.
    """
    _length(length_nm, "a length")
    if isinstance(tiles_used, bool) or not isinstance(tiles_used, int) or tiles_used < 1:
        raise ValueError(f"tiles read must be a whole number of 1 or more, not {tiles_used!r}")
    if (
        isinstance(nm_per_px, bool)
        or not isinstance(nm_per_px, numbers.Real)
        or not math.isfinite(nm_per_px)
        or nm_per_px <= 0
    ):
        raise ValueError(f"the pixel size must be more than 0, not {nm_per_px!r}")
    return (length_nm / 1000) / area_um2(tiles_used, nm_per_px)


def area_um2(tiles_used: int, nm_per_px: float) -> float:
    """The area of `tiles_used` tiles, in square micrometres."""
    return tiles_used * (TILE_PX * nm_per_px / 1000) ** 2


# ---------------------------------------------------------------- the results files


def _record(folder: Path, name: str) -> tuple[dict, str]:
    """The `result` of a recorded results file, and the command that made it.

    A file that records a run that did not finish, or whose hash is not its result's, is refused.
    A file the recorder did not write (the data checks, written bare) is returned as it is.
    """
    found = json.loads((folder / name).read_text(encoding="utf-8"))
    if "exit_code" not in found and "result" not in found:
        return found, ""
    if found.get("exit_code") != 0 or not isinstance(found.get("result"), dict):
        raise ValueError(f"{name} records a run that did not finish: it is not a result")
    if found.get("output_sha256") != output_hash(found["result"]):
        raise ValueError(f"{name}: its recorded hash does not match its result")
    return found["result"], str(found.get("command", ""))


def _made_with(result: dict, command: str, name: str) -> None:
    """Refuse a file that says, or whose command says, that it used another length."""
    said = result.get("length")
    if said is None:
        words = command.split()
        said = words[words.index("--length") + 1] if "--length" in words[:-1] else DEFAULT_LENGTH
    if said != DEFAULT_LENGTH:
        raise ValueError(
            f"{name} was made with the length {said}; the surface is made only from the length "
            f"{DEFAULT_LENGTH}"
        )


def _reading(found: dict, name: str, solid: float) -> dict:
    """One source's lengths for one section as lengths per area, bounds and per volume of solid."""
    sizes = (found["nm_per_px"], found["tiles_used"])
    per_area = {
        c: length_per_area(found["full_sharpness"][c]["length_nm"], sizes[1], sizes[0])
        for c in CLASSES
    }
    upper_and_lower = bounds(per_area)
    return {
        "file": name,
        "tiles_read": sizes[1],
        "nm_per_px": sizes[0],
        "area_um2": area_um2(sizes[1], sizes[0]),
        "length_per_area": {**per_area, "all": sum(per_area.values())},
        "surface_per_volume": {
            "all": surface_per_volume(sum(per_area.values())),
            "open": surface_per_volume(per_area[OPEN]),
        },
        "exposed_per_volume_of_coating": upper_and_lower,
        "exposed_per_volume_of_solid": {k: per_solid(v, solid) for k, v in upper_and_lower.items()},
    }


def _solid_share(checks: dict, section: str) -> float:
    try:
        return float(checks["evenness"][section]["top_labelled"]["solid"])
    except (KeyError, TypeError) as missing:
        raise ValueError(
            f"{DATA_FILE} holds no evenness.{section}.top_labelled.solid ({missing!r})"
        ) from missing


def run(results: Path | None = None) -> dict:
    """The exposed surface of the three sections, from the four results files (and no other).

    Reads `READ` in the folder (default: the project's results folder) and writes nothing. The
    stored section's published labels are not read. Raises FileNotFoundError naming each missing
    file, and ValueError for a file of a run that did not finish, one whose hash is not its
    result's, or one made with a length other than `measure.DEFAULT_LENGTH`.
    """
    folder = Path(paths.RESULTS if results is None else results)
    missing = [name for name in READ if not (folder / name).is_file()]
    if missing:
        raise FileNotFoundError(f"no results file {', '.join(missing)} in {folder}")
    reading, command = _record(folder, READING_FILE)
    _made_with(reading, command, READING_FILE)
    labels = {}
    for section, name in LABEL_FILES.items():
        labels[section], command = _record(folder, name)
        _made_with(labels[section], command, name)
    checks, _ = _record(folder, DATA_FILE)
    sections = {}
    for section in cracks.SECTIONS:
        solid = _solid_share(checks, section)
        about = reading["sections"][section]
        sections[section] = {
            "solid_share": solid,
            "model": _reading(about, READING_FILE, solid),
            "labels": (
                _reading(labels[section], LABEL_FILES[section], solid)
                if section in labels
                else None
            ),
        }
    return {
        "length": DEFAULT_LENGTH,
        "faces": FACES,
        "factor": FACTOR,
        "assumption": ASSUMPTION,
        "not_computed": NOT_BUILT,
        "read": list(READ),
        "sections": sections,
    }


# ---------------------------------------------------------------- the table

HEAD = (
    "Section",
    "Lengths from",
    "Tiles read",
    "Area read (square micrometres)",
    "Solid share",
    "Crack length per area, all classes / open cracks only (micrometres per square micrometre)",
    "Exposed surface per volume of coating, upper / lower bound "
    "(square micrometres per cubic micrometre)",
    "Exposed surface per volume of solid, upper / lower bound "
    "(square micrometres per cubic micrometre)",
)
SOURCES = {"model": "the model's reading", "labels": "the published labels"}
NOT_READ = "not read"


def _pair(first: float, second: float) -> str:
    return f"{_rounded(first, 4)} / {_rounded(second, 4)}"


def _row(section: str, source: str, found: dict, reading: dict | None) -> list[str]:
    if reading is None:
        return [section, SOURCES[source], *[NOT_READ] * (len(HEAD) - 2)]
    length = reading["length_per_area"]
    coating = reading["exposed_per_volume_of_coating"]
    solid = reading["exposed_per_volume_of_solid"]
    return [
        section,
        SOURCES[source],
        str(reading["tiles_read"]),
        _rounded(reading["area_um2"], 2),
        _rounded(found["solid_share"] * 100, 1) + "%",
        _pair(length["all"], length[OPEN]),
        _pair(coating["upper"], coating["lower"]),
        _pair(solid["upper"], solid["lower"]),
    ]


def table(found: dict) -> str:
    """The table of `run`'s result: each section, the model's reading and the labels' reading."""
    rows = []
    for section, part in found["sections"].items():
        for source in SOURCES:
            rows.append(_row(section, source, part, part[source]))
    return _table(HEAD, rows)


def tables(found: dict) -> dict[str, str]:
    """Every table, by name (`TABLE_NAMES`), made from the result of `run`."""
    return {"crack surface": table(found)}


def markdown(found: dict) -> str:
    """The tables as they are pasted into a page (see `coarse_reading.marked`)."""
    return marked(tables(found))
