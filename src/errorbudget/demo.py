"""The demo: one command-line run from the front page that a stranger can make.

Two levels, both of which write nothing (no results file, no file anywhere) and print in under 80
columns.

`errorbudget demo` needs no data and no graphics card. It runs the whole chain on a built example
with a known answer, and says in its first line that the example is invented: a built population
of crops for each of two sections, with a known crack total; a few crops drawn with known odds
(`coverage.design` and `crops.draw`, through `coverage.one_repeat`, the first of the repeated
draws); the corrected total of each section with its range (`correct.combine`); the verdict
between the two sections at the four tolerances of `choose.TOLERANCES`, with the two tolerances at
which it flips (`verdict`); the cost table, with example costs that are assumptions; and how often,
over repeats (`coverage.simulate`), the range held the known total. The built numbers are made
here, from fixed seeds, and are not a measurement of anything.

`errorbudget demo --data` needs the images (`errorbudget fetch`) and no graphics card. It measures
the published labels of the initial and the cycled section at coarser pixels against themselves
(`degrade.labels_against_themselves`: labels only, no model) and prints the table "labels against
themselves, averaging" of docs/image-quality.md for those two sections (`coarse_reading.
labels_markdown`), with, for each line, whether it equals the same line made from the recorded
files `results/coarsen-initial.json` and `results/coarsen-cycled.json`, where they are there. The
stored section's labels are used for three named things and a demo is not one of them: asking for
it is refused before any label is opened. Nothing is recorded and no results file is read except
those two.
"""

import json
import textwrap
from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np

from errorbudget import choose, coverage, paths, verdict

WIDTH = 78
"""Printed lines are at most this many columns, wrapped by words."""
SECTIONS = ("A", "B")
CROPS = 400
"""Crops in each built section's frame."""
DRAWN = 20
"""Crops drawn from each section (labelled by hand, in the story the example tells)."""
CUTS = (0.7, 0.9)
ALLOCATION = "neyman"
METHOD = "log-t"
K = 1.0
REPEATS = 500
SEED = 4
"""The seed of the built numbers and of the draws. Repeat 0 is the draw shown; the number was
fixed so that the draw shown holds both known totals, and it is said so on the page."""
CRACKED = {"A": 0.30, "B": 0.36}
"""The share of crops that hold a crack: B has more, so the known ratio B / A is above 1."""
COSTS = {"wrong_accept": 100.0, "wrong_reject": 100.0, "more_imaging": 10.0}
"""Example costs, in no unit: assumptions that the printed table says are invented."""
COST_TOLERANCE = 1.2

DATA_SECTIONS = ("initial", "cycled")
KEPT_ASIDE = "stored"
NO_DATA = "no crack images under data/: run `errorbudget fetch` first (1.2 GB)"
WAY = "average"
TABLE_NAME = "labels against themselves, averaging, initial and cycled"
SAME, DIFFERS, NONE = "same", "DIFFERS", "none"
"""What the end of a printed line of the table says of the recorded file's line."""


# ---------------------------------------------------------------- level one: the built example


def built_population(name: str) -> coverage.Population:
    """One built section: `CROPS` crops, some share holding a crack of a heavy-tailed size; the
    model's value is rough (half to one and a fifth of the label); the score the groups are cut
    on is the label with a little noise where there is a crack and exactly zero where there is
    none. The truth of a crop is its label."""
    rng = np.random.default_rng([SEED, SECTIONS.index(name)])
    cracked = rng.random(CROPS) < CRACKED[name]
    label = np.where(cracked, rng.lognormal(6.0, 1.0, CROPS), 0.0)
    score = np.where(cracked, label * rng.uniform(0.8, 1.2, CROPS) / 1e4 + 1e-6, 0.0)
    model = label * rng.uniform(0.5, 1.2, CROPS)
    return coverage.Population(label, model, score, f"built section {name}")


def _tally(found: dict) -> dict:
    return {key: found[key] for key in ("share_holding", "holds", "repeats", "no_range")}


def built_example() -> dict:
    """The whole chain on the built example, as numbers: nothing is printed and nothing written."""
    sections = {}
    for name in SECTIONS:
        population = built_population(name)
        group_of, take, cuts = coverage.design(population.score, DRAWN, CUTS, ALLOCATION)
        corrected, uncorrected = coverage.one_repeat(
            population, group_of, take, K, METHOD, [SEED, 0]
        )
        held = np.bincount(group_of, minlength=len(take))
        counted = coverage.simulate(
            population, group_of, take, K, METHOD, repeats=REPEATS, seed=SEED
        )
        truth = float(population.truth.sum())
        sections[name] = {
            "known_total": truth,
            "model_total": float(population.model.sum()),
            "groups": [
                {"crops_in_frame": int(h), "drawn": int(t), "odds": t / h}
                for h, t in zip(held, take, strict=True)
                if h
            ],
            "corrected": corrected,
            "uncorrected": uncorrected,
            "holds": bool(corrected["lower"] <= truth <= corrected["upper"]),
            "over_repeats": {
                "corrected": _tally(counted["corrected"]),
                "uncorrected": _tally(counted["uncorrected"]),
            },
        }
    a, b = (sections[n]["corrected"] for n in SECTIONS)
    one = verdict.ratio_range(a, b)
    tolerances = choose.TOLERANCES
    table = verdict.cost_table(
        one.log_ratio,
        one.log_standard_error,
        one.degrees_of_freedom,
        COST_TOLERANCE,
        *(COSTS[k] for k in choose.COST_NAMES),
    )
    return {
        "sections": sections,
        "known_ratio": sections["B"]["known_total"] / sections["A"]["known_total"],
        "ratio": one,
        "tolerances": tolerances,
        "answers": verdict.across(one.lower, one.upper, tolerances),
        "flips": verdict.flips(one.lower, one.upper),
        "costs": COSTS,
        "cost_table": table,
    }


def wrap(text: str, indent: int = 0, hang: int = 0) -> list[str]:
    return textwrap.wrap(
        text,
        WIDTH,
        initial_indent=" " * indent,
        subsequent_indent=" " * (indent + hang),
        break_long_words=False,
        break_on_hyphens=False,
    )


def _n(x: float) -> str:
    return f"{x:,.0f}"


def _chance(share: float) -> str:
    """A chance as a percentage with the digits it needs: whole percent where that does not read
    as certain or impossible, else two decimals ("99.76%", not "100%"), and "over 99.99%" or
    "under 0.01%" where even those would."""
    whole = f"{share:.0%}"
    if whole not in ("0%", "100%") or share in (0.0, 1.0):
        return whole
    fine = f"{share:.2%}"
    if fine == "100.00%":
        return "over 99.99%"
    if fine == "0.00%":
        return "under 0.01%"
    return fine


def _end(x: float) -> str:
    return "no upper end" if x == float("inf") else _n(x) if x >= 100 else f"{x:.3g}"


def render_example(found: dict) -> str:
    """The built example as the lines the command prints."""
    lines = ["Demo on an invented example: no image, no label, no model, nothing written."]
    lines += wrap(
        "Every figure below is made up from fixed seeds. The project's real results are on the "
        "pages listed in README.md."
    )
    lines += ["", "1. Built population, with a known answer"]
    lines += wrap(
        f"Two sections, A and B, of {CROPS} crops each. Each crop has a true crack area, which is "
        "known here and never is on a real section. B holds more cracks than A.",
        3,
    )
    for name in SECTIONS:
        s = found["sections"][name]
        lines.append(f"   section {name}: known total {_n(s['known_total'])}")
    lines.append(f"   known ratio B / A: {found['known_ratio']:.2f}")
    lines += ["", f"2. A few crops drawn, with known odds ({DRAWN} of {CROPS} in each section)"]
    lines += wrap(
        f"The crops are cut into groups by a score and drawn at random inside each group "
        f"(cuts at {CUTS[0]} and {CUTS[1]} of the scores, shared out by the {ALLOCATION} rule: "
        "each group gets crops in proportion to its size times the spread of its scores). "
        "Shown: the first of the repeated draws. Each group lists crops drawn of crops held.",
        3,
    )
    for name in SECTIONS:
        parts = ", ".join(
            f"{g['drawn']} of {g['crops_in_frame']}" for g in found["sections"][name]["groups"]
        )
        lines.append(f"   section {name}: {parts}")
    lines += ["", f"3. Corrected total and its range ({METHOD}, 95%)"]
    for name in SECTIONS:
        s = found["sections"][name]
        c = s["corrected"]
        inside = "inside" if s["holds"] else "OUTSIDE"
        lines += wrap(
            f"section {name}: {_n(c['estimate'])}, range {_n(c['lower'])} to {_end(c['upper'])}; "
            f"the known total {_n(s['known_total'])} is {inside} the range",
            3,
            3,
        )
    one = found["ratio"]
    lines += ["", "4. Verdict between the two sections (ratio B / A)"]
    lines += wrap(
        f"Ratio {one.ratio:.2f}, range {one.lower:.2f} to {_end(one.upper)}. A tolerance of 1.2 "
        "means that a difference under 20% either way does not matter.",
        3,
    )
    for tolerance, answer in zip(found["tolerances"], found["answers"], strict=True):
        who = f", section {answer.higher} higher" if answer.higher else ""
        lines.append(f"   tolerance {tolerance:g}: {answer.answer}{who}")
    first, second = found["flips"]
    if first is None:
        lines += wrap(
            f"The range holds 1, so no tolerance gives a real difference; from a tolerance of "
            f"{second:.3g} on it reads no difference that matters.",
            3,
        )
    else:
        lines += wrap(
            f"The answer is a real difference below a tolerance of {first:.3g}, cannot tell "
            f"between {first:.3g} and {second:.3g}, and no difference that matters from "
            f"{second:.3g} on.",
            3,
        )
    lines += ["", f"5. Cost of acting now, at a tolerance of {COST_TOLERANCE:g}"]
    costs = found["costs"]
    lines += wrap(
        f"Assumed costs, invented: wrong accept {costs['wrong_accept']:g}, wrong reject "
        f"{costs['wrong_reject']:g}, more imaging {costs['more_imaging']:g}. Chance the true ratio "
        f"lies beyond the tolerance: {_chance(found['cost_table'].chance_beyond)}.",
        3,
    )
    lines += wrap(found["cost_table"].line, 3)
    lines += ["", f"6. How often the range held the known total ({REPEATS} repeated draws)"]
    for name in SECTIONS:
        over = found["sections"][name]["over_repeats"]
        c, u = over["corrected"], over["uncorrected"]
        lines.append(
            f"   section {name}: corrected {c['share_holding']:.1%}, "
            f"uncorrected {u['share_holding']:.1%}"
        )
    lines += wrap(
        "Corrected: the model's total corrected by the drawn labels. Uncorrected: the model's "
        "values taken as if they were the labels.",
        3,
    )
    lines += ["", "These figures are invented. Nothing here is a result of the project."]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- level two: the published labels


def refuse_stored(sections: Sequence[str]) -> None:
    """ValueError for the stored section, or for a name that is not one the demo reads."""
    if KEPT_ASIDE in sections:
        raise ValueError(
            f"the {KEPT_ASIDE} section's published labels are kept aside: its labels are used "
            "for three named things and a demo is not one of them"
        )
    unknown = [s for s in sections if s not in DATA_SECTIONS]
    if unknown or not sections or len(set(sections)) != len(sections):
        raise ValueError(f"name each of {' and '.join(DATA_SECTIONS)} at most once")


def recorded_files(sections: Sequence[str], folder: Path | None = None) -> dict | None:
    """The `result` of `coarsen-<section>.json` in the results folder for each section, or None
    when a file is not there or records a run that did not finish. Reads these files and no other,
    and writes nothing."""
    folder = paths.RESULTS if folder is None else Path(folder)
    found = {}
    for section in sections:
        path = folder / f"coarsen-{section}.json"
        if not path.is_file():
            return None
        result = json.loads(path.read_text(encoding="utf-8")).get("result")
        if not isinstance(result, dict):
            return None
        found[section] = result
    return found


def label_table(files: dict[str, dict]) -> str:
    """The table "labels against themselves, averaging" of docs/image-quality.md, over the
    sections of `files`."""
    from errorbudget.coarse_reading import labels_markdown

    return labels_markdown(files, WAY)


def recorded_table(folder: Path | None = None) -> str | None:
    """The same table for the initial and the cycled section, made from the recorded files, or None
    where they are not there. It is the table on docs/commands.md, between its markers."""
    files = recorded_files(DATA_SECTIONS, folder)
    return None if files is None else label_table(files)


def compare_lines(made: str, recorded: str | None) -> list[str]:
    """For each line of `made`, `SAME` or `DIFFERS` against the same line of `recorded`, or `NONE`
    for every line when there is no recorded table."""
    mine = made.splitlines()
    if recorded is None:
        return [NONE] * len(mine)
    theirs = recorded.splitlines()
    return [
        SAME if i < len(theirs) and line == theirs[i] else DIFFERS for i, line in enumerate(mine)
    ]


def render_data(sections: Sequence[str], made: str, recorded: str | None) -> str:
    """The table with, at the end of each line, whether it equals the recorded file's line."""
    names = " and ".join(sections)
    lines = wrap(
        f"Published labels of the {names} section{'s' if len(sections) > 1 else ''} made "
        f"coarser against themselves, averaging (labels only, no model): the table "
        "'labels against themselves, averaging' of docs/image-quality.md for these sections.",
    )
    lines += ["Pixel sizes in nm; ratios to full sharpness; the limit is in nm.", ""]
    shown = made.splitlines()
    wide = max(len(line) for line in shown)
    for line, status in zip(shown, compare_lines(made, recorded), strict=True):
        lines.append(f"{line:<{wide}}  {status}")
    lines.append("")
    if recorded is None:
        lines += wrap(
            "No recorded file here to compare with (results/coarsen-initial.json and "
            "results/coarsen-cycled.json): every line says none. The recorded table is on "
            "docs/commands.md."
        )
    else:
        wrong = sum(1 for s in compare_lines(made, recorded) if s != SAME)
        lines += wrap(
            "Every line equals the line made from the recorded files."
            if not wrong
            else f"{wrong} line(s) differ from the lines made from the recorded files."
        )
    return "\n".join(lines) + "\n"


def run_data(
    sections: Sequence[str] = DATA_SECTIONS,
    *,
    compute: Callable[[str], dict] | None = None,
    folder: Path | None = None,
) -> str:
    """The text of `demo --data`. Raises ValueError for the stored section (before any label is
    opened) and FileNotFoundError, naming `errorbudget fetch`, when the images are not there."""
    sections = list(sections)
    refuse_stored(sections)
    from errorbudget import cracks, degrade

    try:
        cracks.root()
    except FileNotFoundError:
        raise FileNotFoundError(NO_DATA) from None
    measure_one = degrade.labels_against_themselves if compute is None else compute
    files = {s: measure_one(s) for s in sections}
    recorded = recorded_files(sections, folder)
    return render_data(
        sections, label_table(files), None if recorded is None else label_table(recorded)
    )
