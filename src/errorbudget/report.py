"""The sentences of the report (`docs/report.md`), made from the recorded files.

`errorbudget report-text` reads results files and prints named blocks, each between
`<!-- text: <name> -->` and `<!-- end text -->`, so that no figure of the report is typed by hand.
Each sentence names the file it comes from and the field it reads, in a bracket after it. The
tables of the report are the existing table commands' output (`TABLES`), held beside it.

Three outcomes for a file, none of them silent:

- it is there and finished: the sentence is made from it;
- it is absent: the block says `not yet read: <file> does not exist` (`NOT_YET_READ`), so the
  report can be written before every run exists and says so;
- it records a run that did not finish, or one changed after it was written: the block says it is
  refused and why (`REFUSED`), and the command exits with 1.

Everything here is pure functions of the files read. No model, image, simulation or scoring step is
run, and nothing is written into the results folder (`--out` must lie outside it).
"""

import json
from decimal import Decimal
from pathlib import Path

from errorbudget import (
    accept,
    choose,
    coarse_reading,
    detection,
    front,
    limits,
    look_alikes,
    paths,
    prediction1,
    readout,
    surface,
    tables,
)
from errorbudget import cell as cellmodel
from errorbudget.coarse_reading import _rounded, two
from errorbudget.record import output_hash

SECTIONS = ("initial", "cycled", "stored")
EDGE_SETTINGS = ("-1 px", "-0.5 px", "+0.5 px", "+1 px")
HALF_PIXEL = ("-0.5 px", "+0.5 px")
EDGE_RULE = 0.05
"""Issue 77's rule, fixed before the run it reads: if, with the length of 2026-12-20, the length
rows of the label-edge line at half a pixel outward and inward lie within this share of the label
re-drawn at zero shift in all three sections, the cause is the default length measurement."""
ALTERNATIVE_LENGTH = "2026-12-20"
NOT_READABLE = "not readable, cause not established"
DEFAULT_CAUSE = "the cause is the default length measurement"
MEASURES = ("count", "length", "area")
CRACKS = ("in_grain", "hairline", "open")
CRACK_WORDS = {"in_grain": "in-grain", "hairline": "hairline", "open": "open", "any": "all classes"}
NAME_REPEAT = "labelling, the dataset's own repeat"
SHIFTED_FILE = "shifted-verdicts-initial-cycled.json"
NAMES_OF_LINES = {
    "real": "real cracks",
    "copied": "drawn cracks copied from real ones",
    "new": "drawn cracks of new paths",
}


def not_yet_read(name: str) -> str:
    return f"not yet read: `results/{name}` does not exist"


def refused(name: str, why: str) -> str:
    return f"refused: `results/{name}` {why}, so it is not read"


class Absent(Exception):
    """A results file that is not there."""


class Refused(Exception):
    """A results file that is there but cannot be read as a result."""


def read_result(name: str, folder: Path | None = None) -> dict:
    """The `result` of one recorded file, or `Absent`, or `Refused` with the reason in words.

    A file is refused if its run did not finish (exit code not 0, or no result) or if its
    recorded hash does not match its result."""
    where = Path(paths.RESULTS if folder is None else folder)
    path = where / name
    if not path.is_file():
        raise Absent(name)
    record = json.loads(path.read_text(encoding="utf-8"))
    result = record.get("result")
    if record.get("exit_code") != 0 or not isinstance(result, dict):
        raise Refused(refused(name, "records a run that did not finish"))
    if record.get("output_sha256") != output_hash(result):
        raise Refused(
            refused(name, "was changed after it was written (its recorded hash does not match)")
        )
    return result


def cite(sentence: str, name, field: str) -> str:
    """A sentence with its file (or files) and field in a bracket after it, and its full stop."""
    names = [name] if isinstance(name, str) else name
    files = ", ".join(f"`results/{n}`" for n in names)
    return f"{sentence} ({files}, `{field}`)."


def _percent(share: float, places: int = 1, signed: bool = False) -> str:
    text = _rounded(share * 100, places)
    if text.startswith("-") and not text.strip("-0."):
        text = text[1:]
    if signed and not text.startswith("-") and text.strip("0."):
        text = "+" + text
    return text + "%"


def _spread(values, signed: bool = False) -> str:
    low, high = min(values), max(values)
    return f"{_percent(low, signed=signed)} to {_percent(high, signed=signed)}"


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {i}" for i in items)


# ---------------------------------------------------------------- the answer and Study 1

COARSEN = "coarsen-read.json"
LIMITS = "limits.json"
TRANSITIONS = "transitions.json"
LOOK_ALIKES = "look-alikes.json"
DETECT = "detect-conditions.json"
SECOND = "nmc811.json"
BASELINE = "accept-baseline.json"


def answer(f: dict) -> str:
    """The front page's answer, from the four files it reads."""
    names = ", ".join(f"`results/{n}`" for n in front.FILE_NAMES.values())
    return (
        front.answer_text(
            {
                "coarsen": f[front.FILE_NAMES["coarsen"]],
                "prediction 1": f[front.FILE_NAMES["prediction 1"]],
                "verdicts": f[front.FILE_NAMES["verdicts"]],
                "cell score": f[front.FILE_NAMES["cell score"]],
            }
        )
        + f" (Files: {names}.)"
    )


def prediction_2(f: dict) -> str:
    score = f[COARSEN]["score"]
    types = len(score[score["scored_by"]]["types"])
    word = "met" if score["prediction_met"] else "not met"
    return cite(
        f"Prediction 2 was {word}: {score['types_passing']} of {types} crack types passed. "
        f"A type passes when the limit for length lies at least {coarse_reading.STEPS_APART} "
        f"steps of the pixel grid beyond the limit for area; the prediction needed "
        f"{coarse_reading.TYPES_NEEDED} of {types} types, scored on the {score['scored_by']} "
        "reading",
        COARSEN,
        "score",
    )


def imaging_limits(f: dict) -> str:
    found = f[LIMITS]
    items = []
    for kind in limits.KINDS:
        entry = found["kinds"][kind]
        said = limits.words(limits.Limit(**entry["asked"]), entry["strengths"])
        items.append(cite(f"{limits.LABELS[kind]}: {said}", LIMITS, f"kinds.{kind}.asked"))
    head = cite(
        f"The limits for imaging are, for each fault, {found['asked_from']}; the rule is: "
        f"{found['rule']}",
        LIMITS,
        "asked_from, rule",
    )
    return head + "\n" + _bullets(items)


def crack_types(f: dict) -> str:
    sentences = coarse_reading.transitions_sentences(f[TRANSITIONS])
    return _bullets([cite(s.rstrip("."), TRANSITIONS, "over_sections.readings") for s in sentences])


def look_alike_counts(f: dict) -> str:
    found = f[LOOK_ALIKES]
    both = found["over_sections"]
    kinds = "; ".join(
        f"{both['kinds'][k]['count']} ({look_alikes.WORDS[k]})" for k in look_alikes.KINDS
    )
    named = " and ".join(both["sections"])
    return cite(
        f"The dark features that are not labelled cracks, {found['rule']}, number {kinds}, "
        f"over the {named} sections together",
        LOOK_ALIKES,
        "rule, over_sections.kinds",
    )


def real_and_drawn(f: dict) -> str:
    both = f[DETECT]["over_sections"]
    found = both["found"]
    every = detection.ALL_WIDTHS
    first = []
    for line in detection.SHOWN:
        share = found[line][every]["full_sharpness"]["found"]
        first.append(f"{_percent(share)} of the {NAMES_OF_LINES[line]}")
    held = []
    for line in detection.SHOWN:
        read = found[line][every]["conditions"]
        held.append(
            f"{sum(1 for c in read.values() if c['holds'])} of {len(read)} for the "
            f"{NAMES_OF_LINES[line]}"
        )
    named = " and ".join(both["sections"])
    return _bullets(
        [
            cite(
                f"At full sharpness, in the {named} sections together, the model found "
                f"{', '.join(first)}, from the {both['cracks_read']} cracks read of the "
                f"{both['cracks_standing_alone']} that stand alone",
                DETECT,
                f"over_sections.found.<line>.{every}.full_sharpness",
            ),
            cite(
                "The number of conditions at which the share found stayed within "
                f"{coarse_reading.BAND[0]:g} to {coarse_reading.BAND[1]:g} of its full-sharpness "
                f"value was {', '.join(held)}",
                DETECT,
                f"over_sections.found.<line>.{every}.conditions",
            ),
        ]
    )


def _checked_against(statement: str) -> str:
    """The file's statement of what the image was checked against, said so that "another
    laboratory's images" cannot be read as where the limits came from: the limits were made on this
    dataset's images, and it is the second image that is another laboratory's."""
    said = statement.replace("on another laboratory's images", "on this dataset's images")
    return said[:1].upper() + said[1:]


def second_image(f: dict) -> str:
    seen = f[SECOND]
    made = seen["accept"]
    same = seen["agreement"]
    under = seen["under_conditions"]
    band = under["band"]
    holding = sum(1 for c in under["conditions"].values() if c["holds"])
    return _bullets(
        [
            cite(
                f"{_checked_against(made['statement'])}, the second image (from another "
                f"laboratory) was {made['headline']}",
                SECOND,
                "accept.statement, accept.headline",
            ),
            cite(
                f"Its pore share by a threshold was {_rounded(same['threshold_pore_share'], 3)} "
                f"against {_rounded(same['segmentation_pore_share'], 3)} by the published "
                f"segmentation, with a Dice score of {_rounded(same['dice'], 2)}",
                SECOND,
                "agreement",
            ),
            cite(
                f"The pore share stayed within {band[0]:g} to {band[1]:g} of its untouched value "
                f"in {holding} of {len(under['conditions'])} conditions",
                SECOND,
                "under_conditions.conditions",
            ),
        ]
    )


def accept_or_return(f: dict) -> str:
    sections = f[BASELINE]["sections"]
    tiles = " and ".join(f"{sections[s]['tiles']} tiles of the {s} section" for s in sections)
    asked = f[SECOND]["accept"]["limits"]
    words = {"most": "above", "least": "below"}
    reasons = [
        f"{accept.NAMES[p]} {words[e['direction']]} {_rounded(e['limit'], 2)} {e['unit']}"
        for p, e in asked.items()
    ]
    return _bullets(
        [
            cite(
                f"The accept-or-return check measured {tiles} (images only) for its baseline",
                BASELINE,
                "sections",
            ),
            cite(
                "It returns an image for: " + "; ".join(reasons),
                SECOND,
                "accept.limits",
            ),
        ]
    )


# ---------------------------------------------------------------- Study 2


def _budget_name(section: str, length: str | None = None) -> str:
    return f"budget-{section}.json" if length is None else f"budget-{section}-length-{length}.json"


def _cases(f: dict):
    """Every (section, measure, crack) of the three budgets with its random lines."""
    for section in SECTIONS:
        result = f[_budget_name(section)]
        for measure in MEASURES:
            for crack in CRACKS:
                yield (
                    section,
                    measure,
                    crack,
                    [
                        line
                        for line in result["lines"]
                        if line["measure"] == measure
                        and line["crack"] == crack
                        and line["kind"] == "random"
                    ],
                    result["combined"][measure][crack],
                )


def _count_by_name(winners: list[str]) -> str:
    counts = {}
    for name in winners:
        counts[name] = counts.get(name, 0) + 1
    return ", ".join(f"{name} in {n}" for name, n in sorted(counts.items(), key=lambda x: -x[1]))


def _apart(cases: list, winners: list[str]) -> str:
    """The cases (section, measure, crack class) won by any line but the most common winner,
    named when there are some: which cases are the exceptions."""
    counts = {}
    for name in winners:
        counts[name] = counts.get(name, 0) + 1
    usual = max(counts, key=lambda n: counts[n])
    apart = [
        f"{section} section, {measure}, {CRACK_WORDS[crack]}"
        for (section, measure, crack, *_), name in zip(cases, winners, strict=True)
        if name != usual
    ]
    return f" (the {len(apart)}: {'; '.join(apart)})" if apart else ""


def largest_lines(f: dict) -> str:
    cases = list(_cases(f))
    every = [max(lines, key=lambda x: x["value"])["name"] for *_, lines, _ in cases]
    others = [
        max((x for x in lines if x["name"] != NAME_REPEAT), key=lambda x: x["value"])["name"]
        for *_, lines, _ in cases
    ]
    files = _BUDGETS
    alike = all(
        len(
            {
                x["value"]
                for _, m, c, lines, _ in cases
                for x in lines
                if x["name"] == NAME_REPEAT and (m, c) == (measure, crack)
            }
        )
        == 1
        for measure in MEASURES
        for crack in CRACKS
    )
    combined = [c["value"] for *_, c in cases]
    without = [c["without_repeat"] for *_, c in cases]
    return _bullets(
        [
            cite(
                f"In each of the {len(cases)} cases (each crack class and measure, in each "
                f"section), the largest random line is: {_count_by_name(every)}"
                + (
                    "; that line is measured once, on the cycled section's first hand labels, "
                    "and is the same figure in every section"
                    if alike
                    else ""
                ),
                files,
                "result.lines",
            ),
            cite(
                "Leaving out the dataset's own repeat, the largest random line is: "
                f"{_count_by_name(others)}{_apart(cases, others)}",
                files,
                "result.lines",
            ),
            cite(
                f"The combined random lines run from {_spread(combined)}, and, without the "
                f"dataset's own repeat, from {_spread(without)}",
                files,
                "result.combined",
            ),
        ]
    )


def _edge(result: dict, measure: str, crack: str, setting: str | None, name: str):
    found = [
        x
        for x in result["lines"]
        if x["measure"] == measure
        and x["crack"] == crack
        and x["name"] == name
        and x["setting"] == setting
    ]
    return found[0]["value"] if found else None


def _edge_values(f: dict, measure: str, setting: str | None, name: str, length=None) -> list:
    return [
        _edge(f[_budget_name(s, length)], measure, c, setting, name)
        for s in SECTIONS
        for c in CRACKS
    ]


def label_edges_area(f: dict) -> str:
    files = _BUDGETS
    parts = [
        f"{s}: {_spread(_edge_values(f, 'area', s, 'label edges'), signed=True)}"
        for s in EDGE_SETTINGS
    ]
    again = _edge_values(f, "area", None, "label edges, re-drawing at zero shift")
    return _bullets(
        [
            cite(
                "Moving every label edge changes the area, over the nine cases of the three "
                f"sections and three classes, by (shift: change) {'; '.join(parts)}",
                files,
                "result.lines (label edges)",
            ),
            cite(
                "The re-drawing of the label alone, at zero shift, changes the area by "
                f"{_spread(again, signed=True)}",
                files,
                "result.lines (label edges, re-drawing at zero shift)",
            ),
        ]
    )


def edge_rule_met(f: dict) -> bool:
    """Issue 77's rule, on the files made with the length of 2026-12-20."""
    values = [
        v
        for setting in HALF_PIXEL
        for v in _edge_values(f, "length", setting, "label edges", ALTERNATIVE_LENGTH)
    ]
    return all(v is not None and abs(v) <= EDGE_RULE for v in values)


def label_edges_length(f: dict) -> str:
    default, beside = _BUDGETS, _BESIDE
    below = [_edge_values(f, "length", s, "label edges") for s in EDGE_SETTINGS]
    every = [v for row in below for v in row]
    alternative = [
        v
        for setting in HALF_PIXEL
        for v in _edge_values(f, "length", setting, "label edges", ALTERNATIVE_LENGTH)
    ]
    again = _edge_values(f, "length", None, "label edges, re-drawing at zero shift")
    met = edge_rule_met(f)
    counts = [_edge_values(f, "count", s, "label edges") for s in EDGE_SETTINGS]
    items = [
        cite(
            "With the default length measurement, the length line at the four shifts is "
            f"{_spread(every, signed=True)} against the label re-drawn at zero shift, and is "
            f"below it in {sum(1 for v in every if v < 0)} of {len(every)} cases; the "
            f"re-drawing alone changes the length by {_spread(again, signed=True)}",
            default,
            "result.lines (label edges, length)",
        ),
        cite(
            f"With the length of {ALTERNATIVE_LENGTH}, the length line at half a pixel outward "
            f"and inward is {_spread(alternative, signed=True)} against the label re-drawn, "
            f"over {len(alternative)} cases",
            beside,
            "result.lines (label edges, length)",
        ),
        cite(
            f"The rule fixed before that run asked whether these lay within "
            f"{_percent(EDGE_RULE, 0)} in all three sections: it was "
            + (f"met, so {DEFAULT_CAUSE}" if met else f"not met, so the line is {NOT_READABLE}"),
            default + beside,
            "result.lines",
        ),
    ]
    if not met:
        items.append(
            "The expectation of the scope, that length and count barely move with the label "
            "edge, is not shown for length: the length line cannot be read as the effect of "
            "moving an edge (`results/" + default[0] + "`, `result.lines`)."
        )
    items.append(
        cite(
            "The count line at the four shifts runs from "
            f"{_spread([v for row in counts for v in row], signed=True)}",
            default,
            "result.lines (label edges, count)",
        )
    )
    return _bullets(items)


def length_beside(f: dict) -> str:
    gaps = []
    for s in SECTIONS:
        a = f[_budget_name(s)]["combined"]
        b = f[_budget_name(s, ALTERNATIVE_LENGTH)]["combined"]
        gaps += [abs(a[m][c]["value"] - b[m][c]["value"]) for m in MEASURES for c in CRACKS]
    beside = _BESIDE
    return cite(
        f"With the length of {ALTERNATIVE_LENGTH}, the combined random lines differ from those "
        f"of the default length by at most {_rounded(max(gaps) * 100, 1)} percentage points over "
        f"{len(gaps)} cases",
        beside,
        "result.combined",
    )


def blocks_behind(f: dict) -> str:
    items = []
    for s in SECTIONS:
        result = f[_budget_name(s)]
        items.append(
            cite(
                f"The {s} section's spreads rest on {result['blocks']} blocks of "
                f"{result['layout']['width']} columns and {len(result['seeds'])} seeds",
                _budget_name(s),
                "result.blocks, result.layout.width, result.seeds",
            )
        )
    return _bullets(items)


def not_measured(f: dict) -> str:
    result = f[_budget_name("initial")]
    seen = {}
    for line in result["lines"]:
        if line["kind"] == "not measured":
            seen.setdefault(line["name"], line["reason"])
    return cite(
        "Not measured: " + "; ".join(f"{n} ({why})" for n, why in seen.items()),
        _budget_name("initial"),
        "result.lines (not measured)",
    )


def shifted(f: dict) -> str:
    found = f[SHIFTED_FILE]
    key = format(choose.TOLERANCES[1], "g")
    items = []
    agree = total = 0
    for crack, rows in found["verdicts"].items():
        base = next(r for r in rows if r["kind"] == "base")
        shares = base["over_repeats"]["shares"][key]
        modal = max((a for a in shares if a in front.verdict.ANSWERS), key=lambda a: shares[a])
        moved = [r for r in rows if r["kind"] not in ("published", "base")]
        differing = sum(1 for r in moved if r["differs_from_zero_shift"]["differs"])
        over = [r["over_repeats"]["shares"][key][modal] for r in rows]
        total += len(rows)
        agree += sum(
            1
            for r in rows
            if max(
                (a for a in shares if a in front.verdict.ANSWERS),
                key=lambda a: r["over_repeats"]["shares"][key][a],
            )
            == modal
        )
        items.append(
            cite(
                f"{CRACK_WORDS[crack].capitalize()}: the first draw gives a different answer "
                f"from the zero-shift row, at at least one tolerance, in {differing} of "
                f"{len(moved)} rows with moved edges; over the {base['over_repeats']['repeats']} "
                f'repeats, "{modal}" is the answer at {_percent(choose.TOLERANCES[1] - 1, 0)} '
                f"in {_percent(shares[modal])} of the repeats of the zero-shift row, and "
                f"in {_spread(over)} of the repeats across all {len(rows)} rows ({choose.WORDS})",
                SHIFTED_FILE,
                "result.verdicts",
            )
        )
    summary = cite(
        f"At {_percent(choose.TOLERANCES[1] - 1, 0)}, the most common answer over the repeats is "
        f"the zero-shift row's answer in {agree} of {total} rows (each class, as published, "
        f"re-drawn, and every shift) ({choose.WORDS})",
        SHIFTED_FILE,
        "result.verdicts",
    )
    return _bullets([summary, *items])


# ---------------------------------------------------------------- Study 3

PREDICTION_1 = "prediction-1.json"
VERDICTS = front.FILE_NAMES["verdicts"]
VERDICTS_K1 = "section-verdicts-k1-log-t-initial-cycled-stored.json"
CELL_SCORE = front.FILE_NAMES["cell score"]
SURFACE = "surface.json"
TOLERANCE_KEY = format(choose.TOLERANCES[1], "g")
"""20%, the tolerance the front page and the readout are given at."""
SETTLED_AT = readout.NEEDED[0] * 100 // readout.NEEDED[1]
"""The share of the repeats, in percent, that settles a case (`readout.NEEDED`, 4 of 5)."""
MAKER_IMPEDANCE_OHM = 0.060
"""The maker's upper limit of the impedance of the stored cell at 1 kHz, as the paper quotes it
(`docs/failed-cell.md`, "What is not known about the real cell"): a different measure from a
steady resistance. Used only for the sentence of `docs/analysis-plan.md`, section 6, point 7."""
PLAN_RESISTANCES = (0.5, 1.0)
"""The two resistances, in ohm, that sentence names."""


def _lower(text: str) -> str:
    return text[:1].lower() + text[1:]


def _word(met) -> str:
    return "met" if met else "not met"


def _first(text: str) -> str:
    return text[:1].upper() + text[1:]


def _pair(sections) -> str:
    return " and ".join(sections)


def _widths(values) -> str:
    return f"{_rounded(min(values), 2)} to {_rounded(max(values), 2)}"


def _held(pooled: dict) -> str:
    """The share of the pooled repeats that held the true total, from the exact fraction as
    `errorbudget prediction-1-tables` writes it (a float share can fall on the wrong side of a
    half)."""
    return prediction1._percent(pooled["holds"], pooled["repeats"])


def _files_widths(share: dict, which: str) -> str:
    return _widths([x[which]["width_median"] for x in share["files"]])


def _tried(found: dict) -> list[int]:
    """The numbers of crops tried, smallest first."""
    return sorted({int(c) for part in found["corrected_totals"].values() for c in part["runs"]})


def _tolerances(found: dict) -> list[str]:
    return [format(t, "g") for t in found["tolerances"]]


def _own(found: dict) -> list[dict]:
    """The verdicts at each section's own number of crops (the first draw), pair by pair."""
    return [v for v in found["verdicts"] if v["level"] == "scored"]


def _answer(entry: dict, key: str) -> str:
    return entry["first_repeat"]["answers"][key]["answer"]


def _modal(entry: dict, key: str) -> str:
    shares = entry["over_repeats"]["shares"][key]
    return max(front.verdict.ANSWERS, key=lambda a: shares[a])


def _ratio_end(value) -> str:
    return "no upper end" if value == choose.UNBOUNDED else two(value)


def _flip(value) -> str:
    if value is None:
        return "n/a"
    return "infinite" if value == choose.UNBOUNDED else two(value)


def _case(entry: dict) -> str:
    return f"{_pair(entry['sections'])}, {CRACK_WORDS[entry['class']]}"


def prediction_1(f: dict) -> str:
    found = f[PREDICTION_1]["scored"]
    marks, shares, settings = found["pass_marks"], found["shares"], found["settings"]
    passing = sum(1 for s in shares if s["passes"])
    items = [
        cite(
            f"Prediction 1 was {_word(found['met'])}: {passing} of {len(shares)} shares passed. "
            "A share passes when the corrected range holds the true total in "
            f"{_percent(marks['corrected_at_least'], 0)} to "
            f"{_percent(marks['corrected_at_most'], 0)} of the pooled repeats and the uncorrected "
            f"range in below {_percent(marks['uncorrected_below'], 0)}; the prediction needed "
            f"all {len(shares)}. Each repeat drew {settings['crops']} crops, with the "
            f"{settings['method']} range and k {settings['k']:g}",
            PREDICTION_1,
            "scored.pass_marks, scored.settings, scored.shares",
        )
    ]
    for s in shares:
        c, u = s["pooled"]["corrected"], s["pooled"]["uncorrected"]
        outcome = (
            "passes" if s["passes"] else "fails on the " + " and ".join(s["failed"]) + " range"
        )
        items.append(
            cite(
                f"At the share {s['share']:g} of the area, the corrected range held the true "
                f"total in {_held(c)} of {c['repeats']} repeats and the "
                f"uncorrected range in {_held(u)}, so the share {outcome}; "
                "the median width of the range over the true total, in each of the "
                f"{len(s['files'])} files, was {_files_widths(s, 'corrected')} for the corrected "
                f"range and {_files_widths(s, 'uncorrected')} for the uncorrected one",
                PREDICTION_1,
                "scored.shares",
            )
        )
    items.append(
        cite(
            "A repeat with no range counts as not holding the true total. The corrected range "
            "gave none in "
            + ", ".join(str(s["pooled"]["corrected"]["no_range"]) for s in shares)
            + " and the uncorrected range in "
            + ", ".join(str(s["pooled"]["uncorrected"]["no_range"]) for s in shares)
            + f" of {shares[0]['pooled']['corrected']['repeats']} repeats, at the shares "
            + ", ".join(format(s["share"], "g") for s in shares),
            PREDICTION_1,
            "scored.shares[].pooled",
        )
    )
    return _bullets(items)


def prediction_3(f: dict) -> str:
    found = f[VERDICTS]
    score = found["prediction_3"]
    if score.get("scored") is False:
        return cite(
            "Prediction 3 was not scored: " + "; ".join(score["problems"]), VERDICTS, "prediction_3"
        )
    per = score["per_section"]
    items = [
        cite(
            f"Prediction 3 was {_word(score['met'])}: the guided choice had the narrower range "
            f"for {CRACK_WORDS[score['class']]} cracks in {len(score['sections_narrower'])} of "
            f"{len(per)} sections ({', '.join(score['sections_narrower']) or 'none'}); "
            f"{score['needed']} were needed. Narrower means a smaller median width of the 95% "
            f"range over the {found['repeats']} repeats, for the same number of crops "
            f"({choose.WORDS})",
            VERDICTS,
            "prediction_3",
        )
    ]
    for name, one in per.items():
        less = one["narrower"] and one["guided_share_holding"] < one["random_share_holding"]
        items.append(
            cite(
                f"{_first(name)} section, {one['crops']} crops: the median width was "
                f"{tables._width(one['guided_median_width'])} pixels for the guided choice and "
                f"{tables._width(one['random_median_width'])} for the random one, so the guided "
                f"range was {'narrower' if one['narrower'] else 'not narrower'}; the guided range "
                f"held the published total in {_percent(one['guided_share_holding'])} of the "
                f"repeats and the random one in {_percent(one['random_share_holding'])}"
                + ("; the narrower range held it less often" if less else "")
                + f" ({choose.WORDS})",
                VERDICTS,
                "prediction_3.per_section",
            )
        )
    return _bullets(items)


def corrected_totals(f: dict) -> str:
    found = f[VERDICTS]
    items = [
        cite(
            "The corrected totals are made from the labelled crops alone, weighted back by "
            f"their odds (k {found['k']:g}), with the {found['method']} range, from "
            f"{found['repeats']} repeated draws of seed {found['seed']}; the first of the "
            "draws gives the total and range shown first",
            VERDICTS,
            "k, method, repeats, seed",
        )
    ]
    cells = []
    for section, part in found["corrected_totals"].items():
        for crops, classes in part["runs"].items():
            cells += [(section, crops, name, cell) for name, cell in classes.items()]
        own = min(part["runs"], key=int)
        cell = part["runs"][own]["any"]
        one = cell["first_repeat"]
        if one["lower"] is None:
            said = "no range"
        else:
            said = f"a 95% range of {tables._whole(one['lower'])} to {tables._end(one['upper'])}"
        total = "no total" if one["estimate"] is None else tables._whole(one["estimate"])
        over = cell["median_width_over_total"]
        items.append(
            cite(
                f"{_first(section)} section, {own} crops, all classes together: the corrected "
                f"total from the first draw was {total} pixels, {said}, against the published "
                f"total of {tables._whole(cell['published_total'])} pixels; the range held the "
                f"published total in {_percent(cell['share_holding'])} of the "
                f"{found['repeats']} repeats, with a median width of "
                f"{'n/a' if over is None else over if isinstance(over, str) else two(over)} "
                "times the published total "
                f"({choose.WORDS})",
                VERDICTS,
                "corrected_totals.<section>.runs.<crops>.any",
            )
        )
    low = min(cells, key=lambda c: c[3]["share_holding"])
    high = max(cells, key=lambda c: c[3]["share_holding"])
    none = sum(1 for *_, c in cells if c["first_repeat"]["lower"] is None)
    items.append(
        cite(
            f"Over the {len(cells)} combinations of section, number of crops and crack class, the "
            f"range held the published total in {_percent(low[3]['share_holding'])} to "
            f"{_percent(high[3]['share_holding'])} of the repeats; the lowest was "
            f"{CRACK_WORDS[low[2]]} cracks in the {low[0]} section at {low[1]} crops; the first "
            f"draw gave no range in {none} of them ({choose.WORDS})",
            VERDICTS,
            "corrected_totals",
        )
    )
    return _bullets(items)


def between_sections(f: dict) -> str:
    found = f[VERDICTS]
    entries = _own(found)
    said = front.verdict.CANNOT_TELL
    by_tolerance = []
    for key in _tolerances(found):
        got = [_answer(e, key) for e in entries]
        by_tolerance.append(
            f"at {tables._tolerance_name(key)}: "
            + ", ".join(f'"{a}" in {got.count(a)}' for a in front.verdict.ANSWERS)
        )
    key = TOLERANCE_KEY
    modal = [_modal(e, key) for e in entries]
    cannot = [e["over_repeats"]["shares"][key][said] for e in entries]
    items = [
        cite(
            f"At the sections' own numbers of crops there are {len(entries)} cases (a pair of "
            "sections and a crack class). The answers of the first draw, counted over the cases, "
            "were " + "; ".join(by_tolerance) + f" (each case is one draw) ({choose.WORDS})",
            VERDICTS,
            "verdicts[].first_repeat.answers",
        ),
        cite(
            f"Over the {found['repeats']} repeated draws, the most common answer at "
            f'{tables._tolerance_name(key)} was "{said}" in {modal.count(said)} of '
            f"{len(entries)} cases, and the share of the repeats that gave it ran from "
            f"{_percent(min(cannot))} to {_percent(max(cannot))} ({choose.WORDS})",
            VERDICTS,
            "verdicts[].over_repeats.shares",
        ),
    ]
    for entry in entries:
        if _answer(entry, key) != front.verdict.REAL:
            continue
        first = entry["first_repeat"]
        higher = entry["sections"][0 if first["answers"][key]["higher"] == "A" else 1]
        flips = " and ".join(_flip(v) for v in (first["flips"]["first"], first["flips"]["second"]))
        items.append(
            cite(
                f"{_first(_case(entry))}: the first draw gave a ratio of {two(first['ratio'])} "
                f"with a range of {two(first['lower'])} to {_ratio_end(first['upper'])}, a real "
                f"difference with the {higher} section higher at {tables._tolerance_name(key)}, "
                f'flipping at the ratios {flips}; over the repeats the answer was "{said}" in '
                f"{_percent(entry['over_repeats']['shares'][key][said])} of them "
                f"({choose.WORDS})",
                VERDICTS,
                "verdicts[].first_repeat, verdicts[].over_repeats",
            )
        )
    return _bullets(items)


def _crops_said(crops, pair) -> str:
    a, b = crops
    if a == b:
        return f"{a} crops of each section"
    return f"{a} crops of the {pair[0]} section and {b} of the {pair[1]} section"


def crops_to_settle(f: dict) -> str:
    found = f[VERDICTS]
    repeats = found["repeats"]
    groups: dict[tuple, list] = {}
    for entry in found["verdicts"]:
        groups.setdefault((tuple(entry["sections"]), entry["class"]), []).append(entry)
    items = [
        cite(
            "A case is settled when one decided answer (a real difference with one section "
            f"higher, or no difference that matters) is given in at least {SETTLED_AT}% of the "
            f'{repeats} repeats, as on the readout; "cannot tell" settles nothing. The numbers of '
            "crops tried are " + ", ".join(str(n) for n in _tried(found)) + f" ({choose.WORDS})",
            VERDICTS,
            "verdicts[].crops, verdicts[].over_repeats.shares",
        )
    ]
    for key in _tolerances(found):
        settled = []
        for (pair, cls), entries in groups.items():
            rows = sorted(entries, key=lambda v: tuple(v["crops"]))
            got = readout.settling(
                [(v["crops"], v["over_repeats"]["shares"][key]) for v in rows], repeats
            )
            if got is not None:
                crops, words, count = got
                words = words.replace("lot A", f"the {pair[0]} section").replace(
                    "lot B", f"the {pair[1]} section"
                )
                settled.append(
                    f"{_pair(pair)}, {CRACK_WORDS[cls]}, at {_crops_said(crops, pair)} "
                    f"({words}, in {_percent(count / repeats)} of the repeats)"
                )
        items.append(
            cite(
                f"At {tables._tolerance_name(key)}, {len(settled)} of {len(groups)} cases were "
                f"settled within {_tried(found)[-1]} crops: "
                + ("; ".join(settled) if settled else "none")
                + f" ({choose.WORDS})",
                VERDICTS,
                "verdicts[].over_repeats.shares",
            )
        )
    return _bullets(items)


def cost_of_acting(f: dict) -> str:
    found = f[VERDICTS]
    costs = found["costs"]
    entries = _own(found)
    items = [
        cite(
            "The example costs are assumptions, not measurements: a wrong accept costs "
            f"{costs['wrong_accept']:g}, a wrong reject {costs['wrong_reject']:g} and one more "
            f"day of imaging {costs['more_imaging']:g}, in units of one more day of imaging "
            f'(the file says: "{costs["assumption"]}")',
            VERDICTS,
            "costs",
        )
    ]
    with_cost = [e for e in entries if e["first_repeat"].get("cost_table")]
    for key in _tolerances(found):
        worth = [e for e in with_cost if e["first_repeat"]["cost_table"][key]["worth_considering"]]
        named = "; ".join(_case(e) for e in worth) or "none"
        items.append(
            cite(
                f"At {tables._tolerance_name(key)}, from the first draw, more imaging was worth "
                f"considering in {len(worth)} of the {len(with_cost)} cases that had a range "
                f"({named}); the other {len(entries) - len(with_cost)} cases had no range and "
                f"no cost was computed ({choose.WORDS}, with example costs)",
                VERDICTS,
                "verdicts[].first_repeat.cost_table",
            )
        )
    return _bullets(items)


def other_correction(f: dict) -> str:
    found, beside = f[VERDICTS], f[VERDICTS_K1]
    key = TOLERANCE_KEY
    here = {(tuple(e["sections"]), e["class"]): e for e in _own(found)}
    there = {(tuple(e["sections"]), e["class"]): e for e in _own(beside)}
    differ = [k for k in here if _answer(here[k], key) != _answer(there[k], key)]
    said = front.verdict.CANNOT_TELL
    cannot = [e["over_repeats"]["shares"][key][said] for e in there.values()]
    items = [
        cite(
            f"The file made with k {beside['k']:g} (shown beside, never scoring) gave, at "
            f"{tables._tolerance_name(key)}, the same first-draw answer as the file made with "
            f"k {found['k']:g} in {len(here) - len(differ)} of {len(here)} cases"
            + (
                "; the cases that differ are " + "; ".join(_case(here[k]) for k in differ)
                if differ
                else ""
            )
            + f'; the share of its repeats giving "{said}" ran from '
            f"{_percent(min(cannot))} to {_percent(max(cannot))} ({choose.WORDS})",
            [VERDICTS, VERDICTS_K1],
            "verdicts[].first_repeat.answers, verdicts[].over_repeats.shares",
        )
    ]
    if beside["prediction_3"].get("scored") is False:
        items.append(
            cite(
                "Prediction 3 is not scored from the k "
                f"{beside['k']:g} file, which is not the scored form",
                VERDICTS_K1,
                "prediction_3.scored",
            )
        )
    scored = f[PREDICTION_1]["scored"]
    low, high = (
        scored["pass_marks"]["corrected_at_least"],
        scored["pass_marks"]["corrected_at_most"],
    )
    for variant in f[PREDICTION_1]["beside"]["variants"]:
        if variant.get("scoring_settings") or variant["label"] != f"k {beside['k']:g}":
            continue
        pooled = [s["pooled"]["corrected"] for s in variant["shares"]]
        at = ", ".join(format(s["share"], "g") for s in variant["shares"])
        inside = sum(
            1
            for c in pooled
            if Decimal(str(low))
            <= Decimal(c["holds"]) / Decimal(c["repeats"])
            <= Decimal(str(high))
        )
        items.append(
            cite(
                f"For Prediction 1, with k {beside['k']:g} (beside, not scoring), the corrected "
                f"range held the true total in {', '.join(_held(c) for c in pooled)} of the "
                f"pooled repeats at the shares {at}, inside the pass mark of {_percent(low, 0)} "
                f"to {_percent(high, 0)} at {inside} of {len(pooled)}",
                PREDICTION_1,
                "beside.variants",
            )
        )
    return _bullets(items)


# ---------------------------------------------------------------- Part B


def prediction_4(f: dict) -> str:
    result = f[CELL_SCORE]
    score = result["score"]
    found = cellmodel.summary(result)["ways"]
    items = [
        cite(
            f"Prediction 4 was {score['verdict']}: it holds for a cell when some resistance "
            "lands without a hold and none lands with one, and it needed "
            f"{score['needed']} of {score['cells']} cells under each way of charging; it held "
            "for "
            + " and ".join(f"{w['holds']} of {w['cells']} under {way}" for way, w in found.items()),
            CELL_SCORE,
            "score, rows",
        )
    ]
    for way, w in found.items():
        items.append(
            cite(
                f"Under {way}, some resistance lands without a hold in {w['lands_without']} of "
                f"{w['cells']} cells and some lands with a hold in {w['lands_with']} of "
                f"{w['cells']}, so the prediction holds in {w['holds']} of {w['cells']} cells",
                CELL_SCORE,
                "rows",
            )
        )
    if score.get("sentence"):
        items.append(
            cite(f'The rule\'s own sentence: "{score["sentence"]}"', CELL_SCORE, "score.sentence")
        )
    return _bullets(items)


def cell_said_whatever(f: dict) -> str:
    result = f[CELL_SCORE]
    found = cellmodel.summary(result)["ways"]
    landings = sum(
        w["landings"][h] for w in found.values() for h in (cellmodel.NO_HOLD, cellmodel.HOLD)
    )
    empty = sum(
        w["empty_at_c3"][h] for w in found.values() for h in (cellmodel.NO_HOLD, cellmodel.HOLD)
    )
    ends = [
        v
        for w in found.values()
        for pair in w["lowest_highest"].values()
        if pair is not None
        for v in pair
    ]
    low, high = (cellmodel.FAST_BAND[0], cellmodel.FAST_BAND[1])
    times = [r / MAKER_IMPEDANCE_OHM for r in PLAN_RESISTANCES]
    return _bullets(
        [
            cite(
                f"The band for the discharge at C/3 runs from {low:g}% to {high:g}% of the same "
                "cell with no added resistance, so it reaches down to nothing, and a cell that "
                f"delivers nothing at C/3 lands: {empty} of the {landings} resistances that "
                "landed, over both ways of charging and both holds, delivered nothing at C/3",
                CELL_SCORE,
                "rows",
            ),
            cite(
                f"A resistance between {PLAN_RESISTANCES[0]:g} and {PLAN_RESISTANCES[1]:g} ohm is "
                f"{times[0]:.0f} to {times[1]:.0f} times the {MAKER_IMPEDANCE_OHM * 1000:.0f} "
                "milliohm that the maker gives as an upper limit of the impedance at 1 kHz (as the "
                "paper quotes it, not checked against the paper), a "
                "different measure from a steady resistance; the resistances that landed in this "
                f"run ran from {_rounded(min(ends), 3)} to {_rounded(max(ends), 3)} ohm, which is "
                f"{min(ends) / MAKER_IMPEDANCE_OHM:.0f} to {max(ends) / MAKER_IMPEDANCE_OHM:.0f} "
                "times it",
                CELL_SCORE,
                "rows; the plan, section 6, point 7",
            ),
        ]
    )


def exposed_surface(f: dict) -> str:
    found = f[SURFACE]
    return _bullets(
        [
            cite(
                "The crack lengths already recorded are turned into the surface that the faces "
                f"of the cracks expose, with {found['faces']} faces for each crack and a factor of "
                f"{_rounded(found['factor'], 3)}, from the length measurement named "
                f"{found['length']}",
                SURFACE,
                "length, faces, factor",
            ),
            cite(f"The assumption: {found['assumption'].rstrip('.')}", SURFACE, "assumption"),
            cite(
                f"Not computed: {_lower(found['not_computed'].rstrip('.'))}",
                SURFACE,
                "not_computed",
            ),
        ]
    )


# ---------------------------------------------------------------- the blocks

_FRONT = tuple(front.FILE_NAMES.values())
_BUDGETS = tuple(_budget_name(s) for s in SECTIONS)
_BESIDE = tuple(_budget_name(s, ALTERNATIVE_LENGTH) for s in SECTIONS)

BLOCKS = {
    "answer": (_FRONT, answer),
    "prediction 2": ((COARSEN,), prediction_2),
    "limits for imaging": ((LIMITS,), imaging_limits),
    "crack types": ((TRANSITIONS,), crack_types),
    "look-alikes": ((LOOK_ALIKES,), look_alike_counts),
    "real and drawn cracks": ((DETECT,), real_and_drawn),
    "second image": ((SECOND,), second_image),
    "accept or return": ((BASELINE, SECOND), accept_or_return),
    "largest lines": (_BUDGETS, largest_lines),
    "blocks behind each spread": (_BUDGETS, blocks_behind),
    "label edges, area": (_BUDGETS, label_edges_area),
    "label edges, length": (_BUDGETS + _BESIDE, label_edges_length),
    "length of 2026-12-20, beside": (_BUDGETS + _BESIDE, length_beside),
    "label edges moved, verdicts": ((SHIFTED_FILE,), shifted),
    "not measured": ((_budget_name("initial"),), not_measured),
    "prediction 1": ((PREDICTION_1,), prediction_1),
    "prediction 3": ((VERDICTS,), prediction_3),
    "corrected totals": ((VERDICTS,), corrected_totals),
    "verdicts between sections": ((VERDICTS,), between_sections),
    "crops that would settle it": ((VERDICTS,), crops_to_settle),
    "cost of acting now": ((VERDICTS,), cost_of_acting),
    "the other correction, beside": ((VERDICTS, VERDICTS_K1, PREDICTION_1), other_correction),
    "prediction 4": ((CELL_SCORE,), prediction_4),
    "prediction 4, said whatever the score": ((CELL_SCORE,), cell_said_whatever),
    "exposed surface": ((SURFACE,), exposed_surface),
}
"""Each block of the report: the files it reads, and the function that writes it from them."""
BLOCK_NAMES = tuple(BLOCKS)


def block(name: str, folder: Path | None = None) -> tuple[str, bool]:
    """The text of one block, and whether it is a refusal."""
    names, make = BLOCKS[name]
    absent, found = [], {}
    for file in names:
        try:
            found[file] = read_result(file, folder)
        except Absent:
            absent.append(file)
        except Refused as why:
            return str(why), True
    if absent:
        return "; ".join(not_yet_read(n) for n in absent) + ".", False
    return make(found), False


def blocks(folder: Path | None = None, only=None) -> tuple[dict[str, str], list[str]]:
    """The blocks by name, and the names of those refused."""
    made, bad = {}, []
    for name in BLOCK_NAMES:
        if only is not None and name not in only:
            continue
        made[name], was_refused = block(name, folder)
        if was_refused:
            bad.append(name)
    return made, bad


def marked(made: dict[str, str]) -> str:
    return (
        "\n\n".join(f"<!-- text: {n} -->\n{t}\n<!-- end text -->" for n, t in made.items()) + "\n"
    )


# ---------------------------------------------------------------- the tables of the report


def _result_table(name: str):
    def make(folder: Path | None) -> str:
        return coarse_reading.result_tables(folder)[name]

    return make


def _budget_table(section: str):
    def make(folder: Path | None) -> str:
        from errorbudget import budget

        where = Path(paths.RESULTS if folder is None else folder)
        name = _budget_name(section)
        record = json.loads((where / name).read_text(encoding="utf-8"))
        return budget.recorded_table(record, section, budget.DEFAULT_LENGTH, name)

    return make


def _read(name: str, folder: Path | None) -> dict:
    """The `result` of one recorded file for a table: a file that is not there is a
    `FileNotFoundError`, one that is refused is a `ValueError` with the reason."""
    try:
        return read_result(name, folder)
    except Absent:
        raise FileNotFoundError(f"no results file {name}") from None
    except Refused as why:
        raise ValueError(str(why)) from None


def _verdict_table(name: str, file: str = VERDICTS):
    def make(folder: Path | None) -> str:
        return tables.named_tables(_read(file, folder))[name]

    return make


def _prediction_1_table(name: str):
    def make(folder: Path | None) -> str:
        return prediction1.tables(_read(PREDICTION_1, folder))[name]

    return make


def _cell_table(name: str):
    def make(folder: Path | None) -> str:
        where = Path(paths.RESULTS if folder is None else folder)
        record = json.loads((where / CELL_SCORE).read_text(encoding="utf-8"))
        return tables.cell_tables(cellmodel.read_score_file(record, CELL_SCORE))[name]

    return make


def _surface_table(folder: Path | None) -> str:
    return surface.table(_read(SURFACE, folder))


def _four_predictions(folder: Path | None) -> str:
    return front.predictions_table(front.read_files(folder))


TABLES = {
    "limits in pixels across the crack": _result_table("limits in pixels across the crack"),
    **{f"budget, {s}": _budget_table(s) for s in SECTIONS},
    **{n: _prediction_1_table(n) for n in prediction1.TABLE_NAMES[:2]},
    **{n: _verdict_table(n) for n in tables.TABLE_NAMES},
    "verdicts between sections, from the first draw, k 1": _verdict_table(
        "verdicts between sections, from the first draw, k 1", VERDICTS_K1
    ),
    **{n: _cell_table(n) for n in tables.CELL_TABLE_NAMES},
    "crack surface": _surface_table,
    "four predictions": _four_predictions,
}
"""Each table of the report, by the name it is marked with, and the function that writes it, which
is what the table command of its page runs (`result-tables`, `budget-tables`, `prediction-1-tables`,
`label-tables`, `cell-tables`, `surface`, and the front page's `front-page-text`)."""
