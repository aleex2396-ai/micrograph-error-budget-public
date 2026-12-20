"""Readings built by hand, in the layout of the two results files the limits are made from.

`conditions_result` is a result of `read-conditions` (`results/conditions-read.json`) and
`pixel_result` one of `coarsen-read` (`results/coarsen-read.json`), each for the sections asked
for, with every total of every section worked out from a full-sharpness total and a ratio chosen
for the test: nothing is read by a model and no real file is opened. A ratio left unchosen is 1.
"""

import json
from collections.abc import Callable
from pathlib import Path

from errorbudget import cracks, degrade
from errorbudget.coarse_reading import against_full_sharpness

SECTIONS = tuple(cracks.SECTIONS)
KEYS = ("count", "length_nm", "area_nm2")
CONDITIONS = tuple(c.name for c in degrade.conditions())
SIZES = tuple(f"{float(p):g}" for p in degrade.PIXEL_NM)
WIDTH = {"in_grain": 20.0, "hairline": 30.0, "open": 40.0}  # area over length, in nm, at full

Ratio = Callable[..., float]


def one(*_) -> float:
    return 1.0


def full_totals(scale: float = 1.0) -> dict:
    """Totals at full sharpness: 100 cracks, 1000 nm of length and a width as `WIDTH` says, each
    times `scale`; so a type's width (area over length) does not depend on the scale."""
    return {
        crack: {
            "count": 100.0 * scale,
            "length_nm": 1000.0 * scale,
            "area_nm2": 1000.0 * WIDTH[crack] * scale,
        }
        for crack in cracks.CLASSES
    }


def scaled(full: dict, ratio: Callable[[str, str], float]) -> dict:
    """`full` with each total multiplied by `ratio(crack, measure)`."""
    return {c: {m: full[c][m] * ratio(c, m) for m in KEYS} for c in cracks.CLASSES}


def conditions_result(
    ratio: Ratio = one,
    full: dict[str, dict] | None = None,
    sections: tuple[str, ...] = SECTIONS,
    seed: int = 0,
) -> dict:
    """A conditions reading: `ratio(section, condition, crack, measure)` is the ratio to full
    sharpness that each section's total under that condition is built to have."""
    out = {}
    for section in sections:
        sharp = (full or {}).get(section) or full_totals()
        conditions = {}
        for name in CONDITIONS:
            totals = scaled(sharp, lambda c, m, s=section, n=name: ratio(s, n, c, m))
            conditions[name] = {
                "totals": totals,
                "against_full_sharpness": against_full_sharpness(sharp, totals),
            }
        out[section] = {"tiles_used": 3, "full_sharpness": sharp, "conditions": conditions}
    return {"seed": seed, "conditions_read": list(CONDITIONS), "sections": out}


def pixel_result(
    ratio: Ratio = one,
    full: dict[str, dict] | None = None,
    sections: tuple[str, ...] = SECTIONS,
) -> dict:
    """A scored reading at coarser pixels: `ratio(section, size, crack, measure)`, with the size as
    a string ("32" to "180"), for averaging; sampling is built with every ratio 1 and is never
    used."""
    out = {}
    for section in sections:
        sharp = (full or {}).get(section) or full_totals()
        average = {
            size: scaled(sharp, lambda c, m, s=section, z=size: ratio(s, z, c, m)) for size in SIZES
        }
        sample = {size: scaled(sharp, lambda c, m: 1.0) for size in SIZES}
        out[section] = {
            "nm_per_px": 22.3,
            "tiles_used": 3,
            "full_sharpness": sharp,
            "coarsened": {"average": average, "sample": sample},
        }
    return {
        "seed": 0,
        "pixel_nm": [float(p) for p in degrade.PIXEL_NM],
        "grid": ["full sharpness", *SIZES],
        "sections": out,
    }


def readings(conditions: Ratio = one, pixel: Ratio = one, **kwargs) -> dict:
    """Both readings, as `limits.limits` takes them."""
    return {
        "conditions": conditions_result(conditions, **kwargs),
        "pixel": pixel_result(pixel, **kwargs),
    }


def lay(
    folder: Path,
    found: dict | None = None,
    commit: str | None = "a" * 40,
) -> None:
    """The two files in `folder` as the recorder writes them: the result, and above it what ran.

    `commit=None` leaves out the commit and hash, as `result-tables`' own built files do."""
    found = found or readings()
    for key, name in (("conditions", "conditions-read.json"), ("pixel", "coarsen-read.json")):
        record = {"result": found[key]}
        if commit is not None:
            record = {
                "commit": commit,
                "exit_code": 0,
                "output_sha256": f"{name[0]}{'0' * 63}",
                **record,
            }
        (folder / name).write_text(json.dumps(record), encoding="utf-8")
