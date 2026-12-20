"""The pages of the scored results beside the real results files.

Every table on `docs/blind-labels.md`, `docs/verdict.md`, `docs/failed-cell.md` and
`docs/error-budget.md` that a command of the project prints is compared, byte for byte, with the
command's output on the real results files; the figures of the sentences that give a share, a count,
a range of figures, a width or a resistance are worked out again here from the files, by this
file's own code and not from the page. Nothing here runs a simulation, a model or a scoring command
and nothing is written: the real results are only read. Where a results file is not there the test
is skipped, with the reason, and a run that reports a skipped test has not checked the pages.
"""

import json
import re
from functools import cache
from pathlib import Path

import pytest

from errorbudget import budget, cell, cli, paths, prediction1, tables
from errorbudget.coarse_reading import marked

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
BLOCK = re.compile(r"<!-- table: (.+?) -->\n(.*?)\n<!-- end table -->", re.S)
K0 = "section-verdicts-k0-log-t-initial-cycled-stored.json"
K1 = "section-verdicts-k1-log-t-initial-cycled-stored.json"
SECTIONS = ("initial", "cycled", "stored")
PRED_3 = "prediction 3, open cracks"
CORRECTED = "corrected totals, as one draw and over the repeats"
VERDICT_TABLES = (
    "verdicts between sections, from the first draw",
    "verdicts between sections, over the repeats",
    "cost of acting on the verdict now (example costs)",
)


# ---------------------------------------------------------------- the real files


@cache
def record(name: str) -> dict:
    path = paths.RESULTS / name
    if not path.is_file():
        pytest.skip(f"a results file is not here: {name}")
    return json.loads(path.read_text(encoding="utf-8"))


def label_tables(name: str) -> dict[str, str]:
    found = record(name)
    assert found["exit_code"] == 0
    return tables.named_tables(found["result"])


def prediction_1_tables() -> dict[str, str]:
    try:
        return prediction1.tables(prediction1.read_result())
    except FileNotFoundError as missing:
        pytest.skip(f"a results file is not here: {missing}")


def cell_result() -> dict:
    return cell.read_score_file(record("cell-score.json"))


def budget_files() -> dict[str, tuple[str, str]]:
    """The marker of each budget table on the page, and the file and the length it is made from."""
    out = {}
    for length in ("2026-12-18", "2026-12-20"):
        for section in SECTIONS:
            name = f"budget-{section}.json" if length == "2026-12-18" else (
                f"budget-{section}-length-{length}.json"
            )  # fmt: skip
            out[budget.table_marker(section, length)] = (name, length)
    return out


def budget_tables() -> dict[str, str]:
    made = {}
    for marker, (name, length) in budget_files().items():
        section = marker.split(", ")[1]
        made[marker] = budget.recorded_table(record(name), section, length, name)
    return made


def expected(page: str) -> dict[str, str]:
    """The tables a page holds, in the order of the page, as the commands make them."""
    if page == "blind-labels.md":
        out = dict(prediction_1_tables())
        for k in (label_tables(K0), label_tables(K1)):
            out.update({n: k[n] for n in k if n.startswith((PRED_3, CORRECTED))})
        return out
    if page == "verdict.md":
        k0, k1 = label_tables(K0), label_tables(K1)
        return {n: k[n] for k in (k0, k1) for n in k if n.startswith(VERDICT_TABLES)}
    if page == "failed-cell.md":
        return tables.cell_tables(cell_result())
    if page == "error-budget.md":
        return budget_tables()
    raise AssertionError(page)


PAGES = ("blind-labels.md", "verdict.md", "failed-cell.md", "error-budget.md")


def page_text(page: str) -> str:
    return (DOCS / page).read_text(encoding="utf-8")


def page_blocks(page: str) -> list[tuple[str, str]]:
    found = BLOCK.findall(page_text(page))
    if page == "failed-cell.md":  # the other tables of that page are another command's
        found = [(n, t) for n, t in found if n.startswith("prediction 4")]
    if page == "error-budget.md":  # the shifted verdicts are held to their command in test_shifted
        found = [(n, t) for n, t in found if not n.startswith("shifted verdicts")]
    return found


def mismatches(blocks: list[tuple[str, str]], made: dict[str, str]) -> list[str]:
    out = []
    if [n for n, _ in blocks] != list(made):
        out.append(f"names: page {[n for n, _ in blocks]} against command {list(made)}")
    for name, text in blocks:
        if name in made and text != made[name]:
            out.append(f"the table {name!r} is not the command's output")
    return out


# ---------------------------------------------------------------- tables, byte for byte


@pytest.mark.parametrize("page", PAGES)
def test_each_table_on_the_page_is_the_commands_output_byte_for_byte_and_none_is_missing(page):
    assert mismatches(page_blocks(page), expected(page)) == []


@pytest.mark.parametrize("page", PAGES)
def test_no_table_is_marked_twice_on_a_page(page):
    names = [n for n, _ in page_blocks(page)]
    assert len(set(names)) == len(names)


@pytest.mark.parametrize("page", PAGES)
def test_changing_one_digit_in_a_table_of_the_page_fails_the_comparison(page):
    made = expected(page)
    blocks = page_blocks(page)
    assert mismatches(blocks, made) == []
    for at, (name, text) in enumerate(blocks):
        digits = [i for i, c in enumerate(text) if c.isdigit()]
        if not digits:
            continue
        i = digits[len(digits) // 2]
        changed = text[:i] + str((int(text[i]) + 1) % 10) + text[i + 1 :]
        wrong = [*blocks[:at], (name, changed), *blocks[at + 1 :]]
        assert mismatches(wrong, made) == [f"the table {name!r} is not the command's output"]


def blocks_of(shown: str) -> list[tuple[str, str]]:
    return BLOCK.findall(shown)


def test_the_commands_themselves_print_the_tables_of_the_page(capsys):
    on_pages = {**dict(page_blocks("blind-labels.md")), **dict(page_blocks("verdict.md"))}
    for name in (K0, K1):
        record(name)
        assert cli.main(["label-tables", str(paths.RESULTS / name)]) == 0
        shown = dict(blocks_of(capsys.readouterr().out))
        assert len(shown) == 5 and set(shown) <= set(on_pages)
        assert {n: on_pages[n] for n in shown} == shown
    record("cell-score.json")
    assert cli.main(["cell-tables"]) == 0
    assert dict(blocks_of(capsys.readouterr().out)) == dict(page_blocks("failed-cell.md"))
    for marker, (name, length) in budget_files().items():
        record(name)
        section = marker.split(", ")[1]
        words = ["budget-tables", str(paths.RESULTS / name), "--section", section]
        assert cli.main([*words, "--length", length]) == 0
        assert dict(blocks_of(capsys.readouterr().out)) == {
            marker: dict(page_blocks("error-budget.md"))[marker]
        }
    record("prediction-1.json")
    assert cli.main(["prediction-1-tables"]) == 0
    shown = dict(blocks_of(capsys.readouterr().out))
    assert {n: dict(page_blocks("blind-labels.md"))[n] for n in shown} == shown


def test_the_marked_text_of_a_command_is_what_a_page_holds_between_its_markers():
    shown = marked({"a": "| x |"})
    assert blocks_of(shown) == [("a", "| x |")]


# ---------------------------------------------------------------- Prediction 1


def p1() -> dict:
    return record("prediction-1.json")["result"]["scored"]


def test_prediction_1_is_not_met_and_the_share_that_fails_is_the_one_the_page_names():
    scored = p1()
    assert scored["met"] is False
    assert scored["verdict"] == (
        "Prediction 1 is not met: 2 of 3 shares pass (share 0.0005 fails on the uncorrected half)"
    )
    failing = {s["share"]: s["failed"] for s in scored["shares"]}
    assert failing == {0.0005: ["uncorrected"], 0.0025: [], 0.01: []}
    text = page_text("blind-labels.md")
    assert "**Prediction 1 is not met: 2 of the 3 shares pass.**" in text
    assert "the share 0.0005 fails, on the uncorrected half" in text


def test_the_pooled_counts_the_page_quotes_are_the_files():
    scored = p1()
    by = {s["share"]: s["pooled"] for s in scored["shares"]}
    got = {
        s: (
            p["corrected"]["holds"],
            p["corrected"]["repeats"],
            p["uncorrected"]["holds"],
            prediction1._percent(p["corrected"]["holds"], p["corrected"]["repeats"]),
            prediction1._percent(p["uncorrected"]["holds"], p["uncorrected"]["repeats"]),
        )
        for s, p in by.items()
    }
    assert got == {
        0.0005: (7604, 8000, 7101, "95.1%", "88.8%"),
        0.0025: (7710, 8000, 5512, "96.4%", "68.9%"),
        0.01: (7703, 8000, 1845, "96.3%", "23.1%"),
    }
    assert {s: p["corrected"]["no_range"] for s, p in by.items()} == {
        0.0005: 179,
        0.0025: 0,
        0.01: 0,
    }
    assert {s: p["uncorrected"]["no_range"] for s, p in by.items()} == {
        0.0005: 381,
        0.0025: 1,
        0.01: 0,
    }
    assert {s: p["uncorrected"]["unbounded"] for s, p in by.items()} == {
        0.0005: 1,
        0.0025: 0,
        0.01: 0,
    }
    assert all(p["corrected"]["unbounded"] == 0 for p in by.values())
    marks = scored["pass_marks"]
    assert (
        marks["corrected_at_least"],
        marks["corrected_at_most"],
        marks["uncorrected_below"],
    ) == (
        0.92,
        0.98,
        0.8,
    )
    for sentence in (
        "the corrected range held the true total in 7604 of 8000 repeats (95.1%) and the "
        "uncorrected",
        "range in 7101 (88.8%); at 0.0025 in 7710 (96.4%) and 5512 (68.9%); at 0.01 in 7703 "
        "(96.3%)",
        "and 1845 (23.1%)",
        "gave none in 179 of the 8000 repeats at the share 0.0005",
        "none in 381 repeats at 0.0005, in 1 at 0.0025 and in none at 0.01",
    ):
        assert sentence in " ".join(page_text("blind-labels.md").split()), sentence


def test_the_ranges_of_the_median_widths_over_the_truth_that_the_page_gives_are_the_files():
    shares = {s["share"]: s["files"] for s in p1()["shares"]}

    def span(share, part):
        widths = [f[part]["width_median"] for f in shares[share]]
        return f"{min(widths):.2f} to {max(widths):.2f}"

    assert [span(s, "corrected") for s in shares] == [
        "7.43 to 16.45",
        "1.66 to 2.95",
        "0.76 to 0.82",
    ]
    assert [span(s, "uncorrected") for s in shares] == [
        "19.69 to 37.97",
        "3.76 to 6.03",
        "1.59 to 1.88",
    ]
    for files in shares.values():  # in every file the uncorrected range is the wider
        assert all(f["uncorrected"]["width_median"] > f["corrected"]["width_median"] for f in files)
    text = " ".join(page_text("blind-labels.md").split())
    assert (
        "7.43 to 16.45 in the four files and that of the uncorrected range 19.69 to 37.97" in text
    )
    assert "1.66 to 2.95 and 3.76 to 6.03" in text
    assert "0.76 to 0.82 and 1.59 to 1.88" in text


def output_sha256(name: str) -> str:
    """The `output_sha256` field of a population file, and nothing else of the file."""
    path = paths.RESULTS / name
    if not path.is_file():
        pytest.skip(f"a results file is not here: {name}")
    found = re.findall(r'"output_sha256":\s*"([0-9a-f]{64})"', path.read_text(encoding="utf-8"))
    assert len(found) == 1
    return found[0]


FIRST = "draw-map-cycled-0.0005-seed2.20261220T125935+0800.json"
AGAIN = "draw-map-cycled-0.0005-seed2.json"


def test_the_population_made_twice_has_the_same_recorded_content_hash_both_times():
    first, again = output_sha256(FIRST), output_sha256(AGAIN)
    assert first == again
    assert first in page_text("blind-labels.md")
    assert FIRST in page_text("blind-labels.md")


def test_the_run_records_of_the_population_made_twice_say_what_the_page_says():
    def run(name):
        path = paths.RESULTS / "runs" / f"{name}.run.json"
        if not path.is_file():
            pytest.skip(f"a run record is not here: {name}")
        return json.loads(path.read_text(encoding="utf-8"))

    assert run("p1-draw-cycled-0.0005-seed2")["status"] == "started"
    assert "exit_code" not in run("p1-draw-cycled-0.0005-seed2")
    assert run("p1-cover-cycled-0.0005-seed2")["exit_code"] == 1
    assert run("p1-draw-cycled-0.0005-seed2-again")["exit_code"] == 0
    again = run("p1-cover-cycled-0.0005-seed2-again")
    assert again["exit_code"] == 0 and len(again["outputs"]) == 18
    score = run("p1-score")
    assert score["commit"].startswith("46f8be9") and score["exit_code"] == 0
    assert (score["start"], score["end"]) == (
        "2026-12-20T14:40:07+08:00",
        "2026-12-20T14:40:19+08:00",
    )


# ---------------------------------------------------------------- Prediction 3 and the totals


def p3() -> dict:
    return record(K0)["result"]["prediction_3"]


def test_prediction_3_is_not_met_and_the_widths_and_shares_of_the_page_are_the_files():
    score = p3()
    assert (
        score["met"] is False and score["sections_narrower"] == ["cycled"] and score["needed"] == 2
    )
    got = {
        s: (
            v["crops"],
            f"{round(v['guided_median_width']):,}",
            f"{round(v['random_median_width']):,}",
            v["narrower"],
            round(v["guided_share_holding"] * 100, 1),
            round(v["random_share_holding"] * 100, 1),
        )
        for s, v in score["per_section"].items()
    }
    assert got == {
        "initial": (10, "640,672,127", "259,679", False, 75.3, 54.6),
        "cycled": (11, "366,497", "406,392", True, 93.7, 83.0),
        "stored": (10, "812,228", "598,151", False, 83.2, 47.3),
    }
    text = " ".join(page_text("blind-labels.md").split())
    for sentence in (
        "**Prediction 3 is not met: the guided choice gave the narrower range for open cracks "
        "in 1 of "
        "the 3 sections (cycled); 2 were needed**",
        "the guided range had a median width of 640,672,127 pixels and the random range 259,679",
        "the widths were 366,497 and 406,392 pixels",
        "the widths were 812,228 and 598,151 pixels",
    ):
        assert sentence in text, sentence


def test_how_often_the_guided_choice_gave_no_range_is_the_field_the_page_names():
    totals = record(K0)["result"]["corrected_totals"]
    own = {"initial": "10", "cycled": "11", "stored": "10"}
    got = {s: totals[s]["runs"][own[s]]["open"]["share_no_range"] for s in SECTIONS}
    assert got == {"initial": 0.232, "cycled": 0, "stored": 0.1635}
    first = totals["initial"]["runs"]["10"]["open"]["first_repeat"]
    assert first["estimate"] == 0 and first["lower"] is None
    held = {s: totals[s]["runs"][own[s]]["any"]["share_holding"] for s in SECTIONS}
    assert [round(held[s] * 100, 1) for s in SECTIONS] == [97.0, 91.9, 96.4]
    text = " ".join(page_text("blind-labels.md").split())
    assert (
        "0.232 of the repeats in the initial section, 0 in the cycled section and 0.1635 in the "
        "stored" in text
    )
    assert (
        "97.0% of the 2,000 repeats in the initial section, 91.9% in the cycled section and 96.4%"
        in text
    )


def test_the_two_runs_of_the_verdicts_were_the_ones_the_page_names():
    for name, run, k in ((K0, "p3-verdicts-k0", 0.0), (K1, "p3-verdicts-k1", 1.0)):
        found = record(name)
        assert found["exit_code"] == 0 and found["commit"].startswith("4dbf3b2")
        assert found["result"]["k"] == k and found["result"]["method"] == "log-t"
        assert found["result"]["repeats"] == 2000 and found["result"]["seed"] == 1
        costs = found["result"]["costs"]
        assert (costs["wrong_accept"], costs["wrong_reject"], costs["more_imaging"]) == (20, 5, 1)
        path = paths.RESULTS / "runs" / f"{run}.run.json"
        if not path.is_file():
            pytest.skip(f"a run record is not here: {run}")
        done = json.loads(path.read_text(encoding="utf-8"))
        assert done["exit_code"] == 0 and done["tree_clean_at_start"] and done["tree_clean_at_end"]
    assert record(K1)["result"]["prediction_3"]["scored"] is False


def test_the_verdict_sentences_of_the_page_are_the_rows_of_the_file():
    by = {
        (tuple(v["sections"]), v["class"], tuple(v["crops"])): v
        for v in record(K0)["result"]["verdicts"]
    }

    def first(sections, name, crops):
        return by[(sections, name, crops)]["first_repeat"]

    both = first(("initial", "cycled"), "any", (10, 11))
    assert round(both["ratio"], 2) == 2.20
    assert (round(both["lower"], 2), round(both["upper"], 2)) == (1.58, 3.08)
    assert {a["answer"] for a in both["answers"].values()} == {"real difference"}
    assert {a["higher"] for a in both["answers"].values()} == {"B"}
    grain = first(("initial", "cycled"), "in_grain", (10, 11))
    assert [a["answer"] for a in grain["answers"].values()] == ["real difference"] * 3 + [
        "cannot tell"
    ]
    assert (round(grain["ratio"], 2), round(grain["lower"], 2), round(grain["upper"], 2)) == (
        4.78,
        1.35,
        16.96,
    )
    hair = first(("initial", "cycled"), "hairline", (10, 11))
    assert (round(hair["ratio"], 2), round(hair["lower"], 2), round(hair["upper"], 2)) == (
        0.98,
        0.59,
        1.64,
    )
    assert {a["answer"] for a in hair["answers"].values()} == {"cannot tell"}
    assert first(("initial", "cycled"), "open", (10, 11))["no_range"] is not None
    for pair, crops, ratio, lower, upper in (
        (("initial", "stored"), (10, 10), 1.77, 1.04, 3.01),
        (("cycled", "stored"), (11, 10), 0.80, 0.47, 1.38),
    ):
        one = first(pair, "any", crops)
        assert (round(one["ratio"], 2), round(one["lower"], 2), round(one["upper"], 2)) == (
            ratio,
            lower,
            upper,
        )
        assert {a["answer"] for a in one["answers"].values()} == {"cannot tell"}


def test_the_shares_of_the_repeats_the_page_quotes_are_the_files():
    own = {"initial": 10, "cycled": 11, "stored": 10}
    smallest = 1.0
    seen = {}
    for v in record(K0)["result"]["verdicts"]:
        a, b = v["sections"]
        for tolerance, shares in v["over_repeats"]["shares"].items():
            if tuple(v["crops"]) == (own[a], own[b]):
                smallest = min(smallest, shares["cannot tell"])
            if tuple(v["crops"]) == (80, 80):
                seen[(a, b, v["class"], tolerance)] = shares
    assert f"{smallest * 100:.1f}" == "89.1"
    open_ = [seen[("initial", "cycled", "open", t)]["real difference"] for t in ("1.1", "1.5")]
    assert [f"{x * 100:.1f}" for x in open_] == ["95.0", "94.3"]
    matter = [
        seen[("initial", "stored", "any", t)]["no difference that matters"]
        for t in ("1.1", "1.2", "1.3", "1.5")
    ]
    assert [f"{x * 100:.1f}" for x in matter] == ["0.0", "17.2", "61.1", "85.7"]


# ---------------------------------------------------------------- the budgets


ROW = re.compile(r"\| (label edges[^|]*?) \(bias\) \| ([^|]+) \| ([^|]+) \| ([^|]+) \|")


def edge_rows(table: str) -> dict[tuple[str, str], list[float]]:
    out, measure = {}, None
    for line in table.splitlines():
        if line.startswith("### "):
            measure = line[4:].lower()
        found = ROW.match(line)
        if found:
            out[(measure, found.group(1))] = [
                float(x.strip().rstrip("%")) for x in found.groups()[1:]
            ]
    return out


def edge_span(measure: str, label: str, classes: tuple[int, ...]) -> tuple[float, float]:
    values = [
        rows[(measure, label)][c]
        for rows in (edge_rows(t) for t in budget_tables_default().values())
        for c in classes
    ]
    return min(values), max(values)


@cache
def _default_budgets() -> tuple:
    return tuple((m, t) for m, t in budget_tables().items() if not m.endswith("length 2026-12-20"))


def budget_tables_default() -> dict[str, str]:
    return dict(_default_budgets())


def test_the_label_edge_ranges_of_the_page_are_the_budgets_own_figures():
    wanted = {
        # area: in-grain and hairline, then open
        ("area", "label edges, +0.5 px"): ((21.9, 25.5), (13.5, 16.3)),
        ("area", "label edges, +1 px"): ((44.6, 52.5), (27.3, 33.0)),
        ("area", "label edges, -0.5 px"): ((-24.4, -21.4), (-16.0, -13.4)),
        ("area", "label edges, -1 px"): ((-46.8, -41.9), (-31.7, -26.7)),
    }
    for (measure, label), (grain_hair, open_) in wanted.items():
        assert edge_span(measure, label, (0, 1)) == grain_hair
        assert edge_span(measure, label, (2,)) == open_
    assert edge_span("area", "label edges, re-drawing at zero shift", (0, 1, 2)) == (-0.5, 0.0)
    # length: lower than the re-drawn label at all four shifts, in every class and section
    lows, highs = [], []
    for label in ("label edges, -1 px", "label edges, -0.5 px", "label edges, +0.5 px",
                  "label edges, +1 px"):  # fmt: skip
        low, high = edge_span("length", label, (0, 1, 2))
        lows.append(low)
        highs.append(high)
    assert max(highs) < 0
    assert (min(lows), max(h for h in highs)) == (-32.7, -8.9)
    assert edge_span("length", "label edges, re-drawing at zero shift", (0, 1, 2)) == (-2.5, -1.2)
    # count, as measured
    assert edge_span("count", "label edges, -1 px", (0, 1, 2)) == (2.0, 43.9)
    assert edge_span("count", "label edges, -0.5 px", (0, 1, 2)) == (-5.1, 12.0)
    assert edge_span("count", "label edges, +0.5 px", (0, 1, 2)) == (-3.3, -0.2)
    assert edge_span("count", "label edges, +1 px", (0, 1, 2)) == (-21.7, -8.1)
    assert edge_span("count", "label edges, re-drawing at zero shift", (0, 1, 2)) == (0.0, 0.0)
    text = " ".join(page_text("error-budget.md").split())
    for sentence in (
        "half a pixel outward adds 21.9% to 25.5% to the area of in-grain and hairline cracks and "
        "13.5% to 16.3% to that of open cracks",
        "one pixel outward adds 44.6% to 52.5% and 27.3% to 33.0%",
        "21.4% to 24.4% (in-grain and hairline) and 13.4% to 16.0% (open); one pixel inward "
        "41.9% to "
        "46.8% and 26.7% to 31.7%",
        "(by 8.9% to 32.7%)",
        "lowers the length by 1.2% to 2.5%",
        "by +2.0% to +43.9%",
        "by -5.1% to +12.0%",
        "by -3.3% to -0.2% and one pixel outward by -21.7% to -8.1%",
    ):
        assert sentence in text, sentence


def test_the_label_edge_lines_follow_the_named_length_and_the_rest_differs_little():
    """Since the label-edge line follows the named length (20 Dec 2026), its length rows differ
    between the two lengths by at most 0.1 percentage points; its count and area rows are equal."""
    for section in SECTIONS:
        marker = budget.table_marker(section, "2026-12-18")
        other = budget.table_marker(section, "2026-12-20")
        mine, theirs = budget_tables()[marker], budget_tables()[other]
        a_rows, b_rows = edge_rows(mine), edge_rows(theirs)
        assert a_rows.keys() == b_rows.keys() and len(a_rows) == 15
        for key, values in a_rows.items():
            if key[0] == "length":
                assert max(abs(p - q) for p, q in zip(values, b_rows[key], strict=True)) <= 0.1001
            else:
                assert values == b_rows[key]
        count_and_area = lambda t: t.split("### Length")[0] + t.split("### Area")[1]  # noqa: E731
        assert count_and_area(mine) == count_and_area(theirs)
        a, b = mine.splitlines(), theirs.splitlines()
        assert len(a) == len(b)
        for x, y in zip(a, b, strict=True):
            if x == y or not x.startswith("|") or "not measured" in x:
                continue
            for p, q in zip(x.split("|")[2:5], y.split("|")[2:5], strict=True):
                assert abs(float(p.strip().rstrip("%")) - float(q.strip().rstrip("%"))) <= 0.2001


def test_the_six_budget_runs_are_the_ones_the_page_names():
    for marker, (name, length) in budget_files().items():
        found = record(name)
        section = marker.split(", ")[1]
        # all six recorded once more after the line of the dataset's own repeat was added (issue 90)
        assert found["exit_code"] == 0 and found["commit"].startswith("999b755")
        assert found["result"]["section"] == section and found["result"]["length"] == length
        assert found["result"]["blocks"] == 8 and found["result"]["seeds"] == [0, 1, 2]
        assert found["result"]["layout"]["width"] == 2048
        assert found["command"].endswith(
            "--width 2048 --top 320 --bottom 1536 --share 0.9 --seeds 0 1 2"
            + ("" if length == "2026-12-18" else " --length 2026-12-20")
        )
    # each run set aside the file of the run before it; the first run's files stay set aside too
    assert record("budget-initial.json")["set_aside"] == "budget-initial.20261220T140752+0800.json"
    assert record("budget-cycled.json")["set_aside"] == "budget-cycled.20261220T141612+0800.json"
    assert record("budget-stored.json")["set_aside"] == "budget-stored.20261220T141826+0800.json"
    for section, stamp in (("initial", "230000"), ("cycled", "230413"), ("stored", "230838")):
        assert (
            record(f"budget-{section}-length-2026-12-20.json")["set_aside"]
            == f"budget-{section}-length-2026-12-20.20261220T{stamp}+0800.json"
        )
    for first in (
        "budget-initial.20261220T103449+0800.json",
        "budget-cycled.20261220T103725+0800.json",
        "budget-stored.20261220T105344+0800.json",
    ):
        assert first in page_text("error-budget.md") and record(first)["result"]["section"]


def test_the_budgets_hold_the_dataset_s_own_repeat_and_the_total_without_it():
    """Recorded after issue 90: the repeat line, measured on the cycled section's first hand
    labels, is in every table, and the total without it is beside the combined row."""
    for table in budget_tables().values():
        assert "labelling, person against person" not in table
        assert (
            "| labelling, the dataset's own repeat, spread of two labellings of one area, measured "
            "on the cycled section's first hand labels (random) |"
        ) in table
        assert "| combined random lines, without the dataset's own repeat |" in table
        assert "not measured |" not in table.split("labelling, the dataset's own repeat")[1][:200]


# ---------------------------------------------------------------- Prediction 4


def test_prediction_4_is_not_met_and_what_the_page_says_of_the_tables_is_the_files():
    result = cell_result()
    score = result["score"]
    assert score["verdict"] == "not met" and score["needed"] == 15 and score["sentence"] is None
    assert score["counts"] == {"own-rate": 0, "fixed-c3": 0}  # the file's own score
    counts = cell.summary(result)
    ways = counts["ways"]
    assert {w: v["holds"] for w, v in ways.items()} == score["counts"]  # worked from the rows
    assert {w: (v["lands_without"], v["lands_with"]) for w, v in ways.items()} == {
        "own-rate": (20, 20),
        "fixed-c3": (0, 20),
    }
    assert {w: v["landings"] for w, v in ways.items()} == {
        "own-rate": {"no_hold": 80, "hold": 28},
        "fixed-c3": {"no_hold": 0, "hold": 28},
    }
    assert {w: v["empty_at_c3"] for w, v in ways.items()} == {
        "own-rate": {"no_hold": 80, "hold": 20},
        "fixed-c3": {"no_hold": 0, "hold": 20},
    }
    shown = {
        w: {
            h: None if x is None else tuple(f"{r:.3f}" for r in x)
            for h, x in v["lowest_highest"].items()
        }
        for w, v in ways.items()
    }
    assert shown == {
        "own-rate": {"no_hold": ("0.721", "1.030"), "hold": ("1.159", "1.306")},
        "fixed-c3": {"no_hold": None, "hold": ("1.159", "1.306")},
    }
    assert counts["no_result"] == (0, 0, 0)
    assert counts["rows"] == 8000 and result["counts"]["failed_rows"] == 0
    assert counts["statuses"][0][:2] == ("complete", 6840)
    # the score the file holds equals what the rows give, cell by cell
    for way, found in score["ways"].items():
        assert found["cells_holding"] == ways[way]["holds"]
    text = " ".join(page_text("failed-cell.md").split())
    for sentence in (
        "holds for 0 of the 20 cells under each of the two ways of charging, and 15 of the 20 "
        "were needed under each",
        "some resistance lands without a hold in 20 of the 20 cells, and some also lands with a "
        "hold in 20 of the 20",
        "80 landings without a hold lie between 0.721 and 1.030 ohm and 28 with a hold between "
        "1.159 and 1.306 ohm",
        "80 of the 80 landings without a hold under `own-rate`, 20 of the 28 with a hold under "
        "`own-rate` and 20 of "
        "the 28 with a hold under `fixed-c3` delivered nothing at C/3",
        "Of the 8,000 rows 6840 are complete",
    ):
        assert sentence in text, sentence


def test_the_run_of_the_cell_score_is_the_one_the_page_names():
    found = record("cell-score.json")
    assert found["exit_code"] == 0 and found["commit"].startswith("238434e")
    assert found["result"]["counts"]["rows"] == 8000
    assert found["result"]["counts"]["simulations_with_resistance"] == 7840
    assert found["result"]["counts"]["simulations_without_resistance"] == 160
    path = paths.RESULTS / "runs" / "p4-cell-score.run.json"
    if not path.is_file():
        pytest.skip("a run record is not here: p4-cell-score")
    done = json.loads(path.read_text(encoding="utf-8"))
    assert (done["start"], done["end"]) == (
        "2026-12-20T13:29:25+08:00",
        "2026-12-20T13:40:11+08:00",
    )
    assert done["tree_clean_at_start"] and done["tree_clean_at_end"]


def test_the_two_figures_the_plan_orders_said_are_the_ones_it_gives():
    # 0.5 and 1 ohm over 60 milliohm: 8.3 and 16.7, "8 to 17 times"
    assert (round(0.5 / 0.060), round(1 / 0.060)) == (8, 17)


# ---------------------------------------------------------------- the pages say what is now true

STALE = (
    "to be scored",
    "no budget of a real section has been computed",
    "this page holds no figure of one",
    "no real total has been read",
    "has been given for no pair",
    "none of the three answers above has been given",
    "nothing is scored yet",
    "has not been scored",
    "the final run has not been made",
    "has not been run on the recorded counts",
    "there is no budget of a real section yet",
)


def strip_tables(text: str) -> str:
    return BLOCK.sub("", text)


@pytest.mark.parametrize(
    "page",
    ["README.md", *sorted(p.name for p in DOCS.glob("*.md") if p.name != "analysis-plan.md")],
)
def test_no_page_says_that_a_scored_prediction_or_a_computed_budget_is_not(page):
    path = ROOT / page if page == "README.md" else DOCS / page
    text = " ".join(strip_tables(path.read_text(encoding="utf-8")).lower().split())
    for phrase in STALE:
        assert phrase not in text, (page, phrase)


def test_the_readme_gives_one_line_to_each_scored_prediction_with_the_figure_that_says_why():
    text = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
    for sentence in (
        "Prediction 1 (the corrected range holds the true total in 92% to 98% of repeats and "
        "the uncorrected one in "
        "less than 80%) has been scored and is not met: at the share 0.0005 the uncorrected "
        "range held it in 88.8% "
        "of repeats (7101 of 8000)",
        "Prediction 3 (choosing crops where the model sees cracks gives a narrower range) has "
        "been scored and is "
        "not met: the guided choice gave the narrower range for open cracks in 1 of 3 sections, "
        "and 2 were needed",
        "Prediction 4 (whether one added resistance explains the stored cell depends on how it "
        "was charged) has been "
        "scored and is not met: it holds for 0 of 20 cells under each of the two ways of "
        "charging, and 15 were "
        "needed under each",
    ):
        assert sentence in text, sentence


def test_the_checks_page_and_the_plan_name_the_file_and_the_recorded_step_of_each_score():
    checks = " ".join((DOCS / "checks.md").read_text(encoding="utf-8").split())
    plan = (DOCS / "analysis-plan.md").read_text(encoding="utf-8")
    for file, step in (
        ("results/prediction-1.json", "p1-score"),
        (f"results/{K0}", "p3-verdicts-k0"),
        ("results/cell-score.json", "p4-cell-score"),
    ):
        assert file in checks and f"results/runs/{step}.run.json" in checks
        assert f"`{step}`" in plan


def test_the_reading_of_the_label_edge_length_with_the_other_length_is_the_files():
    """The rule fixed in issue 77 before the run: within 5% at half a pixel in all three sections
    would have named the default length measurement as the cause. The page gives the spans."""
    half, shifts = [], []
    for section in SECTIONS:
        rows = edge_rows(budget_tables()[budget.table_marker(section, "2026-12-20")])
        for (measure, label), values in rows.items():
            if measure != "length" or "re-drawing" in label:
                continue
            shifts += values
            if "0.5 px" in label:
                half += values
    assert max(abs(v) for v in half) > 5.0
    assert (min(half), max(half)) == (-20.3, -10.7)
    assert (min(shifts), max(shifts)) == (-32.8, -8.9)
    text = " ".join(page_text("error-budget.md").split())
    assert "they lie 10.7% to 20.3% below it, and the four shifts 8.9% to 32.8% below it" in text
    assert "So the line stays not readable for length, cause not established" in text
