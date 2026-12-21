"""Limits for imaging, derived from two recorded readings by one stated rule.

Nothing is read here by a model and no image is opened: every function is a pure function of the
results files `conditions-read.json` (a model reads each section under the fixed list of image
conditions) and `coarsen-read.json` (the scored reading at coarser pixels, by averaging).

The rule is the one of Prediction 2 (docs/image-quality.md, "How Prediction 2 is scored", point 3),
with two words that the coarsening grid did not need. For one kind of fault, one crack type and one
measure, the ratios to full sharpness at the strengths read, weakest first, give the limit:

* the strongest strength before the first ratio outside 0.75 to 1.25, looked for from the weakest
  upward; a ratio back inside the band at a stronger strength does not move it; a ratio on an edge
  holds;
* if the weakest strength read already fails, the limit is "below the weakest strength read", never
  full sharpness, because nothing weaker was read;
* if none fails, it is "at least the strongest strength read", never a number past it;
* a zero total at full sharpness gives no limit, and says so.

The totals of the named sections are added first and the ratios made on the sums
(`coarse_reading.conditions_over`), never the mean of the sections' ratios. The three pairs of
`degrade.PAIRS` are not a kind of fault: they set no limit and are only shown as holding or not. The
stored section sets no limit (docs/analysis-plan.md, section 2); its own limits are shown beside.
"""

import json
from collections.abc import Sequence
from pathlib import Path
from typing import NamedTuple

from errorbudget import coarse_reading, cracks, degrade, measure, paths
from errorbudget.coarse_reading import (
    MEASURE_WORDS,
    MEASURES,
    TOGETHER,
    TYPE_NAMES,
    against_full_sharpness,
    conditions_over,
    two,
)

PIXEL = "pixel size"
KINDS = (PIXEL, *degrade.STRENGTHS)
"""The kinds of fault: pixel size (averaging, from `coarsen-read.json`) and the five of
`degrade.STRENGTHS` (from `conditions-read.json`). The three pairs are not kinds of fault."""
LABELS = {
    PIXEL: "Pixel size (nm)",
    "blur": "Blur (pixels of extra blur)",
    "noise": "Noise (grey levels)",
    "low_contrast": "Low contrast (share)",
    "streaks": "Streaks (grey levels)",
    "stripes": "Stripes (grey levels)",
}
UNITS = {
    PIXEL: "nm",
    "blur": "pixels of extra blur",
    "noise": "grey levels",
    "low_contrast": "of the way to the mean",
    "streaks": "grey levels",
    "stripes": "grey levels",
}
"""The dial's own unit of each kind of fault, as docs/image-quality.md states it."""

REQUEST_TYPES = tuple(cracks.CLASSES)
REQUEST_MEASURES = MEASURES
"""What an imaging request names: the count, the length and the area of every crack type."""

BELOW, AT, AT_LEAST, NONE = "below", "at", "at_least", "none"
CONDITIONS_FILE = coarse_reading.CONDITIONS_FILE
SCORED_FILE = coarse_reading.SCORED_FILE
TABLE_LIMITS = "limits, initial and cycled"
TABLE_OWN = "limits, each section's own"
TABLE_DISAGREE = "limits, disagreements"


class Limit(NamedTuple):
    """One limit: its status, the place of its strength among the strengths read, the strength."""

    status: str
    """`at` (the strongest strength before the first failure), `below` (the weakest strength read
    already fails), `at_least` (none fails) or `none` (a zero total at full sharpness)."""
    index: int | None
    """Place among the strengths read, weakest first; for `at_least` the strongest; None for the
    other two."""
    strength: float | None
    """The strength itself in the dial's units, if the strengths were given; None for `below` (the
    weakest strength read is not a limit) and for `none`."""

    @property
    def rank(self) -> int | None:
        """Lower is stricter: -1 below the weakest strength read, then the place of the strength."""
        if self.status == NONE:
            return None
        return -1 if self.status == BELOW else self.index


def limit(ratios: Sequence[float | None], strengths: Sequence[float] | None = None) -> Limit:
    """The limit of one fault, crack type and measure from its ratios to full sharpness.

    `ratios` are in the order of the strengths read, weakest first (full sharpness is not in the
    list). A None ratio, which is what a zero total at full sharpness gives, gives no limit. The
    rule is `coarse_reading.limit`, with full sharpness (a ratio of 1) put first, and `BAND` is that
    module's own.
    """
    if not len(ratios):
        raise ValueError("give the ratios at each strength read, at least one")
    if strengths is not None and len(strengths) != len(ratios):
        raise ValueError("one strength for each ratio")
    if any(r is None for r in ratios):
        return Limit(NONE, None, None)
    last = coarse_reading.limit([1.0, *ratios])  # place among [full sharpness, *strengths]
    if last == 0:
        return Limit(BELOW, None, None)
    index = last - 1
    status = AT_LEAST if last == len(ratios) else AT
    return Limit(status, index, None if strengths is None else strengths[index])


def words(found: Limit, strengths: Sequence[float] | None = None) -> str:
    """A limit as a table shows it: the strength, "below" the weakest read, "at least" the
    strongest read, or "n/a" for none."""
    if found.status == NONE:
        return "n/a"
    if found.status == BELOW:
        if strengths is None:
            raise ValueError("the strengths read are needed to write this limit")
        return f"below {strengths[0]:g}"
    value = found.strength
    if value is None:
        if strengths is None:
            raise ValueError("the strengths read are needed to write this limit")
        value = strengths[found.index]
    return ("at least " if found.status == AT_LEAST else "") + f"{value:g}"


# ---------------------------------------------------------------- the table of limits


def _single_names() -> dict[tuple[str, float], str]:
    """The name of each single condition by its function and strength, from `degrade`'s own list."""
    return {
        (c.steps[0].function, c.steps[0].strength): c.name
        for c in degrade.conditions()
        if len(c.steps) == 1 and c.steps[0].function != degrade.COARSEN
    }


def _ratios_over(entries: dict, name: str) -> dict:
    return entries["conditions"][name]["against_full_sharpness"]


def _pixel_sizes(pixel: dict) -> list[str]:
    return [f"{float(p):g}" for p in pixel["pixel_nm"]]


def _pixel_over(pixel: dict, sections: Sequence[str]) -> dict:
    """Prediction 2's reading (averaging), added over the named sections: the sums first, then
    the ratios, for each pixel size."""
    named = coarse_reading._named(sections, pixel["sections"])
    parts = [pixel["sections"][s] for s in named]
    full = coarse_reading._sum([p["full_sharpness"] for p in parts])
    return {
        "full_sharpness": full,
        "sizes": {
            size: against_full_sharpness(
                full,
                coarse_reading._sum(
                    [p["coarsened"][coarse_reading.SCORING_WAY][size] for p in parts]
                ),
            )
            for size in _pixel_sizes(pixel)
        },
    }


def _cell(ratios: list[float | None], strengths: list[float]) -> dict:
    return {"ratios": ratios, "limit": limit(ratios, strengths)._asdict()}


def limits(found: dict, sections: Sequence[str]) -> dict:
    """The limits of every kind of fault, crack type and measure over the named sections.

    `found` holds the two readings: `found["conditions"]` is `result` of `conditions-read.json` and
    `found["pixel"]` is `result` of `coarsen-read.json`. The totals of the named sections are added
    first and the ratios made on the sums. Called with `TOGETHER` it gives the limits; called with
    one section it gives that section's own, shown beside and never setting a limit.

    The result has `sections` (in the order of the project), `strengths` (for each kind, weakest
    first, in the dial's units), and `cells[kind][crack type][measure]` with the `ratios` at those
    strengths (None for a zero total at full sharpness) and the `limit` (`Limit._asdict()`).
    """
    over = conditions_over(found["conditions"], sections)
    pixel = _pixel_over(found["pixel"], over["sections"])
    names = _single_names()
    strengths = {
        PIXEL: [float(p) for p in found["pixel"]["pixel_nm"]],
        **{kind: [float(s) for s in values] for kind, values in degrade.STRENGTHS.items()},
    }
    cells: dict = {}
    for kind in KINDS:
        cells[kind] = {}
        for crack in cracks.CLASSES:
            cells[kind][crack] = {}
            for m in MEASURES:
                if kind == PIXEL:
                    ratios = [
                        pixel["sizes"][size][crack][m]["ratio"]
                        for size in _pixel_sizes(found["pixel"])
                    ]
                else:
                    ratios = [
                        _ratios_over(over, names[(kind, s)])[crack][m]["ratio"]
                        for s in degrade.STRENGTHS[kind]
                    ]
                cells[kind][crack][m] = _cell(ratios, strengths[kind])
    return {"sections": over["sections"], "strengths": strengths, "cells": cells}


def _limit(cell: dict) -> Limit:
    return Limit(**cell["limit"])


def strictest(
    table: dict,
    kind: str,
    types: Sequence[str] = REQUEST_TYPES,
    measures: Sequence[str] = REQUEST_MEASURES,
) -> tuple[Limit, list[tuple[str, str]]]:
    """The strictest limit of a kind over the crack types and measures named, and which of them
    set it (all that reach it). Cells with no limit are left out; if every one has none, none."""
    best = None
    setting: list[tuple[str, str]] = []
    for crack in types:
        for m in measures:
            found = _limit(table["cells"][kind][crack][m])
            if found.rank is None:
                continue
            if best is None or found.rank < best.rank:
                best, setting = found, [(crack, m)]
            elif found.rank == best.rank:
                setting.append((crack, m))
    return (Limit(NONE, None, None), []) if best is None else (best, setting)


def disagreements(together: dict, single: dict[str, dict]) -> dict:
    """Every kind, type and measure where a single section's limit is stricter than the two's.

    `single` maps a section to its own table (`limits(found, [section])`), in the order to show
    them. Each row names the section, the two limits and the section's ratio at the strength of
    the limit of the two together. `counts` holds the number of rows for each section and
    `compared` the cells in which both limits exist, for each section.
    """
    rows = []
    counts = {s: 0 for s in single}
    compared = {s: 0 for s in single}
    for section, table in single.items():
        for kind in KINDS:
            for crack in cracks.CLASSES:
                for m in MEASURES:
                    both = _limit(together["cells"][kind][crack][m])
                    mine = _limit(table["cells"][kind][crack][m])
                    if both.rank is None or mine.rank is None:
                        continue
                    compared[section] += 1
                    if mine.rank < both.rank:
                        counts[section] += 1
                        rows.append(
                            {
                                "section": section,
                                "kind": kind,
                                "crack": crack,
                                "measure": m,
                                "single": mine._asdict(),
                                "together": both._asdict(),
                                "strength": together["strengths"][kind][both.index],
                                "ratio": table["cells"][kind][crack][m]["ratios"][both.index],
                                "holds": coarse_reading._holds(
                                    table["cells"][kind][crack][m]["ratios"][both.index]
                                ),
                            }
                        )
    return {"rows": rows, "counts": counts, "compared": compared}


# ---------------------------------------------------------------- what an imaging request asks


def asked(found: dict) -> dict:
    """For each kind of fault, the limit a request asks for, and the two sections' together beside.

    The limit asked for is the strictest over the crack types and measures that a request names
    (`REQUEST_TYPES`, `REQUEST_MEASURES`), taken from the stricter of the initial and the cycled
    section read alone (`TOGETHER`); the limit of the two together, over the same types and
    measures, is shown beside it. `set_by` lists every section, crack type and measure that reaches
    the limit asked for.
    """
    both = limits(found, TOGETHER)
    alone = {s: limits(found, [s]) for s in TOGETHER}
    out = {}
    for kind in KINDS:
        here = {s: strictest(alone[s], kind) for s in TOGETHER}
        ranks = [lim.rank for lim, _ in here.values() if lim.rank is not None]
        best = min(ranks) if ranks else None
        chosen = Limit(NONE, None, None)
        set_by = []
        for section, (lim, cells) in here.items():
            if best is not None and lim.rank == best:
                chosen = lim
                set_by += [{"section": section, "crack": c, "measure": m} for c, m in cells]
        together, together_cells = strictest(both, kind)
        out[kind] = {
            "unit": UNITS[kind],
            "strengths": both["strengths"][kind],
            "asked": chosen._asdict(),
            "set_by": set_by,
            "together": together._asdict(),
            "together_set_by": [{"crack": c, "measure": m} for c, m in together_cells],
        }
    return out


def typical_widths(found: dict) -> dict[str, float | None]:
    """A typical crack's width in nanometres for each type: its area over its length, from the
    totals at full sharpness of the initial and cycled sections (Prediction 2's reading, added)."""
    full = _pixel_over(found["pixel"], TOGETHER)["full_sharpness"]
    return {
        crack: (
            full[crack]["area_nm2"] / full[crack]["length_nm"]
            if full[crack]["length_nm"] > 0
            else None
        )
        for crack in cracks.CLASSES
    }


def step_words(function: str, strength: float) -> str:
    """One step of a pair, in words."""
    if function == degrade.COARSEN:
        return f"pixels of {strength:g} nm"
    return f"{function.replace('_', ' ')} of {strength:g}"


def pairs(found: dict, sections: Sequence[str] = TOGETHER) -> list[dict]:
    """The three pairs of `degrade.PAIRS` over the named sections; they set no limit.

    For each pair, over the nine cells (three crack types, three measures) that have a ratio:
    whether every cell holds, how many do not, and in how many of those both parts alone hold (a
    part that coarsens is Prediction 2's reading at that size, by averaging).
    """
    over = conditions_over(found["conditions"], sections)
    pixel = _pixel_over(found["pixel"], over["sections"])
    names = _single_names()
    out = []
    for pair in degrade.PAIRS:
        steps = [degrade.Step(*p) for p in pair]
        name = next(c.name for c in degrade.conditions() if c.steps == tuple(steps))
        both = _ratios_over(over, name)
        parts = []
        for step in steps:
            if step.function == degrade.COARSEN:
                parts.append(pixel["sizes"][f"{float(step.strength):g}"])
            else:
                parts.append(_ratios_over(over, names[(step.function, step.strength)]))
        cells = outside = added = 0
        for crack in cracks.CLASSES:
            for m in MEASURES:
                if both[crack][m]["ratio"] is None:
                    continue
                cells += 1
                if not both[crack][m]["holds"]:
                    outside += 1
                    added += all(part[crack][m]["holds"] for part in parts)
        out.append(
            {
                "name": name,
                "steps": [step_words(s.function, s.strength) for s in steps],
                "cells": cells,
                "outside": outside,
                "outside_each_part_holds": added,
                "holds": cells > 0 and outside == 0,
                "cell_holds": {
                    c: {m: both[c][m]["holds"] for m in MEASURES} for c in cracks.CLASSES
                },
            }
        )
    return out


# ---------------------------------------------------------------- the readings, and the limits file


def check_readings(found: dict) -> None:
    """Refuse readings the limits may not be made from.

    `conditions-read.json` must be the reading with seed 0 and the length of 2026-12-18 that
    docs/image-quality.md reports (a file that records no length is of that default, as the first
    reading of the conditions is); `coarsen-read.json` must have the same length.
    """
    wanted = measure.DEFAULT_LENGTH
    for file, result in ((CONDITIONS_FILE, found["conditions"]), (SCORED_FILE, found["pixel"])):
        length = result.get("length", wanted)
        if length != wanted:
            raise ValueError(
                f"{file} was read with the length {length}; the limits are made from the reading "
                f"with the length of {wanted}"
            )
    seed = found["conditions"].get("seed")
    if seed != 0:
        raise ValueError(
            f"{CONDITIONS_FILE} was read with the seed {seed!r}; the limits are made from seed 0"
        )


def load(folder: Path | None = None) -> tuple[dict, dict]:
    """The two results files as the recorder wrote them, and the checked readings from them.

    Returns (`found`, `sources`): `found` as `limits` takes it, `sources` the file name, recorded
    commit and output hash of each. Refuses a file that is missing, one that is not the record of
    a finished run, and readings that `check_readings` refuses. Writes nothing.
    """
    folder = Path(paths.RESULTS if folder is None else folder)
    names = {"conditions": CONDITIONS_FILE, "pixel": SCORED_FILE}
    missing = [n for n in names.values() if not (folder / n).is_file()]
    if missing:
        raise FileNotFoundError(f"no results file {', '.join(missing)} in {folder}")
    records = {k: json.loads((folder / n).read_text(encoding="utf-8")) for k, n in names.items()}
    for key, record in records.items():
        if record.get("exit_code", 0) != 0 or record.get("result") is None:
            raise ValueError(f"{names[key]} is not the record of a finished run")
    found = {k: r["result"] for k, r in records.items()}
    check_readings(found)
    sources = {
        names[k]: {"commit": r.get("commit"), "output_sha256": r.get("output_sha256")}
        for k, r in records.items()
    }
    return found, sources


def limits_file(found: dict, sources: dict) -> dict:
    """What `limits.json` holds: for each kind of fault the strength in the dial's own units, the
    crack types and measures that set it, and the source files with their recorded commit and
    output hash (an input that records none is refused: the limits would not trace to a run)."""
    for name, source in sources.items():
        if not source.get("commit") or not source.get("output_sha256"):
            raise ValueError(
                f"{name} records no commit or output hash; the limits cannot be traced"
            )
    return {
        "rule": "the strongest strength before the first ratio outside the band, from the weakest "
        "strength read upward; below the weakest strength read if it already fails; at least the "
        "strongest strength read if none fails",
        "band": list(coarse_reading.BAND),
        "sections": list(TOGETHER),
        "asked_from": "the stricter of the initial and the cycled section read alone",
        "types": list(REQUEST_TYPES),
        "measures": list(REQUEST_MEASURES),
        "kinds": asked(found),
        "sources": sources,
    }


# ---------------------------------------------------------------- the tables as Markdown


def _row_head(kind: str) -> str:
    return LABELS[kind]


def _cells_of(table: dict, kind: str) -> list[str]:
    return [
        words(_limit(table["cells"][kind][c][m]), table["strengths"][kind])
        for c in cracks.CLASSES
        for m in MEASURES
    ]


def _head(first: Sequence[str]) -> list[str]:
    return [
        *first,
        *(f"{TYPE_NAMES[c]} {MEASURE_WORDS[m]}" for c in cracks.CLASSES for m in MEASURES),
    ]


def together_markdown(found: dict) -> str:
    """The limits of the initial and cycled sections together: a row for each kind of fault, and,
    beside them, the three pairs as holding or not holding, which set no limit."""
    table = limits(found, TOGETHER)
    rows = [[_row_head(kind), *_cells_of(table, kind)] for kind in KINDS]
    for pair in pairs(found):
        rows.append(
            [
                f"`{pair['name']}` (a pair, sets no limit)",
                *(
                    "holds" if pair["cell_holds"][c][m] else "does not hold"
                    for c in cracks.CLASSES
                    for m in MEASURES
                ),
            ]
        )
    return coarse_reading._table(_head(["Kind of fault"]), rows)


def own_markdown(found: dict) -> str:
    """Each section's own limits, one row for each section and kind of fault; the stored section's
    rows are beside the others and set no limit."""
    rows = []
    for section in cracks.SECTIONS:
        table = limits(found, [section])
        label = section if section in TOGETHER else f"{section} (shown beside, sets no limit)"
        rows += [[label, _row_head(kind), *_cells_of(table, kind)] for kind in KINDS]
    return coarse_reading._table(_head(["Section", "Kind of fault"]), rows)


def disagreements_markdown(found: dict) -> str:
    """Where a section's own limit is stricter than the limit of the two together: first, for each
    section, how many cells that is of those compared; then each such cell."""
    both = limits(found, TOGETHER)
    single = {s: limits(found, [s]) for s in cracks.SECTIONS}
    facts = disagreements(both, single)
    counts = coarse_reading._table(
        ["Section", "Cells where its own limit is stricter", "Cells compared"],
        [
            [
                s if s in TOGETHER else f"{s} (shown beside, sets no limit)",
                str(facts["counts"][s]),
                str(facts["compared"][s]),
            ]
            for s in single
        ],
    )
    strengths = both["strengths"]
    rows = []
    for row in facts["rows"]:
        kind = row["kind"]
        rows.append(
            [
                row["section"],
                _row_head(kind),
                TYPE_NAMES[row["crack"]],
                MEASURE_WORDS[row["measure"]],
                words(Limit(**row["single"]), strengths[kind]),
                words(Limit(**row["together"]), strengths[kind]),
                f"{two(row['ratio'])}{'' if row['holds'] else '*'} at {row['strength']:g}",
            ]
        )
    if not rows:
        return counts + "\n\nNo section's own limit is stricter than the limit of the two together."
    head = [
        "Section",
        "Kind of fault",
        "Crack type",
        "Measure",
        "Its own limit",
        "Limit of the two together",
        "Its ratio at the strength of the limit of the two together",
    ]
    return counts + "\n\n" + coarse_reading._table(head, rows)


def tables(found: dict) -> dict[str, str]:
    """The three tables of the limits, by name, after the readings are checked."""
    check_readings(found)
    return {
        TABLE_LIMITS: together_markdown(found),
        TABLE_OWN: own_markdown(found),
        TABLE_DISAGREE: disagreements_markdown(found),
    }


def printed(found: dict) -> str:
    """What `errorbudget limits` prints: the limit asked for each kind of fault, and the tables."""
    lines = [
        "Limits for imaging, from conditions-read.json and coarsen-read.json (no model is run).",
        "Asked for: the stricter of the initial and the cycled section read alone; beside it the "
        "limit of the two together.",
    ]
    for kind, entry in asked(found).items():
        strengths = entry["strengths"]
        mine = Limit(**entry["asked"])
        both = Limit(**entry["together"])
        sets = entry["set_by"]
        first = (
            f", first {sets[0]['section']} {TYPE_NAMES[sets[0]['crack']]} "
            f"{MEASURE_WORDS[sets[0]['measure']]}"
            if sets
            else ""
        )
        lines.append(
            f"  {LABELS[kind]:<30} asked {words(mine, strengths):<14} together "
            f"{words(both, strengths):<14} set by {len(sets)} cells{first}"
        )
    lines += ["", *(f"{name}\n{text}\n" for name, text in tables(found).items())]
    return "\n".join(lines)


# ---------------------------------------------------------------- the imaging request

FIRST_LINE = "Provisional: limits are simulated."
MOST_WORDS = 450
ARRIVAL_COMMAND = "`errorbudget accept <image> --nm-per-px <size>`"
"""How an image is checked on arrival: the command that accepts or returns one."""


def sharp_nm(found: dict) -> str:
    """The pixel size of the sharp images, in nm to one decimal: the mean over the two sections the
    limits are made from (the number the imaging request states)."""
    sharp = [found["pixel"]["sections"][s]["nm_per_px"] for s in TOGETHER]
    return coarse_reading._rounded(sum(sharp) / len(sharp), 1)


def _pixels_across(found: dict, entry: dict) -> str:
    """One sentence: pixels across a typical crack of each type, at the pixel size asked for."""
    mine = Limit(**entry["asked"])
    strengths = entry["strengths"]
    if mine.status == NONE:
        return "No pixel size could be asked for: every total at full sharpness was zero."
    if mine.status == BELOW:
        size, where = strengths[0], " (the finest size read, which already failed)"
    elif mine.status == AT_LEAST:
        size, where = strengths[mine.index], " (the coarsest size read)"
    else:
        size, where = strengths[mine.index], ""
    widths = typical_widths(found)
    shown = [
        f"{TYPE_NAMES[c]} {coarse_reading._rounded(widths[c] / size, 1)}"
        for c in cracks.CLASSES
        if widths[c] is not None
    ]
    return (
        f"At {size:g} nm{where}, a typical crack (area over length at full sharpness) is this "
        "many pixels across: "
        + ", ".join(shown)
        + f". The sharp images have pixels of {sharp_nm(found)} nm."
    )


def _example(facts: dict, strengths: dict) -> str | None:
    """The disagreement with the widest gap between the two limits (the first of equals)."""
    best = None
    for row in facts["rows"]:
        gap = Limit(**row["together"]).rank - Limit(**row["single"]).rank
        if best is None or gap > best[0]:
            best = (gap, row)
    if best is None:
        return None
    row = best[1]
    kind = row["kind"]
    return (
        f"in the {row['section']} section, {LABELS[kind].lower()}, "
        f"{TYPE_NAMES[row['crack']]} {MEASURE_WORDS[row['measure']]}: its own limit is "
        f"{words(Limit(**row['single']), strengths[kind])} against "
        f"{words(Limit(**row['together']), strengths[kind])} for the two together, and at "
        f"{row['strength']:g} its ratio is {two(row['ratio'])}"
    )


def request_text(found: dict) -> str:
    """The one-page imaging request in Markdown, from the two readings alone.

    Its first line is `FIRST_LINE`. Every figure in it is computed from `found` by the functions
    of this module; the words are fixed. At most `MOST_WORDS` words and one table.
    """
    check_readings(found)
    entries = asked(found)
    both = limits(found, TOGETHER)
    facts = disagreements(both, {s: limits(found, [s]) for s in TOGETHER})
    rows = [
        [
            f"{kind.replace('_', ' ').capitalize()} ({UNITS[kind]})",
            words(Limit(**entries[kind]["asked"]), entries[kind]["strengths"]),
            words(Limit(**entries[kind]["together"]), entries[kind]["strengths"]),
        ]
        for kind in KINDS
    ]
    table = coarse_reading._table(["Fault", "Limit asked for", "The two sections together"], rows)
    low, high = coarse_reading.BAND
    lines = [
        FIRST_LINE,
        "",
        "# Imaging request",
        "",
        "**What it is for.** Counting cracks, and measuring their length and area, in a cathode "
        "cross-section imaged with electrons.",
        "",
        "**What is asked.** An image no worse than each limit. A number is the strongest "
        "strength read at which a trained model's count, length and area of every crack type "
        f'stayed within {low} to {high} times its reading of the sharp image; "below" means '
        "even the weakest strength read failed, so the sharp images' own quality is asked; "
        '"at least" means none failed. Each limit is the stricter of the initial and the cycled '
        "section read alone; the two together are beside it.",
        "",
        table,
        "",
        _pixels_across(found, entries[PIXEL]),
    ]
    never = [
        kind.replace("_", " ")
        for kind, e in entries.items()
        if Limit(**e["asked"]).status == AT_LEAST
    ]
    if never:
        lines += [
            "",
            "**Not seen to fail.** "
            + " and ".join(
                [", ".join(never[:-1]), never[-1]] if len(never) > 1 else never
            ).capitalize()
            + " did not fail at any strength read. That is not evidence that they never matter.",
        ]
    lines += ["", "**Two faults at once**, both sections together:"]
    for pair in pairs(found):
        lines.append(
            f"- {' with '.join(pair['steps']).capitalize()}: {pair['outside']} of "
            f"{pair['cells']} measures outside the band, {pair['outside_each_part_holds']} "
            "where each part alone holds."
        )
    shown = ", ".join(f"{s} {facts['counts'][s]} of {facts['compared'][s]}" for s in TOGETHER)
    example = _example(facts, both["strengths"])
    lines += [
        "",
        "**The sections can disagree.** Cells where a section's own limit is stricter than "
        f"the limit of the two together: {shown}" + ("." if example is None else f"; {example}."),
        "",
        "**What this does not cover.** Beam energy, dose and polishing. The faults are simulated "
        "on published images, not a worse microscope. One model and one seed of the "
        "random faults were read per section.",
        "",
        f"**How an image is checked on arrival.** The command that does it is {ARRIVAL_COMMAND}; "
        "it does not check streaks.",
    ]
    return "\n".join(lines) + "\n"
