"""Known answers for the command that writes the result tables of docs/image-quality.md.

No trained weights, no images and no graphics card: every results file here is built by hand under
pytest's temporary folder, with numbers small enough to work out in the comment beside them. Three
things are tested: that each table equals a hand-made one on built files, that the total over the
initial and cycled sections is a ratio of sums (never a mean of ratios), and that the command
writes nothing into the results folder. The tests that put the page beside the real results files
are at the end and are skipped, with a reason, where a file is not there.
"""

import json
import re
from pathlib import Path

import built_limits
import pytest
from test_transitions import moves_found

from errorbudget import cli, coarse_reading, cracks, look_alikes, paths
from errorbudget.coarse_reading import (
    against_full_sharpness,
    compare_conditions,
    comparison_markdown,
    conditions_markdown,
    conditions_over,
    labels_markdown,
    marked,
    result_tables,
    retrained_markdown,
    score_both,
    scored_markdown,
    two,
)

KEYS = ("count", "length_nm", "area_nm2")
HEAD = (
    "| Condition | in-grain count | in-grain length | in-grain area | hairline count | "
    "hairline length | hairline area | open count | open length | open area |"
)
RULE = "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"


def made(in_grain, hairline, open_) -> dict:
    """Totals as a reading stores them: for each class, count, length and area."""
    return {
        name: dict(zip(KEYS, (float(v) for v in values), strict=True))
        for name, values in zip(cracks.CLASSES, (in_grain, hairline, open_), strict=True)
    }


# ---------------------------------------------------------------- rounding


@pytest.mark.parametrize(
    ("value", "shown"),
    [
        (0.125, "0.13"),  # exactly half in binary: away from zero, not to the even digit
        (0.875, "0.88"),
        (1.125, "1.13"),
        (2.675, "2.67"),  # 2.675 is stored a little below, so it is not a half
        (1.005, "1.00"),
        (0.75, "0.75"),
        (1.0, "1.00"),
        (0.0, "0.00"),
        (12.0, "12.00"),
    ],
)
def test_a_figure_is_shown_with_two_decimals_half_away_from_zero(value, shown):
    assert two(value) == shown


# ---------------------------------------------------------------- the conditions, built


def entry(full: dict, totals: dict, *cut: float) -> dict:
    out = {"totals": totals, "against_full_sharpness": against_full_sharpness(full, totals)}
    if cut:
        out["share_cut_off"] = list(cut)
    return out


FULL = {
    "initial": made((10, 100, 1000), (20, 200, 2000), (0, 0, 0)),
    "cycled": made((30, 300, 3000), (60, 600, 6000), (0, 0, 0)),
    "stored": made((7, 70, 700), (7, 70, 700), (7, 70, 700)),
}
BLUR = {  # condition `blur-1` in each section
    "initial": made((20, 200, 1000), (10, 100, 1500), (5, 5, 5)),
    "cycled": made((34, 340, 3000), (66, 660, 7500), (0, 0, 0)),
    "stored": made((700, 7000, 70000), (700, 7000, 70000), (700, 7000, 70000)),
}
SHARES = {"blur-1": [0.0], "noise-10": [0.25], "coarsen-45+noise-10": [0.0, 0.1234]}


def conditions_found(blur=None) -> dict:
    """A conditions result in the layout of results/conditions-read.json, for three sections."""
    blur = BLUR if blur is None else blur
    sections = {}
    for name, full in FULL.items():
        later = {
            "blur-1": entry(full, blur[name], *SHARES["blur-1"]),
            "noise-10": entry(full, full, *SHARES["noise-10"]),
            "coarsen-45+noise-10": entry(full, full, *SHARES["coarsen-45+noise-10"]),
        }
        sections[name] = {"tiles_used": 3, "full_sharpness": full, "conditions": later}
    return {"seed": 0, "conditions_read": list(SHARES), "sections": sections}


def test_the_total_over_two_sections_is_the_ratio_of_their_totals_not_the_mean_of_their_ratios():
    found = conditions_found()
    both = conditions_over(found, ["initial", "cycled"])
    assert both["sections"] == ["initial", "cycled"]
    # in-grain count under blur-1: (20 + 34) / (10 + 30) = 1.35; the mean of 20/10 and 34/30 is
    # 1.5667, and hairline count (10 + 66) / (20 + 60) = 0.95 against a mean of (0.5 + 1.1) / 2.
    ratios = both["conditions"]["blur-1"]["against_full_sharpness"]
    assert ratios["in_grain"]["count"]["ratio"] == pytest.approx(54 / 40)
    assert ratios["hairline"]["count"]["ratio"] == pytest.approx(76 / 80)
    assert ratios["in_grain"]["count"]["ratio"] != pytest.approx((20 / 10 + 34 / 30) / 2)
    assert ratios["hairline"]["count"]["ratio"] != pytest.approx((10 / 20 + 66 / 60) / 2)
    assert ratios["in_grain"]["count"]["holds"] is False
    assert ratios["hairline"]["count"]["holds"] is True
    # the totals themselves are the sums of the sections' totals, and no more
    assert both["conditions"]["blur-1"]["totals"]["in_grain"] == {
        "count": 54.0,
        "length_nm": 540.0,
        "area_nm2": 4000.0,
    }
    assert both["full_sharpness"]["hairline"]["area_nm2"] == 8000.0


def test_the_stored_section_is_not_in_the_total_over_the_other_two():
    both = conditions_over(conditions_found(), ["initial", "cycled"])
    assert both["full_sharpness"]["open"]["count"] == 0.0  # the stored section's 7 is not in it
    ratios = both["conditions"]["blur-1"]["against_full_sharpness"]["open"]
    assert ratios["count"] == {"ratio": None, "holds": False}


@pytest.mark.parametrize(
    "named", [[], ["initial", "initial"], ["initial", "elsewhere"], ["cycled", "stored", "x"]]
)
def test_the_sections_summed_are_named_once_each_and_must_be_in_the_result(named):
    with pytest.raises(ValueError, match="section"):
        conditions_over(conditions_found(), named)


def test_the_sections_are_added_in_the_order_of_the_project_not_the_order_asked():
    found = conditions_found()
    assert conditions_over(found, ["cycled", "initial"]) == conditions_over(
        found, ["initial", "cycled"]
    )


def test_the_table_over_initial_and_cycled_equals_a_hand_made_one():
    both = conditions_over(conditions_found(), ["initial", "cycled"])
    assert conditions_markdown(both["conditions"]) == "\n".join(
        [
            HEAD,
            RULE,
            # blur-1: in-grain 54/40, 540/400, 4000/4000; hairline 76/80, 760/800, 9000/8000
            # (1.125, a half, shown 1.13); open has no cracks at full sharpness here
            "| `blur-1` | 1.35* | 1.35* | 1.00 | 0.95 | 0.95 | 1.13 | n/a | n/a | n/a |",
            "| `noise-10` | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | n/a | n/a | n/a |",
            "| `coarsen-45+noise-10` | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | n/a | n/a | n/a |",
        ]
    )


def test_the_table_of_one_section_has_the_share_cut_off_at_each_step():
    section = conditions_found()["sections"]["initial"]["conditions"]
    assert conditions_markdown(section) == "\n".join(
        [
            HEAD[:-1] + "| Cut off at black or white, per step |",
            RULE + " --- |",
            # blur-1 in the initial section: in-grain 2.00, 2.00, 1.00; hairline 0.50, 0.50, 0.75
            # (on the edge of the band: holds, no star); open has none at full sharpness
            "| `blur-1` | 2.00* | 2.00* | 1.00 | 0.50* | 0.50* | 0.75 | n/a | n/a | n/a | 0.0% |",
            "| `noise-10` | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | n/a | n/a | n/a | 25.0% |",
            "| `coarsen-45+noise-10` | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | n/a | n/a | n/a"
            " | 0.0% / 12.3% |",
        ]
    )


def test_a_ratio_on_either_edge_of_the_band_has_no_star_and_just_outside_it_has_one():
    full = made((100, 100, 100), (100, 100, 100), (100, 100, 100))
    totals = made((75, 125, 74), (126, 100, 100), (100, 100, 100))
    shown = conditions_markdown({"x": entry(full, totals)}).splitlines()[-1]
    assert shown == "| `x` | 0.75 | 1.25 | 0.74* | 1.26* | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |"


# ---------------------------------------------------------------- Prediction 2, built

GRID = ["full sharpness", "32", "45", "64", "90", "128", "180"]
OUT_AT_64 = [100, 100, 100, 70, 70, 70, 70]  # holds to 45 nm
OUT_AT_128 = [100, 100, 100, 100, 100, 70, 70]  # holds to 90 nm
OUT_AT_32 = [100, 70, 70, 70, 70, 70, 70]  # fails at the first size: full sharpness


def scored_types() -> dict:
    ways = {
        "in_grain": {"area": OUT_AT_64, "length": OUT_AT_128},
        "hairline": {"area": OUT_AT_64, "length": OUT_AT_32},
        "open": {"area": [0] * 7, "length": [0] * 7},
    }
    return score_both({"average": ways, "sample": ways})["average"]["types"]


def test_the_scored_table_equals_a_hand_made_one():
    assert scored_markdown(scored_types(), GRID) == "\n".join(
        [
            "| Crack type | Quantity | 32 | 45 | 64 | 90 | 128 | 180 | Limit (nm) |"
            " Length's limit beyond area's, in steps | Passes |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
            # length holds to 90 nm and area to 45 nm: two steps, so it passes
            "| in-grain | length | 1.00 | 1.00 | 1.00 | 1.00 | 0.70 | 0.70 | 90 |  |  |",
            "| in-grain | area | 1.00 | 1.00 | 0.70 | 0.70 | 0.70 | 0.70 | 45 | 2 | yes |",
            # length fails at the first size: its limit is full sharpness, two steps below area's
            "| hairline | length | 0.70 | 0.70 | 0.70 | 0.70 | 0.70 | 0.70 | full sharpness"
            " |  |  |",
            "| hairline | area | 1.00 | 1.00 | 0.70 | 0.70 | 0.70 | 0.70 | 45 | -2 | no |",
            # no cracks at full sharpness: no ratio, no limit, no step count
            "| open | length | n/a | n/a | n/a | n/a | n/a | n/a | n/a |  |  |",
            "| open | area | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | no |",
        ]
    )


# ---------------------------------------------------------------- the labels against themselves


def label_file(section: str, full: tuple, average: dict, sample: dict) -> dict:
    """A file in the layout of results/coarsen-initial.json, with three pixel sizes."""

    def at(values):
        return {
            size: {"length_nm": float(length), "area_nm2": float(area)}
            for size, (length, area) in values.items()
        }

    classes = {}
    for name in cracks.CLASSES:
        classes[name] = {"average": at(average[name]), "sample": at(sample[name])}
    sharp = {
        name: {"length_nm": float(full[i][0]), "area_nm2": float(full[i][1])}
        for i, name in enumerate(cracks.CLASSES)
    }
    return {"section": section, "pixel_nm": [32.0, 45.0, 64.0], "full_sharpness": sharp,
            "classes": classes}  # fmt: skip


def label_files() -> dict:
    """In-grain length is 100 and 300 in two sections at full sharpness; coarsened it is 100 and
    300, then 45 and 255, then 20 and 180: sums 400, 300, 200 over 400, so ratios 1, 0.75, 0.5, and
    the mean of the sections' ratios would be 1, 0.65, 0.4. Hairline is 1.5 times at every size."""
    at = {
        "initial": (
            {
                "in_grain": {"32": (100, 1000), "45": (45, 1000), "64": (20, 1000)},
                "hairline": {"32": (150, 1500), "45": (150, 1500), "64": (150, 1500)},
                "open": {"32": (0, 0), "45": (0, 0), "64": (0, 0)},
            },
            ((100, 1000), (100, 1000), (0, 0)),
        ),
        "cycled": (
            {
                "in_grain": {"32": (300, 3000), "45": (255, 3000), "64": (180, 3000)},
                "hairline": {"32": (450, 4500), "45": (450, 4500), "64": (450, 4500)},
                "open": {"32": (0, 0), "45": (0, 0), "64": (0, 0)},
            },
            ((300, 3000), (300, 3000), (0, 0)),
        ),
    }
    same = {
        n: {s: (v[0], v[1]) for s, v in zip(("32", "45", "64"), [full] * 3, strict=True)}
        for n, full in zip(cracks.CLASSES, [(100, 1000)] * 3, strict=True)
    }
    out = {}
    for section, (average, full) in at.items():
        scale = 1 if section == "initial" else 3
        sample = {n: {s: (v[0] * scale, v[1] * scale) for s, v in same[n].items()} for n in same}
        out[section] = label_file(section, full, average, sample)
    return out


def test_the_label_table_sums_the_sections_before_it_divides_and_gives_each_limit():
    assert labels_markdown(label_files(), "average") == "\n".join(
        [
            "| Crack type | Quantity | 32 | 45 | 64 | Limit (nm) |",
            "| --- | --- | --- | --- | --- | --- |",
            # in-grain length: 400, 300, 200 over 400. 0.75 holds, 0.5 does not: limit 45 nm
            "| in-grain | length | 1.00 | 0.75 | 0.50 | 45 |",
            # in-grain area never changes: it never fails, so the limit is the last size
            "| in-grain | area | 1.00 | 1.00 | 1.00 | 64 |",
            # hairline is 1.5 times at every size: it fails at the first size
            "| hairline | length | 1.50 | 1.50 | 1.50 | full sharpness |",
            "| hairline | area | 1.50 | 1.50 | 1.50 | full sharpness |",
            "| open | length | n/a | n/a | n/a | n/a |",
            "| open | area | n/a | n/a | n/a | n/a |",
        ]
    )


def test_the_label_table_for_sampling_uses_the_sampling_totals():
    # sampling totals are 100 and 300 in length and 100 and 300 per class at full: ratios of 1
    shown = labels_markdown(label_files(), "sample").splitlines()
    assert shown[2] == "| in-grain | length | 1.00 | 1.00 | 1.00 | 64 |"


def test_a_way_that_is_not_averaging_or_sampling_is_refused():
    with pytest.raises(ValueError, match="way"):
        labels_markdown(label_files(), "nearest")


# ---------------------------------------------------------------- the retrained reading, built

SIZES_RETRAINED = ("45", "90")
SCORED_AT = {  # the scored reading, averaging, at 45 and at 90 nm (the same numbers at both)
    "initial": made((10, 100, 500), (20, 200, 2000), (0, 0, 0)),
    "cycled": FULL["cycled"],
    "stored": made((7, 70, 700), (7, 70, 700), (14, 70, 700)),
}
RETRAINED_AT = {
    "initial": made((12, 120, 1200), (18, 180, 1800), (0, 0, 0)),
    "cycled": made((32, 320, 3200), (62, 620, 6200), (0, 0, 0)),
}


def retrained_found() -> dict:
    scored = {}
    for section, full in FULL.items():
        coarse = {key: SCORED_AT[section] for key in SIZES_RETRAINED}
        scored[section] = {"full_sharpness": full, "coarsened": {"average": coarse, "sample": {}}}
    sections: dict = {}
    over: dict = {}
    for key in SIZES_RETRAINED:
        for section, totals in RETRAINED_AT.items():
            sections.setdefault(section, {})[key] = {
                "status": "read",
                "totals": totals,
                "against_full_sharpness": against_full_sharpness(FULL[section], totals),
            }
        sections.setdefault("stored", {})[key] = {"status": "no model"}
        full = coarse_reading._sum([FULL["initial"], FULL["cycled"]])
        mine = coarse_reading._sum(list(RETRAINED_AT.values()))
        over[key] = {
            "status": "read",
            "sections": ["initial", "cycled"],
            "totals": mine,
            "against_full_sharpness": against_full_sharpness(full, mine),
        }
    return {
        "pixel_nm": [32.0, 45.0, 64.0, 90.0, 128.0, 180.0],
        "sections": scored,
        "retrained": {
            "seed": 0,
            "pixel_nm": [45.0, 90.0],
            "sections": sections,
            "over_sections": over,
        },
    }


NONE = " n/a n/a n/a"


def test_the_retrained_table_sets_each_row_beside_the_scored_reading_of_the_same_sections():
    def row(reading: str, sections: str, size: str, cells: str) -> str:
        return "| " + " | ".join([reading, sections, size, *cells.split(" ")]).rstrip() + " |"

    rows = []
    for size in SIZES_RETRAINED:
        scored = "Scored reading, enlarged back"
        rows += [
            # initial: retrained 12/10, 120/100, 1200/1000 and 18/20, 180/200, 1800/2000; scored
            # area of in-grain 500/1000 = 0.5, outside the band
            row("Retrained", "initial", size, "1.20 1.20 1.20 0.90 0.90 0.90" + NONE),
            row(scored, "initial", size, "1.00 1.00 0.50* 1.00 1.00 1.00" + NONE),
            # cycled: 32/30 and 62/60 are 1.07 and 1.03; the scored reading is its full sharpness
            row("Retrained", "cycled", size, "1.07 1.07 1.07 1.03 1.03 1.03" + NONE),
            row(scored, "cycled", size, "1.00 1.00 1.00 1.00 1.00 1.00" + NONE),
            # the stored section has no retrained model; its scored count is 14 over 7
            f"| Retrained | stored | {size} | no model |" + "  |" * 8,
            row(scored, "stored", size, "1.00 1.00 1.00 1.00 1.00 1.00 2.00* 1.00 1.00"),
            # the two sections together: 44/40 = 1.1 and 80/80 = 1.0; scored area 3500/4000 = 0.875
            row("Retrained", "initial and cycled", size, "1.10 1.10 1.10 1.00 1.00 1.00" + NONE),
            row(scored, "initial and cycled", size, "1.00 1.00 0.88 1.00 1.00 1.00" + NONE),
            # all three: in-grain area 4200/4700 = 0.89, open count 14/7
            row(
                scored, "all three sections", size, "1.00 1.00 0.89 1.00 1.00 1.00 2.00* 1.00 1.00"
            ),
        ]
    head = (
        "| Reading | Sections | Pixel size (nm) | in-grain count | in-grain length |"
        " in-grain area | hairline count | hairline length | hairline area | open count |"
        " open length | open area |"
    )
    rule = "| --- " * 12 + "|"
    assert retrained_markdown(retrained_found()) == "\n".join([head, rule, *rows])


# ---------------------------------------------------------------- the two readings compared


def changed(found: dict) -> dict:
    """The same reading with the length measured the other way: three lengths differ, one of them
    so far that a ratio leaves the band."""
    other = json.loads(json.dumps(found))
    other["length"] = "2026-12-20"
    for section, condition, crack, new in [
        ("initial", "blur-1", "in_grain", 210.0),  # 200 -> 210: ratio 2.0 -> 2.1
        ("cycled", "blur-1", "hairline", 440.0),  # 660 -> 440: 1.1 -> 0.7333, leaves the band
        ("cycled", "noise-10", "in_grain", 270.0),  # 300 -> 270: 1.0 -> 0.9
    ]:
        part = other["sections"][section]
        full = part["full_sharpness"]
        cond = part["conditions"][condition]
        cond["totals"][crack]["length_nm"] = new
        cond["against_full_sharpness"] = against_full_sharpness(full, cond["totals"])
    return other


def test_the_comparison_names_what_differs_the_largest_change_and_the_ratios_that_cross():
    first = conditions_found()
    facts = compare_conditions(first, changed(first))
    # a total's length, a ratio of it, and (the one that leaves the band) whether it holds
    assert facts["differing"] == ["holds of length_nm", "length_nm", "ratio of length_nm"]
    assert facts["only_in_second"] == ["length"]
    assert facts["largest"]["section"] == "cycled"
    assert facts["largest"]["condition"] == "blur-1"
    assert facts["largest"]["crack"] == "hairline"
    assert facts["largest"]["measure"] == "length_nm"
    assert facts["largest"]["change"] == pytest.approx(1.1 - 440 / 600)
    assert facts["largest"]["from"] == pytest.approx(1.1)
    assert facts["largest"]["to"] == pytest.approx(440 / 600)
    # the cycled section's hairline length leaves the band; so does the total of the two sections
    # (760 / 800 = 0.95 before; 540 / 800 = 0.675 after)
    assert [(c["section"], c["condition"], c["crack"]) for c in facts["crossings"]] == [
        ("cycled", "blur-1", "hairline"),
        ("initial and cycled", "blur-1", "hairline"),
    ]
    assert facts["crossings"][0]["from"] == pytest.approx(1.1)
    assert facts["crossings"][0]["to"] == pytest.approx(440 / 600)


def test_two_identical_readings_differ_in_nothing():
    first = conditions_found()
    facts = compare_conditions(first, json.loads(json.dumps(first)))
    assert facts["differing"] == []
    assert facts["only_in_second"] == []
    assert facts["largest"]["change"] == 0.0
    assert facts["crossings"] == []


def test_the_comparison_leaves_out_the_total_the_file_holds_over_all_three_sections():
    def over(ratio: float, holds: bool) -> dict:
        ratios = {"ratio": ratio, "holds": holds}
        return {
            "sections": ["initial", "cycled", "stored"],
            "conditions": {
                "blur-1": {"against_full_sharpness": {"in_grain": {"length_nm": ratios}}}
            },
        }

    first = conditions_found()
    first["over_sections"] = over(1.0, True)
    second = changed(first)
    second["over_sections"] = over(9.0, False)  # a change of 8 and a ratio leaving the band
    facts = compare_conditions(first, second)
    assert facts["largest"]["change"] < 1  # the change of 8 is not looked at
    assert len(facts["crossings"]) == 2  # the two of the sections, not a third
    assert "ratio of length_nm" in facts["differing"]  # though the file's own entry does differ


def test_the_names_the_command_spells_out_are_the_ones_the_module_makes():
    assert cli.TABLES == coarse_reading.TABLE_NAMES


def test_the_comparison_table_equals_a_hand_made_one():
    first = conditions_found()
    shown = comparison_markdown(compare_conditions(first, changed(first)))
    assert shown == "\n".join(
        [
            "| What was compared | Result |",
            "| --- | --- |",
            "| Entries that differ | `holds of length_nm`; `length_nm`; `ratio of length_nm` |",
            "| Entries in one file only | `length` |",
            "| Ratios compared | 81 |",
            "| Ratios that differ | 6 |",
            "| Largest change of a ratio | 0.367, from 1.10 to 0.73: cycled section, `blur-1`,"
            " hairline, length |",
            "| Ratios that move across the band | cycled section, `blur-1`, hairline, length,"
            " from 1.10 to 0.73; initial and cycled sections, `blur-1`, hairline, length,"
            " from 0.95 to 0.68 |",
        ]
    )


def test_the_comparison_table_says_none_where_nothing_differs_or_crosses():
    first = conditions_found()
    shown = comparison_markdown(compare_conditions(first, json.loads(json.dumps(first))))
    assert "| Entries that differ | none |" in shown
    assert "| Entries in one file only | none |" in shown
    assert "| Ratios that move across the band | none |" in shown
    assert "| Largest change of a ratio | 0.000 |" in shown


# ---------------------------------------------------------------- the command


def completed(found: dict) -> dict:
    """The built reading with each condition of the fixed list that it lacks added, as the
    reading of a section that is no different from its reading at full sharpness. The limits are
    made from the whole list, so the files the command reads must hold all of it."""
    out = json.loads(json.dumps(found))
    for part in out["sections"].values():
        full = part["full_sharpness"]
        part["conditions"] = {
            name: part["conditions"].get(name) or entry(full, full)
            for name in built_limits.CONDITIONS
        }
    out["conditions_read"] = list(built_limits.CONDITIONS)
    return out


def lay_results(folder: Path) -> None:
    """Every results file the tables are made from, built, in the layout the commands write."""

    def write(name: str, result: dict) -> None:
        (folder / name).write_text(json.dumps({"result": result}), encoding="utf-8")

    first = completed(conditions_found())
    write("conditions-read.json", first)
    write("conditions-read-length-2026-12-20.json", changed(first))
    write("coarsen-read.json", {**built_limits.pixel_result(), "grid": GRID, "score": score_both(
        {"average": {n: scored_types_values(n) for n in cracks.CLASSES},
         "sample": {n: scored_types_values(n) for n in cracks.CLASSES}})})  # fmt: skip
    write("coarsen-read-retrained.json", retrained_found())
    for section, result in label_files().items():
        write(f"coarsen-{section}.json", result)
    write("coarsen-stored.json", {**label_files()["initial"], "section": "stored"})


def scored_types_values(name: str) -> dict:
    return {
        "in_grain": {"area": OUT_AT_64, "length": OUT_AT_128},
        "hairline": {"area": OUT_AT_64, "length": OUT_AT_32},
        "open": {"area": [0] * 7, "length": [0] * 7},
    }[name]


NAMES = coarse_reading.TABLE_NAMES


def test_there_is_one_table_for_each_name_and_the_names_are_those_the_page_uses():
    assert NAMES == (
        "prediction 2, scored, averaging",
        "prediction 2, beside, sampling",
        "labels against themselves, averaging",
        "labels against themselves, sampling",
        "retrained, beside the scored reading",
        "conditions, initial and cycled",
        "conditions, initial",
        "conditions, cycled",
        "conditions, stored",
        "conditions, corrected length compared",
        "detection, share found under each condition",
        "detection, limits for being found",
        "second image, pore area under each condition",
        "limits, initial and cycled",
        "limits, each section's own",
        "limits, disagreements",
        "limits in pixels across the crack",
        "typical crack width, each section",
        "look-alikes, each kind and size band",
        "crack types under each reading",
    )


def test_every_table_is_made_from_the_files_and_none_from_anything_else(tmp_path):
    lay_results(tmp_path)
    made_ = result_tables(tmp_path)
    assert tuple(made_) == NAMES
    assert made_["conditions, initial and cycled"] == conditions_markdown(
        conditions_over(completed(conditions_found()), ["initial", "cycled"])["conditions"]
    )
    assert made_["conditions, stored"] == conditions_markdown(
        completed(conditions_found())["sections"]["stored"]["conditions"]
    )
    assert made_["prediction 2, beside, sampling"].count("\n") == 7


def test_a_missing_results_file_is_named_and_nothing_is_made(tmp_path):
    lay_results(tmp_path)
    (tmp_path / "coarsen-cycled.json").unlink()
    with pytest.raises(FileNotFoundError, match="coarsen-cycled.json"):
        result_tables(tmp_path)


def test_a_table_is_marked_with_its_name_and_the_whole_output_is_each_one_marked():
    shown = marked({"a b": "| x |\n| y |", "c": "| z |"})
    assert shown == (
        "<!-- table: a b -->\n| x |\n| y |\n<!-- end table -->\n\n"
        "<!-- table: c -->\n| z |\n<!-- end table -->\n"
    )


def test_the_command_prints_the_marked_tables_and_writes_nothing_into_the_results_folder(
    monkeypatch, tmp_path, capsys
):
    lay_results(tmp_path)
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert cli.main(["result-tables"]) == 0
    shown = capsys.readouterr().out
    assert shown == marked(result_tables(tmp_path))
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


def test_the_command_can_print_one_table_and_only_that_one(monkeypatch, tmp_path, capsys):
    lay_results(tmp_path)
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    assert cli.main(["result-tables", "--only", "conditions, stored"]) == 0
    shown = capsys.readouterr().out
    assert shown == marked({"conditions, stored": result_tables(tmp_path)["conditions, stored"]})


def test_the_command_writes_to_a_file_outside_the_results_folder(monkeypatch, tmp_path):
    results = tmp_path / "results"
    results.mkdir()
    lay_results(results)
    monkeypatch.setattr(paths, "RESULTS", results)
    out = tmp_path / "tables.md"
    assert cli.main(["result-tables", "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == marked(result_tables(results))


def test_the_command_refuses_a_file_inside_the_results_folder(monkeypatch, tmp_path, capsys):
    lay_results(tmp_path)
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    before = sorted(p.name for p in tmp_path.rglob("*"))
    for inside in (tmp_path / "tables.md", tmp_path / "runs" / ".." / "tables.md"):
        assert cli.main(["result-tables", "--out", str(inside)]) == 1
    assert "results folder" in capsys.readouterr().err
    assert sorted(p.name for p in tmp_path.rglob("*")) == before


def test_the_command_says_which_file_is_missing_and_fails(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    assert cli.main(["result-tables"]) == 1
    assert "conditions-read.json" in capsys.readouterr().err


# ---------------------------------------------------------------- the look-alike and type tables

LOOK_NAME = "look-alikes, each kind and size band"
TYPES_NAME = "crack types under each reading"
LOOK_MISSING = "Not yet read: `results/look-alikes.json` does not exist."
TYPES_MISSING = "Not yet read: `results/transitions.json` does not exist."


def look_found() -> dict:
    """A look-alike result for two sections, by hand: each kind's count, area and four bands."""

    def part(scale: int) -> dict:
        def cell(count: int) -> dict:
            return {"count": count, "area_px": count * 10, "area_nm2": float(count * 4000)}

        kinds = {k: cell(scale * (i + 1)) for i, k in enumerate(look_alikes.KINDS)}
        bands = {
            k: {b: cell(scale * (i + 1) * (j + 1)) for j, b in enumerate(look_alikes.BANDS)}
            for i, k in enumerate(look_alikes.KINDS)
        }
        return {"kinds": kinds, "bands": bands, "near_a_label": {"count": scale, "area_px": 7}}

    initial, cycled = part(1), part(2)
    both = part(3)
    return {
        "rule": look_alikes.RULE_WORDS,
        "sections": {"initial": initial, "cycled": cycled},
        "over_sections": {"sections": ["initial", "cycled"], **both},
    }


def lay_types(folder: Path, only: tuple[str, ...] = ("look", "types"), **record) -> None:
    """The two files of the readings, built, in the layout the recorder writes."""
    body = {"exit_code": 0} | record
    if "look" in only:
        text = json.dumps(body | {"result": look_found()})
        (folder / "look-alikes.json").write_text(text, encoding="utf-8")
    if "types" in only:
        text = json.dumps(body | {"result": moves_found()})
        (folder / "transitions.json").write_text(text, encoding="utf-8")


def test_the_two_tables_are_named_as_the_page_names_them_and_come_after_the_widths():
    names = coarse_reading.TABLE_NAMES
    assert coarse_reading.LOOK_ALIKES_TABLE == LOOK_NAME
    assert coarse_reading.TRANSITIONS_TABLE == TYPES_NAME
    assert names.index("typical crack width, each section") + 1 == names.index(LOOK_NAME)
    assert names.index(LOOK_NAME) + 1 == names.index(TYPES_NAME) == len(names) - 1
    assert names == cli.TABLES


def test_each_of_the_two_tables_says_not_yet_read_while_its_file_is_missing(tmp_path):
    lay_results(tmp_path)
    made_ = result_tables(tmp_path)
    assert made_[LOOK_NAME] == LOOK_MISSING
    assert made_[TYPES_NAME] == TYPES_MISSING
    lay_types(tmp_path, only=("look",))
    made_ = result_tables(tmp_path)
    assert made_[LOOK_NAME] == look_alikes.table(look_found())
    assert made_[TYPES_NAME] == TYPES_MISSING
    (tmp_path / "look-alikes.json").unlink()
    lay_types(tmp_path, only=("types",))
    made_ = result_tables(tmp_path)
    assert made_[LOOK_NAME] == LOOK_MISSING
    assert made_[TYPES_NAME] == coarse_reading.transitions_table(moves_found())


def test_each_of_the_two_tables_equals_a_hand_made_one_from_the_built_file(tmp_path):
    lay_results(tmp_path)
    lay_types(tmp_path, commit="abc", start="x")
    made_ = result_tables(tmp_path)
    assert tuple(made_) == NAMES
    assert made_[LOOK_NAME] == look_alikes.table(look_found())
    assert made_[TYPES_NAME] == coarse_reading.transitions_table(moves_found())
    assert (
        "Look-alikes: dark features" in made_[LOOK_NAME] and "Not yet read" not in made_[LOOK_NAME]
    )
    assert "Hairline: the largest move into another type" in made_[TYPES_NAME]


def test_a_run_that_did_not_finish_is_not_read_into_either_table(tmp_path):
    lay_results(tmp_path)
    for name in ("look-alikes.json", "transitions.json"):
        failed = {"exit_code": 1, "error": "KeyboardInterrupt: ", "result": None}
        (tmp_path / name).write_text(json.dumps(failed), encoding="utf-8")
    made_ = result_tables(tmp_path)
    assert made_[LOOK_NAME] == (
        "Not yet read: `results/look-alikes.json` records a run that did not finish."
    )
    assert made_[TYPES_NAME] == (
        "Not yet read: `results/transitions.json` records a run that did not finish."
    )


def test_the_two_tables_can_be_held_by_the_marks_of_a_page_and_read_back_whole(tmp_path):
    lay_results(tmp_path)
    lay_types(tmp_path)
    made_ = result_tables(tmp_path)
    for name in (LOOK_NAME, TYPES_NAME):
        assert "<!-- end table -->" not in made_[name] and "<!-- table:" not in made_[name]
        assert dict(BLOCK.findall(marked({name: made_[name]})))[name] == made_[name]


def test_the_command_prints_the_two_tables_from_the_built_files_and_writes_nothing(
    monkeypatch, tmp_path, capsys
):
    lay_results(tmp_path)
    lay_types(tmp_path)
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert cli.main(["result-tables", "--only", LOOK_NAME, TYPES_NAME]) == 0
    shown = capsys.readouterr().out
    assert shown == marked(
        {
            LOOK_NAME: look_alikes.table(look_found()),
            TYPES_NAME: coarse_reading.transitions_table(moves_found()),
        }
    )
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


# ---------------------------------------------------------------- a negative seed


def test_read_conditions_refuses_a_negative_seed_before_anything_is_recorded(
    monkeypatch, tmp_path, capsys
):
    from errorbudget import record

    monkeypatch.setattr(paths, "RESULTS", tmp_path)

    def recorder_called(*args, **kwargs):
        raise AssertionError("the recorder was called")

    monkeypatch.setattr(record, "recorded", recorder_called)
    assert cli.main(["read-conditions", "initial", "--seed", "-1"]) == 1
    assert "seed" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


# ---------------------------------------------------------------- the page beside the real files

PAGE = Path(__file__).resolve().parents[1] / "docs" / "image-quality.md"
BLOCK = re.compile(r"<!-- table: (.+?) -->\n(.*?)\n<!-- end table -->", re.S)


def real_tables() -> dict[str, str]:
    try:
        return result_tables()
    except FileNotFoundError as missing:
        pytest.skip(f"a results file is not here: {missing}")


def page_tables() -> dict[str, str]:
    return {name: text for name, text in BLOCK.findall(PAGE.read_text(encoding="utf-8"))}


def test_each_table_on_the_page_is_the_commands_output_on_the_real_files_byte_for_byte():
    made_ = real_tables()
    on_page = page_tables()
    assert list(on_page) == [n for n in NAMES if n in on_page]  # in the order of the command
    for name, text in on_page.items():
        assert text == made_[name], f"the table {name!r} on the page is not the command's output"


def test_every_table_the_command_makes_is_on_the_page():
    assert set(page_tables()) == set(NAMES)


def test_no_table_is_marked_twice_on_the_page():
    names = BLOCK.findall(PAGE.read_text(encoding="utf-8"))
    assert len({n for n, _ in names}) == len(names)


# ---------------------------------------------------------------- the sentences about the tables
# Each test reads the real results files and works out, by its own code and not from the page, a
# fact that a sentence of docs/image-quality.md states; the expected values are the sentence's.

KINDS = {
    "blur": ["blur-0.5", "blur-1", "blur-2"],
    "noise": ["noise-5", "noise-10", "noise-20"],
    "low contrast": ["low-contrast-0.25", "low-contrast-0.5", "low-contrast-0.75"],
    "streaks": ["streaks-10", "streaks-20", "streaks-40"],
    "stripes": ["stripes-5", "stripes-10", "stripes-20"],
}


def real_conditions() -> dict:
    path = paths.RESULTS / coarse_reading.CONDITIONS_FILE
    if not path.is_file():
        pytest.skip(f"a results file is not here: {path.name}")
    return json.loads(path.read_text(encoding="utf-8"))["result"]


def real_file(name: str) -> dict:
    path = paths.RESULTS / name
    if not path.is_file():
        pytest.skip(f"a results file is not here: {name}")
    return json.loads(path.read_text(encoding="utf-8"))["result"]


def failing_measures(entries: dict, name: str, crack: str) -> list[str]:
    cells = entries[name]["against_full_sharpness"][crack]
    return [m for m in coarse_reading.MEASURES if not cells[m]["holds"]]


def first_failure(entries: dict, kind: str, crack: str):
    """(the strongest strength at which every measure holds, the first at which one does not)."""
    last = None
    for name in KINDS[kind]:
        if failing_measures(entries, name, crack):
            return last, name
        last = name
    return last, None


def test_the_strengths_at_which_a_crack_type_first_fails_in_the_first_table():
    both = conditions_over(real_conditions(), ["initial", "cycled"])["conditions"]
    for crack in cracks.CLASSES:
        assert first_failure(both, "blur", crack) == ("blur-0.5", "blur-1")
        assert first_failure(both, "noise", crack) == ("noise-10", "noise-20")
        assert first_failure(both, "streaks", crack) == ("streaks-40", None)
        assert first_failure(both, "stripes", crack) == ("stripes-20", None)
    assert first_failure(both, "low contrast", "in_grain") == (
        "low-contrast-0.5",
        "low-contrast-0.75",
    )
    for crack in ("hairline", "open"):
        assert first_failure(both, "low contrast", crack) == (
            "low-contrast-0.25",
            "low-contrast-0.5",
        )
    # which measure of which type is the one that does not hold, at the first failure
    assert failing_measures(both, "blur-1", "in_grain") == ["length_nm"]
    assert failing_measures(both, "blur-1", "hairline") == list(coarse_reading.MEASURES)
    assert failing_measures(both, "blur-1", "open") == ["count"]
    assert failing_measures(both, "noise-20", "in_grain") == ["length_nm", "area_nm2"]
    assert failing_measures(both, "noise-20", "hairline") == ["count"]
    assert failing_measures(both, "noise-20", "open") == ["length_nm", "area_nm2"]
    assert failing_measures(both, "low-contrast-0.5", "hairline") == list(coarse_reading.MEASURES)
    assert failing_measures(both, "low-contrast-0.5", "open") == list(coarse_reading.MEASURES)
    assert failing_measures(both, "low-contrast-0.75", "in_grain") == ["length_nm", "area_nm2"]


def test_the_rises_the_page_names_are_rises_and_those_outside_the_band_are_outside_it():
    both = conditions_over(real_conditions(), ["initial", "cycled"])["conditions"]

    def ratio(name, crack, measure):
        return both[name]["against_full_sharpness"][crack][measure]

    assert ratio("blur-1", "open", "count")["ratio"] > 1.25
    assert ratio("blur-2", "open", "count")["ratio"] > ratio("blur-1", "open", "count")["ratio"]
    for measure in ("length_nm", "area_nm2"):
        assert 1 < ratio("blur-1", "open", measure)["ratio"] < 1.25  # a rise inside the band
        assert ratio("blur-2", "open", measure)["ratio"] < ratio("blur-1", "open", measure)["ratio"]
    assert ratio("coarsen-45+blur-1", "open", "count")["ratio"] > 2


def test_the_pairs_against_their_parts_as_the_page_says():
    both = conditions_over(real_conditions(), ["initial", "cycled"])["conditions"]

    def row(name, crack):
        return [both[name]["against_full_sharpness"][crack][m]["ratio"] for m in MEASURES]

    for crack in cracks.CLASSES:
        for name in ("streaks-20+noise-10", "streaks-20", "noise-10"):
            assert failing_measures(both, name, crack) == []
        assert failing_measures(both, "coarsen-45+noise-10", crack) == (
            list(coarse_reading.MEASURES) if crack != "open" else []
        )
        assert failing_measures(both, "noise-10", crack) == []
    for crack in ("in_grain", "hairline"):  # lower than either part, on every measure
        for part in (row("blur-1", crack),):
            assert all(a < b for a, b in zip(row("coarsen-45+blur-1", crack), part, strict=True))
    # the other part of each pair with coarsening is Prediction 2's reading at 45 nm, the same two
    # sections, which the retrained file holds
    retrained = real_file(coarse_reading.RETRAINED_FILE)
    parts = [retrained["sections"][s] for s in TOGETHER]
    full = coarse_reading._sum([p["full_sharpness"] for p in parts])
    alone = against_full_sharpness(
        full, coarse_reading._sum([p["coarsened"]["average"]["45"] for p in parts])
    )
    for crack in ("in_grain", "hairline"):
        mine = [alone[crack][m]["ratio"] for m in MEASURES]
        assert all(a < b for a, b in zip(row("coarsen-45+blur-1", crack), mine, strict=True))
    assert (
        both["coarsen-45+blur-1"]["against_full_sharpness"]["open"]["count"]["ratio"]
        > (alone["open"]["count"]["ratio"])
    )
    assert [round(alone["hairline"][m]["ratio"], 2) for m in MEASURES] == [0.50, 0.48, 0.52]


TOGETHER = coarse_reading.TOGETHER
MEASURES = coarse_reading.MEASURES


def test_the_sections_disagree_as_the_page_says():
    found = real_conditions()
    both = conditions_over(found, TOGETHER)["conditions"]
    spreads = []
    differ = {s: 0 for s in found["sections"]}
    cells = 0
    for name in found["conditions_read"]:
        for crack in cracks.CLASSES:
            for m in MEASURES:
                total = both[name]["against_full_sharpness"][crack][m]
                ratios = {}
                for s in found["sections"]:
                    mine = found["sections"][s]["conditions"][name]["against_full_sharpness"]
                    ratios[s] = mine[crack][m]["ratio"]
                    differ[s] += mine[crack][m]["holds"] != total["holds"]
                cells += 1
                spreads.append((max(ratios.values()) - min(ratios.values()), name, crack, m))
    assert cells == 162
    assert differ == {"initial": 29, "cycled": 14, "stored": 23}
    spreads.sort(reverse=True)
    top = [(name, crack, m) for _, name, crack, m in spreads[:8]]
    assert set(top[:6]) == {
        (name, "open", m)
        for name in ("blur-2", "coarsen-45+blur-1")
        for m in coarse_reading.MEASURES
    }
    assert top[6] == ("noise-20", "open", "count")
    assert top[7] == ("low-contrast-0.5", "in_grain", "area_nm2")


def test_a_limit_read_from_the_first_table_does_not_hold_for_a_single_section():
    found = real_conditions()
    both = conditions_over(found, TOGETHER)["conditions"]
    for crack in cracks.CLASSES:
        assert failing_measures(both, "noise-10", crack) == []
    sections = {s: found["sections"][s]["conditions"] for s in found["sections"]}
    assert failing_measures(sections["initial"], "noise-10", "in_grain") == ["area_nm2"]
    assert failing_measures(sections["initial"], "noise-10", "hairline") == ["count"]
    assert failing_measures(sections["initial"], "noise-10", "open") == list(MEASURES)
    assert failing_measures(sections["cycled"], "noise-10", "hairline") == [
        "length_nm",
        "area_nm2",
    ]
    assert failing_measures(sections["stored"], "noise-10", "in_grain") == list(MEASURES)
    assert failing_measures(sections["stored"], "noise-10", "hairline") == ["count"]
    for entries in sections.values():  # in every section
        for crack in cracks.CLASSES:
            assert first_failure(entries, "blur", crack) == ("blur-0.5", "blur-1")
            assert first_failure(entries, "streaks", crack) == ("streaks-40", None)
            assert first_failure(entries, "stripes", crack) == ("stripes-20", None)


def test_no_cell_of_the_conditions_tables_is_n_a():
    for name, text in real_tables().items():
        if name.startswith("conditions, ") and "compared" not in name:
            assert "n/a" not in text


def test_the_scored_part_of_the_retrained_file_is_the_scored_reading():
    scored = real_file(coarse_reading.SCORED_FILE)
    retrained = real_file(coarse_reading.RETRAINED_FILE)
    for key in ("totals", "score", "sections", "grid", "pixel_nm"):
        assert retrained[key] == scored[key]


def test_the_total_the_file_holds_over_three_sections_is_what_summing_its_sections_gives():
    found = real_conditions()
    again = conditions_over(found, list(cracks.SECTIONS))
    held = found["over_sections"]
    assert again["full_sharpness"] == held["full_sharpness"]
    for name, entry in held["conditions"].items():
        assert again["conditions"][name] == entry


def test_the_corrected_length_reading_moves_no_ratio_across_the_band():
    facts = compare_conditions(
        real_conditions(), real_file(coarse_reading.CONDITIONS_CORRECTED_FILE)
    )
    assert facts["differing"] == ["length_nm", "ratio of length_nm"]
    assert facts["only_in_second"] == ["length"]
    assert facts["crossings"] == []
    assert facts["largest"]["change"] < 0.01
    assert (facts["largest"]["section"], facts["largest"]["condition"]) == (
        "initial",
        "coarsen-45+blur-1",
    )
    assert (facts["largest"]["crack"], facts["largest"]["measure"]) == ("open", "length_nm")


def test_the_retrained_cells_that_hold_are_those_the_page_names():
    found = real_file(coarse_reading.RETRAINED_FILE)
    parts = [found["sections"][s] for s in TOGETHER]
    full = coarse_reading._sum([p["full_sharpness"] for p in parts])

    def holding(entry: dict) -> set[tuple[str, str]]:
        return {(c, m) for c in cracks.CLASSES for m in MEASURES if entry[c][m]["holds"]}

    everything = {(c, m) for c in cracks.CLASSES for m in MEASURES}
    retrained = found["retrained"]["over_sections"]
    assert retrained["45"]["sections"] == ["initial", "cycled"]
    assert everything - holding(retrained["45"]["against_full_sharpness"]) == {
        ("open", "length_nm"),
        ("open", "area_nm2"),
    }
    assert everything - holding(retrained["90"]["against_full_sharpness"]) == {
        ("in_grain", "length_nm"),
        ("hairline", "length_nm"),
        ("open", "length_nm"),
        ("open", "area_nm2"),
    }
    for size, expected in (
        ("45", {("in_grain", "area_nm2"), *(("open", m) for m in MEASURES)}),
        ("90", {("open", "count")}),
    ):
        scored = coarse_reading._sum([p["coarsened"]["average"][size] for p in parts])
        assert holding(against_full_sharpness(full, scored)) == expected
    assert found["retrained"]["seed"] == 0
    assert {s: found["retrained"]["sections"][s]["45"]["status"] for s in cracks.SECTIONS} == {
        "initial": "read",
        "cycled": "read",
        "stored": "no model",
    }


def test_a_condition_that_only_coarsens_is_read_as_prediction_2_reads_a_coarsened_image():
    """So the part of a pair that coarsens, alone, is Prediction 2's reading at that size."""
    import numpy as np

    from errorbudget import degrade

    image = np.random.default_rng(2).integers(0, 256, (96, 96)).astype(np.uint8)
    only = degrade.Condition("coarsen-45", (degrade.Step(degrade.COARSEN, 45),))
    handed, shares = coarse_reading._under(image, only, 0, 22.5)
    assert shares == (0.0,)
    assert np.array_equal(handed, coarse_reading.at_pixel_size(image, 45 / 22.5, "average"))
