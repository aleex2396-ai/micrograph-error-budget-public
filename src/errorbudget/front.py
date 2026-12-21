"""The blocks of the front page (`README.md`) and its one figure, made from the recorded files.

`errorbudget front-page-text` reads four results files and, if it is there, a fifth (the timing of
a fresh clone), and prints the blocks, each between a comment with its name and one that ends it,
so that no figure of the front page is typed by hand:

- `answer`: the method in a few plain sentences, what the project found for the question, for the
  pair and the two classes of the readout, how many crops would be enough (the readout's own
  line), the pixel-size limit of the imaging request, and how many of the four predictions were
  met;
- `cell table`: the capacities of the fresh, the cycled and the stored cell as the dataset's paper
  reports them, with the terms of the table and its source. These are the only figures that are
  not read from a results file: they are typed once, in `PAPER_CELLS`, each with its place in the
  paper;
- `figure caption`: what the figure shows, with its figures;
- `four predictions`: one row for each prediction;
- `times note`, `time first level`, `time second level` and `time third level`: the times of the
  "How to run" section, printed from `fresh-clone.json` (`errorbudget fresh-clone-timing`) with
  the machine and the date they were measured on, and "not yet timed" where that file is not
  there. It is the one results file the page does not need: a page without it is still whole.

`errorbudget front-page-figure --out <file>` draws the figure as SVG. Both are pure functions of
the files read (`read_files`): the same files and the same locked packages give the same bytes
(a fixed hash salt, no date, no program name in the file).

The pair and the two classes are the readout's: the initial section against the cycled one, open
and hairline cracks, at a tolerance of 20%. They were fixed before the verdicts were read for the
readout; the stored section is never used here except through the score of Prediction 3.
Files read: `coarsen-read.json`, `prediction-1.json`, `cell-score.json`, the `k` 0 file of
`section-verdicts` and, for the pixel-size limit, `conditions-read.json`. Nothing is written into
the results folder and no model, image or simulation is run.
"""

import io
import json
import math
import textwrap
from datetime import datetime
from pathlib import Path

from errorbudget import (
    choose,
    coarse_reading,
    fresh_clone,
    limits,
    paths,
    prediction1,
    readout,
    verdict,
)
from errorbudget.coarse_reading import _rounded, _table
from errorbudget.record import output_hash

PAIR = ("initial", "cycled")
"""Lot A and lot B: the readout's two sections of the published dataset."""
CASES = (("open", "open cracks"), ("hairline", "hairline cracks"))
"""The readout's two cases: the crack class and its name, in the order of the figure."""
TOLERANCE = 1.2
"""The tolerance the answer is given at: a difference under 20% either way does not matter."""
KEY = format(TOLERANCE, "g")
FILE_NAMES = {
    "coarsen": "coarsen-read.json",
    "prediction 1": "prediction-1.json",
    "verdicts": "section-verdicts-k0-log-t-initial-cycled-stored.json",
    "cell score": "cell-score.json",
}
CONDITIONS_FILE = limits.CONDITIONS_FILE
"""The reading of the image conditions, read only for the pixel-size limit of the imaging request
(with `coarsen-read.json`, as `errorbudget limits` reads them). Not among `FILE_NAMES`: the report's
answer names those four and no other."""
STEPS = {
    "coarsen": "coarsen-read-all",
    "prediction 1": "p1-score",
    "verdicts": "p3-verdicts-k0",
    "cell score": "p4-cell-score",
}
"""The recorded step of each score (`docs/analysis-plan.md`, "Notes after the tag")."""
TIME_BLOCKS = ("times note", "time first level", "time second level", "time third level")
BLOCK_NAMES = ("answer", "figure caption", "cell table", "four predictions", *TIME_BLOCKS)
TIMING_FILE = f"{fresh_clone.NAME}.json"
NOT_YET = "not yet timed"
FIGURE_NAME = "front-page.svg"
FIGURE_SALT = "errorbudget-front-page"

PAPER = "Tegetmeyer-Kleine and others, arXiv 2608.27162 version 2"
SUPPLEMENT = "supplement, section 'Cell, ageing, and post-mortem sample preparation'"
DISCUSSION = "main text, '2 Discussion'"
PAPER_CELLS = {
    "fresh": {
        "name": "Fresh (two cells)",
        "C/15": {"ah": ("3.59", "3.68"), "share": None, "place": SUPPLEMENT},
        "C/3": {"ah": ("3.51", "3.53"), "share": None, "place": SUPPLEMENT},
    },
    "cycled": {
        "name": "Cycled",
        "C/15": {"ah": ("3.12",), "share": "86", "place": SUPPLEMENT},
        "C/3": {"ah": ("3.04",), "share": "86", "place": SUPPLEMENT},
    },
    "stored": {
        "name": "Stored",
        "C/15": {"ah": ("2.68",), "share": "74", "place": SUPPLEMENT},
        "C/3": {"ah": ("0.15",), "share": "4", "place": SUPPLEMENT},
    },
}
"""The paper's capacities of the three cells at the slow and the moderate rate, in amp-hours, and,
for the cycled and the stored cell, as a share (in percent) of the mean of the fresh cells at the
same rate. Typed once, here, from the paper itself (`PAPER`, read on 21 December 2026 in its
web edition, which has no page numbers): the supplement gives every figure; the main text
repeats the shares (`DISCUSSION`: 74% and 86% at C/15; 4% against 86% at C/3)."""


def _cell_text(entry: dict) -> str:
    text = ", ".join(entry["ah"])
    return text if entry["share"] is None else f"{text} ({entry['share']}%)"


def cell_table() -> str:
    """The table of the three cells, printed from `PAPER_CELLS` and from nothing else."""
    rows = [[c["name"], _cell_text(c["C/15"]), _cell_text(c["C/3"])] for c in PAPER_CELLS.values()]
    return _table(["Cell", "C/15, Ah (% of fresh)", "C/3, Ah (% of fresh)"], rows)


def cell_caption() -> str:
    """The terms of the cell table and its source, said once, under the table."""
    return (
        "C/15 and C/3 are a full discharge in 15 hours and in 3. Fresh is the same "
        f"condition as the {PAIR[0]} section; stored is the paper's calendar-aged cell. One "
        "cycled cell and one stored cell: a caution, not a law. Capacity in amp-hours, from the "
        f"dataset's paper: {PAPER}; {SUPPLEMENT}."
    )


# ---------------------------------------------------------------- the files


def _finished(record: dict, name: str) -> dict:
    result = record.get("result")
    if record.get("exit_code") != 0 or not isinstance(result, dict):
        raise ValueError(f"{name} records a run that did not finish: it is not a result")
    if record.get("output_sha256") != output_hash(result):
        raise ValueError(f"{name}: its recorded hash does not match its result")
    return result


def read_timing(folder=None) -> dict | None:
    """The `result` of `fresh-clone.json`, or None where the file is not there; refused, like
    the others, if it records a run that did not finish (a step that failed, or one cut short) or
    was changed after it was written."""
    path = Path(paths.RESULTS if folder is None else folder) / TIMING_FILE
    if not path.is_file():
        return None
    return _finished(json.loads(path.read_text(encoding="utf-8")), TIMING_FILE)


def read_files(folder=None) -> dict:
    """The `result` of each of the four files (`FILE_NAMES`), by the keys of `FILE_NAMES`, under
    "conditions" that of `conditions-read.json` (read for the pixel-size limit; the answer refuses
    to be made without it, but the prediction table does not need it) and under "timing" that of
    the timing file, None where either is not there.

    The files of Prediction 1 and of Prediction 4 are read as their own commands read them; each
    of the five is refused if it records a run that did not finish or was changed after it was
    written. Reads and writes nothing else."""
    where = Path(paths.RESULTS if folder is None else folder)
    found = {}
    for key, name in FILE_NAMES.items():
        path = where / name
        if not path.is_file():
            raise FileNotFoundError(f"no results file {name} in {where}")
        found[key] = _finished(json.loads(path.read_text(encoding="utf-8")), name)
    path = where / CONDITIONS_FILE
    found["conditions"] = (
        _finished(json.loads(path.read_text(encoding="utf-8")), CONDITIONS_FILE)
        if path.is_file()
        else None
    )
    found["timing"] = read_timing(where)
    return found


# ---------------------------------------------------------------- the two cases


def case_entries(result: dict) -> list[dict]:
    """The verdict entry of each case at the sections' own numbers of crops (the first level
    of crops), in the order of `CASES`; the pair `PAIR` only."""
    entries = []
    for cls, _ in CASES:
        found = [
            v
            for v in result["verdicts"]
            if v["sections"] == list(PAIR) and v["class"] == cls and v["level"] == "scored"
        ]
        if len(found) != 1:
            raise ValueError(
                f"expected one scored verdict for {'/'.join(PAIR)}, {cls}: {len(found)}"
            )
        entries.append(found[0])
    return entries


def _range(first: dict) -> tuple[float | None, float | None]:
    if first["no_range"] is not None or first["lower"] is None:
        return None, None
    upper = math.inf if first["upper"] == choose.UNBOUNDED else float(first["upper"])
    return float(first["lower"]), upper


def case_answer(entry: dict) -> verdict.Verdict:
    """The answer at the tolerance, worked from the range the file holds (`verdict.verdict`); it
    must be the answer the file records."""
    lower, upper = _range(entry["first_repeat"])
    said = verdict.verdict(lower, upper, TOLERANCE)
    recorded = entry["first_repeat"]["answers"][KEY]["answer"]
    if recorded != said.answer:
        raise ValueError(
            f"the answer the file records, {recorded!r}, is not the answer, {said.answer!r}, "
            "that its range gives"
        )
    return said


def _percent(share: float) -> str:
    return _rounded(share * 100, 1) + "%"


def _name(cls: str) -> str:
    return dict(CASES)[cls]


def _tolerance_percent() -> str:
    return _rounded((TOLERANCE - 1) * 100, 0) + "%"


# ---------------------------------------------------------------- the answer


def predictions(files: dict) -> list[dict]:
    """One row for each prediction, in order, made from the four score files: what was
    predicted, the pass mark, whether it was met, the one figure that says why, and the file and
    the recorded step. The pass marks are read from the code that scores (not typed here) except
    those of Prediction 4's landing bands, which are written from `cell.SLOW_BAND`."""
    p2 = files["coarsen"]["score"]
    p1 = files["prediction 1"]["scored"]
    p3 = files["verdicts"]["prediction_3"]
    p4 = files["cell score"]["score"]
    types = len(p2[p2["scored_by"]]["types"])
    steps = _step_words(files["coarsen"])
    rows = [
        {
            "number": 1,
            "predicted": (
                "On drawn cracks (cracks drawn into the images, so the true total is known), the "
                "corrected 95% range is honest and the uncorrected one is not"
            ),
            "mark": _p1_mark(p1["pass_marks"]),
            "met": bool(p1["met"]),
            "why": _p1_why(p1),
            "file": FILE_NAMES["prediction 1"],
            "step": STEPS["prediction 1"],
        },
        {
            "number": 2,
            "predicted": (
                "As pixels get coarser, crack length stays usable after crack area has failed"
            ),
            "mark": (
                f"length's limit at least {coarse_reading.STEPS_APART} steps of the pixel "
                f"grid (the pixel sizes tried, each {steps} the one before) beyond area's, "
                f"for at least {coarse_reading.TYPES_NEEDED} of {types} crack types"
            ),
            "met": bool(p2["prediction_met"]),
            "why": f"{p2['types_passing']} of {types} crack types passed",
            "file": FILE_NAMES["coarsen"],
            "step": STEPS["coarsen"],
        },
        {
            "number": 3,
            "predicted": "Choosing crops where the model sees cracks beats choosing at random",
            "mark": (
                f"a narrower range for open cracks in at least {p3['needed']} of "
                f"{len(p3['per_section'])} sections"
            ),
            "met": bool(p3["met"]),
            "why": f"{len(p3['sections_narrower'])} of {len(p3['per_section'])} sections narrower",
            "file": FILE_NAMES["verdicts"],
            "step": STEPS["verdicts"],
        },
        {
            "number": 4,
            "predicted": (
                "Whether one added resistance (one extra resistance in series with the whole "
                "simulated cell) explains the stored cell depends on how it was charged"
            ),
            "mark": (
                "without a voltage hold at the end of charging, some single added resistance lands "
                "near both measured capacities, and with a hold none does; met only if that holds "
                f"for at least {p4['needed']} of {p4['cells']} simulated "
                "cells (they differ in coating loading, an assumption: the paper gives none) "
                f"under each way of charging ({_ways(p4['counts'])})"
            ),
            "met": p4["verdict"] == "met",
            "why": " and ".join(
                f"{n} of {p4['cells']} cells under {way}" for way, n in p4["counts"].items()
            ),
            "file": FILE_NAMES["cell score"],
            "step": STEPS["cell score"],
        },
    ]
    return rows


def _step_words(reading: dict) -> str:
    """How much coarser each step of the pixel grid is than the one before, from the recorded
    reading: the grid starts at each section's sharp pixel size (`nm_per_px`) and goes through the
    sizes tried (`pixel_nm`); the ratios of neighbours, smallest to largest, as
    `docs/image-quality.md` gives them ("1.41 to 1.44 times")."""
    sizes = [float(p) for p in reading["pixel_nm"]]
    starts = [float(v["nm_per_px"]) for v in reading["sections"].values()]
    ratios = [b / a for a, b in zip(sizes, sizes[1:], strict=False)] + [
        sizes[0] / a for a in starts
    ]
    low, high = _rounded(min(ratios), 2), _rounded(max(ratios), 2)
    return f"{low} to {high} times coarser than" if low != high else f"{low} times coarser than"


WAYS = {
    "own-rate": "each discharge follows a charge at its own current",
    "fixed-c3": "both discharges follow a charge at C/3",
}
"""The two ways of charging of Prediction 4, as `docs/failed-cell.md` ("The command") says them."""


def _ways(counts: dict) -> str:
    return "; ".join(f"{way}: {WAYS.get(way, 'a way of charging')}" for way in counts)


def _p1_mark(marks: dict) -> str:
    low, high = marks["corrected_at_least"], marks["corrected_at_most"]
    return (
        f"corrected range holds the truth in {_rounded(low * 100, 0)}% to "
        f"{_rounded(high * 100, 0)}% of repeats, uncorrected below "
        f"{_rounded(marks['uncorrected_below'] * 100, 0)}%, at each of three rarities (the "
        "share of the image that the drawn cracks cover)"
    )


def _held(pooled: dict) -> str:
    """The share of repeats that held the truth, from the count, by the rounding the table command
    of Prediction 1 uses (the exact fraction, half away from zero)."""
    return prediction1.percent(pooled["holds"], pooled["repeats"])


def _p1_why(scored: dict) -> str:
    failing = [s for s in scored["shares"] if not s["passes"]]
    if failing:
        one = failing[0]
        half = one["failed"][0]
        pooled = one["pooled"][half]
        other = next(w for w in ("corrected", "uncorrected") if w != half)
        beside = one["pooled"][other]
        return (
            f"at the share {one['share']:g} the {half} range held the truth in "
            f"{_held(pooled)} of repeats ({pooled['holds']} of {pooled['repeats']}) and the "
            f"{other} range in {_held(beside)} ({beside['holds']} of {beside['repeats']})"
        )
    lowest = min(scored["shares"], key=lambda s: s["pooled"]["corrected"]["share_holding"])
    pooled = lowest["pooled"]["corrected"]
    return (
        f"every share passed; the lowest corrected share was {_held(pooled)} "
        f"at the share {lowest['share']:g}"
    )


def met_count(rows: list[dict]) -> int:
    return sum(r["met"] for r in rows)


def predictions_table(files: dict) -> str:
    rows = predictions(files)
    return _table(
        ["", "Predicted", "Pass mark", "Result", "The figure that says why", "File, recorded step"],
        [
            [
                f"Prediction {r['number']}",
                r["predicted"],
                r["mark"],
                "met" if r["met"] else "not met",
                r["why"],
                f"`results/{r['file']}`, `{r['step']}`",
            ]
            for r in rows
        ],
    )


def answer_text(files: dict) -> str:
    """The answer in three sentences: the pair and the two classes at the tolerance, what the
    images could and could not tell, and the count of predictions met."""
    entries = case_entries(files["verdicts"])
    parts = []
    same = []
    for entry in entries:
        said = case_answer(entry)
        first = entry["first_repeat"]
        word = said.answer + (f", section {said.higher} higher" if said.higher else "")
        why = ""
        if first["no_range"] is not None:
            why = " (no range: " + str(first["no_range"]).split(":")[0] + ")"
        parts.append(f"{_name(entry['class'])}, {word}{why}")
        same.append(_percent(entry["over_repeats"]["shares"][KEY][said.answer]))
    crops = entries[0]["crops"]
    rows = predictions(files)
    met = met_count(rows)
    return (
        f"Two sections of one published dataset, the {PAIR[0]} and the {PAIR[1]}, with {crops[0]} "
        f"and {crops[1]} labelled crops and a tolerance of {_tolerance_percent()}: "
        f"{parts[0]}; {parts[1]}. "
        f"Each answer is from the first of the {entries[0]['over_repeats']['repeats']} repeated "
        f"draws, as the plan fixes it; {same[0]} and {same[1]} of the draws give the same answer "
        f"({choose.WORDS}). "
        f"All {len(rows)} predictions were scored once and {met} were met; a prediction not met "
        "is a result."
    )


PLAN_PAGE = "docs/analysis-plan.md"
REQUEST_PAGE = "docs/imaging-request.md"


def _higher(said: verdict.Verdict) -> str:
    return "" if said.higher is None else f", {PAIR[0 if said.higher == 'A' else 1]} higher"


def _settle_words(files: dict, cls: str) -> str:
    """How many crops would be enough for one case: the readout's own call (`readout.settled`),
    written for this page, with "no number tried" up to the largest number tried where none does."""
    got, most = readout.settled(files["verdicts"], cls)
    name = _name(cls)
    if got is None:
        return f"for {name}, no number tried, up to {most}"
    same, other = got[0]
    each = f"{same} crops of each section" if same == other else f"{same} and {other} crops"
    return f"for {name}, {each}"


def pixel_limit(files: dict) -> dict:
    """The pixel-size entry of the imaging request's limits (`limits.asked`), made from the
    conditions reading and the scored reading at coarser pixels by the rule of
    `docs/image-quality.md`, the same call that makes the request's table."""
    if files.get("conditions") is None:
        raise FileNotFoundError(f"no results file {CONDITIONS_FILE}")
    found = {"conditions": files["conditions"], "pixel": files["coarsen"]}
    limits.check_readings(found)
    return limits.asked(found)[limits.PIXEL]


def band_percent() -> str:
    """The band the imaging request allows around the reading of the sharp image, as a percentage
    (`coarse_reading.BAND`, 0.75 to 1.25 times)."""
    low, high = coarse_reading.BAND
    return _rounded((high - 1) * 100, 0) + "%" if (high - 1) == (1 - low) else f"{low} to {high}"


def pixel_limit_text(entry: dict, sharp: str) -> str:
    """The pixel-size limit of the imaging request in words, with the size it is found at, the band
    the readings must stay in, the pixel size of the sharp images (`sharp`, from
    `limits.sharp_nm`) and that the coarser pixels are simulated. The status and the strengths
    are those `limits.words` writes into the request's table ("below 32", "90", "at least 180",
    "n/a")."""
    mine = limits.Limit(**entry["asked"])
    strengths = entry["strengths"]
    request = f"the [imaging request]({REQUEST_PAGE})"
    band = band_percent()
    if mine.status == limits.BELOW:
        return (
            f"Pixels: at {strengths[0]:g} nm, the finest coarser size tried, some readings had "
            f"left the {band} band that {request} allows around the readings of the sharp images "
            f"({sharp} nm); coarser pixels are simulated."
        )
    if mine.status == limits.AT:
        return (
            f"Pixels: readings stayed in the {band} band that {request} allows up to "
            f"{strengths[mine.index]:g} nm, and some left it at {strengths[mine.index + 1]:g} nm "
            f"(the sharp images have {sharp} nm); coarser pixels are simulated."
        )
    if mine.status == limits.AT_LEAST:
        return (
            f"Pixels: no reading left the {band} band that {request} allows up to "
            f"{strengths[mine.index]:g} nm, the coarsest size tried (the sharp images have "
            f"{sharp} nm); coarser pixels are simulated."
        )
    return f"Pixels: {request} sets no pixel-size limit (simulated)."


CASE_WORDS = {"open": "large", "hairline": "narrow"}
"""What each class is, in the words of `docs/readout.md` ("open cracks (the large cracks) and
hairline cracks (a narrow class ...)")."""


def answer_block(files: dict) -> str:
    """The answer, in four short paragraphs: the method; the case and its answer for the pair and
    the two classes at the tolerance, at each section's own number of crops (the first of the
    repeats, as the plan fixes it); how many crops would be enough for each case and the
    pixel-size limit of the imaging request; and how many of the four predictions were met. Every
    figure is read from the recorded files by the functions of this module, of `readout` and of
    `limits`; none is typed."""
    result = files["verdicts"]
    entries = case_entries(result)
    parts = []
    for entry in entries:
        said = case_answer(entry)
        why = ""
        if entry["first_repeat"]["no_range"] is not None:
            why = f" ({readout.no_range_words(entry, result)}, so no range)"
        what = CASE_WORDS.get(entry["class"])
        parts.append(
            f"{_name(entry['class'])}{'' if what is None else f' ({what})'}, "
            f"{said.answer}{_higher(said)}{why}"
        )
    crops = entries[0]["crops"]
    share = readout.NEEDED[0] / readout.NEEDED[1]
    repeats = entries[0]["over_repeats"]["repeats"]
    rows = predictions(files)
    found = {"conditions": files["conditions"], "pixel": files["coarsen"]}
    entry_ = pixel_limit(files)
    sentences = [
        choose.METHOD,
        f"Is the {PAIR[1]} or the {PAIR[0]} section's crack area per unit area over {KEY} times "
        f"the other's? With {crops[0]} and {crops[1]} crops: "
        f"{parts[0]}; {parts[1]}.",
        f"Enough (one clear answer in at least {_rounded(share * 100, 0)}% of {repeats} repeated "
        "picks): "
        f"{'; '.join(_settle_words(files, cls) for cls, _ in CASES)}. "
        + pixel_limit_text(entry_, limits.sharp_nm(found)),
        f"{met_count(rows)} of {len(rows)} predictions were met. "
        f"Every corrected number is {choose.WORDS}.",
    ]
    return "\n\n".join(sentences)


def figure_caption(files: dict) -> str:
    entries = case_entries(files["verdicts"])
    shares = []
    for entry in entries:
        got = entry["over_repeats"]["shares"][KEY]
        shares.append(
            f"{_name(entry['class'])}: "
            + ", ".join(
                f"{_percent(got[a])} {a}"
                for a in (verdict.REAL, verdict.NO_MATTER, verdict.CANNOT_TELL)
            )
        )
    bands = ", ".join(_rounded((t - 1) * 100, 0) + "%" for t in files["verdicts"]["tolerances"])
    return (
        f"Left: from the first of the {entries[0]['over_repeats']['repeats']} draws, as "
        f"[the plan]({PLAN_PAGE}) fixed in advance, the ratio "
        f"of the {PAIR[1]} section's crack total to the {PAIR[0]} section's, "
        f"per unit of area, with its 95% range, against the bands of the tolerances ({bands}); "
        "a case with no range from the first draw is named and not plotted. Right: how many of the "
        f"{entries[0]['over_repeats']['repeats']} repeated draws give each answer at "
        f"{_tolerance_percent()} (over {KEY} times either way; a real difference counts either "
        f"section being higher, the two sides together): {'; '.join(shares)}. "
        f"Every corrected number is {choose.WORDS}."
    )


# ---------------------------------------------------------------- the times


MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


def _date(timing: dict) -> str:
    when = datetime.fromisoformat(timing["steps"][0]["start"])
    return f"{when.day} {MONTHS[when.month - 1]} {when.year}"


def _seconds(value: float) -> str:
    return f"{value:.1f} s" if value < 10 else f"{value:.0f} s"


def _machine(timing: dict) -> str:
    one = timing["machine"]
    memory = one["memory_bytes"]
    cards = one["graphics_cards"]
    return (
        f"{one['processor']}, "
        f"{'memory not read' if memory is None else f'{round(memory / 2**30)} GB of memory'}, "
        + ("graphics card: " + "; ".join(cards) if cards else "no graphics card found")
    )


def _step(timing: dict, name: str) -> dict | None:
    return next((one for one in timing["steps"] if one["name"] == name), None)


def _ended(one: dict) -> str:
    return f"exit code {one['exit_code']}"


def time_blocks(timing: dict | None) -> dict[str, str]:
    """The four blocks of the times (`TIME_BLOCKS`), from the timing file's result; each says
    "not yet timed" where there is no file, and the second level too where the file is of a run
    without the flag for it."""
    if timing is None:
        return {
            "times note": (
                "The times are measured on a fresh clone in an empty folder, by a closing run "
                f'that has not been made: every time reads "{NOT_YET}".'
            ),
            "time first level": f"**Time:** {NOT_YET}.",
            "time second level": f"**Time:** {NOT_YET}.",
            "time third level": f"**Time:** {NOT_YET} for any step.",
        }
    commit = (timing["commit"] or "")[:12]
    note = (
        f"The times are of one fresh clone in an empty folder, made by `errorbudget "
        f"fresh-clone-timing` on {_date(timing)} at commit `{commit}`, on {_machine(timing)}; "
        "no step uses the graphics card. Another machine will differ, and a download time "
        "depends on the connection. `uv sync` used the packages already in uv's cache on this "
        f"machine; a first install downloads them. They are in `results/{TIMING_FILE}`."
    )
    clone, sync, check, demo = (_step(timing, n) for n in fresh_clone.LEVEL_ONE)
    counts = check["counts"]
    first = (
        f"**Time:** `git clone` {_seconds(clone['seconds'])}; `uv sync` "
        f"{_seconds(sync['seconds'])}; the one check {_seconds(check['seconds'])} "
        f"({counts['passed']} tests passed, {counts['skipped']} skipped, {_ended(check)}); "
        f"`demo` {_seconds(demo['seconds'])} ({_ended(demo)}; its output is what this page says "
        "it prints)."
    )
    fetch, data, shown = (_step(timing, n) for n in fresh_clone.LEVEL_TWO)
    if timing["level_2"] and fetch and data and shown:
        second = (
            f"**Time:** `fetch` {_seconds(fetch['seconds'])} (this depends on the connection); "
            f"`check` {_seconds(data['seconds'])} ({_ended(data)}); `demo --data` "
            f"{_seconds(shown['seconds'])} ({_ended(shown)})."
        )
    else:
        second = f"**Time:** {NOT_YET}."
    third = (
        "**Time:** not timed: `errorbudget fresh-clone-timing` does not run any step of this level."
    )
    return {
        "times note": note,
        "time first level": first,
        "time second level": second,
        "time third level": third,
    }


def blocks(files: dict) -> dict[str, str]:
    """The blocks of the front page, by name (`BLOCK_NAMES`)."""
    made = {
        "answer": answer_block(files),
        "cell table": cell_table() + "\n\n" + cell_caption(),
        "figure caption": figure_caption(files),
        "four predictions": predictions_table(files),
        **time_blocks(files.get("timing")),
    }
    return {name: made[name] for name in BLOCK_NAMES}


def marked(blocks_: dict[str, str]) -> str:
    return (
        "\n\n".join(f"<!-- front: {n} -->\n{t}\n<!-- end front -->" for n, t in blocks_.items())
        + "\n"
    )


def front_page_text(files: dict) -> str:
    return marked(blocks(files))


# ---------------------------------------------------------------- the figure


def figure_values(result: dict) -> dict:
    """What the figure draws, prepared from the `k` 0 file of `section-verdicts` alone: for each
    case its name, ratio, the ends of its range (None for a case with no range, an infinity for a
    range with no upper end), why it has none, and the shares of the repeats giving each answer at
    the tolerance; and the bands of the tolerances, smallest first."""
    cases = []
    for entry in case_entries(result):
        first = entry["first_repeat"]
        lower, upper = _range(first)
        shares = entry["over_repeats"]["shares"][KEY]
        cases.append(
            {
                "class": entry["class"],
                "name": _name(entry["class"]),
                "ratio": first["ratio"],
                "lower": lower,
                "upper": upper,
                "why_none": (None if lower is not None else readout.no_range_words(entry, result)),
                "answer": case_answer(entry).answer,
                "shares": [shares[a] for a in verdict.ANSWERS],
            }
        )
    return {
        "cases": cases,
        "bands": sorted(float(t) for t in result["tolerances"]),
        "repeats": case_entries(result)[0]["over_repeats"]["repeats"],
        "crops": case_entries(result)[0]["crops"],
    }


def _axis_limits(values: dict) -> tuple[float, float]:
    """The ends of the ratio axis (a logarithmic one): around the widest band and every end of a
    range that exists, and a range with no upper end is drawn to the right edge."""
    top = max(values["bands"])
    ends = [1 / top, top]
    for c in values["cases"]:
        if c["lower"] is not None:
            ends.append(c["lower"])
            if math.isfinite(c["upper"]):
                ends.append(c["upper"])
    return min(ends) / 1.25, max(ends) * 1.25


def front_page_figure(result: dict) -> bytes:
    """The figure as SVG bytes. A fixed hash salt, no date and no program name make the bytes the
    same for the same file and the same locked packages."""
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    values = figure_values(result)
    with matplotlib.rc_context(
        {
            "svg.hashsalt": FIGURE_SALT,
            "svg.fonttype": "none",
            "font.family": "DejaVu Sans",
            "font.size": 9,
        }
    ):
        fig, (left, right) = plt.subplots(
            1, 2, figsize=(8.0, 3.2), gridspec_kw={"width_ratios": [1.5, 1.0]}
        )
        low, high = _axis_limits(values)
        shades = ["#e8eef4", "#d3dfea", "#bccddd", "#a4bad0"]
        for t, shade in zip(reversed(values["bands"]), shades, strict=False):
            left.axvspan(1 / t, t, color=shade, lw=0, zorder=0)
        for n, t in enumerate(values["bands"]):
            left.text(
                t,
                1.01 + 0.09 * (n % 2),
                _rounded((t - 1) * 100, 0) + "%",
                transform=left.get_xaxis_transform(),
                ha="center",
                va="bottom",
                fontsize=7,
            )
        left.axvline(1.0, color="#555555", lw=0.8, zorder=1)
        count = len(values["cases"])
        for y, c in ((count - 1 - n, c) for n, c in enumerate(values["cases"])):
            if c["lower"] is None:
                left.text(
                    1.0,
                    y,
                    "no range from this draw\n("
                    + "\n".join(textwrap.wrap(c["why_none"], 34))
                    + ")",
                    ha="center",
                    va="center",
                    fontsize=8,
                )
                continue
            right_end = high if math.isinf(c["upper"]) else c["upper"]
            left.plot([c["lower"], right_end], [y, y], color="#1b1b1b", lw=1.6, zorder=3)
            left.plot([c["ratio"]], [y], "o", color="#1b1b1b", zorder=4)
        left.set_xscale("log")
        left.set_xlim(low, high)
        left.set_ylim(-0.6, len(values["cases"]) - 0.4)
        left.set_yticks(range(count), [c["name"] for c in reversed(values["cases"])])
        ticks = [t for t in (0.5, 1.0, 2.0) if low < t < high]
        left.set_xticks(ticks, [f"{t:g}" for t in ticks])
        left.set_xlabel("ratio of totals, cycled over initial, per unit of area (log scale)")
        left.set_title(
            "Ratio with its 95% range; bands: tolerances", fontsize=9, loc="left", pad=24
        )
        left.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
        colours = {
            verdict.REAL: "#0072b2",
            verdict.NO_MATTER: "#009e73",
            verdict.CANNOT_TELL: "#bbbbbb",
        }
        for y, c in ((count - 1 - n, c) for n, c in enumerate(values["cases"])):
            start = 0.0
            for answer, share in zip(verdict.ANSWERS, c["shares"], strict=True):
                right.barh(y, share, left=start, color=colours[answer], height=0.5, lw=0)
                start += share
        right.set_xlim(0, 1)
        right.set_ylim(left.get_ylim())
        right.set_yticks([])
        right.xaxis.set_major_formatter(lambda x, _: f"{round(x * 100)}%")
        right.set_xlabel(f"share of {values['repeats']} repeated draws")
        right.set_title(f"Answer at {_tolerance_percent()}", fontsize=9, loc="left", pad=24)
        handles = [plt.Rectangle((0, 0), 1, 1, color=colours[a]) for a in verdict.ANSWERS]
        right.legend(
            handles,
            verdict.ANSWERS,
            fontsize=7,
            loc="upper center",
            bbox_to_anchor=(0.5, -0.32),
            ncol=1,
            frameon=False,
        )
        fig.tight_layout()
        buffer = io.BytesIO()
        fig.savefig(
            buffer,
            format="svg",
            metadata={"Date": None, "Creator": None, "Title": "Front page figure"},
        )
        plt.close(fig)
    return buffer.getvalue()
