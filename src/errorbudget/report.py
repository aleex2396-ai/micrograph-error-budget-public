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
)
from errorbudget.coarse_reading import _rounded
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
    if signed and not text.startswith("-"):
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
                f"The second image, {made['statement']}, was {made['headline']}",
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
                f"{_count_by_name(others)}",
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
                f"in {_spread(over)} of the repeats across all {len(rows)} rows",
                SHIFTED_FILE,
                "result.verdicts",
            )
        )
    summary = cite(
        f"At {_percent(choose.TOLERANCES[1] - 1, 0)}, the most common answer over the repeats is "
        f"the zero-shift row's answer in {agree} of {total} rows (each class, as published, "
        "re-drawn, and every shift)",
        SHIFTED_FILE,
        "result.verdicts",
    )
    return _bullets([summary, *items])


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


TABLES = {
    "limits in pixels across the crack": _result_table("limits in pixels across the crack"),
    **{f"budget, {s}": _budget_table(s) for s in SECTIONS},
}
"""Each table of the report, by the name it is marked with, and the function that writes it, which
is what the table command of its page runs (`result-tables`, `budget-tables`)."""
