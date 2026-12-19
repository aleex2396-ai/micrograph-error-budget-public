"""Count how often a range holds the true total, on a population where the truth is known.

Prediction 1 asks how often a corrected range holds the true crack total. This module repeats a
draw on a population that has, for every crop, the truth, the model's value and the score the
groups are cut on, and counts. It scores nothing and chooses no method: the method is an argument
with no default, and the three are described in `ranges.py`.

One repeat:

1. The groups and the crops taken from each are those of one coating of `errorbudget plan`, made by
   the same functions (`plan.cuts_of`, `crops.groups`, `plan.share_out`): the crops with a score
   above zero are cut at their smallest score and at the given quantiles of those scores, the crops
   with a score of zero are a group of their own, and the number of crops asked is shared by the
   given allocation (one of `plan.ALLOCATIONS`) with at least 2 crops in each group. The cut
   quantiles and the allocation are arguments with no default, written into the recorded command
   and the result. The groups depend on the scores only, so they are made once.
2. `crops.draw` takes that many crops from each group, at random and without replacement.
3. The truth of the drawn crops stands for their labels. `correct.combine` gives the corrected
   estimate and range (the model's total over the whole population, corrected by the labels, with
   `k` as given) and the uncorrected one.

Uncorrected is the model's values standing in for the labels: the same weighted estimate and range
of the same drawn crops, with the model's value of each crop where the label would be and `k` = 0.
It is what one reports when the model is trusted and only the sampling is counted. (With `k` = 1
the model's values would leave nothing to estimate: every difference between "label" and model
would be zero.)

The count, for corrected and for uncorrected: the share of repeats whose range holds the true
total (a range holds it when lower <= truth <= upper), with the Monte Carlo error sqrt(p (1 - p) /
R) of that share over R repeats; a repeat that gives no range counts as not holding the truth and is
also reported apart, with its reasons; and the median and the 90th percentile of the range's width
over the true total, over the repeats that gave a range. Each repeat's seed is made from the
command's seed and the repeat's number.

Population. `read_population` reads either a `draw-map` results file or a plain table of rows with
`truth`, `model` and `score`. From a `draw-map` file: the truth of a crop is the drawn area in it
(`truth_area_px`), the model's value is the area the model marks after the drawing minus the area it
marked before (`marked_difference_px`), and the score the groups are cut on is the area it marks
after the drawing (`marked_after_px`); all in pixels. A file whose crops are in more than one
coating is read one coating at a time. The stored section is not read. This module does not import
PyTorch.
"""

import hashlib
import json
import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from errorbudget import correct, plan, ranges
from errorbudget.crops import draw
from errorbudget.record import recorded

LEVEL = correct.LEVEL
KEPT_ASIDE = "stored"

UNITS_DRAW_MAP = (
    "pixels: truth = area of the drawn cracks in the crop, model = area the model marks after the "
    "drawing minus before, score = area the model marks after the drawing"
)


@dataclass(frozen=True)
class Population:
    """One value per crop: the truth, the model's value, and the score the groups are cut on."""

    truth: np.ndarray
    model: np.ndarray
    score: np.ndarray
    source: object
    units: str = "the table's own units"

    def __post_init__(self):
        sizes = {len(self.truth), len(self.model), len(self.score)}
        if len(sizes) != 1 or not sizes.pop():
            raise ValueError(
                "a population needs the same, non-zero number of values in each column"
            )


# ---- reading a population ----------------------------------------------------------------------


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_population(path, coating: str | None = None) -> Population:
    """Read a `draw-map` results file or a plain table; see the module's docstring."""
    path = Path(path)
    found = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(found, dict) and "exit_code" in found and "result" in found:
        if found["exit_code"] != 0 or found["result"] is None:
            raise ValueError(f"{path} records a run that did not finish: it is not a result")
        found = found["result"]
    rows = found if isinstance(found, list) else found.get("crops")
    if not rows:
        raise ValueError(f"{path} holds no crops")
    if isinstance(found, dict) and found.get("section") == KEPT_ASIDE:
        raise ValueError(f"the {KEPT_ASIDE} section is kept aside: it is not read here")
    drawn = "truth_area_px" in rows[0]
    names = (
        ("truth_area_px", "marked_difference_px", "marked_after_px")
        if drawn
        else ("truth", "model", "score")
    )
    for column in names:
        for row in rows:
            if column not in row:
                raise ValueError(f"{path}: a crop has no {column!r}")
    coatings = sorted({r["coating"] for r in rows if r.get("coating") is not None})
    if coating is None and len(coatings) > 1:
        raise ValueError(
            f"{path} holds crops of the coatings {' and '.join(coatings)}: say which one to count"
        )
    if coating is not None:
        rows = [r for r in rows if r.get("coating") == coating]
        if not rows:
            raise ValueError(f"{path} holds no crop of the {coating} coating")
    columns = []
    for column in names:
        values = np.array([float(r[column]) for r in rows])
        if not np.isfinite(values).all():
            raise ValueError(f"{path}: {column!r} is not a number for some crop")
        columns.append(values)
    source = {
        "file": path.name,
        "sha256": _hash(path),
        "kind": "draw-map results file" if drawn else "plain table",
        "coating": coating,
        "crops": len(rows),
    }
    return Population(*columns, source, UNITS_DRAW_MAP if drawn else "the table's own units")


# ---- the count ---------------------------------------------------------------------------------


def _quantile(sorted_values: list[float], q: float) -> float | str:
    """The q-th quantile by linear interpolation between ranks, as `numpy.quantile` gives it. When
    the rank needs a width that is unbounded (infinite) the answer is the word "unbounded", never a
    NaN: it is a number when the rank falls on, or between, numbers."""
    position = q * (len(sorted_values) - 1)
    low, high = math.floor(position), math.ceil(position)
    fraction = position - low
    if fraction == 0 or low == high:
        value = sorted_values[low]
        return "unbounded" if math.isinf(value) else value
    if math.isinf(sorted_values[high]):
        return "unbounded"
    return sorted_values[low] + fraction * (sorted_values[high] - sorted_values[low])


def count_holds(true_total: float, found: Sequence[tuple[float, float] | None]) -> dict:
    """Count, over repeats, how often a range holds the true total. `found` has one entry for each
    repeat: `(lower, upper)` (an upper end of infinity is a range with no upper end), or None when
    the repeat gave no range. A repeat with no range does not hold the truth; it is counted apart
    as well. A range with no upper end does hold it when the lower end is at or below it, and is
    counted apart too ("unbounded"). The median and the 90th percentile of the widths over the true
    total count an unbounded width as larger than any number: they are the word "unbounded" when
    the rank they need falls on, or between, an unbounded width and another, and numbers
    otherwise."""
    repeats = len(found)
    if not repeats:
        raise ValueError("no repeats to count")
    held = sum(1 for r in found if r is not None and r[0] <= true_total <= r[1])
    given = [r for r in found if r is not None]
    unbounded = sum(1 for r in given if math.isinf(r[1]))
    share = held / repeats
    widths = (
        sorted((upper - lower) / true_total for lower, upper in given) if true_total > 0 else []
    )
    return {
        "repeats": repeats,
        "holds": held,
        "share_holding": share,
        "monte_carlo_error": math.sqrt(share * (1 - share) / repeats),
        "no_range": repeats - len(given),
        "share_no_range": (repeats - len(given)) / repeats,
        "unbounded": unbounded,
        "share_unbounded": unbounded / repeats,
        "width_ratio": {
            "repeats": len(given),
            "median": _quantile(widths, 0.5) if widths else None,
            "p90": _quantile(widths, 0.9) if widths else None,
        },
    }


# ---- the groups and the crops in each ------------------------------------------------------------


def design(
    score: Sequence[float], crops: int, cuts_at: Sequence[float], allocation: str
) -> tuple[np.ndarray, list[int], list[float]]:
    """The group of each crop, the crops to take from each group, and the cut points: what
    `errorbudget plan` makes for one coating with the quantiles `cuts_at` and the `allocation`."""
    if not cuts_at or not all(0 < q < 1 for q in cuts_at):
        raise ValueError(f"the cut quantiles must be numbers between 0 and 1, not {list(cuts_at)}")
    if allocation not in plan.ALLOCATIONS:
        raise ValueError(f"unknown allocation {allocation!r}: use {', '.join(plan.ALLOCATIONS)}")
    score = np.asarray(score, dtype=float)
    cuts = plan.cuts_of(score, cuts_at)
    group_of = plan.groups(score, cuts)
    take = plan.share_out(score, group_of, len(cuts) + 1, allocation, crops)
    return group_of, take, cuts


# ---- repeating the draw ------------------------------------------------------------------------


def one_repeat(
    population: Population,
    group_of: np.ndarray,
    take: Sequence[int],
    k: float,
    method: str,
    seed: Sequence[int],
    draws: int = ranges.DRAWS,
) -> tuple[dict, dict]:
    """One draw: the corrected total and range, and the uncorrected ones (as `correct.combine`
    gives them). `seed` is a list of whole numbers."""
    picks = draw(group_of, take, seed)
    model_total = float(population.model.sum())
    corrected, standing_in = [], []
    for g, n in enumerate(take):
        held = int((group_of == g).sum())
        if not held:
            continue
        index = [p.index for p in picks if p.group == g]
        name = f"group/{g}"
        corrected.append(
            correct.Group(name, held, n, population.truth[index], population.model[index])
        )
        standing_in.append(
            correct.Group(name, held, n, population.model[index], population.model[index])
        )
    return (
        correct.combine(corrected, model_total, k, method=method, seed=[*seed, 1], draws=draws),
        correct.combine(standing_in, model_total, 0.0, method=method, seed=[*seed, 2], draws=draws),
    )


def _reason(status: str) -> str:
    return status.split(":")[0]


def _counted(true_total: float, repeats: list[dict], k: float) -> dict:
    found = [
        None
        if r["lower"] is None
        else (r["lower"], math.inf if r["unbounded_above"] else r["upper"])
        for r in repeats
    ]
    counted = count_holds(true_total, found)
    reasons: dict[str, int] = {}
    for r in repeats:
        if r["lower"] is None:
            reasons[_reason(r["range_status"])] = reasons.get(_reason(r["range_status"]), 0) + 1
    return {"k": k, **counted, "no_range_reasons": reasons}


def simulate(
    population: Population,
    group_of: Sequence[int],
    take: Sequence[int],
    k: float,
    method: str,
    repeats: int,
    seed: int,
    draws: int = ranges.DRAWS,
) -> dict:
    """Repeat the draw `repeats` times with the groups and `take` given, and count. Repeat `i` is
    drawn with the seed `[seed, i]`."""
    group_of = np.asarray(group_of, dtype=int)
    if len(group_of) != len(population.truth):
        raise ValueError(f"{len(group_of)} groups for {len(population.truth)} crops")
    if repeats < 1:
        raise ValueError(f"the number of repeats must be at least 1, not {repeats}")
    ranges.check_method(method)
    corrected, uncorrected = [], []
    for i in range(repeats):
        c, u = one_repeat(population, group_of, take, k, method, [seed, i], draws)
        corrected.append(c)
        uncorrected.append(u)
    true_total = float(population.truth.sum())
    return {
        "method": method,
        "k": k,
        "repeats": repeats,
        "seed": seed,
        "bootstrap_draws": draws if method == "rescaled-bootstrap" else None,
        "true_total": true_total,
        "model_total": float(population.model.sum()),
        "corrected": _counted(true_total, corrected, k),
        "uncorrected": _counted(true_total, uncorrected, 0.0),
    }


def coverage(
    population: Population,
    crops: int,
    k: float,
    method: str,
    repeats: int,
    seed: int,
    *,
    cuts_at: Sequence[float],
    allocation: str,
    draws: int = ranges.DRAWS,
) -> dict:
    """The groups and shares of `errorbudget plan` for `crops` crops, with the cut quantiles and
    the allocation given, then `simulate`."""
    group_of, take, cuts = design(population.score, crops, cuts_at, allocation)
    found = simulate(population, group_of, take, k, method, repeats, seed, draws)
    held = np.bincount(group_of, minlength=len(take))
    return {
        "source": population.source,
        "units": population.units,
        "crops_per_repeat": crops,
        "rule": {
            "cuts_at": list(cuts_at),
            "allocation": allocation,
            "cuts": cuts,
            "how": (
                "as `errorbudget plan` does for one coating: the crops scoring above zero are "
                "cut at their smallest score and at the given quantiles of their scores, the "
                "crops scoring zero are a group of their own, and the crops are shared out by "
                "the given allocation with at least 2 in a group; `groups` gives the crops "
                "per group actually used (the plan's rule shares by group size instead when "
                "the crops asked exceed what the groups with a spread can hold)"
            ),
            "groups": [
                {"group": f"group/{g}", "crops_in_frame": int(held[g]), "drawn": int(take[g])}
                for g in range(len(take))
                if held[g]
            ],
        },
        "uncorrected_how": (
            "the model's value of each drawn crop stands in for its label, with k = 0: the same "
            "weighted estimate and range, counting the sampling only"
        ),
        **found,
    }


# ---- the command -------------------------------------------------------------------------------


def name_of(
    path, method: str, k: float, crops: int, seed: int, cuts_at: Sequence[float], allocation: str
) -> str:
    cuts = "_".join(format(q, "g") for q in cuts_at)
    return (
        f"coverage-{Path(path).stem}-{method}-k{format(k, 'g')}-n{crops}-cuts{cuts}-{allocation}"
        f"-seed{seed}"
    )


def run(
    path,
    crops: int,
    k: float,
    method: str,
    repeats: int,
    seed: int,
    *,
    cuts_at: Sequence[float],
    allocation: str,
    draws: int = ranges.DRAWS,
    coating: str | None = None,
    results=None,
) -> dict:
    """Read the population, count, and write `coverage-<file>-<method>-...json` through
    `record.recorded`."""
    argv = [
        "errorbudget",
        "coverage",
        str(path),
        "--crops",
        str(crops),
        "--k",
        str(k),
        "--method",
        method,
        "--repeats",
        str(repeats),
        "--seed",
        str(seed),
        "--cuts",
        *(format(q, "g") for q in cuts_at),
        "--allocation",
        allocation,
    ]
    if method == "rescaled-bootstrap":
        argv += ["--draws", str(draws)]
    if coating is not None:
        argv += ["--coating", coating]

    def work() -> dict:
        population = read_population(path, coating)
        return coverage(
            population,
            crops,
            k,
            method,
            repeats,
            seed,
            cuts_at=cuts_at,
            allocation=allocation,
            draws=draws,
        )

    return recorded(name_of(path, method, k, crops, seed, cuts_at, allocation), argv, work, results)


def summary(found: dict) -> str:
    """The count as lines of text."""
    lines = [
        f"{found['source']['file'] if isinstance(found['source'], dict) else found['source']}: "
        f"range method {found['method']}, k = {found['k']:g}, "
        f"{found['crops_per_repeat']} crops a repeat, {found['repeats']} repeats, "
        f"seed {found['seed']}",
        "groups (crops in the frame, crops drawn): "
        + ", ".join(f"{g['crops_in_frame']}/{g['drawn']}" for g in found["rule"]["groups"]),
        f"true total {found['true_total']:.6g}, model total {found['model_total']:.6g} "
        f"({found['units'].split(':')[0]})",
    ]
    for part in ("corrected", "uncorrected"):
        one = found[part]
        width = one["width_ratio"]

        def say(value):
            return value if isinstance(value, str) else f"{value:.3g}"

        wide = (
            "no width to report"
            if width["median"] is None
            else f"median {say(width['median'])}, 90th percentile {say(width['p90'])}"
        )
        reasons = "; ".join(f"{n} x {why}" for why, n in one["no_range_reasons"].items())
        lines.append(
            f"{part} (k = {one['k']:g}): holds the true total in {one['share_holding']:.1%} of "
            f"{one['repeats']} repeats (Monte Carlo error {one['monte_carlo_error']:.1%}); "
            f"no range in {one['share_no_range']:.1%}"
            + (f" ({reasons})" if reasons else "")
            + f"; unbounded above (no upper end) in {one['share_unbounded']:.1%}"
        )
        lines.append(f"  width of the range over the true total, where there is one: {wide}")
    return "\n".join(lines)
