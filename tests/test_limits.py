"""Known answers for the limits for imaging and the imaging request written from them.

No trained weights, no images and no graphics card: both readings are built by hand
(`built_limits.py`) under pytest's temporary folder, with totals chosen so that every ratio and
every limit is worked out in the comment beside it. The tests that put a page beside the real
results files are at the end and are skipped, with a reason, where a file is not there.
"""

import json
import re
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import built_limits as built
import pytest

from errorbudget import cli, coarse_reading, cracks, degrade, limits, paths
from errorbudget.limits import AT, AT_LEAST, BELOW, NONE, Limit, limit

STRENGTHS = [0.5, 1.0, 2.0]  # blur, weakest first
TOGETHER = coarse_reading.TOGETHER

# ---------------------------------------------------------------- the rule of one limit


@pytest.mark.parametrize(
    ("ratios", "status", "index"),
    [
        ([1.5, 1.0, 1.0], BELOW, None),  # fails at the weakest strength read
        ([0.5, 0.5, 0.5], BELOW, None),
        ([1.0, 1.0, 1.0], AT_LEAST, 2),  # never fails
        ([1.0, 1.5, 1.0], AT, 0),  # leaves the band and comes back: the limit stays at the first
        ([1.0, 1.0, 0.5], AT, 1),
        ([1.0, 0.5, 1.0], AT, 0),
        ([0.75, 1.25, 1.25], AT_LEAST, 2),  # on an edge holds, at either edge
        ([1.25, 0.75, 1.0], AT_LEAST, 2),
        ([1.0, 1.0, 1.2500001], AT, 1),  # just outside fails
        ([0.7499999, 1.0, 1.0], BELOW, None),
        ([None, None, None], NONE, None),  # a zero total at full sharpness: no limit
    ],
)
def test_the_limit_is_the_strongest_strength_before_the_first_failure(ratios, status, index):
    found = limit(ratios, STRENGTHS)
    assert (found.status, found.index) == (status, index)
    assert found.strength == (None if index is None else STRENGTHS[index])


def test_a_limit_is_never_full_sharpness_nor_a_number_past_the_strengths_read():
    assert limits.words(limit([2.0, 1.0, 1.0], STRENGTHS), STRENGTHS) == "below 0.5"
    assert limits.words(limit([1.0, 1.0, 1.0], STRENGTHS), STRENGTHS) == "at least 2"
    assert limits.words(limit([1.0, 1.0, 0.5], STRENGTHS), STRENGTHS) == "1"
    assert limits.words(limit([None, None, None], STRENGTHS), STRENGTHS) == "n/a"
    assert limit([2.0, 1.0, 1.0]).strength is None  # nothing weaker than the weakest was read


def test_the_band_is_the_one_of_prediction_2_not_a_copy_of_it(monkeypatch):
    assert limit([1.0, 1.4, 1.0]).status == AT
    monkeypatch.setattr(coarse_reading, "BAND", (0.5, 1.5))
    assert limit([1.0, 1.4, 1.0]).status == AT_LEAST


def test_a_limit_needs_at_least_one_ratio_and_one_strength_for_each():
    with pytest.raises(ValueError, match="at least one"):
        limit([])
    with pytest.raises(ValueError, match="one strength"):
        limit([1.0, 1.0], [1.0])


def test_a_stricter_limit_has_a_lower_rank():
    ranks = [
        limit(r, STRENGTHS).rank
        for r in ([2.0, 1, 1], [1, 2.0, 1], [1, 1, 2.0], [1.0, 1, 1], [None] * 3)
    ]
    assert ranks == [-1, 0, 1, 2, None]


# ---------------------------------------------------------------- the limits of a built reading


def totals_of(**changes) -> dict:
    """Full-sharpness totals of one section: 100 of everything, with `changes` as
    `{"in_grain": {"count": 10}}`."""
    full = built.full_totals()
    for crack, values in changes.items():
        full[crack].update(values)
    return full


def test_the_limits_together_are_made_on_the_sum_of_totals_not_the_mean_of_ratios():
    # in-grain count: the initial section has 10 at full sharpness and 20 under blur-1 and blur-2
    # (ratio 2.0), the cycled has 90 and 90 (ratio 1.0). The sums are 100 and 110: ratio 1.10, which
    # holds, so blur never fails together. The mean of the two ratios is 1.5, which would fail at
    # blur-1 and put the limit at 0.5. The same numbers for the pixel sizes from 45 nm.
    full = {
        "initial": totals_of(in_grain={"count": 10.0}),
        "cycled": totals_of(in_grain={"count": 90.0}),
        "stored": totals_of(),
    }

    def conditions(section, name, crack, measure):
        late = name in ("blur-1", "blur-2")
        return (
            2.0 if (section, crack, measure) == ("initial", "in_grain", "count") and late else 1.0
        )

    def pixel(section, size, crack, measure):
        late = size in ("45", "64", "90", "128", "180")
        return (
            2.0 if (section, crack, measure) == ("initial", "in_grain", "count") and late else 1.0
        )

    found = built.readings(conditions, pixel, full=full)
    both = limits.limits(found, TOGETHER)
    blur = both["cells"]["blur"]["in_grain"]["count"]
    assert blur["ratios"] == pytest.approx([1.0, 1.1, 1.1])  # (20 + 90) / (10 + 90)
    assert blur["ratios"] != pytest.approx([1.0, 1.5, 1.5])
    assert Limit(**blur["limit"]).status == AT_LEAST
    sizes = both["cells"][limits.PIXEL]["in_grain"]["count"]
    assert sizes["ratios"] == pytest.approx([1.0, 1.1, 1.1, 1.1, 1.1, 1.1])
    assert Limit(**sizes["limit"]).status == AT_LEAST
    alone = limits.limits(found, ["initial"])["cells"]["blur"]["in_grain"]["count"]
    assert alone["ratios"] == [1.0, 2.0, 2.0]
    assert Limit(**alone["limit"]) == Limit(AT, 0, 0.5)
    assert both["sections"] == ["initial", "cycled"]


def test_the_limit_of_each_kind_of_fault_is_read_at_its_own_strengths():
    # blur fails at 1 for in-grain count in both sections; noise at 20; low contrast at 0.25;
    # streaks and stripes never; pixel size at 90 nm
    def conditions(section, name, crack, measure):
        if (crack, measure) != ("in_grain", "count"):
            return 1.0
        failing = {"blur-1", "blur-2", "noise-20", "low-contrast-0.25", "low-contrast-0.5"}
        failing |= {"low-contrast-0.75"}
        return 1.6 if name in failing else 1.0

    def pixel(section, size, crack, measure):
        late = size in ("90", "128", "180")
        return 0.5 if (crack, measure) == ("in_grain", "count") and late else 1.0

    table = limits.limits(built.readings(conditions, pixel), TOGETHER)
    cell = {k: Limit(**table["cells"][k]["in_grain"]["count"]["limit"]) for k in limits.KINDS}
    assert cell[limits.PIXEL] == Limit(AT, 2, 64.0)  # fails at 90 nm: the limit is 64 nm
    assert cell["blur"] == Limit(AT, 0, 0.5)
    assert cell["noise"] == Limit(AT, 1, 10.0)
    assert cell["low_contrast"] == Limit(BELOW, None, None)  # fails at the weakest, 0.25
    assert cell["streaks"] == Limit(AT_LEAST, 2, 40.0)
    assert cell["stripes"] == Limit(AT_LEAST, 2, 20.0)
    assert table["strengths"]["low_contrast"] == [0.25, 0.5, 0.75]
    assert table["strengths"][limits.PIXEL] == [32.0, 45.0, 64.0, 90.0, 128.0, 180.0]
    assert limits.KINDS == (limits.PIXEL, "blur", "noise", "low_contrast", "streaks", "stripes")


def test_a_zero_total_at_full_sharpness_gives_no_limit_and_says_so():
    full = {s: totals_of(open={"count": 0.0}) for s in built.SECTIONS}
    table = limits.limits(built.readings(full=full), TOGETHER)
    for kind in limits.KINDS:
        cell = table["cells"][kind]["open"]["count"]
        assert cell["ratios"] == [None] * len(table["strengths"][kind])
        assert Limit(**cell["limit"]).status == NONE
    assert "n/a" in limits.together_markdown(built.readings(full=full))


# ---------------------------------------------------------------- where the sections disagree


def test_a_section_that_fails_a_step_before_the_two_together_gives_exactly_that_row():
    # initial hairline count is 1.3 at blur-1 and blur-2 (130 of 100); the cycled is 1.0. Together
    # 230 / 200 = 1.15 holds at both, so the limit together is "at least 2" and the initial
    # section's own is 0.5. Its ratio at the strength of the limit together (2) is 1.3.
    def conditions(section, name, crack, measure):
        late = name in ("blur-1", "blur-2")
        return (
            1.3 if (section, crack, measure) == ("initial", "hairline", "count") and late else 1.0
        )

    found = built.readings(conditions)
    both = limits.limits(found, TOGETHER)
    single = {s: limits.limits(found, [s]) for s in built.SECTIONS}
    facts = limits.disagreements(both, single)
    assert len(facts["rows"]) == 1
    row = facts["rows"][0]
    assert (row["section"], row["kind"], row["crack"], row["measure"]) == (
        "initial",
        "blur",
        "hairline",
        "count",
    )
    assert Limit(**row["single"]) == Limit(AT, 0, 0.5)
    assert Limit(**row["together"]) == Limit(AT_LEAST, 2, 2.0)
    assert row["strength"] == 2.0
    assert row["ratio"] == 1.3
    assert facts["counts"] == {"initial": 1, "cycled": 0, "stored": 0}
    assert facts["compared"] == {s: 6 * 3 * 3 for s in built.SECTIONS}


def test_a_ratio_back_inside_the_band_at_the_limit_together_has_no_star():
    # 1.3 at blur-1, back to 1.0 at blur-2: the section's own limit is still 0.5 (the first
    # failure), the limit together is "at least 2", and at 2 the section's ratio holds
    def conditions(section, name, crack, measure):
        if (section, crack, measure) == ("initial", "hairline", "count") and name == "blur-1":
            return 1.3
        return 1.0

    found = built.readings(conditions)
    single = {"initial": limits.limits(found, ["initial"])}
    row = limits.disagreements(limits.limits(found, TOGETHER), single)["rows"][0]
    assert (row["ratio"], row["holds"]) == (1.0, True)
    assert "| 1.00 at 2 |" in limits.disagreements_markdown(found)


def test_equal_limits_give_no_disagreement():
    found = built.readings()
    single = {s: limits.limits(found, [s]) for s in built.SECTIONS}
    facts = limits.disagreements(limits.limits(found, TOGETHER), single)
    assert facts["rows"] == []
    assert facts["counts"] == {s: 0 for s in built.SECTIONS}


def test_a_section_that_is_laxer_than_the_two_together_is_not_a_disagreement():
    # cycled hairline count 1.6 at blur-1 and blur-2: together (100 + 160) / 200 = 1.3 fails too,
    # so the limit together is 0.5 as the cycled section's own; the initial section's own is laxer.
    def conditions(section, name, crack, measure):
        late = name in ("blur-1", "blur-2")
        return 1.6 if (section, crack, measure) == ("cycled", "hairline", "count") and late else 1.0

    found = built.readings(conditions)
    both = limits.limits(found, TOGETHER)
    single = {s: limits.limits(found, [s]) for s in built.SECTIONS}
    assert limits.disagreements(both, single)["rows"] == []


# ---------------------------------------------------------------- what the request asks


def two_sections_differ():
    """The initial section's hairline count and in-grain area are 1.3 at blur-1 and blur-2, its open
    length 1.3 at blur-2; the cycled section's open area is 1.3 at blur-2 only."""

    def conditions(section, name, crack, measure):
        if section == "initial":
            if (crack, measure) in (("hairline", "count"), ("in_grain", "area_nm2")):
                return 1.3 if name in ("blur-1", "blur-2") else 1.0
            if (crack, measure) == ("open", "length_nm"):
                return 1.3 if name == "blur-2" else 1.0
        if (section, crack, measure) == ("cycled", "open", "area_nm2"):
            return 1.3 if name == "blur-2" else 1.0
        return 1.0

    return built.readings(conditions)


def test_the_limit_asked_for_is_the_stricter_section_alone_with_the_two_together_beside_it():
    found = two_sections_differ()
    blur = limits.asked(found)["blur"]
    # initial: hairline count and in-grain area fail at blur-1 (limit 0.5), open length at blur-2
    # (limit 1); cycled: open area fails at blur-2 (limit 1). The strictest is the initial's 0.5,
    # set by the two cells that reach it. The sums are 1.15 (hairline count, in-grain area) and
    # 1.15 (open length, area): every one holds, so the two together never fail.
    assert Limit(**blur["asked"]) == Limit(AT, 0, 0.5)
    assert blur["set_by"] == [
        {"section": "initial", "crack": "in_grain", "measure": "area_nm2"},
        {"section": "initial", "crack": "hairline", "measure": "count"},
    ]
    assert Limit(**blur["together"]) == Limit(AT_LEAST, 2, 2.0)
    assert blur["together_set_by"] and len(blur["together_set_by"]) == 9
    assert blur["unit"] == "pixels of extra blur"
    assert blur["strengths"] == [0.5, 1.0, 2.0]


def test_the_stored_section_never_sets_the_limit_asked_for_nor_the_request():
    names = limits._single_names()
    weakest = {
        (degrade.STRENGTHS[kind][0] and names[(kind, degrade.STRENGTHS[kind][0])])
        for kind in degrade.STRENGTHS
    }
    finest = built.SIZES[0]

    def stored_fails(section, name, crack, measure):
        return 3.0 if section == "stored" and name in weakest else 1.0

    def stored_fails_pixel(section, size, crack, measure):
        return 3.0 if section == "stored" and size == finest else 1.0

    failing = built.readings(stored_fails, stored_fails_pixel)
    quiet = built.readings()
    # the stored section does fail at the weakest strength of every kind when read alone ...
    own = limits.limits(failing, ["stored"])
    for kind in limits.KINDS:
        assert limits.strictest(own, kind)[0].status == BELOW
    # ... and the limit asked for, and the request, are what they are when its ratios are all 1
    assert limits.asked(failing) == limits.asked(quiet)
    assert limits.request_text(failing) == limits.request_text(quiet)


def test_a_kind_of_fault_nothing_fails_is_at_least_the_strongest_read():
    streaks = limits.asked(two_sections_differ())["streaks"]
    assert Limit(**streaks["asked"]) == Limit(AT_LEAST, 2, 40.0)
    assert streaks["unit"] == "grey levels"


def test_the_pairs_never_enter_a_limit():
    def failing(section, name, crack, measure):
        return 5.0 if "+" in name else 1.0

    found = built.readings(built.one)
    broken = built.readings(failing)
    assert limits.limits(found, TOGETHER) == limits.limits(broken, TOGETHER)
    assert limits.asked(found) == limits.asked(broken)
    assert limits.limits(found, ["initial"]) == limits.limits(broken, ["initial"])
    assert [p["holds"] for p in limits.pairs(found)] == [True, True, True]
    assert [p["holds"] for p in limits.pairs(broken)] == [False, False, False]
    again = built.readings(built.one)
    for section in again["conditions"]["sections"].values():  # nor are they needed for a limit
        for name in [n for n in section["conditions"] if "+" in n]:
            del section["conditions"][name]
    assert limits.limits(again, TOGETHER) == limits.limits(found, TOGETHER)


def test_a_pair_is_shown_as_holding_or_not_and_counts_where_each_part_alone_holds():
    def conditions(section, name, crack, measure):
        if name == "coarsen-45+noise-10" and crack == "open":
            return 0.5  # three cells outside the band; the part noise-10 holds, the coarse part too
        if name == "streaks-20+noise-10" and (crack, measure) == ("hairline", "count"):
            return 1.4  # outside, and streaks-20 is outside too
        if name == "streaks-20" and (crack, measure) == ("hairline", "count"):
            return 1.4
        return 1.0

    found = built.readings(conditions)
    by_name = {p["name"]: p for p in limits.pairs(found)}
    first = by_name["coarsen-45+noise-10"]
    assert (first["cells"], first["outside"], first["outside_each_part_holds"]) == (9, 3, 3)
    assert not first["holds"]
    assert by_name["coarsen-45+blur-1"]["holds"]
    last = by_name["streaks-20+noise-10"]
    assert (last["outside"], last["outside_each_part_holds"]) == (1, 0)
    assert last["steps"] == ["streaks of 20", "noise of 10"]
    assert first["steps"] == ["pixels of 45 nm", "noise of 10"]


def test_the_part_of_a_pair_that_coarsens_is_the_reading_of_coarser_pixels_at_that_size():
    def pixel(section, size, crack, measure):
        return 0.5 if size == "45" and (crack, measure) == ("open", "count") else 1.0

    def conditions(section, name, crack, measure):
        return 0.5 if name == "coarsen-45+blur-1" and (crack, measure) == ("open", "count") else 1.0

    found = built.readings(conditions, pixel)
    pair = {p["name"]: p for p in limits.pairs(found)}["coarsen-45+blur-1"]
    assert (pair["outside"], pair["outside_each_part_holds"]) == (1, 0)  # coarse part fails too


# ---------------------------------------------------------------- the tables, as Markdown

HEAD = (
    "| Kind of fault | in-grain count | in-grain length | in-grain area | hairline count | "
    "hairline length | hairline area | open count | open length | open area |"
)
RULE = "| " + " | ".join(["---"] * 10) + " |"


def row(first: str, *cells: str) -> str:
    return "| " + " | ".join([first, *cells]) + " |"


def test_the_table_of_limits_together_equals_a_hand_made_one():
    # in-grain count: fails at blur-1 (0.5), at noise-5 (below 5) and, in pixels, at 64 nm (45)
    def conditions(section, name, crack, measure):
        if (crack, measure) == ("in_grain", "count") and name in ("blur-1", "blur-2", "noise-5"):
            return 2.0
        if (crack, measure) == ("in_grain", "count") and name.startswith("noise-"):
            return 2.0
        if (crack, measure) == ("open", "area_nm2") and name == "low-contrast-0.75":
            return 0.1
        if name == "coarsen-45+noise-10" and (crack, measure) == ("hairline", "length_nm"):
            return 0.1
        return 1.0

    def pixel(section, size, crack, measure):
        late = size in ("64", "90", "128", "180")
        return 0.5 if (crack, measure) == ("in_grain", "count") and late else 1.0

    shown = limits.together_markdown(built.readings(conditions, pixel))
    expected = [
        HEAD,
        RULE,
        row("Pixel size (nm)", "45", *["at least 180"] * 8),
        row("Blur (pixels of extra blur)", "0.5", *["at least 2"] * 8),
        row("Noise (grey levels)", "below 5", *["at least 20"] * 8),
        row("Low contrast (share)", *["at least 0.75"] * 7, "at least 0.75", "0.5"),
        row("Streaks (grey levels)", *["at least 40"] * 9),
        row("Stripes (grey levels)", *["at least 20"] * 9),
        row("`coarsen-45+noise-10` (a pair, sets no limit)", *["holds"] * 4, "does not hold",
            *["holds"] * 4),
        row("`coarsen-45+blur-1` (a pair, sets no limit)", *["holds"] * 9),
        row("`streaks-20+noise-10` (a pair, sets no limit)", *["holds"] * 9),
    ]  # fmt: skip
    assert shown == "\n".join(expected)


def test_the_table_of_each_sections_own_limits_has_a_row_for_each_section_and_kind():
    found = two_sections_differ()
    lines = limits.own_markdown(found).split("\n")
    assert len(lines) == 2 + 3 * len(limits.KINDS)
    assert lines[2].startswith("| initial | Pixel size (nm) |")
    assert lines[2 + 6].startswith("| cycled | Pixel size (nm) |")
    assert lines[2 + 12].startswith("| stored (shown beside, sets no limit) | Pixel size (nm) |")
    # initial blur: in-grain area (third cell) and hairline count (fourth) fail at blur-1 (limit
    # 0.5); open length (eighth) fails at blur-2 (limit 1)
    cells = ["at least 2"] * 9
    cells[2], cells[3], cells[7] = "0.5", "0.5", "1"
    assert lines[3] == "| initial | Blur (pixels of extra blur) | " + " | ".join(cells) + " |"


def test_the_table_of_disagreements_has_its_counts_first_and_then_each_cell():
    shown = limits.disagreements_markdown(two_sections_differ())
    counts, rows = shown.split("\n\n")
    assert counts.split("\n") == [
        "| Section | Cells where its own limit is stricter | Cells compared |",
        "| --- | --- | --- |",
        "| initial | 3 | 54 |",
        "| cycled | 1 | 54 |",
        "| stored (shown beside, sets no limit) | 0 | 54 |",
    ]
    lines = rows.split("\n")
    assert len(lines) == 2 + 4
    blur = "Blur (pixels of extra blur)"
    assert lines[2] == f"| initial | {blur} | in-grain | area | 0.5 | at least 2 | 1.30* at 2 |"
    assert f"| cycled | {blur} | open | area | 1 | at least 2 | 1.30* at 2 |" in lines


def test_the_table_of_disagreements_says_so_when_there_is_none():
    shown = limits.disagreements_markdown(built.readings())
    assert shown.endswith("No section's own limit is stricter than the limit of the two together.")
    assert "| initial | 0 | 54 |" in shown


def test_the_three_tables_carry_the_names_the_page_and_the_command_use():
    assert (limits.TABLE_LIMITS, limits.TABLE_OWN, limits.TABLE_DISAGREE) == (
        "limits, initial and cycled",
        "limits, each section's own",
        "limits, disagreements",
    )
    names = coarse_reading.TABLE_NAMES
    first = names.index(limits.TABLE_LIMITS)
    assert names[first : first + 3] == (
        limits.TABLE_LIMITS,
        limits.TABLE_OWN,
        limits.TABLE_DISAGREE,
    )
    assert list(limits.tables(built.readings())) == list(names[first : first + 3])


# ---------------------------------------------------------------- the imaging request

NUMBER = re.compile(r"\d+(?:\.\d+)?")


def half_up(value: float, places: int) -> str:
    return str(Decimal(value).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def request_found():
    """Two sections that differ, and a pixel size that fails at 90 nm for hairline length."""

    def pixel(section, size, crack, measure):
        late = size in ("90", "128", "180")
        return 0.5 if (crack, measure) == ("hairline", "length_nm") and late else 1.0

    found = two_sections_differ()
    return {"conditions": found["conditions"], "pixel": built.pixel_result(pixel)}


def allowed_numbers(found: dict) -> set[str]:
    """Every number the request may hold, worked out here from the built files: the band, the
    strengths read, each pair's strengths, the counts of cells that the disagreements and the pairs
    really hold, the pixels across a typical crack (the area over the length of the initial and
    cycled sections, over the size), the mean pixel size of the sharp images and one ratio."""
    out = {str(x) for x in coarse_reading.BAND}
    for values in limits.limits(found, TOGETHER)["strengths"].values():
        out |= {f"{v:g}" for v in values}
    for pair in degrade.PAIRS:
        out |= {f"{strength:g}" for _, strength in pair}
    facts = limits.disagreements(
        limits.limits(found, TOGETHER), {s: limits.limits(found, [s]) for s in TOGETHER}
    )
    out |= {str(v) for d in (facts["counts"], facts["compared"]) for v in d.values()}
    out |= {
        str(p[k])
        for p in limits.pairs(found)
        for k in ("cells", "outside", "outside_each_part_holds")
    }
    nm = [found["pixel"]["sections"][s]["nm_per_px"] for s in TOGETHER]
    out.add(half_up(sum(nm) / len(nm), 1))  # the pixel size of the sharp images
    size = limits.asked(found)[limits.PIXEL]["asked"]["strength"]
    sharp = found["pixel"]["sections"]
    for crack in cracks.CLASSES:
        area = sum(sharp[s]["full_sharpness"][crack]["area_nm2"] for s in TOGETHER)
        length = sum(sharp[s]["full_sharpness"][crack]["length_nm"] for s in TOGETHER)
        out.add(half_up(area / length / size, 1))
    out |= {half_up(r, 2) for r in (1.3, 1.15, 1.0)}
    return out


def test_the_request_begins_with_the_one_line_and_every_number_in_it_comes_from_the_files():
    found = request_found()
    text = limits.request_text(found)
    assert text.split("\n")[0] == "Provisional: limits are simulated."
    assert limits.FIRST_LINE == "Provisional: limits are simulated."
    numbers = NUMBER.findall(text)
    assert len(numbers) > 20
    stray = sorted({n for n in numbers if n not in allowed_numbers(found)})
    assert stray == [], (
        f"numbers in the request that no built file or stated function gives: {stray}"
    )
    assert len(text.split()) <= 450
    assert text.count("\n| --- ") == 1  # one table
    assert "| Fault | Limit asked for | The two sections together |" in text
    assert "| Low contrast (of the way to the mean) | at least 0.75 | at least 0.75 |" in text
    assert "The sharp images have pixels of 22.3 nm." in text
    # the words of the limit asked for are in the table, in the units of each fault
    assert "| Pixel size (nm) | 64 |" in text
    assert "| Blur (pixels of extra blur) | 0.5 | at least 2 |" in text
    assert "| Streaks (grey levels) | at least 40 | at least 40 |" in text


def test_the_request_says_in_words_what_streaks_and_stripes_did_and_what_it_does_not_cover():
    # blur, noise and low contrast fail at their weakest strength here, so that only streaks and
    # stripes are left that never fail
    names = limits._single_names()
    kinds = ("blur", "noise", "low_contrast")
    fails = {names[(kind, degrade.STRENGTHS[kind][0])] for kind in kinds}
    found = request_found()
    found["conditions"] = built.conditions_result(
        lambda section, name, crack, measure: 1.5 if name in fails else 1.0
    )
    text = limits.request_text(found)
    assert "**Not seen to fail.** Streaks and stripes did not fail at any strength read." in text
    assert "not evidence that they never matter" in text
    assert "Beam energy, dose and polishing" in text
    assert "not a worse microscope" in text
    assert "One model and one seed" in text
    assert "to be added" not in text
    assert (
        f"The command that does it is {limits.ARRIVAL_COMMAND}; it does not check streaks." in text
    )
    assert limits.ARRIVAL_COMMAND == "`errorbudget accept <image> --nm-per-px <size>`"
    assert text.count("\n- ") == 3  # one sentence for each pair
    assert text.endswith("\n") and not text.endswith("\n\n")


def test_the_request_counts_the_disagreements_of_each_section_and_gives_one_example():
    text = limits.request_text(request_found())
    assert "initial 3 of 54, cycled 1 of 54" in text
    # the widest gap is the initial section's in-grain area (limit 0.5 against at least 2)
    assert (
        "in the initial section, blur (pixels of extra blur), in-grain area: its own limit is 0.5 "
        "against at least 2 for the two together, and at 2 its ratio is 1.30"
    ) in text


def test_the_request_gives_the_pixels_across_a_typical_crack_by_the_stated_function():
    text = limits.request_text(request_found())
    # the limit asked for is 64 nm; areas over lengths at full sharpness are 20, 30 and 40 nm
    expected = ", ".join(
        f"{n} {half_up(w / 64, 1)}" for n, w in (("in-grain", 20), ("hairline", 30), ("open", 40))
    )
    assert "At 64 nm, a typical crack" in text
    assert expected in text
    assert half_up(30 / 64, 1) == "0.5"


def test_a_request_where_the_finest_size_fails_names_that_size_as_the_one_that_failed():
    def pixel(section, size, crack, measure):
        return 0.5 if (crack, measure) == ("hairline", "count") else 1.0

    found = {"conditions": built.conditions_result(), "pixel": built.pixel_result(pixel)}
    text = limits.request_text(found)
    assert "| Pixel size (nm) | below 32 |" in text
    assert "At 32 nm (the finest size read, which already failed), a typical crack" in text


def test_a_request_where_no_size_fails_asks_for_at_least_the_coarsest_read_and_no_more():
    text = limits.request_text({"conditions": built.conditions_result(),
                                "pixel": built.pixel_result()})  # fmt: skip
    assert "| Pixel size (nm) | at least 180 |" in text
    assert "At 180 nm (the coarsest size read), a typical crack" in text
    assert "182" not in text


def test_the_request_refuses_a_reading_made_another_way():
    found = request_found()
    found["conditions"]["length"] = "2026-12-20"
    with pytest.raises(ValueError, match="length"):
        limits.request_text(found)


# ---------------------------------------------------------------- the files and the command


def test_the_readings_refuse_a_missing_file_a_different_length_and_a_different_seed(tmp_path):
    built.lay(tmp_path)
    found, _ = limits.load(tmp_path)  # built the right way: accepted
    assert found["conditions"]["seed"] == 0
    (tmp_path / "coarsen-read.json").unlink()
    with pytest.raises(FileNotFoundError, match="coarsen-read.json"):
        limits.load(tmp_path)
    (tmp_path / "conditions-read.json").unlink()
    with pytest.raises(FileNotFoundError, match="conditions-read.json, coarsen-read.json"):
        limits.load(tmp_path)

    other = built.readings()
    other["conditions"]["length"] = "2026-12-20"
    built.lay(tmp_path, other)
    with pytest.raises(ValueError, match="length 2026-12-20"):
        limits.load(tmp_path)

    other = built.readings()
    other["conditions"] = built.conditions_result(seed=1)
    built.lay(tmp_path, other)
    with pytest.raises(ValueError, match="seed 1"):
        limits.load(tmp_path)

    other = built.readings()
    other["pixel"]["length"] = "2026-12-20"
    built.lay(tmp_path, other)
    with pytest.raises(ValueError, match="coarsen-read.json was read with the length"):
        limits.load(tmp_path)


def test_a_conditions_file_that_records_the_default_length_is_accepted(tmp_path):
    other = built.readings()
    other["conditions"]["length"] = "2026-12-18"
    built.lay(tmp_path, other)
    limits.load(tmp_path)


def test_a_file_that_is_not_the_record_of_a_finished_run_is_refused(tmp_path):
    built.lay(tmp_path)
    path = tmp_path / "conditions-read.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    record["exit_code"] = 1
    path.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError, match="not the record of a finished run"):
        limits.load(tmp_path)


def run_in(monkeypatch, folder: Path, *argv: str) -> int:
    monkeypatch.setattr(paths, "RESULTS", folder)
    return cli.main(list(argv))


def test_the_command_refuses_with_a_sentence_and_writes_nothing(monkeypatch, tmp_path, capsys):
    assert run_in(monkeypatch, tmp_path, "limits") == 1  # nothing there
    assert "no results file conditions-read.json, coarsen-read.json" in capsys.readouterr().err
    other = built.readings()
    other["conditions"]["length"] = "2026-12-20"
    built.lay(tmp_path, other)
    assert run_in(monkeypatch, tmp_path, "limits") == 1
    assert "length 2026-12-20" in capsys.readouterr().err
    assert run_in(monkeypatch, tmp_path, "limits", "--record") == 1
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "coarsen-read.json",
        "conditions-read.json",
    ]
    assert run_in(monkeypatch, tmp_path, "imaging-request") == 1
    assert "length 2026-12-20" in capsys.readouterr().err


def test_the_command_prints_the_limits_and_writes_nothing_without_record(
    monkeypatch, tmp_path, capsys
):
    built.lay(tmp_path, two_sections_differ() | {"pixel": built.pixel_result()})
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert run_in(monkeypatch, tmp_path, "limits") == 0
    shown = capsys.readouterr().out
    assert shown.startswith("Limits for imaging")
    assert "Blur (pixels of extra blur)" in shown
    assert "asked 0.5" in shown and "together at least 2" in shown
    assert "<!--" not in shown  # printed as tables, not marked for a page
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


def test_the_command_with_record_writes_limits_json_through_the_recorder(monkeypatch, tmp_path):
    built.lay(tmp_path, two_sections_differ() | {"pixel": built.pixel_result()})
    assert run_in(monkeypatch, tmp_path, "limits", "--record") == 0
    record = json.loads((tmp_path / "limits.json").read_text(encoding="utf-8"))
    assert record["exit_code"] == 0
    assert record["command"] == "errorbudget limits --record"
    result = record["result"]
    assert set(result["kinds"]) == set(limits.KINDS)
    blur = result["kinds"]["blur"]
    assert blur["asked"] == {"status": "at", "index": 0, "strength": 0.5}
    assert blur["unit"] == "pixels of extra blur"
    assert {(s["section"], s["crack"], s["measure"]) for s in blur["set_by"]} == {
        ("initial", "in_grain", "area_nm2"),
        ("initial", "hairline", "count"),
    }
    assert result["sources"]["conditions-read.json"] == {
        "commit": "a" * 40,
        "output_sha256": "c" + "0" * 63,
    }
    assert result["sources"]["coarsen-read.json"]["output_sha256"] == "c" + "0" * 63
    assert result["band"] == [0.75, 1.25]
    assert result["sections"] == ["initial", "cycled"]
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "coarsen-read.json",
        "conditions-read.json",
        "limits.json",
    ]


def test_the_limits_file_is_refused_for_an_input_that_records_no_commit(monkeypatch, tmp_path):
    built.lay(tmp_path, commit=None)  # results only, as the table tests lay them
    assert run_in(monkeypatch, tmp_path, "limits") == 0  # printing needs only the readings
    assert run_in(monkeypatch, tmp_path, "limits", "--record") == 1
    assert not (tmp_path / "limits.json").exists()


def test_the_imaging_request_command_prints_or_writes_outside_the_results_folder(
    monkeypatch, tmp_path, capsys
):
    results = tmp_path / "results"
    results.mkdir()
    built.lay(results, request_found())
    assert run_in(monkeypatch, results, "imaging-request") == 0
    shown = capsys.readouterr().out
    assert shown == limits.request_text(request_found())
    out = tmp_path / "request.md"
    assert run_in(monkeypatch, results, "imaging-request", "--out", str(out)) == 0
    assert out.read_bytes() == shown.encode("utf-8")
    assert capsys.readouterr().out == ""
    before = sorted(p.name for p in results.rglob("*"))
    for inside in (results / "request.md", results / "runs" / ".." / "request.md"):
        assert run_in(monkeypatch, results, "imaging-request", "--out", str(inside)) == 1
    assert "results folder" in capsys.readouterr().err
    assert sorted(p.name for p in results.rglob("*")) == before


def test_the_imaging_request_does_not_need_limits_json(monkeypatch, tmp_path, capsys):
    built.lay(tmp_path, request_found())
    assert not (tmp_path / "limits.json").exists()
    assert run_in(monkeypatch, tmp_path, "imaging-request") == 0
    assert not (tmp_path / "limits.json").exists()


# ---------------------------------------------------------------- the page beside the real files

REQUEST = Path(__file__).resolve().parents[1] / "docs" / "imaging-request.md"


def real_found() -> dict:
    try:
        found, _ = limits.load()
    except FileNotFoundError as missing:
        pytest.skip(f"a results file is not here: {missing}")
    return found


def test_the_request_page_is_the_commands_output_on_the_real_files_byte_for_byte():
    made = limits.request_text(real_found())
    assert REQUEST.read_bytes() == made.encode("utf-8")


def test_the_request_page_is_one_page_that_begins_as_the_rule_says():
    text = REQUEST.read_text(encoding="utf-8")
    assert text.split("\n")[0] == "Provisional: limits are simulated."
    assert len(text.split()) <= 450
