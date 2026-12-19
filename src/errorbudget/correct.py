"""Correct a section's crack total with the crops labelled by hand, and give a range.

For a section, a coating and a class (each of the three crack classes, and any of them):

    estimate = k x (the model's total over every crop of the coating)
               + the sum, over the labelled crops, of weight x (label - k x model)

where a crop's weight is one over its odds of being drawn, as the key written by `crops.pick`
says. `k = 0` leaves the labels alone (the weighted total `crops.weighted_totals` gives);
`k = 1` is the model's total corrected by the weighted difference between label and model. The
caller states `k`; nothing here chooses it.

The crops were drawn without replacement from groups, so the estimate and its variance are
worked group by group, never pooled. A group h of N_h crops in the frame, of which n_h are
labelled, with s_h squared the sample variance of d = label - k x model over those n_h, adds
N_h squared x (1 - n_h / N_h) x s_h squared / n_h to the variance of the total; the total's
variance is the sum over groups. The range is given by a method that is named by the caller and
has no default (`ranges.py`): `t` is estimate +/- t x standard error, with Student's t at 95% and
the degrees of freedom of Satterthwaite's approximation over the groups, not held at zero; `log-t`
and `rescaled-bootstrap` are described there. The estimate and the variance are the same under every
method.

A group is worked from the crops that are labelled, and the number used is stated. A group with
no labelled crop gives no total; one with one labelled crop (unless that is the whole group) gives
the total and no range, and neither does any total that holds it. A variance of zero while some
group is not labelled whole gives no range either: the labelled crops show no spread, which is not
known to be a width of zero. A key that holds only some of the map's coatings gives those coatings'
totals and no section total.

Units: the map file holds the share of each crop the model marks, so a total is an area, in nm
squared (pixels times the section's pixel size squared), and the crack length is not given. The
module does not import PyTorch.
"""

import json
import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from errorbudget import cracks, paths, ranges
from errorbudget.crops import COATINGS, SCORE_NAMES, _file_hash, read_labels, read_map

LEVEL = 0.95
UNIT = "nm^2 of crack area (marked pixels times the section's pixel size squared)"

ESTIMATE_HOW = (
    "estimate = k x (the model's total over every crop of the coating) + the sum over the "
    "labelled crops of weight x (label - k x model), where a group's weight is its crops in the "
    "frame over its labelled crops (the weight of the key when no label is missing)"
)
VARIANCE_HOW = (
    "per group, never pooled: N^2 x (1 - n/N) x s^2 / n for a group of N crops in the frame of "
    "which n are labelled, s^2 the sample variance of (label - k x model) over those n; the "
    "variance of a total is the sum over its groups; a group labelled whole adds nothing"
)
DEGREES_HOW = (
    "Satterthwaite's approximation over the groups: (sum of the group terms)^2 divided by the sum "
    "of (term^2 / (n - 1)), n the labelled crops of the group; groups that add nothing are left "
    "out; when the variance is zero there is no degrees-of-freedom figure"
)
RANGE_NOTES = {
    "t": (
        "range = estimate +/- t x standard error, t from Student's t at 95% with those degrees of "
        "freedom; it is not held at zero, so the lower end can be below it"
    ),
    "log-t": (
        "range = estimate x exp(-/+ t x standard error / estimate), t from Student's t at 95% with "
        "those degrees of freedom: Student's t on the logarithm of the estimate, the standard "
        "error carried over by the delta method; the lower end is above zero; an estimate at or "
        "below zero gives no range"
    ),
    "rescaled-bootstrap": (
        "range = the 2.5th and 97.5th percentiles of replicates of the total: in each group of N "
        "crops of which n are labelled, n - 1 labelled crops are drawn with replacement and the "
        "group's mean is the labelled mean plus sqrt(1 - n/N) times the drawn mean's distance from "
        "it (Rao and Wu); a group labelled whole adds nothing; seeded"
    ),
}
NO_SPREAD = "no spread among the labelled crops: the width is not known to be zero"
UNBOUNDED = (
    "unbounded above: the spread is too large against the estimate for a range on the logarithm"
)
NON_POSITIVE = "estimate at or below zero: a range on the logarithm of the estimate is not defined"


@dataclass(frozen=True)
class Group:
    """One group of the draw: `population` crops in the frame, `drawn` of them picked, and the
    value of the label and of the model for each of those that are labelled."""

    name: str
    population: int
    drawn: int
    label: np.ndarray
    model: np.ndarray


def _plural(n: int) -> str:
    return f"{n} labelled crop" + ("" if n == 1 else "s")


def _term(group: Group, differences: np.ndarray) -> float:
    """What the group adds to the variance of the total: N^2 x (1 - n/N) x s^2 / n."""
    n, size = len(differences), group.population
    return size**2 * (1 - n / size) * float(differences.var(ddof=1)) / n


def combine(
    groups: Sequence[Group],
    model_total: float,
    k: float,
    level: float = LEVEL,
    *,
    method: str,
    seed=None,
    draws: int = ranges.DRAWS,
) -> dict:
    """The estimate and the range for one total made of `groups`, whose model total over every
    crop of the frame (all of the groups' crops) is `model_total`.

    `method` is one of `ranges.METHODS` and has no default. The estimate, the variance and the
    groups are the same under every method. `rescaled-bootstrap` needs a `seed` (anything
    `numpy.random.default_rng` takes) and uses `draws` replicates.
    """
    if not math.isfinite(k):
        raise ValueError(f"k must be a number, not {k}")
    ranges.check_method(method)
    if method == "rescaled-bootstrap":
        if seed is None:
            raise ValueError("the rescaled bootstrap is seeded: give a seed")
        if draws < ranges.MIN_DRAWS:
            raise ValueError(f"at least {ranges.MIN_DRAWS} draws are needed, not {draws}")
    pieces, short, empty, terms, parts = [], [], [], [], []
    mean_sum = 0.0
    for group in groups:
        n = len(group.label)
        if len(group.model) != n:
            raise ValueError(
                f"group {group.name}: {n} labels but {len(group.model)} marks of the model"
            )
        if group.population < 1 or n > group.population:
            raise ValueError(
                f"group {group.name} holds {group.population} crops and {n} are labelled"
            )
        piece = {
            "group": group.name,
            "crops_in_frame": group.population,
            "drawn": group.drawn,
            "labelled_used": n,
            "mean_difference": None,
            "variance_term": None,
        }
        pieces.append(piece)
        if n == 0:
            empty.append(group.name)
            short.append(f"{group.name} has {_plural(0)}")
            continue
        differences = np.asarray(group.label, float) - k * np.asarray(group.model, float)
        parts.append((group.population, differences))
        piece["mean_difference"] = float(differences.mean())
        mean_sum += group.population * float(differences.mean())
        if n == group.population:
            piece["variance_term"] = (
                0.0  # every crop of the group is labelled: nothing is left to guess
            )
        elif n < 2:
            short.append(f"{group.name} has {_plural(n)}")
        else:
            piece["variance_term"] = _term(group, differences)
            terms.append((piece["variance_term"], n))
    out = {
        "method": method,
        "k": k,
        "level": level,
        "model_total": float(model_total),
        "groups": pieces,
        "estimate": None if empty else float(k * model_total + mean_sum),
        "variance": None,
        "standard_error": None,
        "degrees_of_freedom": None,
        "t_multiplier": None,
        "log_standard_error": None,
        "unbounded_above": False,
        "bootstrap": None,
        "lower": None,
        "upper": None,
        "range_status": "ok",
    }
    if short:
        out["range_status"] = "not enough labels: " + "; ".join(short)
        return out
    variance = sum(t for t, _ in terms)
    out["variance"] = float(variance)
    out["standard_error"] = math.sqrt(variance)
    if variance == 0:
        if all(p["labelled_used"] == p["crops_in_frame"] for p in pieces):
            out["lower"] = out["upper"] = out[
                "estimate"
            ]  # every crop is labelled: nothing to guess
        else:
            out["range_status"] = NO_SPREAD
        return out
    df = variance**2 / sum(t**2 / (n - 1) for t, n in terms)
    out["degrees_of_freedom"] = float(df)
    if method == "t":
        out.update(ranges.t_range(out["estimate"], out["standard_error"], df, level))
    elif method == "log-t":
        found = ranges.log_t_range(out["estimate"], out["standard_error"], df, level)
        if found is None:
            out["range_status"] = NON_POSITIVE
        else:
            out.update(found)
            if found["unbounded_above"]:
                out["upper"] = None  # JSON has no infinity: null, with `unbounded_above` true
                out["range_status"] = UNBOUNDED
    else:
        replicates = ranges.bootstrap_estimates(k * model_total, parts, draws, seed)
        out["lower"], out["upper"] = ranges.percentile_range(replicates, level)
        out["bootstrap"] = {
            "draws": draws,
            "seed": seed if np.ndim(seed) == 0 else [int(v) for v in seed],
        }
    return out


def _cells(key: dict, size: int) -> dict:
    """The picks of each (coating, group number), with the number of crops that group held in the
    frame, which is the number drawn over the odds the key gives them."""
    cells: dict = {}
    for name, about in key.items():
        if about["size"] != size:
            raise ValueError(
                f"{name} is a crop of size {about['size']}, the map is for crops of size {size}"
            )
        cells.setdefault((about["coating"], about["group"]), []).append(name)
    held = {}
    for cell, names in cells.items():
        odds = [key[n]["odds"] for n in names]
        if not np.allclose(odds, odds[0], rtol=1e-9, atol=0):
            raise ValueError(f"the odds of group {cell} are not all the same: {sorted(set(odds))}")
        crops_in_frame = len(names) / odds[0]
        if abs(crops_in_frame - round(crops_in_frame)) > 1e-6 * max(1.0, crops_in_frame):
            raise ValueError(
                f"group {cell}: {len(names)} drawn at odds {odds[0]} is not a whole number "
                f"of crops ({crops_in_frame}); the crops of a coating must be drawn in groups "
                f"of that coating alone"
            )
        held[cell] = round(crops_in_frame)
    return {"names": cells, "held": held}


def _no_section_total(method: str, k: float, held: list[str], mapped: list[str]) -> dict:
    """What stands for the section's total when the key does not hold every coating of the map."""
    only = ", ".join(held)
    every = " and ".join(mapped)
    return {
        "method": method,
        "k": k,
        "model_total": None,
        "groups": [],
        "estimate": None,
        "variance": None,
        "standard_error": None,
        "degrees_of_freedom": None,
        "t_multiplier": None,
        "log_standard_error": None,
        "unbounded_above": False,
        "bootstrap": None,
        "lower": None,
        "upper": None,
        "range_status": (
            f"no section total: the key holds only the {only} coating, and the map holds {every}; "
            "the totals of the coatings the key holds are given"
        ),
    }


def correct_section(
    section: str,
    k: float,
    folder: Path,
    key_path: Path,
    results: Path | None = None,
    *,
    method: str,
    seed: int | None = None,
    draws: int = ranges.DRAWS,
) -> dict:
    """Read the labels for `section` beside their crops in `folder`, the key `key_path` that
    `errorbudget pick` wrote, and `<results>/map-<section>.json`; give the corrected total of
    each class for each coating the key holds and for the section (the coatings added up, when the
    key holds every coating of the map; otherwise no section total, and the status says so).

    `method` is one of `ranges.METHODS` and has no default. The bootstrap needs a `seed`; each
    total (every coating and class, and the section) is given a seed of its own made from it.
    """
    if not math.isfinite(float(k)):
        raise ValueError(f"k must be a number, not {k}")
    ranges.check_method(method)
    key_path = Path(key_path)
    whole = json.loads(key_path.read_text(encoding="utf-8"))
    key = {n: a for n, a in whole.items() if a["section"] == section}
    if not key:
        raise ValueError(f"{key_path} holds no crop of the {section} section")
    map_file, mapped = read_map(paths.RESULTS if results is None else Path(results), section)
    size = mapped["size"]
    cells = _cells(key, size)
    coatings = [c for c in COATINGS if any(cell[0] == c for cell in cells["held"])]
    in_the_map = [c for c in COATINGS if any(m["coating"] == c for m in mapped["crops"])]
    place = {(c["coating"], c["row"], c["col"]): c for c in mapped["crops"]}
    for coating in coatings:
        in_map = sum(1 for c in mapped["crops"] if c["coating"] == coating)
        in_key = sum(n for cell, n in cells["held"].items() if cell[0] == coating)
        if in_map != in_key:
            raise ValueError(
                f"the odds in the key make {in_key} crops of the {coating} coating, the map "
                f"holds {in_map}: they are not for the same draw"
            )
    for name, about in key.items():
        if (about["coating"], about["row"], about["col"]) not in place:
            raise ValueError(f"{name} is at a place the map does not hold")
    read = read_labels(folder, key)
    nm = cracks.SECTIONS[section].nm_per_px
    pixel_area = nm**2

    def name_of(coating: str, number: int) -> str:
        return f"{coating}/{number}"

    coating_totals: dict = {c: {} for c in coatings}
    section_total: dict = {}
    bootstrap = method == "rescaled-bootstrap"

    def seed_of(index: int, total: int):
        return [seed, index, total] if bootstrap and seed is not None else seed

    for index, class_name in enumerate(SCORE_NAMES):
        all_groups, model_sum = [], 0.0
        for number, coating in enumerate(coatings, start=1):
            there = [c for c in mapped["crops"] if c["coating"] == coating]
            model_here = math.fsum(c[class_name] for c in there) * size**2 * pixel_area
            these = []
            for cell in sorted(c for c in cells["held"] if c[0] == coating):
                labelled = [n for n in cells["names"][cell] if n in read["labels"]]
                label = np.array(
                    [
                        float(
                            (
                                read["labels"][n].any(0) if index == 3 else read["labels"][n][index]
                            ).sum()
                        )
                        * pixel_area
                        for n in labelled
                    ]
                )
                model = np.array(
                    [
                        place[(coating, key[n]["row"], key[n]["col"])][class_name]
                        * size**2
                        * pixel_area
                        for n in labelled
                    ]
                )
                these.append(
                    Group(
                        name_of(*cell),
                        cells["held"][cell],
                        len(cells["names"][cell]),
                        label,
                        model,
                    )
                )
            coating_totals[coating][class_name] = combine(
                these,
                model_here,
                float(k),
                method=method,
                seed=seed_of(index, number),
                draws=draws,
            )
            all_groups += these
            model_sum += model_here
        if coatings == in_the_map:
            section_total[class_name] = combine(
                all_groups,
                model_sum,
                float(k),
                method=method,
                seed=seed_of(index, 0),
                draws=draws,
            )
        else:
            section_total[class_name] = _no_section_total(method, float(k), coatings, in_the_map)
    return {
        "section": section,
        "k": float(k),
        "method": method,
        "level": LEVEL,
        "unit": UNIT,
        "estimate_how": ESTIMATE_HOW,
        "variance_how": VARIANCE_HOW,
        "degrees_of_freedom_how": DEGREES_HOW,
        "range_note": RANGE_NOTES[method],
        "key_sha256": _file_hash(key_path),
        "map": {"file": map_file.name, "sha256": _file_hash(map_file)},
        "labelled": {
            "in_key": len(key),
            "labelled": len(read["labels"]),
            "missing": read["missing"],
        },
        "coatings": coating_totals,
        "section_total": section_total,
    }


def table(result: dict) -> str:
    """The any-class total of each coating and of the section, as lines of text."""
    lines = [
        f"{result['section']}, k = {result['k']:g}, range method {result['method']}, any class, "
        f"{result['unit']}"
    ]
    rows = [(c, result["coatings"][c]["any"]) for c in result["coatings"]]
    for label, one in [*rows, ("section", result["section_total"]["any"])]:
        if one["estimate"] is None and one["range_status"].startswith("no section total"):
            lines.append(f"  {label}: {one['range_status']}")
        elif one["estimate"] is None:
            lines.append(f"  {label}: no total: {one['range_status']}")
        elif one["lower"] is None:
            lines.append(f"  {label}: {one['estimate']:.4g}, no range: {one['range_status']}")
        elif one["unbounded_above"]:
            lines.append(
                f"  {label}: {one['estimate']:.4g}, range {one['lower']:.4g} to no upper end "
                f"({one['range_status']})"
            )
        else:
            if one["bootstrap"] is not None:
                how = f"{one['bootstrap']['draws']} bootstrap draws"
            else:
                how = f"degrees of freedom {one['degrees_of_freedom']:.1f}"
            lines.append(
                f"  {label}: {one['estimate']:.4g}, range {one['lower']:.4g} to "
                f"{one['upper']:.4g} ({how})"
            )
    return "\n".join(lines)
