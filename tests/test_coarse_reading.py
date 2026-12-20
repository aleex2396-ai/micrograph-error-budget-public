"""Known answers for scoring Prediction 2 and for reading coarsened images with a stand-in model.

No trained weights and no graphics card: the model is a function that marks bright pixels. Every
expected value is worked out in the comment beside it. The grid is the list full sharpness, 32, 45,
64, 90, 128, 180, so the indices below are 0, 1, 2, 3, 4, 5, 6.
"""

import dataclasses
import hashlib
import json
import subprocess
import sys

import numpy as np
import pytest

from errorbudget import cli, coarse_reading, cracks, paths
from errorbudget.coarse_reading import at_pixel_size, enlarge, limit, score, score_both, score_type
from errorbudget.degrade import coarsen
from errorbudget.measure import measure
from errorbudget.record import output_hash

FULL = [100] * 7
OUT_AT = {  # the first size at which a total of 100 at full sharpness has left the band
    32: [100, 70, 70, 70, 70, 70, 70],
    45: [100, 100, 70, 70, 70, 70, 70],
    64: [100, 100, 100, 70, 70, 70, 70],
    90: [100, 100, 100, 100, 70, 70, 70],
    128: [100, 100, 100, 100, 100, 70, 70],
    180: [100, 100, 100, 100, 100, 100, 70],
}
NEVER = FULL


def passing() -> dict:
    """Area fails at 64 nm (limit 45 nm), length at 128 nm (limit 90 nm): two steps, passes."""
    return {"area": OUT_AT[64], "length": OUT_AT[128]}


def failing() -> dict:
    """Area fails at 64 nm (limit 45 nm), length at 90 nm (limit 64 nm): one step, does not pass."""
    return {"area": OUT_AT[64], "length": OUT_AT[90]}


def table(*types: dict) -> dict:
    return dict(zip(cracks.CLASSES, types, strict=True))


# ---------------------------------------------------------------- the limit


@pytest.mark.parametrize(
    ("values", "index"),
    [
        (OUT_AT[32], 0),  # fails at the first size: the limit is full sharpness
        (OUT_AT[45], 1),
        (OUT_AT[64], 2),
        (OUT_AT[128], 4),
        (OUT_AT[180], 5),
        (NEVER, 6),  # never fails: the last size, 180 nm
    ],
)
def test_the_limit_is_the_size_before_the_first_failure(values, index):
    assert limit(values) == index


@pytest.mark.parametrize(
    ("values", "index"),
    [
        ([100, 100, 70, 100, 100, 100, 100], 1),  # out at 45, back at 64: limit stays 32 nm
        ([100, 70, 100, 100, 100, 100, 100], 0),  # out at 32, back at 45: still full sharpness
        ([100, 100, 100, 100, 100, 100, 70], 5),
        ([100, 100, 130, 100, 70, 100, 100], 1),  # two excursions: the first one counts
    ],
)
def test_a_ratio_that_leaves_the_band_and_returns_does_not_move_the_limit(values, index):
    assert limit(values) == index


def test_a_ratio_exactly_on_the_band_edge_holds():
    # 75 / 100 = 0.75 and 125 / 100 = 1.25 exactly, in floating point as on paper.
    assert limit([100, 75, 125, 75, 125, 75, 125]) == 6
    assert limit([100, 125, 75, 125, 75, 125, 75]) == 6
    assert limit([100, 75, 100, 100, 100, 100, 100]) == 6


def test_a_ratio_just_outside_the_band_fails_and_nothing_is_rounded():
    # 0.7499 rounds to 0.75 at two decimals; as computed it is outside, so the limit is 32 nm.
    assert limit([100, 100, 74.99, 100, 100, 100, 100]) == 1
    assert limit([100, 100, 100, 125.01, 100, 100, 100]) == 2
    assert limit([100, 74.99, 100, 100, 100, 100, 100]) == 0  # full sharpness


def test_a_zero_total_at_full_sharpness_has_no_limit():
    assert limit([0, 0, 0, 0, 0, 0, 0]) is None
    assert limit([0, 50, 100, 100, 100, 100, 100]) is None


# ---------------------------------------------------------------- one crack type


def test_a_type_passes_when_length_outlasts_area_by_exactly_two_steps():
    found = score_type(passing())
    assert found["limit_index"] == {"length": 4, "area": 2}  # 90 nm and 45 nm
    assert found["steps_beyond_area"] == 2
    assert found["passes"]


def test_a_type_misses_by_one_step():
    found = score_type(failing())
    assert found["limit_index"] == {"length": 3, "area": 2}  # 64 nm and 45 nm
    assert found["steps_beyond_area"] == 1
    assert not found["passes"]


def test_steps_are_counted_on_the_list_that_starts_with_full_sharpness():
    # Area already fails at 32 nm (limit: full sharpness, index 0); length fails at 64 nm
    # (limit 45 nm, index 2). Full sharpness is a step of the list, so that is two steps: passes.
    two = score_type({"area": OUT_AT[32], "length": OUT_AT[64]})
    assert two["limit_index"] == {"length": 2, "area": 0}
    assert two["passes"]
    # Length failing at 45 nm (limit 32 nm, index 1) is one step beyond full sharpness: not.
    assert not score_type({"area": OUT_AT[32], "length": OUT_AT[45]})["passes"]


def test_a_type_whose_area_never_fails_does_not_pass():
    for length in (NEVER, OUT_AT[32], OUT_AT[180]):
        found = score_type({"area": NEVER, "length": length})
        assert found["limit_index"]["area"] == 6  # 180 nm
        assert not found["passes"]
        assert "never fails" in found["reason"]


def test_a_type_whose_length_fails_at_32_nm_does_not_pass():
    # Length limit is full sharpness (0); area fails later, so length is not beyond it.
    for area in (OUT_AT[45], OUT_AT[180], NEVER):
        found = score_type({"area": area, "length": OUT_AT[32]})
        assert found["limit_index"]["length"] == 0
        assert not found["passes"]
    # Both failing at 32 nm: no steps apart.
    both = score_type({"area": OUT_AT[32], "length": OUT_AT[32]})
    assert both["steps_beyond_area"] == 0
    assert not both["passes"]


def test_length_never_failing_passes_when_area_fails_by_128_nm_but_not_at_180_nm():
    # Area fails at 128 nm: limit 90 nm (index 4); length never fails: limit 180 nm (index 6).
    assert score_type({"area": OUT_AT[128], "length": NEVER})["passes"]
    # Area fails only at 180 nm: limit 128 nm (index 5); two steps would be 220 nm: not on the grid.
    assert not score_type({"area": OUT_AT[180], "length": NEVER})["passes"]


def test_the_band_edges_hold_in_a_whole_type():
    # Area sits on 0.75 and 1.25 at 32 and 45 nm and goes out at 64 nm: limit 45 nm (index 2).
    # Length never leaves the band, limit 180 nm: four steps beyond. An exclusive band would end
    # area at full sharpness and length at full sharpness too: no steps, no pass.
    on_the_edge = {
        "area": [100, 75, 125, 125.0001, 100, 100, 100],
        "length": [100, 75, 125, 75, 125, 75, 125],
    }
    found = score_type(on_the_edge)
    assert found["limit_index"] == {"length": 6, "area": 2}
    assert found["passes"]


def test_a_zero_total_at_full_sharpness_does_not_pass_and_does_not_crash():
    for zero in ("area", "length"):
        values = passing()
        values[zero] = [0, 0, 0, 0, 0, 0, 0]
        found = score_type(values)
        assert not found["passes"]
        assert found["limit_index"][zero] is None
        assert found["ratios"][zero] == [None] * 7
        assert "zero" in found["reason"]


def test_a_type_with_a_zero_total_at_full_sharpness_but_cracks_later_does_not_pass():
    values = {"area": [0, 5, 5, 5, 5, 5, 5], "length": passing()["length"]}
    assert not score_type(values)["passes"]


def test_the_ratios_are_the_totals_over_the_total_at_full_sharpness():
    found = score_type({"area": [200, 150, 100, 400, 0, 0, 0], "length": FULL})
    assert found["ratios"]["area"] == [1.0, 0.75, 0.5, 2.0, 0.0, 0.0, 0.0]


def test_lengths_and_areas_must_be_on_one_grid():
    with pytest.raises(ValueError, match="grid"):
        score_type({"area": [1, 2, 3], "length": [1, 2]})


# ---------------------------------------------------------------- the prediction


@pytest.mark.parametrize(
    ("kinds", "met"),
    [
        ("ppp", True),
        ("ppf", True),  # two of three
        ("pfp", True),
        ("fpp", True),
        ("pff", False),  # one of three
        ("fpf", False),
        ("fff", False),
    ],
)
def test_the_prediction_needs_two_of_the_three_types(kinds, met):
    made = {"p": passing(), "f": failing()}
    found = score(table(*(made[k] for k in kinds)))
    assert found["types_passing"] == kinds.count("p")
    assert found["prediction_met"] is met


def test_a_zero_total_counts_as_a_type_that_does_not_pass():
    zero = {"area": [0] * 7, "length": [0] * 7}
    assert score(table(passing(), passing(), zero))["prediction_met"]
    assert not score(table(passing(), failing(), zero))["prediction_met"]
    assert not score(table(passing(), zero, zero))["prediction_met"]


def test_only_the_three_crack_types_are_scored():
    assert set(score(table(passing(), passing(), passing()))["types"]) == {
        "in_grain",
        "hairline",
        "open",
    }


# ---------------------------------------------------------------- which way scores


def test_averaging_scores_the_prediction_and_sampling_is_only_shown_beside_it():
    good = table(passing(), passing(), passing())
    bad = table(failing(), failing(), failing())
    met = score_both({"average": good, "sample": bad})
    assert met["scored_by"] == "average"
    assert met["prediction_met"] is True
    assert met["types_passing"] == 3
    assert met["sample"]["types_passing"] == 0  # shown beside it
    not_met = score_both({"average": bad, "sample": good})
    assert not_met["prediction_met"] is False
    assert not_met["types_passing"] == 0
    assert not_met["sample"]["prediction_met"] is True  # shown, and does not score


def test_grid_table_puts_full_sharpness_first_and_the_sizes_in_order():
    def entry(n: int) -> dict:
        return {"count": n, "length_nm": 10.0 * n, "area_nm2": 100.0 * n}

    full = {name: entry(1) for name in cracks.CLASSES}
    coarse = {
        "32": {n: entry(2) for n in cracks.CLASSES},
        "45": {n: entry(3) for n in cracks.CLASSES},
    }
    made = coarse_reading.grid_table(full, coarse)
    assert made["open"]["length"] == [10.0, 20.0, 30.0]
    assert made["open"]["area"] == [100.0, 200.0, 300.0]


# ---------------------------------------------------------------- enlarging


def test_enlarging_by_hand_two_pixels_back_to_four():
    # Factor 2, coarse row [0, 8]. Output pixel i sits at coarse coordinate (i + 0.5) / 2 - 0.5:
    # -0.25 -> 0 (clamped), 0.25, 0.75, 1.25 -> 1 (clamped); values 0, 2, 6, 8.
    out = enlarge(np.array([[0.0, 8.0], [0.0, 8.0]]), (4, 4), 2)
    assert np.array_equal(out, [[0.0, 2.0, 6.0, 8.0]] * 4)


def test_the_dropped_edge_is_filled_by_the_nearest_coarse_value():
    # Five pixels at factor 2 coarsen to two; pixel 4 lies past the last coarse centre (1.75 -> 1).
    out = enlarge(np.array([[0.0, 8.0], [0.0, 8.0]]), (5, 5), 2)
    assert np.array_equal(out, [[0.0, 2.0, 6.0, 8.0, 8.0]] * 5)


@pytest.mark.parametrize("how", ["average", "sample"])
@pytest.mark.parametrize("factor", [1.43, 2.0, 2.02, 4.2, 8.08])
def test_the_enlarged_image_has_the_tile_shape_and_no_value_outside_the_coarse_range(how, factor):
    image = np.random.default_rng(7).integers(0, 256, (101, 77)).astype(np.uint8)
    coarse = coarsen(image, factor, how)
    assert coarse.shape != image.shape
    out = at_pixel_size(image, factor, how)
    assert out.shape == image.shape
    assert out.min() >= coarse.min()
    assert out.max() <= coarse.max()
    # A constant image stays that constant (to rounding of the averages).
    flat = at_pixel_size(np.full((50, 60), 77, np.uint8), factor, how)
    assert flat == pytest.approx(77.0, abs=1e-9)


@pytest.mark.parametrize("how", ["average", "sample"])
def test_at_factor_one_the_image_handed_over_is_the_original_array(how):
    image = np.random.default_rng(1).integers(0, 256, (20, 30)).astype(np.uint8)
    assert at_pixel_size(image, 1, how) is image


# ---------------------------------------------------------------- reading, with a stand-in model


def stand_in(image: np.ndarray) -> np.ndarray:
    """Marks bright pixels: class 0 above 60, class 1 never, class 2 above 200."""
    image = np.asarray(image, dtype=float)
    return np.stack([image > 60, np.zeros(image.shape, bool), image > 200])


def strip_image(length: int) -> np.ndarray:
    """64 x 64 black, with the row 30 white (255) over `length` columns from column 8."""
    image = np.zeros((64, 64), np.uint8)
    image[30, 8 : 8 + length] = 255
    return image


def built(monkeypatch, images: dict[str, np.ndarray], numbers=(0, 1, 32)) -> None:
    """Tiles 0, 1 and 32 of every section; only tile 0 is one that does not overlap the others."""
    monkeypatch.setattr(
        cracks,
        "tiles",
        lambda section, labels="assisted": [cracks.Tile(section, n) for n in numbers],
    )
    monkeypatch.setattr(cracks, "tile_image", lambda tile, labels="assisted": images[tile.section])


def at_pixel(monkeypatch, section: str, nm: float) -> None:
    changed = dataclasses.replace(cracks.SECTIONS[section], nm_per_px=nm)
    monkeypatch.setitem(cracks.SECTIONS, section, changed)


def test_totals_in_nanometres_match_a_hand_calculation(monkeypatch):
    """A one-row line 48 pixels long, 20 nm pixels, read at 40 nm (factor 2).

    Full sharpness: the line is marked as it is: 48 pixels, area 48 * 20^2 = 19,200 nm^2.
    Averaging: the row 30 and the black row 31 make one coarse pixel row of 127.5, enlarged to
    rows 30 and 31 (0.75 * 127.5 = 95.6, above 60; the rows 29 and 32 get 0.25 * 127.5 = 31.9,
    below), columns 8 to 55 (the end columns 0.75 * 0.75 * 127.5 = 71.7 are above 60, the columns
    7 and 56 below). The model marks 2 x 48 = 96 pixels: area 96 * 400 = 38,400 nm^2, ratio 2.
    Sampling: the coarse pixel takes row 2j + 1, never row 30, so the line is not there at all.
    Class 2 (above 200) is marked at full sharpness and never after coarsening (at most 127.5).
    """
    at_pixel(monkeypatch, "initial", 20.0)
    built(monkeypatch, {"initial": strip_image(48)})
    seen = []

    def spy(image):
        seen.append(image)
        return stand_in(image)

    found = coarse_reading.read_section("initial", spy, pixel_nm=(40,))
    assert found["tiles_used"] == 1
    assert len(seen) == 3  # full sharpness, averaging, sampling: tiles 1 and 32 are not read
    line = np.zeros((64, 64), bool)
    line[30, 8:56] = True
    sharp = found["full_sharpness"]
    assert sharp["in_grain"] == {
        "count": 1,
        "length_nm": measure(line).length * 20,
        "area_nm2": 19200.0,
    }
    assert sharp["open"] == sharp["in_grain"]
    assert sharp["hairline"] == {"count": 0, "length_nm": 0.0, "area_nm2": 0.0}
    both = np.zeros((64, 64), bool)
    both[30:32, 8:56] = True
    average = found["coarsened"]["average"]["40"]
    assert average["in_grain"] == {
        "count": 1,
        "length_nm": measure(both).length * 20,  # on the full-sharpness grid: 20 nm, not 40
        "area_nm2": 38400.0,
    }
    assert average["open"] == {"count": 0, "length_nm": 0.0, "area_nm2": 0.0}
    assert found["coarsened"]["sample"]["40"]["in_grain"] == {
        "count": 0,
        "length_nm": 0.0,
        "area_nm2": 0.0,
    }


def test_full_sharpness_is_read_from_the_original_array_and_the_rest_from_enlarged_ones(
    monkeypatch,
):
    at_pixel(monkeypatch, "initial", 20.0)
    image = strip_image(48)
    built(monkeypatch, {"initial": image})
    seen = []

    def spy(handed):
        seen.append(handed)
        return stand_in(handed)

    coarse_reading.read_section("initial", spy, pixel_nm=(40, 20))
    assert seen[0] is image  # full sharpness: the tile as it is
    assert seen[1].shape == seen[2].shape == image.shape  # 40 nm, averaging then sampling
    assert seen[1].dtype == float
    assert seen[3] is image and seen[4] is image  # a pixel size equal to the section's: factor 1


def test_only_tiles_with_even_row_and_column_are_read(monkeypatch):
    # Numbers are row * 32 + column: 0 (0,0), 2 (0,2), 64 (2,0) and 66 (2,2) are kept;
    # 1, 3, 32 and 33 each have an odd row or column.
    built(monkeypatch, {"initial": strip_image(10)}, numbers=(0, 1, 2, 3, 32, 33, 64, 66))
    calls = []
    found = coarse_reading.read_section("initial", lambda i: calls.append(1) or stand_in(i), (45,))
    assert found["tiles_used"] == 4
    assert len(calls) == 4 * (1 + 2)


def test_a_reader_that_returns_the_wrong_shape_is_refused(monkeypatch):
    built(monkeypatch, {"initial": strip_image(10)})
    with pytest.raises(ValueError, match="shape"):
        coarse_reading.read_section("initial", lambda image: np.zeros((2, 64, 64), bool), (45,))


# ---------------------------------------------------------------- one model for each section


def lay_models(folder, sections=None) -> dict:
    """Stand-in model files, each with its own bytes, and decoys named for other seeds."""
    models = folder / "models"
    models.mkdir(parents=True)
    made = {}
    for section in sections or cracks.SECTIONS:
        made[section] = f"weights of the model with {section} held out".encode()
        (models / f"{section}-seed0.pt").write_bytes(made[section])
        (models / f"{section}-seed1.pt").write_bytes(b"another seed")
    return made


def test_each_section_is_read_only_by_the_model_file_named_for_it_and_its_hash_is_kept(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(paths, "RESULTS", tmp_path / "results")
    made = lay_models(tmp_path / "results")
    lengths = {"initial": 20, "cycled": 30, "stored": 40}
    built(monkeypatch, {s: strip_image(n) for s, n in lengths.items()})
    asked: list[tuple[str, str]] = []

    def load(section, file):
        asked.append((section, file.name))
        assert file.parent == tmp_path / "results" / "models"
        return stand_in

    result = coarse_reading.run(list(cracks.SECTIONS), load=load, pixel_nm=(45,))
    assert asked == [(s, f"{s}-seed0.pt") for s in ("initial", "cycled", "stored")]
    for section, weights in made.items():
        assert result["sections"][section]["model"] == {
            "file": f"{section}-seed0.pt",
            "sha256": hashlib.sha256(weights).hexdigest(),
        }
    assert result["seed"] == 0
    json.dumps(result)  # everything in it can be written to the results file


def test_the_totals_add_the_three_sections_each_on_its_own_pixel_size(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "RESULTS", tmp_path / "results")
    lay_models(tmp_path / "results")
    lengths = {"initial": 20, "cycled": 30, "stored": 40}
    built(monkeypatch, {s: strip_image(n) for s, n in lengths.items()})
    result = coarse_reading.run(list(cracks.SECTIONS), load=lambda s, f: stand_in, pixel_nm=(45,))
    area = sum(n * cracks.SECTIONS[s].nm_per_px ** 2 for s, n in lengths.items())
    length = 0.0
    for section, n in lengths.items():
        line = np.zeros((64, 64), bool)
        line[30, 8 : 8 + n] = True
        length += measure(line).length * cracks.SECTIONS[section].nm_per_px
    totals = result["totals"]["full_sharpness"]["in_grain"]
    assert totals["count"] == 3
    assert totals["area_nm2"] == pytest.approx(area, rel=1e-12)
    assert totals["length_nm"] == pytest.approx(length, rel=1e-12)
    for section in cracks.SECTIONS:
        assert result["sections"][section]["tiles_used"] == 1


def test_a_section_not_given_all_three_is_refused_and_no_model_is_loaded():
    def load(section, file):
        raise AssertionError("no model should be loaded")

    for bad in (["initial"], ["initial", "cycled"], ["initial", "initial", "cycled", "stored"]):
        with pytest.raises(ValueError, match="all of"):
            coarse_reading.run(bad, load=load)


def test_a_missing_model_file_stops_the_run(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "RESULTS", tmp_path / "results")
    lay_models(tmp_path / "results", sections=["initial", "cycled"])
    built(monkeypatch, {s: strip_image(10) for s in cracks.SECTIONS})
    with pytest.raises(FileNotFoundError):
        coarse_reading.run(list(cracks.SECTIONS), load=lambda s, f: stand_in, pixel_nm=(45,))


def test_the_model_file_name_carries_the_section_and_seed_zero(tmp_path):
    assert coarse_reading.model_file("stored", tmp_path) == tmp_path / "models" / "stored-seed0.pt"


# ---------------------------------------------------------------- the reading is not changed


def pinned_image(n: int) -> np.ndarray:
    """A strip of length n on a ramp that crosses the stand-in model's cut-offs (60 and 200)."""
    ramp = np.add.outer(np.arange(64) * 3, np.arange(64) * 5) % 256
    return np.maximum(ramp.astype(np.uint8), strip_image(n))


PINNED_RESULT_HASH = "d77c420015634d0a865dfdd73db94b94db57444c24cb69137a22cf360679a747"
PINNED_TABLE_HASH = "705ad9e4ff338e138d07244b3a0f59ba8897d80c5e2c004e9817fb2bb78ab22e"


def test_the_prediction_2_reading_gives_the_result_it_gave_before_conditions_were_added(
    monkeypatch, tmp_path
):
    """The hashes were computed on `main` (commit ecf71b7) by the same fixture, before any change.

    They fix every field of the result of `run` on a stand-in reader (grid, the three sections'
    totals at full sharpness and at each size, both ways, the score) and the printed table.
    """
    monkeypatch.setattr(paths, "RESULTS", tmp_path / "results")
    lay_models(tmp_path / "results")
    lengths = {"initial": 20, "cycled": 30, "stored": 40}
    built(monkeypatch, {s: pinned_image(n) for s, n in lengths.items()}, numbers=(0, 1, 2, 32, 66))
    result = coarse_reading.run(list(cracks.SECTIONS), load=lambda s, f: stand_in)
    assert result["sections"]["initial"]["tiles_used"] == 3  # tiles 0, 2 and 66
    assert output_hash(result) == PINNED_RESULT_HASH
    assert output_hash(coarse_reading.table(result)) == PINNED_TABLE_HASH


def diagonal_image(n: int) -> np.ndarray:
    """A band two pixel rows wide along the diagonal of a 64 x 64 black image, white (255), about
    `n` pixels long: the shape the thinning named "2026-12-18" reads at about half its length."""
    i, j = np.mgrid[:64, :64]
    band = (i - j >= 0) & (i - j < 2) & (i + j >= 11) & (i + j < 11 + 2 * n)
    return np.where(band, 255, 0).astype(np.uint8)


PINNED_DIAGONAL_RESULT_HASH = "a3b3888175c7406101150c41e63deccdc1df6aaf5a53320ee02c5ff3238a2f41"


def test_the_prediction_2_reading_with_the_length_of_20_december_is_pinned(monkeypatch, tmp_path):
    """A second pinned reading, on diagonal bands, of the length "2026-12-20", which is named. The
    bands are read at about half their length by "2026-12-18", which is the default; the totals
    of the two differ only in length."""
    monkeypatch.setattr(paths, "RESULTS", tmp_path / "results")
    lay_models(tmp_path / "results")
    lengths = {"initial": 20, "cycled": 25, "stored": 30}
    built(monkeypatch, {s: diagonal_image(n) for s, n in lengths.items()}, numbers=(0, 1, 32))
    default = coarse_reading.run(list(cracks.SECTIONS), load=lambda s, f: stand_in)
    named = coarse_reading.run(
        list(cracks.SECTIONS), load=lambda s, f: stand_in, length="2026-12-20"
    )
    old = coarse_reading.run(list(cracks.SECTIONS), load=lambda s, f: stand_in, length="2026-12-18")
    assert output_hash(named) == PINNED_DIAGONAL_RESULT_HASH
    assert output_hash(default) == output_hash(old) != output_hash(named)
    sharp_new = named["totals"]["full_sharpness"]["in_grain"]
    sharp_old = old["totals"]["full_sharpness"]["in_grain"]
    assert sharp_old["length_nm"] < 0.6 * sharp_new["length_nm"]
    assert sharp_new["area_nm2"] == sharp_old["area_nm2"] and sharp_new["count"] == 3


# ---------------------------------------------------------------- the command and the table


def fake_result() -> dict:
    ways = {"average": table(passing(), passing(), failing()), "sample": table(*[failing()] * 3)}
    return {
        "grid": ["full sharpness", "32", "45", "64", "90", "128", "180"],
        "score": score_both(ways),
    }


def test_the_command_writes_its_result_through_the_results_file_and_prints_the_table(
    monkeypatch, tmp_path, capsys
):
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    monkeypatch.setattr(coarse_reading, "run", lambda sections: fake_result())
    assert cli.main(["coarsen-read", "initial", "cycled", "stored"]) == 0
    written = json.loads((tmp_path / "coarsen-read.json").read_text(encoding="utf-8"))
    assert written["command"] == "errorbudget coarsen-read initial cycled stored"
    assert written["exit_code"] == 0
    assert written["result"]["score"]["types_passing"] == 2
    for key in ("commit", "start", "end", "output_sha256"):
        assert key in written
    shown = capsys.readouterr().out
    assert "Prediction 2 is met" in shown
    assert "in_grain" in shown and "hairline" in shown and "open" in shown


def test_the_command_records_the_length_it_used_and_names_the_file_for_any_but_the_default(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    asked = []

    def fake(sections, length="2026-12-18"):
        asked.append(length)
        return fake_result()

    monkeypatch.setattr(coarse_reading, "run", fake)
    assert cli.main(["coarsen-read", "initial", "cycled", "stored"]) == 0
    assert asked == ["2026-12-18"]
    written = json.loads((tmp_path / "coarsen-read.json").read_text(encoding="utf-8"))
    assert written["result"]["length"] == "2026-12-18"
    assert cli.main(["coarsen-read", "initial", "cycled", "stored", "--length", "2026-12-20"]) == 0
    assert asked == ["2026-12-18", "2026-12-20"]
    named = json.loads(
        (tmp_path / "coarsen-read-length-2026-12-20.json").read_text(encoding="utf-8")
    )
    assert named["command"] == "errorbudget coarsen-read initial cycled stored --length 2026-12-20"
    assert named["result"]["length"] == "2026-12-20"
    # the folder gives its files in no fixed order (it differs between systems): compare the names
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(
        ["coarsen-read-length-2026-12-20.json", "coarsen-read.json"]
    )


def test_the_table_says_which_way_scores_and_when_the_prediction_is_not_met():
    ways = {"average": table(failing(), failing(), passing()), "sample": table(*[passing()] * 3)}
    shown = coarse_reading.table({"grid": fake_result()["grid"], "score": score_both(ways)})
    assert "averaging scores it" in shown
    assert "Prediction 2 is not met" in shown
    assert "1 of 3 types pass" in shown


def test_the_module_and_the_command_need_no_pytorch_to_be_imported():
    code = (
        "import sys, errorbudget.coarse_reading, errorbudget.cli; sys.exit('torch' in sys.modules)"
    )
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0
