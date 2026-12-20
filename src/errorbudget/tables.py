"""The tables of the corrected totals and the verdicts between sections, as Markdown.

`errorbudget label-tables` reads the result of `errorbudget section-verdicts` (one results file) and
writes the tables below, each between a comment with its name and one that ends it, as
`coarse_reading.marked` does, so that no figure is typed onto a page by hand. It reads the file and
writes nothing into the results folder. Every corrected number is followed by the words "corrected
towards the dataset's published labels, not towards the truth"; the tables that hold one end with
them. Example costs are marked as assumptions. Pixels are the unit of every total.
"""

from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal

from errorbudget.choose import UNBOUNDED, WORDS
from errorbudget.coarse_reading import _rounded, _table, marked, two

NAMES = {"in_grain": "in-grain", "hairline": "hairline", "open": "open", "any": "all classes"}
TABLE_NAMES = (
    "prediction 3, open cracks",
    "corrected totals, as one draw and over the repeats",
    "verdicts between sections, from the first draw",
    "verdicts between sections, over the repeats",
    "cost of acting on the verdict now (example costs)",
)


def _whole(value: float) -> str:
    return f"{int(Decimal(value).quantize(Decimal(1), rounding=ROUND_HALF_UP)):,}"


def _end(value) -> str:
    return "no upper end" if value in (None, UNBOUNDED) else _whole(value)


def _percent(share: float) -> str:
    return _rounded(share * 100, 1) + "%"


def _width(value) -> str:
    return value if isinstance(value, str) else _whole(value)


def _ratio(value) -> str:
    return "n/a" if value is None else two(value)


def _caption(extra: str = "") -> str:
    return f"\nEvery corrected number is {WORDS}.{extra}"


def _tolerance_name(key: str) -> str:
    return f"{_rounded((float(key) - 1) * 100, 0)}%"


def prediction_3_table(found: dict) -> str:
    score = found["prediction_3"]
    if score.get("scored") is False:
        return "Not scored: " + "; ".join(score["problems"]) + "."
    head = [
        "Section",
        "Crops",
        "Guided median width (pixels)",
        "Random median width (pixels)",
        "Guided narrower",
        "Guided range holds the published total",
        "Random range holds the published total",
    ]
    rows = [
        [
            s,
            str(v["crops"]),
            _width(v["guided_median_width"]),
            _width(v["random_median_width"]),
            "yes" if v["narrower"] else "no",
            _percent(v["guided_share_holding"]),
            _percent(v["random_share_holding"]),
        ]
        for s, v in score["per_section"].items()
    ]
    return _table(head, rows) + "\n\n" + score["sentence"]


def corrected_table(found: dict) -> str:
    head = [
        "Section",
        "Crack class",
        "Crops",
        "Published total (pixels)",
        "Corrected total, first draw (pixels)",
        "95% range, first draw",
        "Range holds the published total",
        "Median width over the published total",
    ]
    rows = []
    for section, part in found["corrected_totals"].items():
        for crops, classes in part["runs"].items():
            for name, cell in classes.items():
                one = cell["first_repeat"]
                if one["estimate"] is None:
                    total, range_ = "no total", one["range_status"].split(":")[0]
                elif one["lower"] is None:
                    total, range_ = _whole(one["estimate"]), "no range"
                else:
                    total = _whole(one["estimate"])
                    upper = "no upper end" if one["unbounded_above"] else _whole(one["upper"])
                    range_ = f"{_whole(one['lower'])} to {upper}"
                over = cell["median_width_over_total"]
                rows.append(
                    [
                        section,
                        NAMES[name],
                        crops,
                        _whole(cell["published_total"]),
                        total,
                        range_,
                        _percent(cell["share_holding"]),
                        "n/a" if over is None else (over if isinstance(over, str) else two(over)),
                    ]
                )
    return _table(head, rows) + "\n" + _caption(f" k = {found['k']:g}, range {found['method']}.")


def _answers(first: dict, tolerances: Sequence) -> list[str]:
    words = {
        "real difference": "real",
        "no difference that matters": "no matter",
        "cannot tell": "cannot tell",
    }
    cells = []
    for t in tolerances:
        got = first["answers"][format(t, "g")]
        side = f" ({got['higher']} higher)" if got["higher"] else ""
        cells.append(words[got["answer"]] + side)
    return cells


def verdicts_first_table(found: dict) -> str:
    tolerances = found["tolerances"]
    head = [
        "Sections (A, B)",
        "Crack class",
        "Crops (A, B)",
        "Ratio B / A per unit of area",
        "95% range",
        *(f"At {_tolerance_name(format(t, 'g'))}" for t in tolerances),
        "Flips at (first, second)",
    ]
    rows = []
    for v in found["verdicts"]:
        first = v["first_repeat"]
        if first["no_range"] is not None:
            range_ = "no range"
        else:
            upper = "no upper end" if first["upper"] == UNBOUNDED else two(first["upper"])
            range_ = f"{two(first['lower'])} to {upper}"
        flips = first["flips"]
        second = "infinite" if flips["second"] == UNBOUNDED else _ratio(flips["second"])
        flip = (
            "no range" if first["no_range"] is not None else f"{_ratio(flips['first'])}, {second}"
        )
        rows.append(
            [
                ", ".join(v["sections"]),
                NAMES[v["class"]],
                f"{v['crops'][0]}, {v['crops'][1]}",
                _ratio(first["ratio"]),
                range_,
                *_answers(first, tolerances),
                flip,
            ]
        )
    return _table(head, rows) + "\n" + _caption()


def verdicts_repeats_table(found: dict) -> str:
    tolerances = found["tolerances"]
    head = [
        "Sections (A, B)",
        "Crack class",
        "Crops (A, B)",
        *(
            f"At {_tolerance_name(format(t, 'g'))}: real, no matter, cannot tell"
            for t in tolerances
        ),
    ]
    rows = []
    for v in found["verdicts"]:
        over = v["over_repeats"]
        cells = []
        for t in tolerances:
            s = over["shares"][format(t, "g")]
            cells.append(
                " / ".join(
                    _percent(s[a])
                    for a in ("real difference", "no difference that matters", "cannot tell")
                )
            )
        rows.append(
            [
                ", ".join(v["sections"]),
                NAMES[v["class"]],
                f"{v['crops'][0]}, {v['crops'][1]}",
                *cells,
            ]
        )
    return (
        _table(head, rows)
        + f"\n\nShares of {found['repeats']} repeats, repeat i of one section with repeat i of the "
        "other." + _caption()
    )


def cost_table(found: dict) -> str:
    costs = found["costs"]
    head = [
        "Sections (A, B)",
        "Crack class",
        "Tolerance",
        "Chance the ratio is beyond the tolerance",
        "Expected cost of accepting now",
        "Expected cost of rejecting now",
        "More imaging worth considering",
    ]
    rows = []
    for v in found["verdicts"]:
        table = v["first_repeat"]["cost_table"]
        if table is None:
            continue
        for key, one in table.items():
            rows.append(
                [
                    ", ".join(v["sections"]),
                    NAMES[v["class"]],
                    _tolerance_name(key),
                    _percent(one["chance_beyond"]),
                    _rounded(one["cost_accept"], 2),
                    _rounded(one["cost_reject"], 2),
                    "yes" if one["worth_considering"] else "no",
                ]
            )
    note = (
        "\n\nAssumptions, not measurements: cost of a wrong accept "
        f"{costs['wrong_accept']:g}, of a wrong reject {costs['wrong_reject']:g}, of more "
        f"imaging {costs['more_imaging']:g}, in one unit. From the first draw, at each section's "
        "own number of crops."
    )
    return _table(head, rows) + note + "\n" + _caption()


def result_tables(found: dict) -> dict[str, str]:
    """Every table, by name (`TABLE_NAMES`), made from the result of `section-verdicts`."""
    made = {
        "prediction 3, open cracks": prediction_3_table(found),
        "corrected totals, as one draw and over the repeats": corrected_table(found),
        "verdicts between sections, from the first draw": verdicts_first_table(found),
        "verdicts between sections, over the repeats": verdicts_repeats_table(found),
        "cost of acting on the verdict now (example costs)": cost_table(found),
    }
    return {name: made[name] for name in TABLE_NAMES}


def markdown(found: dict) -> str:
    """The tables as they are pasted into a page (see `coarse_reading.marked`)."""
    return marked(result_tables(found))
