"""Known answers for how crack types turn into each other as image quality falls.

No trained weights, no graphics card and no real image: the reader is a function that marks pixels
by their grey level, tiles are built, 64 by 64 pixels, and every expected count is worked out in
the comment beside it. The stored section is never read, and nothing here reads a real label.
"""

import json

import numpy as np
import pytest
from test_coarse_reading import built, lay_models
from test_conditions_reading import at_native, dark_lines, single, strips, textured, three_classes

from errorbudget import cli, coarse_reading, cracks, degrade, look_alikes, paths
from errorbudget.coarse_reading import ROWS, read_conditions, shares, transitions
from errorbudget.degrade import COARSEN

NONE = "none"
KINDS = ("gap_between_particles", "enclosed", "dead_end", "wide_enclosed")


def zero_moves() -> dict:
    return {row: {col: 0 for col in ROWS} for row in ROWS}


def only(**cells: int) -> dict:
    """A table of moves with the named cells set, as `row_col=count`: `in_grain_none=128`."""
    found = zero_moves()
    for key, count in cells.items():
        row, col = next((r, c) for r in ROWS for c in ROWS if f"{r}_{c}" == key)
        found[row][col] = count
    return found


def moves_of(found: dict, name: str) -> dict:
    return found["readings"][name]["moves"]


BY_FOUR = single("coarsen-4", (COARSEN, 80))  # 80 nm on 20 nm pixels: a factor of 4


# ---------------------------------------------------------------- the rows and columns


def test_the_rows_and_the_columns_are_the_three_types_and_none():
    assert ROWS == ("in_grain", "hairline", "open", "none")


# ---------------------------------------------------------------- 2: strips, and one cell filled


def test_coarsening_by_four_empties_the_row_of_the_two_pixel_strip_into_none_and_leaves_the_rest(
    monkeypatch,
):
    # Strips 2, 4 and 8 wide on 64 rows. Marked by the reader of dark lines (class 0, in-grain) at
    # full sharpness: 14 columns, 14 * 64 = 896 pixels. After coarsening by four (and enlarging) the
    # strip of 2 is not marked at all, the strip of 4 keeps columns 21 and 22 and the strip of 8
    # keeps columns 33 to 38 (the same worked answer as the conditions reading's): 8 columns,
    # 512 pixels. So 512 stay in-grain and the 384 that go are all in the column "none". Nothing
    # marked afterwards lay outside a strip, so none goes nowhere.
    at_native(monkeypatch, 20.0)
    built(monkeypatch, {"initial": strips((8, 2), (20, 4), (32, 8))})
    found = transitions("initial", dark_lines, [BY_FOUR], 0)
    assert moves_of(found, "coarsen-4") == only(in_grain_in_grain=512, in_grain_none=384)


@pytest.mark.parametrize(("width", "stay", "go"), [(2, 0, 128), (4, 128, 128), (8, 384, 128)])
def test_each_strip_alone_empties_into_none_by_what_coarsening_by_four_loses(
    monkeypatch, width, stay, go
):
    # a strip of 2 loses every one of its 2 * 64 pixels; a strip of 4 keeps 2 columns and loses 2;
    # a strip of 8 keeps 6 columns and loses 2 (the two edge columns the enlarging brings above 60)
    at_native(monkeypatch, 20.0)
    built(monkeypatch, {"initial": strips((32, width))})
    found = transitions("initial", dark_lines, [BY_FOUR], 0)
    assert moves_of(found, "coarsen-4") == only(in_grain_in_grain=stay, in_grain_none=go)


def condition_aware(image) -> np.ndarray:
    """Marks the pixels below the image's own mean as hairline when the image still has its
    darkest grey of 0 (the sharp tile), and as open when it has not (any contrast pulled in)."""
    image = np.asarray(image, dtype=float)
    dark = image < image.mean()
    nothing = np.zeros(image.shape, bool)
    if image.min() == 0:
        return np.stack([nothing, dark, nothing])
    return np.stack([nothing, nothing, dark])


def test_a_reader_that_calls_a_hairline_at_full_sharpness_and_open_under_a_condition_fills_one_cell(
    monkeypatch,
):
    # the strips are the 14 columns below the mean (156.25) at full sharpness, hairline: 896 pixels.
    # With the contrast pulled in by half they are still below the mean and are marked open. So the
    # row hairline sends all 896 to the column open and every other cell is 0
    built(monkeypatch, {"initial": strips((8, 2), (20, 4), (32, 8))})
    found = transitions("initial", condition_aware, [single("lc", ("low_contrast", 0.5))], 0)
    assert moves_of(found, "lc") == only(hairline_open=896)


def test_a_sharp_reading_of_itself_keeps_every_pixel_where_it_was(monkeypatch):
    built(monkeypatch, {"initial": strips((8, 2), (20, 4), (32, 8))})
    found = transitions("initial", dark_lines, [single("same", ("blur", 0))], 0)
    assert moves_of(found, "same") == only(in_grain_in_grain=896)


def test_the_cell_none_to_none_is_not_counted_though_it_is_almost_the_whole_tile(monkeypatch):
    # 64 * 64 - 896 = 3200 pixels are marked neither before nor after; none of them is counted
    built(monkeypatch, {"initial": strips((8, 2), (20, 4), (32, 8))})
    found = transitions("initial", dark_lines, [single("same", ("blur", 0))], 0)
    assert moves_of(found, "same")[NONE][NONE] == 0
    assert sum(sum(row.values()) for row in moves_of(found, "same").values()) == 896
    assert coarse_reading.NOT_COUNTED == (NONE, NONE)


def test_a_pixel_marked_only_after_the_condition_goes_from_none_to_that_type(monkeypatch):
    # One strip of 2 on grey 200: the mean is 193.75. The reader marks grey below 195 as in-grain.
    # Sharp, that is the strip alone: 2 * 64 = 128 pixels. Pulling the contrast all the way in
    # makes every pixel the mean, 194 after rounding, and every pixel is marked: the 128 stay and
    # the other 62 * 64 = 3968 go from none to in-grain.
    built(monkeypatch, {"initial": strips((8, 2))})

    def below_195(image) -> np.ndarray:
        image = np.asarray(image, dtype=float)
        nothing = np.zeros(image.shape, bool)
        return np.stack([image < 195, nothing, nothing])

    found = transitions("initial", below_195, [single("flat", ("low_contrast", 1))], 0)
    assert moves_of(found, "flat") == only(in_grain_in_grain=128, none_in_grain=3968)


# ---------------------------------------------------------------- 3: two classes, and the shares


def two_classes_then_one(image) -> np.ndarray:
    """Dark pixels as in-grain and hairline both at full sharpness; as open only, afterwards."""
    image = np.asarray(image, dtype=float)
    dark = image < image.mean()
    nothing = np.zeros(image.shape, bool)
    if image.min() == 0:
        return np.stack([dark, dark, nothing])
    return np.stack([nothing, nothing, dark])


def test_a_pixel_marked_as_two_classes_counts_in_each_row(monkeypatch):
    # 896 pixels marked in-grain and hairline at full sharpness, open afterwards: the pixel is in
    # both rows, so each row holds 896 and the cells are 896 each
    built(monkeypatch, {"initial": strips((8, 2), (20, 4), (32, 8))})
    found = transitions("initial", two_classes_then_one, [single("lc", ("low_contrast", 0.5))], 0)
    assert moves_of(found, "lc") == only(in_grain_open=896, hairline_open=896)


def one_class_then_two(image) -> np.ndarray:
    image = np.asarray(image, dtype=float)
    dark = image < image.mean()
    nothing = np.zeros(image.shape, bool)
    if image.min() == 0:
        return np.stack([dark, nothing, nothing])
    return np.stack([nothing, dark, dark])


def test_a_pixel_marked_as_two_classes_afterwards_counts_in_each_column(monkeypatch):
    built(monkeypatch, {"initial": strips((8, 2), (20, 4), (32, 8))})
    found = transitions("initial", one_class_then_two, [single("lc", ("low_contrast", 0.5))], 0)
    assert moves_of(found, "lc") == only(in_grain_hairline=896, in_grain_open=896)


def test_the_shares_of_each_row_add_to_one_and_a_row_with_nothing_has_none():
    moves = only(in_grain_in_grain=512, in_grain_none=384, hairline_open=5, hairline_hairline=15)
    found = shares(moves)
    assert found["in_grain"] == {
        "in_grain": 512 / 896,
        "hairline": 0.0,
        "open": 0.0,
        "none": 384 / 896,
    }
    assert found["hairline"]["open"] == 0.25 and found["hairline"]["hairline"] == 0.75
    for row in ("in_grain", "hairline"):
        assert sum(found[row].values()) == pytest.approx(1.0)
    assert found["open"] == {col: None for col in ROWS}  # no pixel at full sharpness: no share
    assert found["none"] == {col: None for col in ROWS}


def test_the_shares_of_a_pixel_marked_as_two_classes_afterwards_still_add_to_one(monkeypatch):
    # the row in-grain holds 896 + 896 counts in its cells (one pixel in two columns): the row's
    # total is the sum of its cells, so the shares are one half and one half
    built(monkeypatch, {"initial": strips((8, 2), (20, 4), (32, 8))})
    found = transitions("initial", one_class_then_two, [single("lc", ("low_contrast", 0.5))], 0)
    made = shares(moves_of(found, "lc"))
    assert made["in_grain"] == {"in_grain": 0.0, "hairline": 0.5, "open": 0.5, "none": 0.0}
    assert sum(made["in_grain"].values()) == 1.0


def test_the_shares_of_a_real_sized_reading_each_add_to_one(monkeypatch):
    built(monkeypatch, {"initial": textured()})
    found = transitions("initial", three_classes, list(degrade.conditions()), 3)
    for reading in found["readings"].values():
        for row, cells in shares(reading["moves"]).items():
            if row == NONE:
                continue
            if sum(reading["moves"][row].values()):
                assert sum(cells.values()) == pytest.approx(1.0)


# ---------------------------------------------------------------- 6: the same tiles and picture


def handed_to(monkeypatch, run, reader) -> list[np.ndarray]:
    seen: list[np.ndarray] = []

    def spy(image):
        seen.append(np.array(image))
        return reader(image)

    run(spy)
    return seen


def test_transitions_hands_the_reader_what_read_conditions_hands_it_for_three_conditions(
    monkeypatch,
):
    at_native(monkeypatch, 20.0)
    built(monkeypatch, {"initial": textured()})
    three = [
        single("noise-10", ("noise", 10)),
        single("blur-1", ("blur", 1)),
        single("coarsen-4+noise-10", (COARSEN, 80), ("noise", 10)),
    ]
    first = handed_to(
        monkeypatch, lambda spy: read_conditions("initial", spy, three, 11), three_classes
    )
    second = handed_to(
        monkeypatch, lambda spy: transitions("initial", spy, three, 11, pixel_nm=()), three_classes
    )
    assert len(first) == len(second) == 1 + 3  # full sharpness, then each condition
    for a, b in zip(first, second, strict=True):
        assert a.dtype == b.dtype
        assert np.array_equal(a, b)


def test_transitions_hands_a_pixel_size_what_the_scored_reading_hands_it(monkeypatch):
    at_native(monkeypatch, 20.0)
    image = textured()
    built(monkeypatch, {"initial": image})
    seen = handed_to(
        monkeypatch,
        lambda spy: transitions("initial", spy, [], 0, pixel_nm=(40, 100)),
        three_classes,
    )
    assert len(seen) == 3  # full sharpness, 40 nm, 100 nm
    assert np.array_equal(seen[0], image)
    for handed, size in zip(seen[1:], (40, 100), strict=True):
        assert np.array_equal(handed, coarse_reading.at_pixel_size(image, size / 20.0, "average"))


def test_a_pixel_size_is_read_as_the_condition_that_only_coarsens_to_it(monkeypatch):
    at_native(monkeypatch, 20.0)
    built(monkeypatch, {"initial": strips((8, 2), (20, 4), (32, 8))})
    found = transitions("initial", dark_lines, [BY_FOUR], 0, pixel_nm=(80,))
    assert list(found["readings"]) == ["coarsen-4", "coarsen-80"]
    assert moves_of(found, "coarsen-80") == moves_of(found, "coarsen-4")


def test_the_conditions_and_the_pixel_sizes_of_the_fixed_lists_are_each_read_once_by_name(
    monkeypatch,
):
    built(monkeypatch, {"initial": textured()})
    found = transitions("initial", three_classes, degrade.conditions(), 0)
    names = [c.name for c in degrade.conditions()] + [f"coarsen-{p:g}" for p in degrade.PIXEL_NM]
    assert list(found["readings"]) == names
    json.dumps(found)  # everything in it can be written to the results file


def test_only_tiles_with_even_row_and_column_are_read(monkeypatch):
    built(monkeypatch, {"initial": textured()})  # tiles 0, 1 and 32: only tile 0 does not overlap
    found = transitions("initial", three_classes, [single("same", ("blur", 0))], 0, pixel_nm=())
    assert found["tiles_used"] == 1
    assert sum(sum(r.values()) for r in moves_of(found, "same").values()) > 0


def test_the_noise_of_a_tile_is_the_one_read_conditions_draws_for_it_whichever_seed_is_given(
    monkeypatch,
):
    at_native(monkeypatch, 20.0)
    built(monkeypatch, {"initial": textured()})
    noisy = [single("noise-20", ("noise", 20))]
    one = transitions("initial", three_classes, noisy, 5, pixel_nm=())
    again = transitions("initial", three_classes, noisy, 5, pixel_nm=())
    other = transitions("initial", three_classes, noisy, 6, pixel_nm=())
    assert one == again
    assert moves_of(one, "noise-20") != moves_of(other, "noise-20")


def test_two_readings_with_one_name_and_a_wrong_seed_are_refused(monkeypatch):
    built(monkeypatch, {"initial": textured()})
    with pytest.raises(ValueError, match="one name"):
        transitions(
            "initial", three_classes, [single("a", ("blur", 1)), single("a", ("blur", 2))], 0
        )
    with pytest.raises(ValueError, match="one name"):  # a condition named like a pixel size
        transitions("initial", three_classes, [single("coarsen-32", ("blur", 1))], 0)
    with pytest.raises(ValueError, match="seed"):
        transitions("initial", three_classes, [], -1)


def test_a_reader_that_returns_the_wrong_shape_is_refused(monkeypatch):
    built(monkeypatch, {"initial": textured()})
    with pytest.raises(ValueError, match="shape"):
        transitions("initial", lambda image: np.zeros((2, 64, 64), bool), [], 0)


# ---------------------------------------------------------------- 11: the share on look-alikes


def test_the_share_of_a_class_marks_on_each_kind_of_look_alike_is_counted_with_the_marks(
    monkeypatch,
):
    # Strip 8 wide (columns 32 to 39) is the one dark feature; a stand-in says the left half of
    # it (columns 32 to 35) is a gap between particles and the right half (36 to 39) is enclosed.
    # The reader marks the dark strip as in-grain at full sharpness: 8 * 64 = 512 pixels, 256 on
    # each kind. Under the condition `coarsen-4` it marks columns 33 to 38: 6 * 64 = 384 pixels,
    # 3 columns (192 pixels) on each kind.
    at_native(monkeypatch, 20.0)
    built(monkeypatch, {"initial": strips((32, 8))})
    calls = []

    def kinds(tile, image):
        calls.append(tile)
        columns = np.arange(image.shape[1])[None, :] + np.zeros(image.shape, int)
        return {
            "gap_between_particles": (columns >= 32) & (columns < 36),
            "enclosed": (columns >= 36) & (columns < 40),
            "dead_end": np.zeros(image.shape, bool),
            "wide_enclosed": np.zeros(image.shape, bool),
        }

    found = transitions("initial", dark_lines, [BY_FOUR], 0, pixel_nm=(), kinds=kinds)
    assert len(calls) == 1  # once for the tile, not once for each reading
    look = found["look_alikes"]
    assert look["kinds"] == list(KINDS)
    assert look["area_px"] == {
        "gap_between_particles": 256,
        "enclosed": 256,
        "dead_end": 0,
        "wide_enclosed": 0,
    }
    sharp = look["readings"]["full sharpness"]
    assert sharp["marked"] == {"in_grain": 512, "hairline": 0, "open": 0}
    assert sharp["on"]["in_grain"] == {
        "gap_between_particles": 256,
        "enclosed": 256,
        "dead_end": 0,
        "wide_enclosed": 0,
    }
    coarse = look["readings"]["coarsen-4"]
    assert coarse["marked"]["in_grain"] == 384
    assert coarse["on"]["in_grain"]["gap_between_particles"] == 192
    assert coarse["on"]["in_grain"]["enclosed"] == 192
    assert coarse["on"]["hairline"] == {k: 0 for k in KINDS}


def test_without_look_alikes_asked_for_the_result_has_none(monkeypatch):
    built(monkeypatch, {"initial": strips((32, 8))})
    assert "look_alikes" not in transitions("initial", dark_lines, [], 0, pixel_nm=())


def test_the_shares_on_look_alikes_are_the_marks_on_a_kind_over_all_the_marks_of_the_class():
    on = {"in_grain": {"gap_between_particles": 192, "enclosed": 96, "dead_end": 0}}
    marked = {"in_grain": 384, "hairline": 0}
    found = coarse_reading.look_alike_shares({"marked": marked, "on": on | {"hairline": {}}})
    assert found["in_grain"] == {"gap_between_particles": 0.5, "enclosed": 0.25, "dead_end": 0.0}
    assert found["hairline"] is None  # nothing marked: no share


# ---------------------------------------------------------------- 11b: the share on each size band

BANDS = look_alikes.BANDS


def banded_kinds(tile, image):
    """A stand-in for `look_alikes.tile_kinds`, with size bands: columns 32 to 35 are a gap between
    particles, in two features, rows 0 to 31 (128 pixels, band 20 to 99) and rows 32 to 63 (128
    pixels, band 100 and more); columns 36 to 39 are one enclosed feature of 256 pixels (100 and
    more)."""
    columns = np.arange(image.shape[1])[None, :] + np.zeros(image.shape, int)
    rows = np.arange(image.shape[0])[:, None] + np.zeros(image.shape, int)
    gap = (columns >= 32) & (columns < 36)
    nobody = np.zeros(image.shape, bool)
    by_band = {
        "gap_between_particles": {
            "under_5": nobody,
            "5_to_19": nobody,
            "20_to_99": gap & (rows < 32),
            "100_and_more": gap & (rows >= 32),
        },
        "enclosed": {
            "under_5": nobody,
            "5_to_19": nobody,
            "20_to_99": nobody,
            "100_and_more": (columns >= 36) & (columns < 40),
        },
        "dead_end": dict.fromkeys(BANDS, nobody),
        "wide_enclosed": dict.fromkeys(BANDS, nobody),
    }
    masks = look_alikes.Masks(
        {kind: np.logical_or.reduce(list(b.values())) for kind, b in by_band.items()}
    )
    masks.bands = by_band
    return masks


def test_the_share_on_each_size_band_is_counted_beside_the_share_on_each_kind(monkeypatch):
    # The reader marks the dark strip of 8 (columns 32 to 39: 512 pixels) as in-grain at full
    # sharpness, and under `coarsen-4` columns 33 to 38 (384 pixels). Of the 512: the gap's rows 0
    # to 31 are 4 * 32 = 128 pixels (20 to 99), its rows 32 to 63 128 (100 and more), the enclosed
    # feature 256 (100 and more). Of the 384: 3 * 32 = 96, 96 and 192.
    at_native(monkeypatch, 20.0)
    built(monkeypatch, {"initial": strips((32, 8))})
    found = transitions("initial", dark_lines, [BY_FOUR], 0, pixel_nm=(), kinds=banded_kinds)
    look = found["look_alikes"]
    assert look["bands"] == list(BANDS)
    assert look["area_px_by_band"]["gap_between_particles"] == {
        "under_5": 0,
        "5_to_19": 0,
        "20_to_99": 128,
        "100_and_more": 128,
    }
    assert look["area_px"]["gap_between_particles"] == 256  # the total is the sum of its bands
    sharp = look["readings"]["full sharpness"]["on_by_band"]["in_grain"]
    assert sharp["gap_between_particles"] == {
        "under_5": 0,
        "5_to_19": 0,
        "20_to_99": 128,
        "100_and_more": 128,
    }
    assert sharp["enclosed"]["100_and_more"] == 256 and sharp["enclosed"]["20_to_99"] == 0
    assert sharp["dead_end"] == dict.fromkeys(BANDS, 0)
    coarse = look["readings"]["coarsen-4"]["on_by_band"]["in_grain"]
    assert coarse["gap_between_particles"]["20_to_99"] == 96
    assert coarse["gap_between_particles"]["100_and_more"] == 96
    assert coarse["enclosed"]["100_and_more"] == 192
    assert look["readings"]["coarsen-4"]["on_by_band"]["hairline"]["enclosed"] == dict.fromkeys(
        BANDS, 0
    )
    for name, reading in look["readings"].items():  # the bands add to the kind's own count
        for crack in cracks.CLASSES:
            for kind in KINDS:
                assert (
                    sum(reading["on_by_band"][crack][kind].values()) == reading["on"][crack][kind]
                ), name
    json.dumps(found)


def lone_pixel_kinds(tile, image):
    """A stand-in for `look_alikes.tile_kinds`: one enclosed feature of a single pixel, row 10,
    column 35 (band under 5), and a dead end of 64 pixels (column 3, band 20 to 99); no other band
    holds a pixel of this tile."""
    nobody = np.zeros(image.shape, bool)
    lone = nobody.copy()
    lone[10, 35] = True
    column = nobody.copy()
    column[:, 3] = True
    by_band = {kind: dict.fromkeys(BANDS, nobody) for kind in KINDS}
    by_band["enclosed"]["under_5"] = lone
    by_band["dead_end"]["20_to_99"] = column
    masks = look_alikes.Masks(
        {kind: np.logical_or.reduce(list(b.values())) for kind, b in by_band.items()}
    )
    masks.bands = by_band
    return masks


def test_a_band_that_holds_a_single_pixel_of_a_tile_is_counted_with_the_marks_on_it(monkeypatch):
    # The dark strip (columns 32 to 39) is marked as in-grain at full sharpness, and under
    # `coarsen-4` columns 33 to 38: the lone pixel (column 35) is marked under both, so it is 1
    # under each. The band of one pixel is the whole of `enclosed`; nothing is marked on column 3.
    at_native(monkeypatch, 20.0)
    built(monkeypatch, {"initial": strips((32, 8))})
    found = transitions("initial", dark_lines, [BY_FOUR], 0, pixel_nm=(), kinds=lone_pixel_kinds)
    look = found["look_alikes"]
    assert look["area_px"]["enclosed"] == 1
    assert look["area_px_by_band"]["enclosed"] == {
        "under_5": 1,
        "5_to_19": 0,
        "20_to_99": 0,
        "100_and_more": 0,
    }
    for name in ("full sharpness", "coarsen-4"):
        on = look["readings"][name]["on_by_band"]["in_grain"]
        assert on["enclosed"] == {"under_5": 1, "5_to_19": 0, "20_to_99": 0, "100_and_more": 0}
        assert look["readings"][name]["on"]["in_grain"]["enclosed"] == 1
        assert on["dead_end"] == dict.fromkeys(BANDS, 0)  # the dead end holds no mark


def test_the_shares_on_the_bands_are_the_marks_on_a_band_over_all_the_marks_of_the_class():
    entry = {
        "marked": {"in_grain": 384, "hairline": 0},
        "on_by_band": {
            "in_grain": {"enclosed": {"under_5": 96, "100_and_more": 48}},
            "hairline": {"enclosed": {"under_5": 0, "100_and_more": 0}},
        },
    }
    found = coarse_reading.look_alike_band_shares(entry)
    assert found["in_grain"] == {"enclosed": {"under_5": 0.25, "100_and_more": 0.125}}
    assert found["hairline"] is None


def test_asking_for_the_bands_changes_nothing_else_the_tables_of_moves_are_the_same(monkeypatch):
    at_native(monkeypatch, 20.0)
    built(monkeypatch, {"initial": strips((8, 2), (20, 4), (32, 8))})
    plain = transitions("initial", dark_lines, [BY_FOUR], 0, kinds=None)
    banded = transitions("initial", dark_lines, [BY_FOUR], 0, kinds=banded_kinds)

    def without_bands(kinds, tile, image):
        return dict(kinds(tile, image))  # the same kinds, a plain dict: no bands

    totals_only = transitions(
        "initial", dark_lines, [BY_FOUR], 0, kinds=lambda t, i: without_bands(banded_kinds, t, i)
    )
    assert plain["readings"] == banded["readings"] == totals_only["readings"]
    assert "bands" in banded["look_alikes"] and "bands" not in totals_only["look_alikes"]
    for key in ("kinds", "area_px"):
        assert banded["look_alikes"][key] == totals_only["look_alikes"][key]
    for name, reading in banded["look_alikes"]["readings"].items():
        plain_reading = totals_only["look_alikes"]["readings"][name]
        assert reading["marked"] == plain_reading["marked"] and reading["on"] == plain_reading["on"]


def test_a_band_mask_that_is_not_of_the_tiles_shape_is_refused(monkeypatch):
    built(monkeypatch, {"initial": strips((32, 8))})

    def wrong(tile, image):
        masks = banded_kinds(tile, image)
        masks.bands["enclosed"]["under_5"] = np.zeros((3, 3), bool)
        return masks

    with pytest.raises(ValueError, match="shape"):
        transitions("initial", dark_lines, [], 0, pixel_nm=(), kinds=wrong)


def test_the_bands_are_added_over_two_sections_before_a_share_is_made(monkeypatch, tmp_path):
    at_native(monkeypatch, 20.0)
    built(monkeypatch, {"initial": strips((32, 8)), "cycled": strips((32, 8))})
    found = run(
        monkeypatch,
        tmp_path,
        ["initial", "cycled"],
        conditions=[BY_FOUR],
        pixel_nm=(),
        kinds=banded_kinds,
    )
    over = found["over_sections"]["look_alikes"]
    assert over["bands"] == list(BANDS)
    assert over["area_px_by_band"]["enclosed"]["100_and_more"] == 512
    assert (
        over["readings"]["full sharpness"]["on_by_band"]["in_grain"]["enclosed"]["100_and_more"]
        == 512
    )
    assert (
        over["readings"]["coarsen-4"]["on_by_band"]["in_grain"]["enclosed"]["100_and_more"] == 384
    )
    json.dumps(found)


# ---------------------------------------------------------------- the run over sections


def run(monkeypatch, tmp_path, sections, **kwargs):
    monkeypatch.setattr(paths, "RESULTS", tmp_path / "results")
    lay_models(tmp_path / "results")
    return coarse_reading.run_transitions(sections, 5, load=lambda s, f: dark_lines, **kwargs)


def test_the_moves_over_two_sections_are_summed_before_the_shares_are_made(monkeypatch, tmp_path):
    # initial: strips 2 and 4 (6 columns, 384 pixels); coarsening by four keeps columns 21 and 22 of
    # the strip of 4 (128 pixels) and loses 256. Cycled: strips 4, 4 and 8 (16 columns, 1024
    # pixels): keeps 2 + 2 + 6 columns (640) and loses 384. Together 1408 pixels, 768 stay, 640
    # go: shares 0.5455 and 0.4545; the mean of the two rows' shares (1/3, 5/8 stay) is 0.4792.
    at_native(monkeypatch, 20.0)
    built(
        monkeypatch,
        {"initial": strips((8, 2), (20, 4)), "cycled": strips((8, 4), (20, 4), (32, 8))},
    )
    found = run(monkeypatch, tmp_path, ["cycled", "initial"], conditions=[BY_FOUR], pixel_nm=())
    assert list(found["sections"]) == ["initial", "cycled"]
    assert moves_of(found["sections"]["initial"], "coarsen-4") == only(
        in_grain_in_grain=128, in_grain_none=256
    )
    assert moves_of(found["sections"]["cycled"], "coarsen-4") == only(
        in_grain_in_grain=640, in_grain_none=384
    )
    over = found["over_sections"]
    assert over["sections"] == ["initial", "cycled"]
    assert over["readings"]["coarsen-4"]["moves"] == only(in_grain_in_grain=768, in_grain_none=640)
    made = shares(over["readings"]["coarsen-4"]["moves"])["in_grain"]
    assert made["in_grain"] == pytest.approx(768 / 1408)
    assert made["in_grain"] != pytest.approx((128 / 384 + 640 / 1024) / 2)
    json.dumps(found)


def test_each_section_is_read_by_its_own_model_file_and_the_stored_section_is_refused(
    monkeypatch, tmp_path
):
    asked = []

    def load(section, file):
        asked.append((section, file.name))
        return dark_lines

    monkeypatch.setattr(paths, "RESULTS", tmp_path / "results")
    lay_models(tmp_path / "results")
    built(monkeypatch, {s: strips((8, 2)) for s in cracks.SECTIONS})
    coarse_reading.run_transitions(["initial", "cycled"], 0, load=load, conditions=[], pixel_nm=())
    assert asked == [("initial", "initial-seed0.pt"), ("cycled", "cycled-seed0.pt")]
    asked.clear()
    for bad in (["stored"], ["initial", "stored"], ["initial", "cycled", "stored"]):
        with pytest.raises(ValueError, match="stored"):
            coarse_reading.run_transitions(bad, 0, load=load)
    assert asked == []  # refused before any model was loaded


def test_sections_that_cannot_be_read_and_a_negative_seed_are_refused_before_any_model(monkeypatch):
    def load(section, file):
        raise AssertionError("no model should be loaded")

    for bad in ([], ["initial", "initial"], ["initial", "elsewhere"]):
        with pytest.raises(ValueError, match="section"):
            coarse_reading.run_transitions(bad, 0, load=load)
    with pytest.raises(ValueError, match="seed"):
        coarse_reading.run_transitions(["initial"], -1, load=load)


# ---------------------------------------------------------------- the command


def test_the_command_refuses_the_stored_section_before_anything_is_loaded_or_recorded(
    monkeypatch, tmp_path, capsys
):
    from errorbudget import record

    monkeypatch.setattr(paths, "RESULTS", tmp_path)

    def recorded(*args, **kwargs):
        raise AssertionError("the recorder was called")

    def run_transitions(*args, **kwargs):
        raise AssertionError("a reading was started")

    monkeypatch.setattr(record, "recorded", recorded)
    monkeypatch.setattr(coarse_reading, "run_transitions", run_transitions)
    for sections in (["stored"], ["initial", "stored"]):
        assert cli.main(["read-transitions", *sections, "--seed", "0"]) == 1
    assert "stored" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_the_command_has_no_default_seed_and_refuses_a_negative_one(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    with pytest.raises(SystemExit):
        cli.main(["read-transitions", "initial"])
    assert cli.main(["read-transitions", "initial", "--seed", "-1"]) == 1
    assert "seed" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_the_command_writes_transitions_json_with_the_seed_and_asks_for_the_look_alike_shares(
    monkeypatch, tmp_path, capsys
):
    from errorbudget import look_alikes

    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    asked = []

    def fake(sections, seed, **kwargs):
        asked.append((sections, seed, kwargs))
        return {"seed": seed, "sections": {}}

    monkeypatch.setattr(coarse_reading, "run_transitions", fake)
    monkeypatch.setattr(coarse_reading, "transitions_table", lambda found: "THE TABLE")
    assert cli.main(["read-transitions", "initial", "cycled", "--seed", "7"]) == 0
    assert asked == [(["initial", "cycled"], 7, {"kinds": look_alikes.tile_kinds})]
    written = json.loads((tmp_path / "transitions.json").read_text(encoding="utf-8"))
    assert written["command"] == "errorbudget read-transitions initial cycled --seed 7"
    assert written["exit_code"] == 0
    assert written["result"]["seed"] == 7
    for key in ("commit", "start", "end", "output_sha256"):
        assert key in written
    assert "THE TABLE" in capsys.readouterr().out


# ---------------------------------------------------------------- the table and the sentences


def moves_found() -> dict:
    """A result for two sections and three readings, with moves worked out in the comments."""

    def reading(**cells: int) -> dict:
        return {"steps": [], "moves": only(**cells)}

    initial = {
        "blur-1": reading(
            hairline_hairline=60, hairline_open=30, hairline_none=10, in_grain_in_grain=100
        ),
        "noise-10": reading(
            hairline_hairline=80, hairline_in_grain=15, hairline_none=5, open_open=10, open_none=40
        ),
    }
    cycled = {
        "blur-1": reading(hairline_hairline=40, hairline_open=60, in_grain_none=20),
        "noise-10": reading(hairline_hairline=20, hairline_in_grain=5, open_open=10),
    }
    together = {
        name: {"moves": coarse_reading._sum_moves([initial[name]["moves"], cycled[name]["moves"]])}
        for name in initial
    }
    return {
        "seed": 0,
        "sections": {
            "initial": {"readings": initial},
            "cycled": {"readings": cycled},
        },
        "over_sections": {"sections": ["initial", "cycled"], "readings": together},
    }


def test_there_is_one_sentence_for_each_type_naming_the_largest_move_into_another_type():
    # over the two sections together. blur-1: hairline sends 30 + 60 = 90 of 200 to open (45%);
    # noise-10: hairline sends 15 + 5 = 20 of 125 to in-grain (16%). So hairline's largest is
    # open under blur-1. In-grain under blur-1 keeps 100 of 120 and sends 20 to none, which is not
    # a type: no move into another type. Open under noise-10 keeps 20 of 70 and sends 40 to none.
    sentences = coarse_reading.transitions_sentences(moves_found())
    assert len(sentences) == 3
    assert sentences[1] == (
        "Hairline: the largest move into another type is to open, 45.0% of the pixels marked "
        "hairline at full sharpness, under `blur-1`."
    )
    assert sentences[0].startswith("In-grain: no pixel marked in-grain at full sharpness moved")
    assert sentences[2].startswith("Open: no pixel marked open at full sharpness moved")


def test_a_type_nothing_marked_at_full_sharpness_is_said_to_have_nothing():
    found = moves_found()
    for scope in (found["over_sections"], *found["sections"].values()):
        for entry in scope["readings"].values():
            entry["moves"]["open"] = {col: 0 for col in ROWS}
    sentences = coarse_reading.transitions_sentences(found)
    assert sentences[2] == "Open: no pixel was marked open at full sharpness."


def test_the_table_lists_each_reading_with_the_shares_of_each_row_and_the_sentences():
    shown = coarse_reading.transitions_table(moves_found())
    assert "blur-1" in shown and "noise-10" in shown
    assert "45.0" in shown  # hairline to open together, as a percentage
    assert shown.rstrip().splitlines()[-1].startswith("Open:")
