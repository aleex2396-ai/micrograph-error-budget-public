"""The blind-label plan: where to cut the scores and how many crops to take, by a fixed rule.

`errorbudget plan` reads the map files (the share of every crop that a model marks), tries the
fixed candidates below and writes the one the rule names, in the form `crops.pick` reads, with the
table behind the choice. The stand-in for the hand label is the share the model marks as any class,
for every crop of every section and coating. Nothing here draws a sample of its own: the 2,000
simulated draws go through `crops.draw` and `crops.estimate`.

The rule (issue 12, written before any hand label exists):

1. A candidate is one way to cut the scores (`CUT_SPECS`) and one way to split a cell's crops over
   its groups (`ALLOCATIONS`). The same candidate is used for every section.
2. A cell is one coating of one section; a stratum is one group of one cell. The total number of
   crops is divided between cells by `divide_total`, the same for every candidate.
3. For each candidate, the predicted relative standard error of the total any-class area, per
   section, is `strata_variance` (the formula for a stratified sample without replacement) over the
   stand-in's total. The candidate with the smallest value at its worst section is chosen; a tie
   goes to fewer groups, then to the candidate that comes first in the fixed order.
4. Reported beside every candidate, never used to choose: the same figure for the open-crack
   stand-in, plain random sampling of the same number of crops for both, and, for the top coating
   of the sections whose published labels exist, the same figure for those labels.
"""

import itertools
import json
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

import numpy as np

from errorbudget import cracks, paths
from errorbudget.crops import COATINGS, Crop, _file_hash, draw, estimate, groups, read_map

CUT_SPECS = ((0.5,), (0.7,), (0.8,), (0.9,), (0.5, 0.8), (0.5, 0.9), (0.7, 0.9))
ALLOCATIONS = ("proportional", "equal", "neyman")
MINIMUM = 2  # crops in every group that holds crops (fewer if the group holds fewer)
DRAWS = 2000
TOLERANCE = 0.10  # formula and simulation may differ by this much, as a share of the formula
PUBLISHED_SECTIONS = ("initial", "cycled")  # the stored section's published labels are never read
PUBLISHED_COATING = "top"


@dataclass(frozen=True)
class StandIn:
    """What the model marks in every frame crop of one section, in the frame's order."""

    section: str
    crops: list[Crop]
    marked: np.ndarray  # share marked as any class
    open: np.ndarray  # share marked as open crack, reported only

    @property
    def coating(self) -> np.ndarray:
        return np.array([c.coating for c in self.crops])


# ----------------------------------------------------------------------------------- the formula


def strata_variance(
    values: Sequence[float], group_of: Sequence[int], take: Sequence[float]
) -> float:
    """Variance of the estimated total over strata, a simple random sample in each, no replacement.

    `values[i]` is crop i's value and `group_of[i]` its stratum; `take[g]` crops are taken from
    stratum g (it may be fractional). Each stratum holding N crops with n taken adds
    N (N - n) / n times the variance of its values (divided by N - 1). A stratum with no crops adds
    nothing; one with crops needs 0 < n <= N.
    """
    values = np.asarray(values, dtype=float)
    group_of = np.asarray(group_of, dtype=int)
    total = 0.0
    for g in range(len(take)):
        found = values[group_of == g]
        held = len(found)
        if held == 0:
            continue
        if not 0 < take[g] <= held * (1 + 1e-12):
            raise ValueError(f"stratum {g} holds {held} crops and {take[g]} are taken")
        if held >= 2:
            total += held * (held - take[g]) / take[g] * float(found.var(ddof=1))
    return total


def relative_se(variance: float, total: float) -> float | None:
    """Standard error over the true total; None when the total is not above zero."""
    return None if total <= 0 else math.sqrt(max(variance, 0.0)) / total


def plain_variance(values: Sequence[float], taken: int) -> float:
    """The same for one simple random sample of `taken` crops from all the values, no groups."""
    values = np.asarray(values, dtype=float)
    return strata_variance(values, np.zeros(len(values), dtype=int), [taken])


# ------------------------------------------------------------------------------ how many crops


def _largest_remainder(shares: Sequence[Fraction], total: int) -> list[int]:
    """Round shares that add up to `total` to whole numbers that still add up to it. The biggest
    fractions are rounded up first; equal fractions go to the earlier entry."""
    whole = [int(s.numerator // s.denominator) for s in shares]
    order = sorted(range(len(shares)), key=lambda i: (-(shares[i] - whole[i]), i))
    for i in order[: total - sum(whole)]:
        whole[i] += 1
    return whole


def _shares(
    low: Sequence[int], high: Sequence[int], weight: Sequence[Fraction], total: int
) -> list[Fraction] | None:
    """Shares `clip(x * weight, low, high)` for the one x that makes them add up to `total`;
    None if no x does (a group of weight zero would have to take more than its minimum)."""

    def at(x: Fraction) -> list[Fraction]:
        return [
            min(max(x * w, Fraction(lo)), Fraction(hi))
            for lo, hi, w in zip(low, high, weight, strict=True)
        ]

    marks = {Fraction(0)}
    for lo, hi, w in zip(low, high, weight, strict=True):
        if w > 0:
            marks |= {Fraction(lo) / w, Fraction(hi) / w}
    marks_sorted = sorted(marks)
    if sum(at(marks_sorted[-1])) < total:
        return None
    for before, after in itertools.pairwise(marks_sorted):
        if sum(at(after)) >= total:
            middle = at((before + after) / 2)
            active = [
                w for lo, hi, w, got in zip(low, high, weight, middle, strict=True) if lo < got < hi
            ]
            gained = total - sum(at(before))
            return at(before + gained / sum(active)) if active else at(before)
    return at(marks_sorted[-1])


def allocate(sizes: Sequence[int], weights: Sequence[float], total: int) -> list[int]:
    """Split `total` crops over groups of `sizes` crops, in proportion to `weights`.

    Every group that holds crops gets at least MINIMUM of them (all of them if it holds fewer) and
    never more than it holds; the numbers add up to `total`. A group's share is its weight times
    one common factor, held between its minimum and its size; the factor is the one that makes the
    shares add up to `total`. If that cannot be done (every weight is zero, or a group of weight
    zero would have to take more than its minimum) the crops are shared in proportion to size
    instead. Whole numbers by largest remainder, equal fractions to the earlier group.
    """
    held = [int(n) for n in sizes]
    low = [min(MINIMUM, n) for n in held]
    if total < sum(low):
        raise ValueError(f"{total} crops are fewer than the {sum(low)} that the groups need")
    if total > sum(held):
        raise ValueError(f"{total} crops are more than the {sum(held)} the groups hold")
    weight = [Fraction(float(w)) if n else Fraction(0) for w, n in zip(weights, held, strict=True)]
    shares = _shares(low, held, weight, total)
    if shares is None:
        shares = _shares(low, held, [Fraction(n) for n in held], total)
    assert shares is not None and sum(shares) == total
    found = _largest_remainder(shares, total)
    if any(not lo <= got <= hi for lo, got, hi in zip(low, found, held, strict=True)):
        raise ValueError(f"cannot give {total} crops to groups of {held}")
    return found


def divide_total(sizes: dict[str, dict[str, int]], total: int) -> dict[str, dict[str, int]]:
    """Crops for each cell: equally between the sections (the sections listed first get one more
    when it does not divide), then between a section's coatings in proportion to the crops each
    holds in the frame (largest remainders, ties to the top coating)."""
    sections = list(sizes)
    each = _largest_remainder([Fraction(total, len(sections))] * len(sections), total)
    cells = {}
    for section, share in zip(sections, each, strict=True):
        held = sizes[section]
        every = sum(held.values())
        parts = _largest_remainder([Fraction(share * n, every) for n in held.values()], share)
        cells[section] = dict(zip(held, parts, strict=True))
    return cells


def spreads(values: np.ndarray, group_of: np.ndarray, count: int) -> list[float]:
    """The standard deviation of the values in each group (0 for a group of one or none)."""
    found = []
    for g in range(count):
        here = values[group_of == g]
        found.append(float(here.std(ddof=1)) if len(here) >= 2 else 0.0)
    return found


def cuts_of(scores: np.ndarray, quantiles: Sequence[float]) -> list[float]:
    """Cut points for one section: the smallest score above zero (it parts the crops marked
    nowhere from the others), then the given quantiles of the scores above zero. Cuts that
    coincide count once."""
    marked = scores[scores > 0]
    if not len(marked):
        raise ValueError("the model marks no crop of this section: there is nothing to plan on")
    found = {float(marked.min()), *(float(np.quantile(marked, q)) for q in quantiles)}
    return sorted(found)


def share_out(
    scores: np.ndarray, group_of: np.ndarray, count: int, method: str, total: int
) -> list[int]:
    """The crops of each of `count` groups for one cell: `total` crops over the crops whose
    scores are `scores` and whose groups are `group_of`, by the allocation `method`. This is the
    rule `evaluate` applies to each cell; anything else that shares crops out the way the plan does
    calls it."""
    sizes = np.bincount(group_of, minlength=count).tolist()
    spread = spreads(scores, group_of, count)
    return allocate(sizes, _weights(method, sizes, spread), total)


# --------------------------------------------------------------------------------- candidates


def candidates() -> list[tuple[tuple[float, ...], str]]:
    """The candidates in their fixed order: by cut points as listed, then by how crops are split."""
    return [(spec, method) for spec in CUT_SPECS for method in ALLOCATIONS]


def _weights(method: str, sizes: list[int], spread: list[float]) -> list[float]:
    if method == "proportional":
        return [float(n) for n in sizes]
    if method == "equal":
        return [1.0] * len(sizes)
    if method == "neyman":
        return [n * s for n, s in zip(sizes, spread, strict=True)]
    raise ValueError(f"unknown allocation {method}")


def evaluate(
    stands: dict[str, StandIn],
    spec: Sequence[float],
    method: str,
    cells: dict[str, dict[str, int]],
    published: dict[str, tuple[np.ndarray, np.ndarray]] | None = None,
) -> dict:
    """One row of the table: the plan this candidate makes, and its predicted errors.

    `published[section]` is (positions in the section's frame of the top-coating crops, the
    published-label value of each, NaN where the labels do not cover it). It is only reported.
    """
    row: dict = {"cuts_at": list(spec), "allocation": method, "feasible": True}
    row.update(
        cuts={}, take={}, groups=0, rse_any={}, rse_open={}, plain_rse_any={}, plain_rse_open={}
    )
    row["rse_published"] = {}
    try:
        for section, stand in stands.items():
            cuts = cuts_of(stand.marked, spec)
            group_of = groups(stand.marked, cuts)
            count = len(cuts) + 1
            coating = stand.coating
            takes, var_any, var_open, taken = {}, 0.0, 0.0, 0
            for name, n in cells[section].items():
                here = coating == name
                take = share_out(stand.marked[here], group_of[here], count, method, n)
                takes[name] = take
                taken += n
                var_any += strata_variance(stand.marked[here], group_of[here], take)
                var_open += strata_variance(stand.open[here], group_of[here], take)
            row["cuts"][section] = cuts
            row["take"][section] = takes
            row["groups"] += int(np.unique(group_of).size)
            total_any, total_open = float(stand.marked.sum()), float(stand.open.sum())
            row["rse_any"][section] = relative_se(var_any, total_any)
            row["rse_open"][section] = relative_se(var_open, total_open)
            plain_any = plain_variance(stand.marked, taken)
            plain_open = plain_variance(stand.open, taken)
            row["plain_rse_any"][section] = relative_se(plain_any, total_any)
            row["plain_rse_open"][section] = relative_se(plain_open, total_open)
            if published and section in published:
                row["rse_published"][section] = _published_row(
                    stand, group_of, takes[PUBLISHED_COATING], *published[section]
                )
    except ValueError as why:
        return {"cuts_at": list(spec), "allocation": method, "feasible": False, "reason": str(why)}
    row["worst_rse_any"] = max(row["rse_any"].values())
    return row


def _published_row(
    stand: StandIn, group_of: np.ndarray, take: Sequence[int], at: np.ndarray, value: np.ndarray
) -> dict:
    """What the plan would have given for the published labels, over the crops they cover.

    Each group keeps its odds: the crops it takes are scaled to the covered crops it holds.
    """
    covered = ~np.isnan(value)
    top, got = at[covered], value[covered]
    count = len(take)
    held = np.bincount(group_of[at], minlength=count)
    here = np.bincount(group_of[top], minlength=count)
    scaled = [t * h / n if n else 0 for t, h, n in zip(take, here, held, strict=True)]
    return {
        "covered_crops": int(len(top)),
        "published_rse": relative_se(strata_variance(got, group_of[top], scaled), float(got.sum())),
        "model_rse_on_same_crops": relative_se(
            strata_variance(stand.marked[top], group_of[top], scaled),
            float(stand.marked[top].sum()),
        ),
    }


def _same(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=0.0)


def choose(rows: Sequence[dict]) -> dict:
    """The feasible row with the smallest relative standard error at its worst section; a tie
    goes to fewer groups, and a tie again to the row that comes first. Only `worst_rse_any` and
    `groups` are looked at."""
    best = None
    for row in rows:
        if not row["feasible"]:
            continue
        if best is None:
            best = row
            continue
        tied = _same(row["worst_rse_any"], best["worst_rse_any"])
        if (tied and row["groups"] < best["groups"]) or (
            not tied and row["worst_rse_any"] < best["worst_rse_any"]
        ):
            best = row
    if best is None:
        why = {r["reason"] for r in rows if not r["feasible"]}
        raise ValueError(f"no candidate can be planned: {sorted(why)}")
    return best


# ------------------------------------------------------------------------------ the simulation


def simulate(
    stand: StandIn,
    cuts: Sequence[float],
    take: dict[str, list[int]],
    seed,
    draws: int = DRAWS,
) -> dict:
    """The standard error of the estimated total over `draws` draws made by `crops.draw`, and the
    one the formula gives for the same plan."""
    group_of = groups(stand.marked, cuts)
    count = len(cuts) + 1
    names = list(take)
    stratum = np.array([names.index(c) for c in stand.coating]) * count + group_of
    taking = [t for name in names for t in take[name]]
    totals = []
    for number in range(draws):
        picked = draw(stratum, taking, [*seed, number])
        values = [stand.marked[p.index] for p in picked]
        totals.append(estimate(values, picked))
    totals = np.asarray(totals)
    formula = 0.0
    for name in names:
        here = stand.coating == name
        formula += strata_variance(stand.marked[here], group_of[here], take[name])
    formula = math.sqrt(formula)
    found = float(totals.std(ddof=1))
    negligible = 1e-9 * abs(float(stand.marked.sum()))  # a spread of nothing, up to rounding
    if formula <= negligible:
        difference = 0.0 if found <= negligible else math.inf
    else:
        difference = abs(found - formula) / formula
    return {
        "draws": draws,
        "formula_se": formula,
        "simulated_se": found,
        "difference": difference,
        "true_total": float(stand.marked.sum()),
        "simulated_mean": float(totals.mean()),
    }


# ------------------------------------------------------------------------------- the published


def published_areas(section: str, crops: Sequence[Crop]) -> np.ndarray:
    """For each crop, the share of it that the published labels mark as any class; NaN where no
    labelled tile holds the crop whole. Reads the published labels, so it is only for sections in
    PUBLISHED_SECTIONS."""
    if section not in PUBLISHED_SECTIONS:
        raise ValueError(f"the published labels of {section} are not read")
    found = np.full(len(crops), np.nan)
    wanted = list(range(len(crops)))
    for tile in cracks.tiles(section):
        rows, cols = tile.box
        inside = [
            i
            for i in wanted
            if rows.start <= crops[i].row
            and crops[i].row + crops[i].size <= rows.stop
            and cols.start <= crops[i].col
            and crops[i].col + crops[i].size <= cols.stop
        ]
        if not inside:
            continue
        marked = cracks.tile_mask(tile).any(0)
        for i in inside:
            crop = crops[i]
            part = marked[
                crop.row - rows.start : crop.row - rows.start + crop.size,
                crop.col - cols.start : crop.col - cols.start + crop.size,
            ]
            found[i] = float(part.mean())
        wanted = [i for i in wanted if i not in inside]
    return found


# ------------------------------------------------------------------------------------- the plan


def make_plan(
    stands: dict[str, StandIn],
    total: int,
    coatings: Sequence[str],
    seed: int,
    size: int,
    published: Callable[[str, Sequence[Crop]], np.ndarray] | None = None,
    draws: int = DRAWS,
) -> dict:
    """Choose the plan. `published(section, crops)` gives the published-label value of each crop
    (see `published_areas`); it is called only for the top coating of the sections in
    PUBLISHED_SECTIONS, once each, and what it gives is reported and never used to choose.
    """
    sizes = {
        section: {c: int((stand.coating == c).sum()) for c in COATINGS if c in coatings}
        for section, stand in stands.items()
    }
    cells = divide_total(sizes, total)
    at = {}
    if published is not None and PUBLISHED_COATING in coatings:
        for section, stand in stands.items():
            if section not in PUBLISHED_SECTIONS:
                continue
            top = [i for i, c in enumerate(stand.crops) if c.coating == PUBLISHED_COATING]
            at[section] = (
                np.array(top, dtype=int),
                np.asarray(published(section, [stand.crops[i] for i in top]), dtype=float),
            )
    rows = [evaluate(stands, spec, method, cells, at) for spec, method in candidates()]
    best = choose(rows)
    simulation = {}
    for k, (section, stand) in enumerate(stands.items()):
        simulation[section] = simulate(
            stand, best["cuts"][section], best["take"][section], [seed, 3, k], draws
        )
    off = {s: v["difference"] for s, v in simulation.items() if not v["difference"] <= TOLERANCE}
    if off:
        raise ValueError(
            f"the formula and {draws} simulated draws differ by more than {TOLERANCE:.0%} "
            f"for the chosen plan: {off}"
        )
    check = {
        section: {**best["rse_published"][section], "predicted_rse_any": best["rse_any"][section]}
        for section in best["rse_published"]
    }
    return {
        "plan": {
            "size": size,
            "coatings": [c for c in COATINGS if c in coatings],
            "seed": seed,
            "sections": {
                section: {"cuts": best["cuts"][section], "take": best["take"][section]}
                for section in stands
            },
        },
        "crops_asked": total,
        "crops_per_cell": cells,
        "chosen": {"cuts_at": best["cuts_at"], "allocation": best["allocation"]},
        "worst_rse_any": best["worst_rse_any"],
        "simulation": simulation,
        "check_on_published_labels": check,
        "table": rows,
    }


def stand_ins(results: Path, sections: Sequence[str], coatings: Sequence[str]) -> tuple:
    """Read `<results>/map-<section>.json` for each section: the stand-ins, the crop size and the
    hashes of the files."""
    stands, maps, sizes = {}, {}, set()
    for section in sections:
        file, mapped = read_map(results, section)
        sizes.add(mapped["size"])
        found = [c for c in mapped["crops"] if c["coating"] in coatings]
        stands[section] = StandIn(
            section,
            [Crop(section, c["coating"], c["row"], c["col"], mapped["size"]) for c in found],
            np.array([c["any"] for c in found], dtype=float),
            np.array([c["open"] for c in found], dtype=float),
        )
        maps[section] = {"file": file.name, "sha256": _file_hash(file)}
    if len(sizes) != 1:
        raise ValueError(f"the map files are for different crop sizes: {sorted(sizes)}")
    return stands, maps, sizes.pop()


def plan(
    total: int,
    coatings: Sequence[str],
    sections: Sequence[str],
    seed: int = 0,
    results: Path | None = None,
    published: Callable[[str, Sequence[Crop]], np.ndarray] | None = published_areas,
) -> dict:
    """What `errorbudget plan` records: the plan for these sections, with the table behind it."""
    folder = paths.RESULTS if results is None else Path(results)
    stands, maps, size = stand_ins(folder, sections, coatings)
    done = make_plan(stands, total, coatings, seed, size, published)
    done["maps"] = maps
    return json.loads(json.dumps(done))
