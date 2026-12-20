"""The tables of the mock readout (`docs/readout.md`), made from the result of `section-verdicts`.

`errorbudget readout-tables <file>` reads the recorded result made with `k` 0 (and, beside it, one
made with `k` 1) and prints, each between a comment with its name and one that ends it, the tables
of the page, so that no figure is typed onto it by hand. It reads the files and writes nothing into
the results folder.

The page is a decision for an invented buyer who has one section of each of two lots: lot A is the
initial section and lot B the cycled one. Two cases are fixed here, before the verdicts between
sections were read for the page: open cracks and hairline cracks. The buyer's tolerance is 20%. The
section held back is never used. Every verdict, range and share is read from the file: the decision
at the buyer's tolerance is `verdict.verdict` on the file's own range (and must equal the answer the
file records); nothing is worked again from crops.

"What to label next" is the smallest number of crops at which one decided answer (a real difference
with A higher, a real difference with B higher, or no difference that matters) is given in at least
80% of the repeats; "cannot tell" is not a decided answer, so it never settles a case. The two sides
of a real difference are not added: a split of the repeats between "A higher" and "B higher" settles
nothing.
"""

import math
from collections.abc import Sequence

from errorbudget import tables, verdict
from errorbudget.choose import UNBOUNDED, WORDS
from errorbudget.coarse_reading import _rounded, _table, marked, two

PAIR = ("initial", "cycled")
"""Lot A and lot B of the mock: two sections of one published dataset, renamed."""
CASES = (("open", "open cracks"), ("hairline", "hairline cracks"))
"""The two cases, fixed before the verdicts were read for the page: the crack class and its name."""
TOLERANCE = 1.2
"""The buyer's tolerance: a difference of less than 20% either way does not matter."""
KEY = format(TOLERANCE, "g")
NEEDED = (4, 5)
"""The share of the repeats that settles a case, 80%, as a fraction (so that the test is exact)."""

NAMES = (
    "readout, decision",
    "readout, how sure",
    "readout, corrected totals",
    "readout, verdicts at the four tolerances",
    "readout, what to label next",
    "readout, what waiting costs",
    "readout, beside, k 1",
)
SETTLING = (
    ("real_higher_B", "real difference, lot B higher"),
    ("real_higher_A", "real difference, lot A higher"),
    ("no difference that matters", "no difference that matters"),
)


def _finished(record: dict, k: int, role: str) -> dict:
    """The result of a finished run made with `k`, or ValueError."""
    if record.get("exit_code") != 0 or record.get("result") is None:
        raise ValueError(f"the {role} file is not the record of a finished run")
    result = record["result"]
    if float(result["k"]) != k:
        if role == "headline":
            raise ValueError(
                f"the headline must be a file made with k 0, not k {float(result['k']):g} "
                "(a file of k 1 goes beside, never as the headline)"
            )
        raise ValueError(f"the file beside must be made with k 1, not k {float(result['k']):g}")
    if TOLERANCE not in [float(t) for t in result["tolerances"]]:
        raise ValueError(f"the {role} file has no tolerance of {TOLERANCE:g}, the buyer's")
    return result


def levels(result: dict, cls: str) -> list[dict]:
    """The verdicts of the pair for one class, the smallest numbers of crops first."""
    found = [v for v in result["verdicts"] if v["sections"] == list(PAIR) and v["class"] == cls]
    if not found:
        raise ValueError(f"no verdict for {', '.join(PAIR)} in the class {cls}")
    return sorted(found, key=lambda v: tuple(v["crops"]))


def selected(result: dict) -> list[dict]:
    """The verdict of each case at the sections' own numbers of crops (the first draw), in the
    order of `CASES`: the pair `PAIR` only, never the section held back."""
    return [levels(result, cls)[0] for cls, _ in CASES]


def crops_words(crops: Sequence[int]) -> str:
    a, b = crops
    return f"{a} crops of each lot" if a == b else f"{a} crops of lot A and {b} of lot B"


def settling(rows: Sequence[tuple], repeats: int) -> tuple | None:
    """The smallest level of crops at which one decided answer is given in at least 80% of the
    repeats, as (crops, the answer in words, the number of repeats), or None. `rows` are (crops,
    the shares of the file at the buyer's tolerance), the smallest crops first."""
    for crops, shares in rows:
        for key, words in SETTLING:
            count = round(shares[key] * repeats)
            if count * NEEDED[1] >= repeats * NEEDED[0]:
                return tuple(crops), words, count
    return None


def _percent(share: float) -> str:
    return tables._percent(share)


def _range(first: dict) -> tuple[float | None, float | None]:
    if first["no_range"] is not None or first["lower"] is None:
        return None, None
    upper = math.inf if first["upper"] == UNBOUNDED else float(first["upper"])
    return float(first["lower"]), upper


def _said(entry: dict) -> verdict.Verdict:
    """The verdict at the buyer's tolerance, from the range the file holds; it must be the answer
    the file records."""
    first = entry["first_repeat"]
    lower, upper = _range(first)
    said = verdict.verdict(lower, upper, TOLERANCE)
    recorded = first["answers"][KEY]["answer"]
    if recorded != said.answer:
        raise ValueError(
            f"the answer the file records, {recorded!r}, is not the answer, {said.answer!r}, "
            "that its range gives"
        )
    return said


def _words(said: verdict.Verdict) -> str:
    return said.answer + (f", lot {said.higher} higher" if said.higher else "")


def _name(cls: str) -> str:
    return dict(CASES)[cls]


def _range_words(first: dict) -> str:
    if first["no_range"] is not None or first["lower"] is None:
        return "no range (" + str(first["no_range"] or "none").split(":")[0] + ")"
    upper = "no upper end" if first["upper"] == UNBOUNDED else two(first["upper"])
    return f"{two(first['lower'])} to {upper}"


def _decision(chosen: list[dict]) -> str:
    rows = []
    for entry in chosen:
        said = _said(entry)
        a, b = entry["crops"]
        rows.append([_name(entry["class"]), f"{a}, {b}", _words(said), said.sentence])
    head = ["Case", "Crops (lot A, lot B)", f"Verdict at {tables._tolerance_name(KEY)}", "In words"]
    return (
        f"The buyer's tolerance is {tables._tolerance_name(KEY)}: a difference of less than that "
        "either way does not matter. Lot A is the initial section, lot B the cycled section; "
        "section A and section B in the sentences are lot A and lot B.\n\n"
        + _table(head, rows)
        + "\n"
        + tables._caption()
    )


def _how_sure(chosen: list[dict]) -> str:
    rows = []
    for entry in chosen:
        first, over = entry["first_repeat"], entry["over_repeats"]
        shares = over["shares"][KEY]
        rows.append(
            [
                _name(entry["class"]),
                "n/a" if first["ratio"] is None else two(first["ratio"]),
                _range_words(first),
                " / ".join(
                    _percent(shares[a])
                    for a in ("real difference", "no difference that matters", "cannot tell")
                ),
                f"{over['no_range']} of {over['repeats']}",
            ]
        )
    head = [
        "Case",
        "Ratio B / A per unit of area, first draw",
        "95% range, first draw",
        f"Share of the repeats at {tables._tolerance_name(KEY)}: real, no matter, cannot tell",
        "Repeats with no range",
    ]
    repeats = chosen[0]["over_repeats"]["repeats"]
    return (
        _table(head, rows)
        + f"\n\nShares of {repeats} repeats, repeat i of one section with repeat i of the "
        "other." + tables._caption()
    )


def _corrected(result: dict, chosen: list[dict]) -> str:
    crops = {tuple(e["crops"]) for e in chosen}
    if len(crops) != 1:
        raise ValueError("the two cases are not read at the same numbers of crops")
    ((a, b),) = crops
    classes = [cls for cls, _ in CASES]
    runs = {}
    for section, count in zip(PAIR, (a, b), strict=True):
        part = result["corrected_totals"][section]
        runs[section] = {
            **part,
            "runs": {str(count): {cls: part["runs"][str(count)][cls] for cls in classes}},
        }
    return tables.corrected_table({**result, "corrected_totals": runs})


def _label_next(result: dict) -> str:
    repeats = result["repeats"]
    rows, sentences = [], []
    for cls, name in CASES:
        found = levels(result, cls)
        for entry in found:
            shares = entry["over_repeats"]["shares"][KEY]
            a, b = entry["crops"]
            rows.append(
                [
                    name,
                    f"{a}, {b}",
                    *(
                        _percent(shares[key])
                        for key in (
                            "real_higher_A",
                            "real_higher_B",
                            "no difference that matters",
                            "cannot tell",
                        )
                    ),
                ]
            )
        got = settling([(v["crops"], v["over_repeats"]["shares"][KEY]) for v in found], repeats)
        most = found[-1]["crops"][0]
        if got is None:
            sentences.append(f"- {name.capitalize()}: not within {most} crops.")
        else:
            crops, words, count = got
            share = _percent(count / repeats)
            sentences.append(
                f"- {name.capitalize()}: {crops_words(crops)} ({words}, in {share} of the repeats)."
            )
    head = [
        "Case",
        "Crops (lot A, lot B)",
        "Real, lot A higher",
        "Real, lot B higher",
        "No matter",
        "Cannot tell",
    ]
    return (
        f"Shares of {repeats} repeats at {tables._tolerance_name(KEY)}, repeat i of one section "
        "with repeat i of the other.\n\n"
        + _table(head, rows)
        + '\n\nThe smallest number of crops at which one answer (not "cannot tell") is given in at '
        "least 80% of the repeats:\n\n" + "\n".join(sentences) + "\n" + tables._caption()
    )


def _costs(result: dict, chosen: list[dict]) -> str:
    costs = result["costs"]
    used = (
        f"wrong accept {costs['wrong_accept']:g}, wrong reject {costs['wrong_reject']:g}, one "
        f"more day of imaging {costs['more_imaging']:g}: assumptions, not measurements"
    )
    rows = []
    for entry in chosen:
        table = entry["first_repeat"]["cost_table"]
        if table is None:
            rows.append(
                [
                    _name(entry["class"]),
                    "not computed (no range from the first draw)",
                    "n/a",
                    "n/a",
                    "n/a",
                    used,
                ]
            )
            continue
        one = table[KEY]
        rows.append(
            [
                _name(entry["class"]),
                _percent(one["chance_beyond"]),
                _rounded(one["cost_accept"], 2),
                _rounded(one["cost_reject"], 2),
                "yes" if one["worth_considering"] else "no",
                used,
            ]
        )
    head = [
        "Case",
        f"Chance the ratio is beyond {tables._tolerance_name(KEY)}",
        "Expected cost of accepting now",
        "Expected cost of rejecting now",
        "More imaging worth considering",
        "Example costs, in units of one more day of imaging",
    ]
    return (
        _table(head, rows)
        + "\n\nFrom the first draw, at each section's own number of crops."
        + tables._caption()
    )


def _beside(result: dict) -> str:
    chosen = selected(result)
    return (
        "Made with k 1, shown beside the score and never scoring.\n\n"
        + tables.verdicts_first_table({**result, "verdicts": chosen})
    )


def tables_of(record: dict, beside: dict | None = None) -> dict[str, str]:
    """The tables of the page by name (`NAMES`), made from the record of `section-verdicts` made
    with `k` 0 and, when given, the one made with `k` 1 beside it. ValueError for a file that is
    not a finished run, a headline of `k` 1, or a file without the pair or the buyer's tolerance."""
    result = _finished(record, 0, "headline")
    chosen = selected(result)
    made = {
        NAMES[0]: _decision(chosen),
        NAMES[1]: _how_sure(chosen),
        NAMES[2]: _corrected(result, chosen),
        NAMES[3]: tables.verdicts_first_table({**result, "verdicts": chosen}),
        NAMES[4]: _label_next(result),
        NAMES[5]: _costs(result, chosen),
    }
    if beside is not None:
        made[NAMES[6]] = _beside(_finished(beside, 1, "beside"))
    return made


def markdown(record: dict, beside: dict | None = None) -> str:
    """The tables as they are pasted into a page (see `coarse_reading.marked`)."""
    return marked(tables_of(record, beside))


__all__ = ["CASES", "NAMES", "PAIR", "TOLERANCE", "WORDS", "markdown", "tables_of"]
