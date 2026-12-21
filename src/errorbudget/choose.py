"""Two ways of choosing crops to label, drawn again and again on a section's published labels.

Analysis plan, sections 5 and 7. For one section and one crack class (`published.py`) the
population holds, for every crop of the set, the published label, the model's value and the score.
A user with a number of labelled crops would have drawn them in one of two ways, and each is
repeated here with the corrected total and its range worked out every time:

- Guided: exactly `coverage`'s repeat with the cut quantiles 0.7 and 0.9 and the Neyman allocation
  (`errorbudget plan`'s rule), on the crops of the set themselves: the cut points and the shares
  are made from the crops of the set and the scores of the seed-0 model.
- Random: the same number of crops from the same crops with equal odds, without replacement: one
  group holding every crop, the same estimate and the same range code.

Both take `k` and the range method as given, and repeat `repeats` times. Repeat `i` of the guided
way is drawn with the seed `[seed, i]`, as `coverage` does; the random way uses the seed
`[seed, i, RANDOM_STREAM]`, a stream of its own.

What is counted, for each way: the median width of the 95% range, where a repeat with no range and a
repeat whose range is unbounded above both count as infinitely wide (so the median can be
infinite: a median whose middle pair holds an infinite width is infinite); the share of repeats
with no range and the share with an unbounded range, reported apart; how often the range holds the
published total over the same crops; and the median width over that total. The guided way is
`narrower` than the random one only when its median width is strictly smaller: two infinite
medians, or two equal ones, are not narrower.

`prediction_3` scores Prediction 3 from the results of `label-draws`. It is never run here on a real
label: the scoring belongs to the final run, from a clean commit. The corrected totals of every run
are corrected towards the published labels, not towards the truth.
"""

import json
import math
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from errorbudget import coverage, ranges

CUTS_AT = (0.7, 0.9)
ALLOCATION = "neyman"
WAYS = ("guided", "random")
RANDOM_STREAM = 3  # the random way's own stream: [seed, repeat, RANDOM_STREAM]
UNBOUNDED = "unbounded"
WORDS = "corrected towards the dataset's published labels, not towards the truth"
METHOD = (
    "A trained model reads the whole section. A few small crops are drawn at random, with higher "
    "odds where it sees cracks. Their published labels alone estimate the section's crack total, "
    "with a 95% range."
)
"""The method, in plain words. It rests on `docs/blind-labels.md` ("Groups, odds and weights": a
model reads the whole section, crops are grouped by the share it marks and drawn at random inside
each group, the labels of the picked crops alone are weighted back by their odds) and on
`docs/analysis-plan.md`, section 2 ("the labelled crops alone ... the model deciding only where
to look") and section 5 (the plan's own name for the guided choice: crops "where the model sees
cracks")."""


def repeat_seed(way: str, seed: int, repeat: int) -> list[int]:
    """The seed of one repeat: `[seed, repeat]` as `coverage` makes it for the guided way, and a
    stream of its own for the random one."""
    if way == "guided":
        return [seed, repeat]
    if way == "random":
        return [seed, repeat, RANDOM_STREAM]
    raise ValueError(f"unknown way {way!r}: use one of {', '.join(WAYS)}")


# ---- the two designs -----------------------------------------------------------------------------


def guided_design(score: Sequence[float], crops: int) -> tuple[np.ndarray, list[int], list[float]]:
    """The group of each crop, the crops to take from each, and the cut points: `coverage.design`
    with the quantiles and the allocation of Prediction 3."""
    return coverage.design(score, crops, CUTS_AT, ALLOCATION)


def random_design(in_set: int, crops: int) -> tuple[np.ndarray, list[int]]:
    """One group holding every crop of the set, and `crops` crops to take from it."""
    if crops < 1:
        raise ValueError(f"the number of crops must be at least 1, not {crops}")
    if crops > in_set:
        raise ValueError(f"{crops} crops are more than the {in_set} the set holds")
    return np.zeros(in_set, dtype=int), [crops]


# ---- repeating the draw --------------------------------------------------------------------------


def repeats_of(
    population: coverage.Population,
    group_of: Sequence[int],
    take: Sequence[int],
    k: float,
    method: str,
    repeats: int,
    seed: int,
    way: str,
    draws: int = ranges.DRAWS,
) -> list[dict]:
    """The corrected estimate and range (as `correct.combine` gives them) of each of `repeats`
    draws, made with `coverage.one_repeat`."""
    if repeats < 1:
        raise ValueError(f"the number of repeats must be at least 1, not {repeats}")
    ranges.check_method(method)
    group_of = np.asarray(group_of, dtype=int)
    if len(group_of) != len(population.truth):
        raise ValueError(f"{len(group_of)} groups for {len(population.truth)} crops")
    return [
        coverage.one_repeat(
            population, group_of, take, k, method, repeat_seed(way, seed, i), draws
        )[0]
        for i in range(repeats)
    ]


# ---- counting ------------------------------------------------------------------------------------


def width_of(repeat: dict) -> float:
    """The width of a repeat's range; infinity when there is none or it has no upper end."""
    if repeat["lower"] is None or repeat["unbounded_above"]:
        return math.inf
    return float(repeat["upper"] - repeat["lower"])


def median_of(values: Sequence[float]) -> float:
    """The median of widths, some of them perhaps infinite: the middle one, or the mean of the
    middle pair (infinite if the larger of the pair is)."""
    if not len(values):
        raise ValueError("no widths to take a median of")
    ordered = sorted(values)
    n, mid = len(ordered), len(ordered) // 2
    if n % 2:
        return float(ordered[mid])
    low, high = ordered[mid - 1], ordered[mid]
    return math.inf if math.isinf(high) else float((low + high) / 2)


def _say(width: float) -> float | str:
    return UNBOUNDED if math.isinf(width) else width


def _number(width) -> float:
    if isinstance(width, str):
        if width != UNBOUNDED:
            raise ValueError(f"a width is a number or {UNBOUNDED!r}, not {width!r}")
        return math.inf
    if width is None or math.isnan(width):
        raise ValueError(f"a width is a number or {UNBOUNDED!r}, not {width!r}")
    return float(width)


def count_way(true_total: float, repeats: Sequence[dict]) -> dict:
    """What is counted for one way over its repeats (see the module's docstring). Widths that are
    infinite are given as the word "unbounded"."""
    found = [
        None
        if r["lower"] is None
        else (r["lower"], math.inf if r["unbounded_above"] else r["upper"])
        for r in repeats
    ]
    counted = coverage.count_holds(true_total, found)
    median = median_of([width_of(r) for r in repeats])
    return {
        "repeats": counted["repeats"],
        "holds": counted["holds"],
        "share_holding": counted["share_holding"],
        "monte_carlo_error": counted["monte_carlo_error"],
        "no_range": counted["no_range"],
        "share_no_range": counted["share_no_range"],
        "unbounded": counted["unbounded"],
        "share_unbounded": counted["share_unbounded"],
        "median_width": _say(median),
        "median_width_over_total": None if not true_total > 0 else _say(median / true_total),
    }


def narrower(guided, random) -> bool:
    """True only when the guided median width is strictly smaller than the random one. Medians are
    numbers or the word "unbounded"; two unbounded, or two equal, are not narrower."""
    return bool(_number(guided) < _number(random))


def _first(repeat: dict) -> dict:
    keep = (
        "estimate",
        "lower",
        "upper",
        "unbounded_above",
        "range_status",
        "standard_error",
        "degrees_of_freedom",
    )
    return {key: repeat[key] for key in keep}


def per_repeat(repeats: Sequence[dict]) -> dict:
    """What a verdict between sections needs from every repeat of a way."""
    return {
        key: [None if r[key] is None else float(r[key]) for r in repeats]
        for key in ("estimate", "standard_error", "degrees_of_freedom")
    }


def compare(
    population: coverage.Population,
    crops: int,
    k: float,
    method: str,
    repeats: int,
    seed: int,
    draws: int = ranges.DRAWS,
    keep: bool = False,
) -> dict:
    """Both ways on one population, `crops` crops a repeat. `keep` also keeps the estimate, standard
    error and degrees of freedom of every guided repeat, for the verdicts between sections."""
    group_of, take, cuts = guided_design(population.score, crops)
    at_random = random_design(len(population.truth), crops)
    true_total = float(population.truth.sum())
    drawn = {
        "guided": repeats_of(population, group_of, take, k, method, repeats, seed, "guided", draws),
        "random": repeats_of(population, *at_random, k, method, repeats, seed, "random", draws),
    }
    out: dict = {
        "published_total": true_total,
        "model_total": float(population.model.sum()),
        "cuts": cuts,
        "groups": [
            {"group": f"group/{g}", "crops_in_set": int(n), "drawn": int(take[g])}
            for g, n in enumerate(np.bincount(group_of, minlength=len(take)))
            if n
        ],
    }
    for way, found in drawn.items():
        out[way] = {**count_way(true_total, found), "first_repeat": _first(found[0])}
    if keep:
        out["guided"]["per_repeat"] = per_repeat(drawn["guided"])
    out["narrower"] = narrower(out["guided"]["median_width"], out["random"]["median_width"])
    return out


# ---- the score of Prediction 3 -------------------------------------------------------------------

SCORED_CROPS = {"initial": 10, "cycled": 11, "stored": 10}  # the sampling plan's top coatings
MORE_CROPS = (20, 40, 80)  # shown beside, for the corrected totals and the verdicts
SCORED_CLASS = "open"  # "large cracks"
SCORED_K = 0.0
SCORED_METHOD = "log-t"
SCORED_REPEATS = 2000
SCORED_SEED = 1
SECTIONS_NEEDED = 2  # of the three


def _guided_rule() -> dict:
    return {"cuts_at": list(CUTS_AT), "allocation": ALLOCATION}


def scoring_problems(results: Sequence[dict]) -> list[str]:
    """What stops Prediction 3 being scored from these results of `label-draws`, as sentences; an
    empty list when each of the three sections has exactly one run made as the plan says."""
    problems = []
    for section, crops in SCORED_CROPS.items():
        mine = [
            r
            for r in results
            if r.get("section") == section
            and r.get("k") == SCORED_K
            and r.get("method") == SCORED_METHOD
        ]
        if not mine:
            problems.append(
                f"no run of the {section} section with k {SCORED_K:g} and the {SCORED_METHOD} range"
            )
            continue
        if len(mine) > 1:
            problems.append(
                f"more than one run of the {section} section with k {SCORED_K:g} and the "
                f"{SCORED_METHOD} range: say which one scores"
            )
            continue
        (one,) = mine
        if one.get("repeats") != SCORED_REPEATS:
            problems.append(
                f"the {section} run has {one.get('repeats')} repeats; Prediction 3 is scored on "
                f"{SCORED_REPEATS:,} repeats"
            )
        if one.get("seed") != SCORED_SEED:
            problems.append(
                f"the {section} run has seed {one.get('seed')}; Prediction 3 is scored with seed "
                f"{SCORED_SEED}"
            )
        if one.get("guided_rule") != _guided_rule():
            problems.append(
                f"the {section} run was guided with {one.get('guided_rule')}; Prediction 3 is "
                f"scored with the cut quantiles {list(CUTS_AT)} and the {ALLOCATION} allocation"
            )
        draw = one.get("runs", {}).get(str(crops))
        if draw is None:
            problems.append(f"the {section} run has no draw of {crops} crops")
        elif SCORED_CLASS not in draw.get("classes", {}):
            problems.append(
                f"the {section} run's draw of {crops} crops has no {SCORED_CLASS} class, "
                "which is the one Prediction 3 is scored on"
            )
    return problems


def _pct(share: float) -> str:
    return f"{share:.1%}"


def _section_sentence(section: str, crops: int, cell: dict) -> dict:
    g, r = cell["guided"], cell["random"]
    is_narrower = narrower(g["median_width"], r["median_width"])
    held = (
        f"the guided range held the published total in {_pct(g['share_holding'])} of repeats and "
        f"the random one in {_pct(r['share_holding'])}"
    )
    said = (
        f"{section}, {crops} crops: the median width of the 95% range is {g['median_width']} for "
        f"the guided choice and {r['median_width']} for the random one, so the guided range is "
        f"{'narrower' if is_narrower else 'not narrower'}; {held}"
    )
    if is_narrower and g["share_holding"] < r["share_holding"]:
        said += "; the narrower range holds the published total less often"
    return {
        "section": section,
        "crops": crops,
        "guided_median_width": g["median_width"],
        "random_median_width": r["median_width"],
        "guided_share_holding": g["share_holding"],
        "random_share_holding": r["share_holding"],
        "narrower": is_narrower,
        "sentence": said + f" ({WORDS}).",
    }


def prediction_3(results: Sequence[dict]) -> dict:
    """Prediction 3 from the results of `label-draws`: met when the guided choice is narrower for
    the open class, with the sections' own numbers of crops, `k` 0 and the log-t range, in at least
    2 of the 3 sections. Only those cells are read. Raises, naming what is missing, when the
    three sections do not each have one run made as the analysis plan says."""
    problems = scoring_problems(results)
    if problems:
        raise ValueError("Prediction 3 cannot be scored: " + "; ".join(problems))
    per = {}
    for section, crops in SCORED_CROPS.items():
        (one,) = [
            r
            for r in results
            if r["section"] == section and r["k"] == SCORED_K and r["method"] == SCORED_METHOD
        ]
        per[section] = _section_sentence(
            section, crops, one["runs"][str(crops)]["classes"][SCORED_CLASS]
        )
    won = [s for s, v in per.items() if v["narrower"]]
    met = len(won) >= SECTIONS_NEEDED
    sentence = (
        f"Prediction 3 is {'met' if met else 'not met'}: the guided choice has the narrower range "
        f"for open cracks in {len(won)} of {len(per)} sections"
        + (f" ({', '.join(won)})" if won else "")
        + f"; {SECTIONS_NEEDED} are needed ({WORDS})."
    )
    return {
        "met": met,
        "needed": SECTIONS_NEEDED,
        "sections_narrower": won,
        "class": SCORED_CLASS,
        "k": SCORED_K,
        "method": SCORED_METHOD,
        "per_section": per,
        "sentence": sentence,
    }


# ---- verdicts between sections -------------------------------------------------------------------

TOLERANCES = (1.1, 1.2, 1.3, 1.5)  # 10%, 20%, 30% and 50%
COST_NAMES = ("wrong_accept", "wrong_reject", "more_imaging")
COSTS_ARE = (
    "example costs given on the command line: assumptions, not measured; they have no default"
)


def _key(tolerance: float) -> str:
    return format(tolerance, "g")


def _per_area(total: dict, area: float) -> dict:
    """A total, its standard error and degrees of freedom, per unit of area of the set."""
    est, se = total.get("estimate"), total.get("standard_error")
    return {
        "estimate": None if est is None else est / area,
        "standard_error": None if se is None else se / area,
        "degrees_of_freedom": total.get("degrees_of_freedom"),
    }


def _end(x):
    return None if x is None else (UNBOUNDED if math.isinf(x) else x)


def _check_costs(costs: dict | None) -> dict | None:
    if costs is None:
        return None
    from errorbudget import verdict

    values = {name: verdict._cost(f"cost_{name}", costs[name]) for name in COST_NAMES}
    return {**values, "assumption": COSTS_ARE}


def _answer(one) -> dict:
    return {"answer": one.answer, "higher": one.higher, "detail": one.detail}


def pair_verdicts(
    first_a: dict,
    first_b: dict,
    repeats_a: dict | None,
    repeats_b: dict | None,
    area_a: float,
    area_b: float,
    tolerances: Sequence[float] = TOLERANCES,
    costs: dict | None = None,
) -> dict:
    """The verdict for two sections on one class and one number of crops: the ratio b / a of their
    corrected totals per unit of area of their sets, with its range (`verdict.ratio_range`), read at
    each tolerance (`verdict.across`) with the two tolerances at which the answer flips
    (`verdict.flips`), from the first repeat; and, over the repeats (repeat `i` of one section with
    repeat `i` of the other), the share of repeats that give each answer at each tolerance.

    `first_a`, `first_b` hold `estimate`, `standard_error` and `degrees_of_freedom`; `repeats_a`
    and `repeats_b` hold the three as lists, one entry for each repeat (or are None). `costs` are
    the example costs of `verdict.cost_table`, with no default."""
    from errorbudget import verdict

    checked = _check_costs(costs)
    one = verdict.ratio_range(_per_area(first_a, area_a), _per_area(first_b, area_b))
    seen = verdict.across(one.lower, one.upper, tolerances)
    first_low, second_low = verdict.flips(one.lower, one.upper)
    first = {
        "ratio": one.ratio,
        "lower": one.lower,
        "upper": _end(one.upper),
        "no_range": one.reason,
        "answers": {_key(t): _answer(v) for t, v in zip(tolerances, seen, strict=True)},
        "flips": {"first": first_low, "second": _end(second_low)},
        "cost_table": None,
    }
    if checked is not None and one.reason is None:
        first["cost_table"] = {}
        for tolerance in tolerances:
            table = verdict.cost_table(
                one.log_ratio, one.log_standard_error, one.degrees_of_freedom, tolerance,
                *(checked[name] for name in COST_NAMES),
            )  # fmt: skip
            first["cost_table"][_key(tolerance)] = {
                "chance_beyond": table.chance_beyond,
                "cost_accept": table.cost_accept,
                "cost_reject": table.cost_reject,
                "smaller": table.smaller,
                "worth_considering": table.worth_considering,
                "line": table.line,
            }
    out: dict = {"first_repeat": first, "over_repeats": None, "costs": checked}
    if repeats_a is None or repeats_b is None:
        return out
    count = len(repeats_a["estimate"])
    if count != len(repeats_b["estimate"]) or not count:
        raise ValueError("the two sections need the same, non-zero number of repeats")
    tallies = {
        _key(t): {**dict.fromkeys(verdict.ANSWERS, 0), "real_higher_A": 0, "real_higher_B": 0}
        for t in tolerances
    }
    without = 0
    for i in range(count):
        found = verdict.ratio_range(
            _per_area({key: values[i] for key, values in repeats_a.items()}, area_a),
            _per_area({key: values[i] for key, values in repeats_b.items()}, area_b),
        )
        without += found.reason is not None
        for tolerance, got in zip(
            tolerances, verdict.across(found.lower, found.upper, tolerances), strict=True
        ):
            tally = tallies[_key(tolerance)]
            tally[got.answer] += 1
            if got.higher is not None:
                tally[f"real_higher_{got.higher}"] += 1
    out["over_repeats"] = {
        "repeats": count,
        "no_range": without,
        "shares": {
            t: {name: n / count for name, n in tally.items()} for t, tally in tallies.items()
        },
    }
    return out


def _same(files: Sequence[dict], key: str):
    found = {json.dumps(f.get(key), sort_keys=True) for f in files}
    if len(found) != 1:
        raise ValueError(f"the results were not made alike: they differ in {key!r}")
    return files[0].get(key)


def _levels(a: dict, b: dict) -> list[tuple[str, int, int]]:
    """The numbers of crops, as (name, crops in a, crops in b), that both sections' results hold:
    each section's own number, then 20, 40 and 80."""
    found = []
    own_a, own_b = SCORED_CROPS[a["section"]], SCORED_CROPS[b["section"]]
    if str(own_a) in a["runs"] and str(own_b) in b["runs"]:
        found.append(("scored", own_a, own_b))
    found += [(str(n), n, n) for n in MORE_CROPS if str(n) in a["runs"] and str(n) in b["runs"]]
    return found


def _corrected(result: dict) -> dict:
    """What the page needs of one section's result, without the repeats."""
    runs = {}
    for crops, run in result["runs"].items():
        runs[crops] = {
            name: {
                "published_total": cell["published_total"],
                "model_total": cell["model_total"],
                "first_repeat": cell["guided"]["first_repeat"],
                **{
                    key: cell["guided"][key]
                    for key in (
                        "share_holding",
                        "median_width",
                        "median_width_over_total",
                        "share_no_range",
                        "share_unbounded",
                    )
                },
            }
            for name, cell in run["classes"].items()
        }
    return {"population": result["population"], "runs": runs}


def between(files: Sequence[dict], costs: dict, tolerances: Sequence[float] = TOLERANCES) -> dict:
    """Verdicts between sections from the results of `label-draws` (the `result` of each file):
    corrected totals as a user with that many labelled crops would have got them, the verdict for
    each pair of sections and each class at each number of crops, the cost table of each pair at
    the sections' own numbers of crops, and Prediction 3 when the three results it needs are among
    them. `costs` are the example costs, with no default."""
    files = sorted(files, key=lambda f: list(SCORED_CROPS).index(f["section"]))
    names = [f["section"] for f in files]
    if len(files) < 2 or len(set(names)) != len(names):
        raise ValueError(f"name two or three different sections, once each, not {names}")
    for key in ("k", "method", "repeats", "seed", "guided_rule"):
        _same(files, key)
    checked = _check_costs(costs)
    problems = scoring_problems(files)
    out: dict = {
        "words": WORDS,
        "k": files[0]["k"],
        "method": files[0]["method"],
        "repeats": files[0]["repeats"],
        "seed": files[0]["seed"],
        "tolerances": list(tolerances),
        "costs": checked,
        "sections": names,
        "corrected_totals": {f["section"]: _corrected(f) for f in files},
        "prediction_3": (
            {"scored": False, "problems": problems} if problems else prediction_3(files)
        ),
        "verdicts": [],
        "skipped": [],
    }
    for i, a in enumerate(files):
        for b in files[i + 1 :]:
            levels = _levels(a, b)
            if not levels:
                out["skipped"].append(
                    f"{a['section']} and {b['section']}: no number of crops in both"
                )
            for level, crops_a, crops_b in levels:
                for name in a["runs"][str(crops_a)]["classes"]:
                    cell_a = a["runs"][str(crops_a)]["classes"][name]["guided"]
                    cell_b = b["runs"][str(crops_b)]["classes"][name]["guided"]
                    found = pair_verdicts(
                        cell_a["first_repeat"],
                        cell_b["first_repeat"],
                        cell_a["per_repeat"],
                        cell_b["per_repeat"],
                        a["population"]["area_px"],
                        b["population"]["area_px"],
                        tolerances,
                        costs if level == "scored" else None,
                    )
                    found.pop("costs")
                    out["verdicts"].append(
                        {
                            "sections": [a["section"], b["section"]],
                            "class": name,
                            "level": level,
                            "crops": [crops_a, crops_b],
                            **found,
                        }
                    )
    return out


# ---- one section, all its classes ----------------------------------------------------------------


def crops_to_draw(section: str, crops: int | None = None) -> tuple[int, ...]:
    """The numbers of crops a run covers: the one given, or the section's own number and 20, 40
    and 80."""
    if crops is not None:
        if crops < 1:
            raise ValueError(f"the number of crops must be at least 1, not {crops}")
        return (crops,)
    return (SCORED_CROPS[section], *MORE_CROPS)


def run_section(
    section: str,
    k: float,
    method: str,
    repeats: int,
    seed: int,
    crops: int | None = None,
    draws: int = ranges.DRAWS,
    results=None,
) -> dict:
    """Both ways of choosing, on the published labels of one section, for each crack class and each
    number of crops (`crops_to_draw`). The corrected totals are corrected towards the dataset's
    published labels, not towards the truth."""
    from errorbudget import published

    found = published.read_set(section, results)
    out: dict = {
        "section": section,
        "words": WORDS,
        "truth": (
            "the published labels over the same crops of the set, not the cracks themselves; "
            "published.py says what is read"
        ),
        "population": {
            "crops_in_set": len(found.crops),
            "crop_size": found.size,
            "rows": [published.ROW_FIRST, published.ROW_STOP],
            "coating": published.COATING,
            "area_px": found.area_px,
            "area_um2": found.area_um2,
            "map": found.map,
            "units": published.UNITS,
        },
        "k": k,
        "method": method,
        "repeats": repeats,
        "seed": seed,
        "bootstrap_draws": draws if method == "rescaled-bootstrap" else None,
        "guided_rule": _guided_rule(),
        "random_rule": "the same number of crops from the same crops, equal odds, no replacement",
        "runs": {},
    }
    populations = {name: found.population(name) for name in published.CLASSES}
    for n in crops_to_draw(section, crops):
        classes = {
            name: compare(population, n, k, method, repeats, seed, draws, keep=True)
            for name, population in populations.items()
        }
        design = {key: classes["any"][key] for key in ("cuts", "groups")}
        for cell in classes.values():
            for key in design:
                del cell[key]
        out["runs"][str(n)] = {
            "crops": n,
            "scored": n == SCORED_CROPS[section],
            **design,
            "classes": classes,
        }
    return out


def name_of(section: str, counts: Sequence[int], k: float, method: str) -> str:
    return f"label-draws-{section}-n{'_'.join(str(n) for n in counts)}-k{format(k, 'g')}-{method}"


def run(
    section: str,
    k: float,
    method: str,
    repeats: int,
    seed: int,
    crops: int | None = None,
    draws: int = ranges.DRAWS,
    results=None,
) -> dict:
    """`run_section`, written through `record.recorded` to `label-draws-<section>-...json`."""
    from errorbudget.record import recorded

    argv = ["errorbudget", "label-draws", section]
    if crops is not None:
        argv += ["--crops", str(crops)]
    argv += ["--k", str(k), "--method", method, "--repeats", str(repeats), "--seed", str(seed)]
    if method == "rescaled-bootstrap":
        argv += ["--draws", str(draws)]
    return recorded(
        name_of(section, crops_to_draw(section, crops), k, method),
        argv,
        lambda: run_section(section, k, method, repeats, seed, crops, draws, results),
        results,
    )


def _over_total(way: dict) -> str:
    value = way["median_width_over_total"]
    if value is None:
        return "n/a"
    return value if isinstance(value, str) else f"{value:.4g}"


def summary(found: dict) -> str:
    """The run as lines of text: for each number of crops and class, the median width of the range
    of each way over the published total, and how often each held it."""
    lines = [
        f"{found['section']}: {found['population']['crops_in_set']} crops in the set, k = "
        f"{found['k']:g}, range method {found['method']}, {found['repeats']} repeats, seed "
        f"{found['seed']} ({found['words']})"
    ]
    for crops, run_ in found["runs"].items():
        lines.append(f"{crops} crops:")
        for name, cell in run_["classes"].items():
            g, r = cell["guided"], cell["random"]
            verdict = "narrower" if cell["narrower"] else "not narrower"
            lines.append(
                f"  {name:<9} median width over the published total: guided {_over_total(g)}, "
                f"random {_over_total(r)}; holds it in {g['share_holding']:.1%} and "
                f"{r['share_holding']:.1%}; guided {verdict}"
            )
    return "\n".join(lines)


# ---- the layout, counts only ---------------------------------------------------------------------


def layout(section: str, counts: Sequence[int] | None = None, results=None) -> dict:
    """What the guided choice would do on the real crops of a section, as counts only: the number of
    crops in the set, the number in each group, the crops each group would take at each number of
    crops asked (None where that cannot be done), and whether every label and model value is a
    finite number at or above zero. No area, total, share or range is computed into the answer."""
    from errorbudget import published
    from errorbudget.crops import groups as group_of_scores

    found = published.read_set(section, results)
    counts = tuple(counts) if counts is not None else (SCORED_CROPS[section], *MORE_CROPS)
    out: dict = {
        "section": section,
        "crops_in_set": len(found.crops),
        "groups": None,
        "takes": {},
        "values_ok": found.values_ok(),
    }
    if not out["values_ok"]:
        return out
    from errorbudget import plan

    cuts = plan.cuts_of(found.score, CUTS_AT)
    group_of = group_of_scores(found.score, cuts)
    out["groups"] = np.bincount(group_of, minlength=len(cuts) + 1).tolist()
    for n in counts:
        try:
            out["takes"][n] = plan.share_out(found.score, group_of, len(cuts) + 1, ALLOCATION, n)
        except ValueError:
            out["takes"][n] = None
    return out


def layout_lines(found: dict) -> list[str]:
    """The layout as text: counts, and yes or no."""
    lines = [
        f"{found['section']}: {found['crops_in_set']} crops in the set",
        "every label and model value is a finite number at or above zero: "
        + ("yes" if found["values_ok"] else "NO"),
    ]
    if found["groups"] is None:
        return lines
    lines.append("crops in each group: " + ", ".join(str(n) for n in found["groups"]))
    for n, take in found["takes"].items():
        lines.append(
            f"at {n} crops, each group takes: "
            + (", ".join(str(t) for t in take) if take is not None else "cannot be taken")
        )
    return lines


# ---- the verdicts command ------------------------------------------------------------------------


def read_result(path) -> dict:
    """The result in a results file of `label-draws`, if it records a finished run."""
    path = Path(path)
    found = json.loads(path.read_text(encoding="utf-8"))
    if not (isinstance(found, dict) and found.get("exit_code") == 0 and found.get("result")):
        raise ValueError(f"{path} is not the record of a finished run")
    if "runs" not in found["result"] or "section" not in found["result"]:
        raise ValueError(f"{path} is not a result of label-draws")
    return found["result"]


def verdicts_run(files: Sequence, costs: dict, results=None) -> dict:
    """`between`, on the results files given, written through `record.recorded` to
    `section-verdicts-k<k>-<method>-<sections>.json`. Costs have no default."""
    from errorbudget.record import recorded

    found = [read_result(f) for f in files]
    first = found[0]
    sections = "-".join(sorted((r["section"] for r in found), key=list(SCORED_CROPS).index))
    name = f"section-verdicts-k{format(first['k'], 'g')}-{first['method']}-{sections}"
    argv = ["errorbudget", "section-verdicts", *(str(f) for f in files)]
    for key, flag in zip(COST_NAMES, ("wrong-accept", "wrong-reject", "more-imaging"), strict=True):
        argv += [f"--cost-{flag}", str(costs[key])]

    def work() -> dict:
        from errorbudget.crops import _file_hash

        return {
            **between(found, costs),
            "files": [{"file": Path(f).name, "sha256": _file_hash(Path(f))} for f in files],
        }

    return recorded(name, argv, work, results)


def verdicts_summary(found: dict) -> str:
    """The result of `between` as a few lines: Prediction 3, and how many verdicts were made."""
    score = found["prediction_3"]
    lines = [
        f"sections {', '.join(found['sections'])}: k = {found['k']:g}, range method "
        f"{found['method']}, {found['repeats']} repeats, seed {found['seed']}",
        score["sentence"]
        if score.get("scored") is not False
        else "Prediction 3 is not scored from these files: " + "; ".join(score["problems"]) + ".",
        f"{len(found['verdicts'])} verdicts between sections (class by number of crops), "
        f"{len(found['skipped'])} pairs skipped ({found['words']}).",
    ]
    return "\n".join(lines)
