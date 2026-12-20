"""The verdict between the initial and the cycled section with every label edge moved.

The project's scope promises, under Study 2, that labels are shifted by half a pixel and one pixel
each way and that the report shows whether the verdict changes. The error budget's label-edge line
shows what moving every edge does to one section's total; this module shows what it does to the
verdict between two sections, which is what a reader decides on.

It re-scores nothing. The recorded verdicts (`choose.between`, Prediction 3) stay as they are and
nothing here replaces or corrects them; this is a reading beside them.

What is read.

- Sections: the initial and the cycled only. The analysis plan (section 2) lets the stored section's
  published labels be read for its error budget, Prediction 3 and the corrected totals, "and for
  nothing else new"; a verdict on moved labels is a new use, so the stored section is refused, by
  `shifted_verdicts`, by `published.shifted_labels` and by the command.
- Shifts: `edges.SHIFTS` (-1, -0.5, +0.5 and +1 pixel). The base is the label re-drawn at zero
  shift, as for the label-edge line, because every shifted picture is a re-drawn label moved; the
  re-drawing's own effect is a row of its own (the re-drawn labels against the published labels as
  they are).
- The estimate: the form the plan scores. `k` 0, range `log-t`, 2,000 repeats, seed 1, the guided
  choice of crops at the sections' own numbers of crops (`choose.SCORED_CROPS`), the four
  tolerances of `choose.TOLERANCES`, no example costs.
- What is measured: area only. The corrected totals are crack areas. Length is not computed here:
  the budget's label-edge line can be read for area but not for length (against the re-drawn label,
  length comes out lower at every shift, outward as well as inward, which moving an edge cannot do;
  the cause is not established; issue 77).

Why only the labels change. The crops drawn in each repeat do not depend on the labels: the guided
design cuts the groups and shares out the crops on the model's marked share of each crop (`score`),
and each repeat draws with `choose.repeat_seed("guided", seed, i)`. So with the same crop set, the
same map, the same seed and the same numbers of crops, every repeat draws the same crops under every
shift and only each crop's label value changes. This is held three ways: each population is the
section's `published.PublishedSet` with only `label` replaced (`dataclasses.replace`), a test holds
the drawn crops of every repeat equal under every version, and the run compares the "as published"
rows, field for field, with the recorded verdicts of the same pair (`compare_with_recorded`). A
difference there ends the command with exit code 2 and nothing of the shifted reading is put on a
page until the cause is found.

Every corrected number is corrected towards the dataset's published labels, not towards the truth.
Nothing here reads a real label unless a command is run for it; the tests build everything.
"""

import dataclasses
import json
import time
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from errorbudget import choose, coverage, edges, paths, published, ranges
from errorbudget.choose import SCORED_CROPS, TOLERANCES, WORDS
from errorbudget.coarse_reading import _rounded, _table, marked, two

SECTIONS = published.SHIFTED_SECTIONS
STORED = "stored"
PUBLISHED = published.AS_PUBLISHED
REDRAWN = "redrawn"
SHIFTS = tuple(edges.SHIFTS)
ONE_SECTION = (-0.5, 0.5)
"""The shifts at which only one section is moved and the other is left re-drawn."""
CLASSES = published.CLASSES
NAMES = {"in_grain": "in-grain", "hairline": "hairline", "open": "open", "any": "all classes"}
OUTPUT = "shifted-verdicts-initial-cycled"
COMMAND = "shifted-verdicts"
REPEATS_PLANNED = 2000
SAME_WORDS = "reproduces the recorded verdicts"
MEASURED = (
    "area only: the corrected totals are crack areas, so only area enters this reading; length is "
    "not computed"
)
LENGTH_WORDS = (
    "the budget's label-edge line can be read for area but not for length: against the re-drawn "
    "label, length comes out lower at every shift, outward as well as inward, which moving an edge "
    "cannot do; the cause is not established (issue 77)"
)
BASE_WORDS = (
    "both sections' label re-drawn at zero shift; the re-drawing's own effect is the row of the "
    "re-drawn labels against the published labels as they are"
)
DIFFERS_AT = "differs_from_zero_shift"
DIFFERS_FROM_PUBLISHED = "differs_from_published"
COMPARED = ("ratio", "lower", "upper", "answers", "flips")


# ---- what is asked -------------------------------------------------------------------------------


def _check_sections(sections: Sequence[str]) -> tuple[str, ...]:
    """The sections asked, which must be the initial and the cycled, once each; the stored section
    is refused with a sentence."""
    named = list(sections)
    if STORED in named:
        raise ValueError(
            "the stored section is not read for moved labels: the analysis plan (section 2) lets "
            "its published labels be read for its error budget, Prediction 3 and the corrected "
            "totals, and for nothing else new"
        )
    if sorted(named) != sorted(SECTIONS):
        raise ValueError(f"name the {' and '.join(SECTIONS)} sections, once each, not {named}")
    return SECTIONS


def _check_shifts(shifts: Sequence[float], one_section: Sequence[float]) -> list[float]:
    asked = [float(by) for by in shifts]
    if not asked or 0 in asked or len(set(asked)) != len(asked):
        raise ValueError(
            f"name each shift once and not 0 (0 is the re-drawn label, always included): {asked}"
        )
    lacking = [by for by in one_section if float(by) not in asked]
    if lacking:
        raise ValueError(f"the shifts of the one-section rows {lacking} are not among {asked}")
    return asked


def version_name(by: float) -> str:
    """The name of a shifted version: +0.5, -1 and so on."""
    return f"{float(by):+g}"


def _versions(shifts: Sequence[float]) -> list[str]:
    return [PUBLISHED, REDRAWN, *(version_name(by) for by in shifts)]


def row_plan(shifts: Sequence[float], one_section: Sequence[float] = ONE_SECTION) -> list[dict]:
    """The rows of a verdict table: which version of each section's labels goes into each.

    Both sections as published; both re-drawn (the base); both shifted alike at each shift; and,
    at each shift of `one_section`, the initial section shifted with the cycled one re-drawn, and
    the cycled section shifted with the initial one re-drawn (a labeller who draws wider on one
    sample than on the other). A shift applied to both sections partly cancels in the ratio; one
    applied to a single section does not."""
    rows = [
        {
            "name": "both as published",
            "kind": "published",
            "initial": PUBLISHED,
            "cycled": PUBLISHED,
        },
        {
            "name": "both re-drawn, zero shift",
            "kind": "base",
            "initial": REDRAWN,
            "cycled": REDRAWN,
        },
    ]
    for by in shifts:
        v = version_name(by)
        rows.append({"name": f"both {v}", "kind": "both", "initial": v, "cycled": v})
    for by in one_section:
        v = version_name(by)
        rows.append(
            {
                "name": f"initial {v}, cycled re-drawn",
                "kind": "one",
                "initial": v,
                "cycled": REDRAWN,
            }
        )
        rows.append(
            {
                "name": f"cycled {v}, initial re-drawn",
                "kind": "one",
                "initial": REDRAWN,
                "cycled": v,
            }
        )
    return rows


# ---- the verdict rows ----------------------------------------------------------------------------


def _answers(verdicts: dict) -> dict:
    """What a row answers at each tolerance, as (answer, which section is higher)."""
    return {t: (a["answer"], a["higher"]) for t, a in verdicts["first_repeat"]["answers"].items()}


def _differs(row: dict, base: dict) -> dict:
    """Does the answer at any tolerance differ from the base's answer at that tolerance?"""
    mine, theirs = _answers(row), _answers(base)
    where = [t for t in mine if mine[t] != theirs[t]]
    return {"differs": bool(where), "tolerances": where}


def verdict_rows(
    draws: dict,
    areas: dict,
    shifts: Sequence[float],
    one_section: Sequence[float] = ONE_SECTION,
    tolerances: Sequence[float] = TOLERANCES,
) -> dict:
    """For each class, the verdict of every row of `row_plan`, from the draws of every version.

    `draws[section][class][version]` holds `first` (the first repeat: estimate, standard error and
    degrees of freedom as `choose._first` gives them) and `per` (every repeat, as
    `choose.per_repeat` gives it); `areas[section]` is the area of the section's set in pixels. The
    verdict is `choose.pair_verdicts` as it is, with repeat `i` of one section paired with repeat
    `i` of the other, and no example costs. Each row also says whether its answer at any tolerance
    differs from the base's (both re-drawn) and from the published labels as they are."""
    out = {}
    for name in CLASSES:
        found = []
        for plan_ in row_plan(shifts, one_section):
            a = draws["initial"][name][plan_["initial"]]
            b = draws["cycled"][name][plan_["cycled"]]
            pair = choose.pair_verdicts(
                a["first"],
                b["first"],
                a["per"],
                b["per"],
                areas["initial"],
                areas["cycled"],
                tolerances,
                costs=None,
            )
            pair.pop("costs")
            found.append({**plan_, **pair})
        base = next(r for r in found if r["kind"] == "base")
        published_ = next(r for r in found if r["kind"] == "published")
        for row in found:
            row[DIFFERS_AT] = _differs(row, base)
            row[DIFFERS_FROM_PUBLISHED] = _differs(row, published_)
        out[name] = found
    return out


# ---- the run -------------------------------------------------------------------------------------


def shifted_verdicts(
    sections: Sequence[str],
    shifts: Sequence[float],
    k: float,
    method: str,
    repeats: int,
    seed: int,
    results=None,
    one_section: Sequence[float] = ONE_SECTION,
) -> dict:
    """The verdicts between the initial and the cycled section on labels with every edge moved.

    Refuses the stored section and any list of sections other than the initial and the cycled. For
    each section it reads `published.read_set` once and `published.shifted_labels` once; for each
    version of the labels (as published, re-drawn, and each shift) and each class it builds the
    population by replacing only the `label` field, takes the guided design of the section's own
    number of crops on `score` (the same for every version), and repeats the draw
    (`choose.repeats_of`), keeping the first repeat and every repeat. The estimate, the range, the
    ratio and the three answers are those of `choose.pair_verdicts`; nothing is re-implemented here.
    The corrected totals are corrected towards the dataset's published labels, not towards the
    truth."""
    names = _check_sections(sections)
    asked = _check_shifts(shifts, one_section)
    ranges.check_method(method)
    versions = _versions(asked)
    draws: dict = {}
    areas: dict = {}
    population: dict = {}
    for section in names:
        found = published.read_set(section, results)
        moved = published.shifted_labels(section, found.crops, asked)
        for name in CLASSES:
            if not np.array_equal(moved[PUBLISHED][name], found.label[name]):
                raise ValueError(
                    f"the {section} section's published labels read twice disagree for {name}"
                )
        labels = {
            PUBLISHED: found.label,
            REDRAWN: moved[0.0],
            **{version_name(by): moved[float(by)] for by in asked},
        }
        group_of, take, _cuts = choose.guided_design(found.score, SCORED_CROPS[section])
        draws[section] = {name: {} for name in CLASSES}
        for version in versions:
            only_labels = dataclasses.replace(found, label=labels[version])
            for name in CLASSES:
                again = choose.repeats_of(
                    only_labels.population(name), group_of, take, k, method, repeats, seed, "guided"
                )
                draws[section][name][version] = {
                    "first": choose._first(again[0]),
                    "per": choose.per_repeat(again),
                }
        areas[section] = found.area_px
        population[section] = {
            "crops_in_set": len(found.crops),
            "crops_drawn": SCORED_CROPS[section],
            "area_px": found.area_px,
            "map": found.map,
        }
    return {
        "words": WORDS,
        "measured": MEASURED,
        "length": LENGTH_WORDS,
        "base": BASE_WORDS,
        "sections": list(names),
        "k": k,
        "method": method,
        "repeats": repeats,
        "seed": seed,
        "tolerances": list(TOLERANCES),
        "shifts": asked,
        "one_section_shifts": [float(by) for by in one_section],
        "versions": versions,
        "rows": [r["name"] for r in row_plan(asked, one_section)],
        "population": population,
        "corrected_totals": {
            section: {
                name: {v: draws[section][name][v]["first"] for v in versions} for name in CLASSES
            }
            for section in names
        },
        "verdicts": verdict_rows(draws, areas, asked, one_section),
        "reproduces": None,
    }


# ---- the comparison with the recorded verdicts ---------------------------------------------------


def _plain(value):
    """A value as the results file holds it, so that two are compared as they are on disk."""
    return json.loads(json.dumps(value))


def _differences(path: str, recorded, found) -> list[str]:
    if isinstance(recorded, dict) and isinstance(found, dict):
        lines = []
        for key in sorted(set(recorded) | set(found)):
            if key not in recorded or key not in found:
                lines.append(f"{path}.{key}: present in only one of the two")
            else:
                lines += _differences(f"{path}.{key}", recorded[key], found[key])
        return lines
    if isinstance(recorded, list) and isinstance(found, list) and len(recorded) == len(found):
        lines = []
        for i, (a, b) in enumerate(zip(recorded, found, strict=True)):
            lines += _differences(f"{path}[{i}]", a, b)
        return lines
    return [] if recorded == found else [f"{path}: recorded {recorded!r}, here {found!r}"]


def compare_with_recorded(found: dict, recorded: dict) -> list[str]:
    """Each way in which the "as published" rows differ from the recorded verdicts of the same pair.

    `recorded` is the `result` of `choose.between` (the file of `section-verdicts`). For each class,
    the entry of the pair (initial, cycled) at the scored level is compared, field for field, in
    `first_repeat` the `ratio`, `lower`, `upper`, `answers` and `flips`, and in `over_repeats` the
    `shares`. An empty list means the two are equal."""
    problems = []
    for key in ("k", "method", "repeats", "seed"):
        if _plain(recorded.get(key)) != _plain(found[key]):
            problems.append(f"{key}: recorded {recorded.get(key)!r}, here {found[key]!r}")
    for name in CLASSES:
        mine = next(r for r in found["verdicts"][name] if r["kind"] == "published")
        there = [
            v
            for v in recorded.get("verdicts", [])
            if v["sections"] == list(SECTIONS) and v["class"] == name and v["level"] == "scored"
        ]
        if len(there) != 1:
            problems.append(f"{name}: the recorded file holds {len(there)} scored verdicts, not 1")
            continue
        old = there[0]
        want = [found["population"][s]["crops_drawn"] for s in SECTIONS]
        if old.get("crops") != want:
            problems.append(f"{name}: recorded for crops {old.get('crops')}, here {want}")
        first, now = old["first_repeat"], _plain(mine["first_repeat"])
        for field in COMPARED:
            problems += _differences(f"{name}.first_repeat.{field}", first[field], now[field])
        over = old["over_repeats"]
        here = _plain(mine["over_repeats"])
        if over is None or here is None:
            problems.append(
                f"{name}.over_repeats: recorded {over is not None}, here {here is not None}"
            )
        else:
            problems += _differences(f"{name}.over_repeats.shares", over["shares"], here["shares"])
    return problems


def read_recorded(path) -> tuple[dict, str]:
    """The result of a finished `section-verdicts` file and its `output_sha256`, after checking
    that the hash is that of the result."""
    from errorbudget.record import output_hash

    path = Path(path)
    if not path.is_file():
        raise ValueError(f"the recorded verdicts {path} are not there to compare with")
    record = json.loads(path.read_text(encoding="utf-8"))
    result = record.get("result") if isinstance(record, dict) else None
    if not (isinstance(result, dict) and record.get("exit_code") == 0 and "verdicts" in result):
        raise ValueError(f"{path} is not the record of a finished run of section-verdicts")
    if output_hash(result) != record.get("output_sha256"):
        raise ValueError(f"{path}: its output_sha256 is not the hash of its result")
    return result, record["output_sha256"]


def recorded_name(k: float, method: str) -> str:
    return f"section-verdicts-k{format(k, 'g')}-{method}-initial-cycled-stored.json"


def run(
    sections: Sequence[str],
    k: float,
    method: str,
    repeats: int,
    seed: int,
    recorded_file=None,
    results=None,
    shifts: Sequence[float] = SHIFTS,
) -> dict:
    """`shifted_verdicts`, with the comparison of its "as published" rows with the recorded
    verdicts, written through `record.recorded` to `shifted-verdicts-initial-cycled.json`.

    The recorded file (default: the `section-verdicts` file of the same `k` and method in the
    results folder) is read and checked before anything is drawn. The comparison, and its
    `output_sha256`, go into the result under `reproduces`: `same` is true when nothing differs, and
    the result says "reproduces the recorded verdicts"; otherwise each difference is listed. The
    recorded file is never written."""
    from errorbudget.record import recorded

    _check_sections(sections)
    folder = Path(paths.RESULTS if results is None else results)
    source = Path(recorded_file) if recorded_file is not None else folder / recorded_name(k, method)
    old, sha = read_recorded(source)
    argv = [
        "errorbudget",
        COMMAND,
        *sections,
        "--k",
        str(k),
        "--method",
        method,
        "--repeats",
        str(repeats),
        "--seed",
        str(seed),
    ]

    def work() -> dict:
        found = shifted_verdicts(sections, shifts, k, method, repeats, seed, results)
        differences = compare_with_recorded(found, old)
        found["reproduces"] = {
            "recorded_file": source.name,
            "recorded_output_sha256": sha,
            "same": not differences,
            "sentence": SAME_WORDS
            if not differences
            else "does not reproduce the recorded verdicts",
            "differences": differences,
        }
        return found

    return recorded(OUTPUT, argv, work, results)


def summary(found: dict) -> str:
    """The run as a few lines: what it is, whether its published rows reproduce the recorded ones,
    and for each class how many rows change an answer against the base. No figure of a total."""
    same = found["reproduces"]
    lines = [
        f"sections {', '.join(found['sections'])}: k = {found['k']:g}, range method "
        f"{found['method']}, {found['repeats']} repeats, seed {found['seed']}; {found['measured']}",
        f"the rows as published {same['sentence']} ({same['recorded_file']})."
        if same["same"]
        else f"{len(same['differences'])} differences from {same['recorded_file']}; nothing of the "
        "shifted reading goes on a page until the cause is found.",
    ]
    for name, rows in found["verdicts"].items():
        changed = [r["name"] for r in rows if r[DIFFERS_AT]["differs"]]
        lines.append(
            f"{NAMES[name]}: {len(changed)} of {len(rows)} rows give an answer unlike the base's "
            "at some tolerance"
        )
    return "\n".join(lines)


# ---- the layout, counts and an estimate of the length --------------------------------------------


def _made_up_tile(cracks: int = 30, seed: int = 0) -> np.ndarray:
    """A made-up label tile of 1,024 by 1,024 pixels with `cracks` straight cracks four pixels wide,
    for timing. It is not a label."""
    rng = np.random.default_rng(seed)
    side = 1024
    rows, cols = np.mgrid[:side, :side]
    mask = np.zeros((side, side), bool)
    for _ in range(cracks):
        centre = rng.uniform(100, side - 100, 2)
        t = rng.uniform(0, np.pi)
        half = rng.uniform(75, 200) * np.array([np.sin(t), np.cos(t)])
        a, b = centre - half, centre + half
        lo = np.maximum(np.floor(np.minimum(a, b) - 4), 0).astype(int)
        hi = np.minimum(np.ceil(np.maximum(a, b) + 4), side).astype(int)
        r, c = rows[lo[0] : hi[0], lo[1] : hi[1]], cols[lo[0] : hi[0], lo[1] : hi[1]]
        along = np.clip(
            ((r - a[0]) * (b - a)[0] + (c - a[1]) * (b - a)[1]) / ((b - a) ** 2).sum(), 0, 1
        )
        near = np.hypot(r - (a[0] + along * (b - a)[0]), c - (a[1] + along * (b - a)[1])) <= 2
        mask[lo[0] : hi[0], lo[1] : hi[1]] |= near
    return mask


def time_one_tile(shifts: Sequence[float] = SHIFTS, cracks: int = 30) -> tuple[float, int]:
    """Seconds to move one made-up class picture at the re-drawn and every shift, and the number of
    cracks it holds. No label is read."""
    mask = _made_up_tile(cracks)
    start = time.perf_counter()
    edges.shifted_shares(mask, (0.0, *shifts))
    return time.perf_counter() - start, cracks


def time_one_repeat(crops_in_set: int, crops: int, repeats: int = 40) -> float:
    """Seconds for one repeat of the guided draw on made-up numbers for a set of `crops_in_set`
    crops. No label or map value is read."""
    rng = np.random.default_rng(0)
    score = rng.uniform(0, 1, crops_in_set)
    made = coverage.Population(
        rng.gamma(2.0, 500.0, crops_in_set), rng.gamma(2.0, 500.0, crops_in_set), score, "made up"
    )
    group_of, take, _cuts = choose.guided_design(score, crops)
    start = time.perf_counter()
    choose.repeats_of(made, group_of, take, 0.0, "log-t", repeats, 1, "guided")
    return (time.perf_counter() - start) / repeats


def layout(sections: Sequence[str] = SECTIONS, repeats: int = REPEATS_PLANNED) -> dict:
    """What a run would do, as counts, and an estimate of its length from a timing of one made-up
    tile and of made-up draws. It reads no label and no map: only which tiles hold which crops."""
    names = _check_sections(sections)
    seconds, cracks = time_one_tile()
    found: dict = {"sections": {}, "tile_seconds": seconds, "tile_cracks": cracks}
    total = 0.0
    versions = len(_versions(SHIFTS))
    for section in names:
        crops = published.crop_set(section)
        held = published.holding_tiles(section, crops)
        tiles = len({t.number for t in held if t is not None})
        drawn = SCORED_CROPS[section]
        per_repeat = time_one_repeat(len(crops), drawn)
        moving = tiles * len(CLASSES) * seconds
        drawing = per_repeat * repeats * versions * len(CLASSES)
        total += moving + drawing
        found["sections"][section] = {
            "tiles_to_shift": tiles,
            "crops_in_set": len(crops),
            "crops_drawn": drawn,
            "seconds_moving": moving,
            "seconds_drawing": drawing,
        }
    found["seconds_total"] = total
    found["repeats"] = repeats
    return found


def layout_lines(found: dict) -> list[str]:
    lines = []
    for section, one in found["sections"].items():
        lines.append(
            f"{section}: {one['tiles_to_shift']} tiles to move (each class picture shifted whole, "
            f"{len(CLASSES)} pictures a tile), {one['crops_in_set']} crops in the set, "
            f"{one['crops_drawn']} crops drawn in each repeat"
        )
    minutes = found["seconds_total"] / 60
    lines.append(
        f"estimated length of the recorded run: about {minutes:.0f} minutes at {found['repeats']} "
        f"repeats, {len(_versions(SHIFTS))} versions of the labels, {len(CLASSES)} classes; an "
        f"estimate from the time one made-up tile with {found['tile_cracks']} straight cracks "
        f"took to move ({found['tile_seconds']:.2f} s) and from made-up draws, not a measurement, "
        "and no label or map value was read"
    )
    return lines


# ---- the tables ----------------------------------------------------------------------------------


def _percent_of_area(value, area: float) -> str:
    return _rounded(value / area * 100, 3) + "%"


def _total(first: dict, area: float) -> str:
    if first["estimate"] is None:
        return "no total"
    total = _percent_of_area(first["estimate"], area)
    if first["lower"] is None:
        return f"{total} (no range)"
    upper = "no upper end" if first["unbounded_above"] else _percent_of_area(first["upper"], area)
    return f"{total} ({_percent_of_area(first['lower'], area)} to {upper})"


def _ratio(first: dict) -> str:
    if first["ratio"] is None:
        return "no range"
    upper = "no upper end" if first["upper"] in (None, choose.UNBOUNDED) else two(first["upper"])
    return f"{two(first['ratio'])} ({two(first['lower'])} to {upper})"


def _tolerance_name(key: str) -> str:
    return f"{_rounded((float(key) - 1) * 100, 0)}%"


def _answer(first: dict, key: str) -> str:
    words = {
        "real difference": "real",
        "no difference that matters": "no matter",
        "cannot tell": "cannot tell",
    }
    got = first["answers"][key]
    side = f" ({got['higher']} higher)" if got["higher"] else ""
    return words[got["answer"]] + side


def _differs_words(found: dict) -> str:
    if not found["differs"]:
        return "no"
    return "yes, at " + ", ".join(_tolerance_name(t) for t in found["tolerances"])


def check_file(record: dict) -> dict:
    """The result of a finished `shifted-verdicts` file; refuses a file of another command and a file
    whose rows with the published labels did not reproduce the recorded verdicts."""
    result = record.get("result") if isinstance(record, dict) else None
    command = str(record.get("command", "")) if isinstance(record, dict) else ""
    if record.get("exit_code") != 0 or result is None:
        raise ValueError("the file is not the record of a finished run")
    if not command.startswith(f"errorbudget {COMMAND}") or "verdicts" not in result:
        raise ValueError(f"the file is not the result of {COMMAND} (its command is {command!r})")
    reproduces = result.get("reproduces")
    if not isinstance(reproduces, dict) or reproduces.get("same") is not True:
        differences = reproduces.get("differences") if isinstance(reproduces, dict) else None
        named = "; ".join(str(d) for d in differences) if differences else "none are listed"
        raise ValueError(
            f"the file did not reproduce the recorded verdicts (differences: {named}), "
            "so no tables are made from it"
        )
    return result


def class_table(found: dict, name: str) -> str:
    rows = found["verdicts"][name]
    keys = [format(t, "g") for t in found["tolerances"]]
    base = next(r for r in rows if r["kind"] == "base")
    base_answer = base["first_repeat"]["answers"]["1.2"]["answer"]
    head = [
        "Labels",
        "Initial: corrected total, share of the set's area (95% range)",
        "Cycled: corrected total, share of the set's area (95% range)",
        "Ratio cycled over initial (95% range)",
        *(f"Answer at {_tolerance_name(t)}" for t in keys),
        "Repeats giving the base's answer at 20%",
        "Differs from zero shift",
    ]
    cells = []
    for row in rows:
        first = row["first_repeat"]
        totals = [
            _total(found["corrected_totals"][s][name][row[s]], found["population"][s]["area_px"])
            for s in found["sections"]
        ]
        share = row["over_repeats"]["shares"]["1.2"][base_answer]
        cells.append(
            [
                row["name"],
                *totals,
                _ratio(first),
                *(_answer(first, t) for t in keys),
                _rounded(share * 100, 1) + "%",
                _differs_words(row[DIFFERS_AT]),
            ]
        )
    return (
        _table(head, cells)
        + f"\n\nEvery corrected total is {WORDS}. k = {found['k']:g}, range {found['method']}, "
        f"{found['repeats']} repeats, seed {found['seed']}; area only. The base is {BASE_WORDS}."
    )


def table_names(found: dict) -> dict[str, str]:
    return {name: f"shifted verdicts, {NAMES[name]}" for name in found["verdicts"]}


def tables(found: dict) -> dict[str, str]:
    """One table per class, by name, made from the result of `shifted-verdicts`."""
    return {label: class_table(found, name) for name, label in table_names(found).items()}


def markdown(record: dict) -> str:
    """The tables as they are pasted into the page (see `coarse_reading.marked`), from a results
    file's record; refuses a file of another command."""
    return marked(tables(check_file(record)))
