"""Known answers for the limits as pixels across a typical crack (`errorbudget.across`).

No trained weights, no image and no graphics card: every totals table and results file here is
built by hand, with numbers small enough to work out in the comment beside them. Nothing reads the
stored section's published labels: the tables are made from the labels of the initial and cycled
sections, and a stand-in for the labels that raises if the stored section is asked for is used to
show it. The tests that put the page beside the real results files are at the end.
"""

import json
import re
from pathlib import Path

import built_limits as built
import pytest

from errorbudget import across, cli, coarse_reading, cracks, degrade, limits, paths
from errorbudget.limits import AT, Limit, limit

SIZES = [float(p) for p in degrade.PIXEL_NM]  # 32 45 64 90 128 180
BLUR = [0.5, 1.0, 2.0]
TOGETHER = coarse_reading.TOGETHER


def totals(in_grain, hairline, open_) -> dict:
    """Label totals as a `coarsen` file holds them: (length in nm, area in nm squared) of each."""
    return {
        name: {"length_nm": float(length), "area_nm2": float(area)}
        for name, (length, area) in zip(cracks.CLASSES, (in_grain, hairline, open_), strict=True)
    }


# initial: in-grain 150 nm wide, hairline 100 nm wide, no open crack
# cycled: in-grain 100 nm wide, hairline 500 nm wide, no open crack
# together, area over length of the sums: in-grain 45000 / 400 = 112.5, hairline 45000 / 250 = 180;
# the mean of the two widths would be 125 and 300
INITIAL = totals((100, 15000), (200, 20000), (0, 0))
CYCLED = totals((300, 30000), (50, 25000), (0, 0))


# ---------------------------------------------------------------- a typical width


def test_a_typical_width_is_area_over_length_for_each_type():
    found = across.typical_width(INITIAL)
    assert found == {"in_grain": 150.0, "hairline": 100.0, "open": None}  # no length: no width


def test_the_width_of_two_sections_together_is_the_ratio_of_the_sums_not_the_mean_of_the_ratios():
    both = across.typical_width_over([INITIAL, CYCLED])
    assert both["in_grain"] == pytest.approx(45000 / 400)  # 112.5
    assert both["hairline"] == pytest.approx(45000 / 250)  # 180
    assert both["in_grain"] != pytest.approx((150 + 100) / 2)
    assert both["hairline"] != pytest.approx((100 + 500) / 2)
    assert both["open"] is None


def test_the_sections_are_added_in_any_order_and_a_section_with_no_length_adds_nothing():
    assert across.typical_width_over([CYCLED, INITIAL]) == across.typical_width_over(
        [INITIAL, CYCLED]
    )
    assert across.typical_width_over([totals((0, 0), (0, 0), (0, 0)), INITIAL]) == (
        across.typical_width(INITIAL)
    )


def test_totals_that_lack_a_crack_type_or_a_quantity_are_refused():
    with pytest.raises(ValueError, match="hairline"):
        across.typical_width({"in_grain": {"length_nm": 1.0, "area_nm2": 1.0}})
    with pytest.raises(ValueError, match="area_nm2"):
        across.typical_width(totals((1, 1), (1, 1), (1, 1)) | {"open": {"length_nm": 1.0}})
    with pytest.raises(ValueError, match="at least one"):
        across.typical_width_over([])


def test_a_file_made_with_the_other_length_is_refused_and_one_that_records_none_is_taken():
    across.checked_length({}, "a.json")  # the files made before the length had a name record none
    across.checked_length({"length": "2026-12-18"}, "a.json")
    with pytest.raises(ValueError, match="a.json.*2026-12-20"):
        across.checked_length({"length": "2026-12-20"}, "a.json")


# ---------------------------------------------------------------- pixels across


def test_pixels_across_is_the_width_over_the_pixel_size():
    assert across.pixels_across(90.0, 45.0) == 2.0
    assert across.pixels_across(112.5, 32.0) == pytest.approx(3.515625)
    with pytest.raises(ValueError, match="pixel size"):
        across.pixels_across(90.0, 0.0)


def at(ratios):
    return limit(ratios, SIZES)


def test_a_limit_at_a_size_gives_the_width_over_that_size():
    # holds to 64 nm and fails at 90: the limit is 64, so a 112.5 nm crack is 1.7578 pixels across
    found = across.across_at_limit(112.5, at([1.0, 1.0, 1.0, 0.5, 0.5, 0.5]), SIZES)
    assert (found.word, found.value) == ("", pytest.approx(112.5 / 64))
    assert found.shown(1) == "1.8"


def test_a_limit_below_the_weakest_size_read_gives_more_than_the_value_at_32_nm():
    # 32 nm already fails: nothing finer was read, so the crack must be more than 180/32 across
    found = across.across_at_limit(180.0, at([0.5] * 6), SIZES)
    assert (found.word, found.value) == ("more than", pytest.approx(180 / 32))
    assert found.shown(1) == "more than 5.6"  # 5.625, away from zero, is 5.6 to one decimal


def test_a_limit_at_least_the_strongest_size_read_gives_at_most_the_value_at_180_nm():
    # nothing failed up to 180 nm: so at most 40/180 pixels across was enough
    found = across.across_at_limit(40.0, at([1.0] * 6), SIZES)
    assert (found.word, found.value) == ("at most", pytest.approx(40 / 180))
    assert found.shown(2) == "at most 0.22"


def test_no_limit_or_no_width_gives_n_a_and_not_zero():
    assert across.across_at_limit(40.0, at([None] * 6), SIZES).shown(1) == "n/a"
    assert across.across_at_limit(None, at([1.0] * 6), SIZES).shown(1) == "n/a"
    assert across.across_at_limit(None, at([1.0] * 6), SIZES).value is None


def test_the_grid_the_limit_was_read_on_must_be_the_one_given():
    with pytest.raises(ValueError, match="one size for each"):
        across.across_at_limit(40.0, limit([1.0, 1.0], [32.0, 45.0]), SIZES)


# ---------------------------------------------------------------- blur as a share of the width


def test_blur_at_the_limit_is_given_over_the_width_in_pixels():
    # a limit of 1 pixel of extra blur; a crack of 111.5 nm on a 22.3 nm pixel is 5 pixels across
    found = across.blur_over_width(111.5, 22.3, limit([1.0, 1.0, 0.5], BLUR), BLUR)
    assert (found.word, found.value) == ("", pytest.approx(0.2))
    assert found.shown(2) == "0.20"


def test_a_blur_limit_below_the_weakest_or_at_least_the_strongest_is_worded_as_such():
    below = across.blur_over_width(111.5, 22.3, limit([2.0, 1.0, 1.0], BLUR), BLUR)
    assert (below.word, below.value) == ("below", pytest.approx(0.5 / 5))
    most = across.blur_over_width(111.5, 22.3, limit([1.0, 1.0, 1.0], BLUR), BLUR)
    assert (most.word, most.value) == ("at least", pytest.approx(2 / 5))
    assert most.shown(2) == "at least 0.40"
    assert across.blur_over_width(None, 22.3, limit([1.0, 1.0, 1.0], BLUR), BLUR).shown(2) == "n/a"
    assert across.blur_over_width(111.5, 22.3, limit([None] * 3, BLUR), BLUR).shown(2) == "n/a"


# ---------------------------------------------------------------- the tables, on built files

NAME_ACROSS = "limits in pixels across the crack"
NAME_WIDTHS = "typical crack width, each section"


MODEL = {  # the model's totals at full sharpness, in every section: widths 25, 30 and 50 nm
    "in_grain": {"count": 10.0, "length_nm": 1000.0, "area_nm2": 25000.0},
    "hairline": {"count": 10.0, "length_nm": 1000.0, "area_nm2": 30000.0},
    "open": {"count": 10.0, "length_nm": 1000.0, "area_nm2": 50000.0},
}


def found_readings() -> dict:
    """Both readings built. Pixel size: in-grain holds to 64 nm, hairline fails at 32 nm, open
    never fails. Blur: in-grain holds to 1 pixel, hairline fails at 0.5, open never fails."""

    def pixel(section, size, crack, measure):
        if crack == "in_grain":
            return 1.0 if float(size) <= 64 else 0.5
        return 0.5 if crack == "hairline" else 1.0

    def conditions(section, name, crack, measure):
        if crack == "in_grain":
            return 0.5 if name == "blur-2" else 1.0
        return 2.0 if crack == "hairline" and name.startswith("blur") else 1.0

    return built.readings(conditions, pixel, full={s: MODEL for s in built.SECTIONS})


def label_files() -> dict:
    return {
        "initial": {"nm_per_px": 22.3, "full_sharpness": INITIAL},
        "cycled": {"nm_per_px": 22.3, "full_sharpness": CYCLED},
    }


def test_the_table_equals_a_hand_made_one():
    shown = across.across_markdown(found_readings(), label_files())
    head = (
        "| Crack type | Measure | Pixel-size limit (nm) | Typical width by labels (nm) | "
        "Typical width by model (nm) | Pixels across at the limit, by labels | "
        "Pixels across at the limit, by model | Blur limit (pixels of extra blur) | "
        "Blur at the limit, share of the width by labels | "
        "Blur at the limit, share of the width by model |"
    )
    rows = []
    # in-grain: labels 112.5 nm, model 25 nm. The pixel-size limit is 64 nm: 112.5 / 64 = 1.7578 and
    # 25 / 64 = 0.3906 across. Blur holds to 1 pixel, and a pixel is 22.3 nm: the width of 112.5 nm
    # is 5.0448 pixels and 1 / 5.0448 = 0.1982 of it; 25 nm is 1.1211 pixels and 1 / 1.1211 = 0.892
    rows += [
        f"| in-grain | {m} | 64 | 112.5 | 25.0 | 1.8 | 0.4 | 1 | 0.20 | 0.89 |"
        for m in ("count", "length", "area")
    ]
    # hairline: labels 180 nm, model 30 nm. 32 nm already fails: more than 180 / 32 = 5.625 and
    # 30 / 32 = 0.9375 across. Blur 0.5 already fails: below 0.5 / (180 / 22.3) = 0.0619 and
    # below 0.5 / (30 / 22.3) = 0.3717
    rows += [
        f"| hairline | {m} | below 32 | 180.0 | 30.0 | more than 5.6 | more than 0.9 | "
        "below 0.5 | below 0.06 | below 0.37 |"
        for m in ("count", "length", "area")
    ]
    # open: no length in either label file, so no width by labels. The model's width is 50 nm and
    # nothing failed up to 180 nm: at most 50 / 180 = 0.2778 across. Blur never failed: at least
    # 2 / (50 / 22.3) = 0.892 of the model's width
    rows += [
        f"| open | {m} | at least 180 | n/a | 50.0 | n/a | at most 0.3 | at least 2 | n/a | "
        "at least 0.89 |"
        for m in ("count", "length", "area")
    ]
    assert shown == "\n".join([head, "| " + " | ".join(["---"] * 10) + " |", *rows])


def test_the_table_of_widths_of_each_section_has_the_stored_models_beside_and_no_stored_labels():
    shown = across.widths_markdown(found_readings(), label_files())
    head = (
        "| Crack type | Labels, initial (nm) | Labels, cycled (nm) | Labels, together (nm) | "
        "Model, initial (nm) | Model, cycled (nm) | Model, together (nm) | "
        "Model, stored (shown beside; its labels are not read) (nm) |"
    )
    assert shown == "\n".join(
        [
            head,
            "| " + " | ".join(["---"] * 8) + " |",
            "| in-grain | 150.0 | 100.0 | 112.5 | 25.0 | 25.0 | 25.0 | 25.0 |",
            "| hairline | 100.0 | 500.0 | 180.0 | 30.0 | 30.0 | 30.0 | 30.0 |",
            "| open | n/a | n/a | n/a | 50.0 | 50.0 | 50.0 | 50.0 |",
        ]
    )


class NoStored(dict):
    """Label files that raise if anything asks for the stored section's."""

    def __getitem__(self, key):
        if key == "stored":
            raise AssertionError("the stored section's labels were opened")
        return super().__getitem__(key)

    def get(self, key, default=None):
        self[key]  # noqa: B018 - asking at all is what is refused
        return default

    def __iter__(self):
        raise AssertionError("the label files were listed, and the stored section's might be in it")

    def keys(self):
        raise AssertionError("the label files were listed, and the stored section's might be in it")

    def items(self):
        raise AssertionError("the label files were listed, and the stored section's might be in it")

    def __contains__(self, key):
        if key == "stored":
            raise AssertionError("the stored section's labels were asked for")
        return super().__contains__(key)


def test_the_tables_never_ask_for_the_stored_sections_labels():
    guarded = NoStored(label_files())
    made = across.tables(found_readings(), guarded)
    assert tuple(made) == (NAME_ACROSS, NAME_WIDTHS)
    assert made[NAME_ACROSS] == across.across_markdown(found_readings(), label_files())


def test_the_stored_labels_given_by_mistake_change_nothing_and_are_not_used():
    labels = label_files() | {"stored": {"nm_per_px": 22.4, "full_sharpness": totals(
        (1, 1000), (1, 1000), (1, 1000)
    )}}  # fmt: skip
    assert across.tables(found_readings(), labels) == across.tables(found_readings(), label_files())


def test_the_labels_of_a_section_that_is_not_there_are_named_and_nothing_is_made():
    labels = label_files()
    del labels["cycled"]
    with pytest.raises(ValueError, match="cycled"):
        across.tables(found_readings(), labels)


def test_the_widths_are_sums_first_in_the_model_file_too():
    # the model's totals differ between the sections here: in-grain 1000 nm long and 20000 nm
    # squared in the initial section (20 nm) and 4000 nm long and 200000 nm squared in the cycled
    # (50 nm); together 220000 / 5000 = 44, not the mean 35
    full = {
        "initial": built.full_totals() | {"in_grain": {"count": 1, "length_nm": 1000.0,
                                                       "area_nm2": 20000.0}},
        "cycled": built.full_totals() | {"in_grain": {"count": 1, "length_nm": 4000.0,
                                                      "area_nm2": 200000.0}},
        "stored": built.full_totals(),
    }  # fmt: skip
    found = built.readings(full=full)
    shown = across.widths_markdown(found, label_files()).splitlines()[2]
    assert shown == "| in-grain | 150.0 | 100.0 | 112.5 | 20.0 | 50.0 | 44.0 | 20.0 |"


# ---------------------------------------------------------------- the page beside the real files

PAGE = Path(__file__).resolve().parents[1] / "docs" / "image-quality.md"
BLOCK = re.compile(r"<!-- table: (.+?) -->\n(.*?)\n<!-- end table -->", re.S)


def real_tables() -> dict[str, str]:
    try:
        return coarse_reading.result_tables()
    except FileNotFoundError as missing:
        pytest.skip(f"a results file is not here: {missing}")


def test_the_table_on_the_page_is_the_commands_output_on_the_real_files_byte_for_byte():
    made = real_tables()
    on_page = {name: text for name, text in BLOCK.findall(PAGE.read_text(encoding="utf-8"))}
    for name in (NAME_ACROSS, NAME_WIDTHS):
        assert name in on_page, f"the table {name!r} is not on the page"
        assert on_page[name] == made[name]


def test_the_command_knows_the_two_tables_by_the_names_the_page_uses():
    assert NAME_ACROSS in cli.TABLES and NAME_WIDTHS in cli.TABLES
    assert NAME_ACROSS in coarse_reading.TABLE_NAMES and NAME_WIDTHS in coarse_reading.TABLE_NAMES
    assert across.TABLE_ACROSS == NAME_ACROSS and across.TABLE_WIDTHS == NAME_WIDTHS


# ---------------------------------------------------------------- the sentences about the table
# Each test reads the real results files and works out, by its own code and not from the page, a
# fact that a sentence of docs/image-quality.md states.


def real_file(name: str) -> dict:
    path = paths.RESULTS / name
    if not path.is_file():
        pytest.skip(f"a results file is not here: {name}")
    return json.loads(path.read_text(encoding="utf-8"))["result"]


def own_widths() -> dict:
    """The widths by the labels and by the model, together, made here from the files' own fields."""
    labels = [real_file(f"coarsen-{s}.json") for s in TOGETHER]
    model = real_file(coarse_reading.SCORED_FILE)
    parts = [model["sections"][s]["full_sharpness"] for s in TOGETHER]
    return {
        "labels": {
            c: sum(f["full_sharpness"][c]["area_nm2"] for f in labels)
            / sum(f["full_sharpness"][c]["length_nm"] for f in labels)
            for c in cracks.CLASSES
        },
        "model": {
            c: sum(p[c]["area_nm2"] for p in parts) / sum(p[c]["length_nm"] for p in parts)
            for c in cracks.CLASSES
        },
    }


def own_cells() -> list[dict]:
    found = {
        "conditions": real_file(coarse_reading.CONDITIONS_FILE),
        "pixel": real_file(coarse_reading.SCORED_FILE),
    }
    table = limits.limits(found, TOGETHER)
    widths = own_widths()
    native = sum(found["pixel"]["sections"][s]["nm_per_px"] for s in TOGETHER) / 2
    cells = []
    for c in cracks.CLASSES:
        for m in coarse_reading.MEASURES:
            size = Limit(**table["cells"][limits.PIXEL][c][m]["limit"])
            blur = Limit(**table["cells"]["blur"][c][m]["limit"])
            cells.append(
                {
                    "status": (size.status, blur.status),
                    **{
                        who: {
                            "across": widths[who][c] / size.strength,
                            "share": blur.strength / (widths[who][c] / native),
                        }
                        for who in ("labels", "model")
                    },
                }
            )
    return cells


def test_every_pixel_size_and_blur_limit_of_the_two_sections_is_a_figure_not_a_bound():
    assert {c["status"] for c in own_cells()} == {(AT, AT)}  # no "more than", "at most", "below"


def test_the_pixels_across_at_the_limit_are_as_the_page_says():
    cells = own_cells()
    assert len(cells) == 9
    for who, low, high in (("labels", "1.7", "3.5"), ("model", "1.9", "4.2")):
        shown = [coarse_reading._rounded(c[who]["across"], 1) for c in cells]
        assert (min(shown), max(shown)) == (low, high)
    for who, low, high in (("labels", "0.07", "0.20"), ("model", "0.07", "0.17")):
        shown = [coarse_reading._rounded(c[who]["share"], 2) for c in cells]
        assert (min(shown), max(shown)) == (low, high)


def test_the_models_width_is_greater_than_the_labels_for_every_type_as_the_page_says():
    widths = own_widths()
    for c in cracks.CLASSES:
        assert widths["model"][c] > widths["labels"][c]


def test_a_pixel_is_22_285_nm_the_mean_of_the_two_sections_as_the_page_says():
    model = real_file(coarse_reading.SCORED_FILE)
    sizes = [model["sections"][s]["nm_per_px"] for s in TOGETHER]
    assert sizes == [22.28, 22.29]
    assert across.pixel_nm({"pixel": model}) == pytest.approx(22.285)
    for s in TOGETHER:  # the label files say the same
        assert real_file(f"coarsen-{s}.json")["nm_per_px"] == model["sections"][s]["nm_per_px"]


def test_the_labels_files_the_widths_are_made_from_were_made_with_the_default_length():
    for s in TOGETHER:
        across.checked_length(real_file(f"coarsen-{s}.json"), f"coarsen-{s}.json")
