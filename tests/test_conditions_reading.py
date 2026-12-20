"""Known answers for a model reading a section under the named image conditions.

No trained weights and no graphics card: the model is a function that marks pixels by their grey
level. Tiles are built, 64 by 64 pixels; real tiles of the initial and cycled sections are used only
where the data are present, and the stored section is never read. Every expected value is worked
out in the comment beside it.
"""

import hashlib
import json
import time

import numpy as np
import pytest
from test_coarse_reading import built, lay_models, strip_image

from errorbudget import cli, coarse_reading, cracks, degrade, paths
from errorbudget.coarse_reading import against_full_sharpness, read_conditions, tile_seed
from errorbudget.degrade import COARSEN, Condition, Step
from errorbudget.paths import DATA

MEASURES = ("count", "length_nm", "area_nm2")
NAMES = [c.name for c in degrade.conditions()]


def single(name: str, *steps: tuple[str, float]) -> Condition:
    return Condition(name, tuple(Step(function, strength) for function, strength in steps))


def textured() -> np.ndarray:
    """Seeded grey levels from 0 to 255: every cut-off of `three_classes` crosses many pixels."""
    return np.random.default_rng(5).integers(0, 256, (64, 64)).astype(np.uint8)


def three_classes(image) -> np.ndarray:
    """Marks grey above 60 as class 0, above 128 as class 1 and above 200 as class 2."""
    image = np.asarray(image, dtype=float)
    return np.stack([image > 60, image > 128, image > 200])


def dark_lines(image) -> np.ndarray:
    """Marks grey below 60 as class 0 only: a reader of dark lines."""
    image = np.asarray(image, dtype=float)
    nothing = np.zeros(image.shape, bool)
    return np.stack([image < 60, nothing, nothing])


def strips(*at_and_width: tuple[int, int]) -> np.ndarray:
    """Grey level 200, with full-height strips of grey level 0 from a column, of a width."""
    image = np.full((64, 64), 200, np.uint8)
    for start, width in at_and_width:
        image[:, start : start + width] = 0
    return image


def at_native(monkeypatch, nm: float = 20.0, sections=("initial", "cycled")) -> None:
    from test_coarse_reading import at_pixel

    for section in sections:
        at_pixel(monkeypatch, section, nm)


def tiles_of(monkeypatch, images: dict[tuple[str, int], np.ndarray], numbers: dict) -> None:
    """Built tiles where each tile (section, number) has an image of its own."""
    monkeypatch.setattr(
        cracks,
        "tiles",
        lambda section, labels="assisted": [cracks.Tile(section, n) for n in numbers[section]],
    )
    monkeypatch.setattr(
        cracks, "tile_image", lambda tile, labels="assisted": images[(tile.section, tile.number)]
    )


# ---------------------------------------------------------------- 1: nothing changes


@pytest.mark.parametrize(
    "steps",
    [
        [("blur", 0)],
        [("noise", 0)],
        [("low_contrast", 0)],
        [("streaks", 0)],
        [("stripes", 0)],
        [("blur", 0), ("noise", 0)],
    ],
)
def test_a_condition_that_changes_nothing_gives_a_ratio_of_exactly_one(monkeypatch, steps):
    built(monkeypatch, {"initial": textured()})
    found = read_conditions("initial", three_classes, [single("same", *steps)], 3)
    cells = found["conditions"]["same"]["against_full_sharpness"]
    for name in cracks.CLASSES:
        assert found["full_sharpness"][name]["count"] > 0  # there is something to be 1 of
        for measure in MEASURES:
            assert cells[name][measure] == {"ratio": 1.0, "holds": True}
    assert found["conditions"]["same"]["totals"] == found["full_sharpness"]


# ---------------------------------------------------------------- 2: the image is blanked


def test_a_condition_that_blanks_the_image_gives_a_ratio_of_zero_and_is_outside_the_band(
    monkeypatch,
):
    # Dark strips 2, 4 and 8 wide on grey 200: the mean is 156.25, so pulling every level all the
    # way to it leaves one flat grey of 156, which the reader of dark lines (below 60) never marks.
    built(monkeypatch, {"initial": strips((8, 2), (20, 4), (32, 8))})
    blank = single("blank", ("low_contrast", 1))
    found = read_conditions("initial", dark_lines, [blank], 0)
    assert found["full_sharpness"]["in_grain"]["count"] == 3
    cells = found["conditions"]["blank"]["against_full_sharpness"]
    for measure in MEASURES:
        assert cells["in_grain"][measure] == {"ratio": 0.0, "holds": False}
    assert found["conditions"]["blank"]["totals"]["in_grain"] == {
        "count": 0,
        "length_nm": 0.0,
        "area_nm2": 0.0,
    }


def test_a_class_with_nothing_at_full_sharpness_has_no_ratio_and_does_not_hold(monkeypatch):
    # The reader of dark lines never marks classes 1 and 2: their totals are 0 at full sharpness.
    built(monkeypatch, {"initial": strips((8, 2))})
    found = read_conditions("initial", dark_lines, [single("same", ("blur", 0))], 0)
    cells = found["conditions"]["same"]["against_full_sharpness"]
    for name in ("hairline", "open"):
        for measure in MEASURES:
            assert cells[name][measure] == {"ratio": None, "holds": False}


def test_the_band_holds_on_both_edges_and_is_compared_unrounded():
    full = {n: {"count": 100, "length_nm": 100.0, "area_nm2": 100.0} for n in cracks.CLASSES}

    def cell(value: float) -> dict:
        found = {n: {"count": value, "length_nm": value, "area_nm2": value} for n in full}
        return against_full_sharpness(full, found)["open"]["length_nm"]

    assert cell(75) == {"ratio": 0.75, "holds": True}  # 0.75 holds, as written on the page
    assert cell(125) == {"ratio": 1.25, "holds": True}
    assert cell(100) == {"ratio": 1.0, "holds": True}
    assert cell(74.99)["holds"] is False  # 0.7499 would show as 0.75 and still lies outside
    assert cell(125.01)["holds"] is False
    assert cell(0) == {"ratio": 0.0, "holds": False}


def test_a_zero_total_at_full_sharpness_gives_no_ratio_and_does_not_hold():
    zero = {n: {"count": 0, "length_nm": 0.0, "area_nm2": 0.0} for n in cracks.CLASSES}
    some = {n: {"count": 5, "length_nm": 50.0, "area_nm2": 500.0} for n in cracks.CLASSES}
    for found in (zero, some):
        cell = against_full_sharpness(zero, found)["hairline"]
        for measure in MEASURES:
            assert cell[measure] == {"ratio": None, "holds": False}


# ---------------------------------------------------------------- 3: the 2 px strip is lost


def test_coarsening_by_four_loses_the_two_pixel_strip_and_keeps_the_others(monkeypatch):
    # Strips 2, 4 and 8 wide start on columns 8, 20 and 32, so each lies on whole blocks of four.
    # Strip 2 shares its block of columns 8 to 11 with grey 200: block mean 100, which is above 60,
    # and the neighbours of that block are 200 and above 100: nothing is marked. Strip 4 is one
    # block of 0 between two of 200; enlarged, the columns 21 and 22 are 25 and are marked (20 and
    # 23 are 75). Strip 8 is two blocks of 0, marked on columns 33 to 38.
    at_native(monkeypatch, 20.0)
    built(monkeypatch, {"initial": strips((8, 2), (20, 4), (32, 8))})
    by_four = single("coarsen-4", (COARSEN, 80))  # 80 nm on 20 nm pixels: a factor of 4
    found = read_conditions("initial", dark_lines, [by_four], 0)
    assert found["full_sharpness"]["in_grain"]["count"] == 3
    assert found["conditions"]["coarsen-4"]["totals"]["in_grain"]["count"] == 2
    cell = found["conditions"]["coarsen-4"]["against_full_sharpness"]["in_grain"]["count"]
    assert cell == {"ratio": 2 / 3, "holds": False}


@pytest.mark.parametrize(("width", "kept"), [(2, 0), (4, 1), (8, 1)])
def test_each_strip_alone_survives_coarsening_by_four_only_from_four_pixels_wide(
    monkeypatch, width, kept
):
    at_native(monkeypatch, 20.0)
    built(monkeypatch, {"initial": strips((32, width))})
    found = read_conditions("initial", dark_lines, [single("c", (COARSEN, 80))], 0)
    assert found["full_sharpness"]["in_grain"]["count"] == 1
    assert found["conditions"]["c"]["totals"]["in_grain"]["count"] == kept


def test_what_the_reader_is_handed_after_coarsening_is_on_the_full_grid(monkeypatch):
    at_native(monkeypatch, 20.0)
    image = strips((8, 2), (20, 4), (32, 8))
    built(monkeypatch, {"initial": image})
    seen = []

    def spy(handed):
        seen.append(np.asarray(handed))
        return dark_lines(handed)

    pair = single("coarsen-then-blur", (COARSEN, 80), ("blur", 1))
    read_conditions("initial", spy, [pair], 0)
    assert len(seen) == 2  # full sharpness, then the condition
    assert seen[0] is image
    assert seen[1].shape == image.shape  # the 16 by 16 coarse image was enlarged back
    assert not np.array_equal(seen[1], image)


# ---------------------------------------------------------------- 4: the seed


RANDOM = [c for c in degrade.conditions() if {s.function for s in c.steps} & {"noise", "stripes"}]
STEADY = [c for c in degrade.conditions() if c not in RANDOM]


def test_noise_with_one_seed_gives_the_same_result_twice_and_another_result_with_another_seed(
    monkeypatch,
):
    built(monkeypatch, {"initial": textured()})
    noisy = [single("noise-20", ("noise", 20))]
    first = read_conditions("initial", three_classes, noisy, 7)
    again = read_conditions("initial", three_classes, noisy, 7)
    other = read_conditions("initial", three_classes, noisy, 8)
    assert first == again
    assert first["seed"] == 7 and other["seed"] == 8
    assert first["conditions"]["noise-20"]["totals"] != other["conditions"]["noise-20"]["totals"]


def test_conditions_without_randomness_give_the_same_result_for_any_seed(monkeypatch):
    built(monkeypatch, {"initial": textured()})
    assert STEADY and RANDOM
    one = read_conditions("initial", three_classes, degrade.conditions(), 1)
    two = read_conditions("initial", three_classes, degrade.conditions(), 2)
    for condition in STEADY:
        assert one["conditions"][condition.name] == two["conditions"][condition.name]
    for condition in RANDOM:  # every one that draws random numbers read differently
        assert (
            one["conditions"][condition.name]["totals"]
            != two["conditions"][condition.name]["totals"]
        ), condition.name


def test_the_seed_of_a_tile_depends_only_on_the_commands_seed_and_the_tile():
    tile = cracks.Tile("initial", 2)
    assert tile_seed(5, tile) == tile_seed(5, cracks.Tile("initial", 2))
    assert tile_seed(5, tile) != tile_seed(6, tile)
    assert tile_seed(5, tile) != tile_seed(5, cracks.Tile("initial", 4))
    assert tile_seed(5, tile) != tile_seed(5, cracks.Tile("cycled", 2))
    assert isinstance(tile_seed(5, tile), int) and tile_seed(5, tile) >= 0


def test_each_tile_has_noise_of_its_own_whichever_tiles_are_read_with_it(monkeypatch):
    same = textured()
    noisy = [single("noise-20", ("noise", 20))]

    def handed_noisy(section: str, numbers: tuple[int, ...]) -> list[np.ndarray]:
        """The noisy image given to the reader for each tile, in the order the tiles are read."""
        tiles_of(monkeypatch, {(section, n): same for n in numbers}, {section: numbers})
        seen: list[np.ndarray] = []

        def spy(image):
            seen.append(np.array(image))
            return three_classes(image)

        read_conditions(section, spy, noisy, 4)
        return seen[1::2]  # each tile is read at full sharpness, then under the one condition

    both = handed_noisy("initial", (0, 2))
    reversed_ = handed_noisy("initial", (2, 0))
    alone = handed_noisy("initial", (2,))
    assert np.array_equal(both[1], reversed_[0]) and np.array_equal(both[1], alone[0])
    assert np.array_equal(both[0], reversed_[1])
    assert not np.array_equal(both[0], both[1])  # the same picture, a different tile: other noise
    assert not np.array_equal(handed_noisy("cycled", (0,))[0], handed_noisy("initial", (0,))[0])


# ---------------------------------------------------------------- 5: every condition once


def test_the_result_holds_every_condition_once_by_name_and_full_sharpness(monkeypatch):
    built(monkeypatch, {"initial": textured()})
    shapes = []

    def spy(image):
        shapes.append(np.shape(image))
        return three_classes(image)

    found = read_conditions("initial", spy, degrade.conditions(), 0)
    assert list(found["conditions"]) == NAMES
    assert len(NAMES) == 18 == len(set(NAMES))
    assert set(found["full_sharpness"]) == set(cracks.CLASSES)
    assert len(shapes) == 1 + 18  # one tile: full sharpness once, each condition once
    assert set(shapes) == {(64, 64)}  # also the ones that made the image smaller
    for entry in found["conditions"].values():
        assert set(entry["totals"]) == set(cracks.CLASSES)
        assert len(entry["share_cut_off"]) == len(entry["steps"])


def test_two_conditions_with_one_name_are_refused(monkeypatch):
    built(monkeypatch, {"initial": textured()})
    twice = [single("x", ("blur", 1)), single("x", ("blur", 2))]
    with pytest.raises(ValueError, match="once"):
        read_conditions("initial", three_classes, twice, 0)


def test_a_seed_below_zero_is_refused(monkeypatch):
    built(monkeypatch, {"initial": textured()})
    with pytest.raises(ValueError, match="seed"):
        read_conditions("initial", three_classes, degrade.conditions(), -1)


def test_only_tiles_with_even_row_and_column_are_read_under_conditions(monkeypatch):
    built(monkeypatch, {"initial": textured()}, numbers=(0, 1, 2, 3, 32, 33, 64, 66))
    calls = []
    one = [single("same", ("blur", 0))]
    found = read_conditions("initial", lambda i: calls.append(1) or three_classes(i), one, 0)
    assert found["tiles_used"] == 4
    assert len(calls) == 4 * 2


def test_a_reader_that_returns_the_wrong_shape_is_refused(monkeypatch):
    built(monkeypatch, {"initial": textured()})
    with pytest.raises(ValueError, match="shape"):
        read_conditions("initial", lambda i: np.zeros((2, 64, 64), bool), [], 0)


# ---------------------------------------------------------------- 7: the share cut off


def test_the_share_cut_off_is_the_count_degrade_makes_on_the_same_tile(monkeypatch):
    at_native(monkeypatch, 20.0)
    image = textured()
    image[:, :32] = 0  # a black half: noise and stripes lose about half of what they add there
    built(monkeypatch, {"initial": image})
    found = read_conditions("initial", three_classes, degrade.conditions(), 11)
    tile_seed_ = tile_seed(11, cracks.Tile("initial", 0))
    cut = {}
    for condition in degrade.conditions():
        _, shares = degrade.apply(image, condition, tile_seed_, 20.0, count=True)
        assert found["conditions"][condition.name]["share_cut_off"] == list(shares)
        cut[condition.name] = shares
    assert cut["blur-1"] == (0.0,) and cut["low-contrast-0.5"] == (0.0,)
    assert 0.2 < cut["noise-20"][0] < 0.3  # half of the black half: a quarter of the pixels
    assert cut["coarsen-45+noise-10"][0] == 0.0 and cut["coarsen-45+noise-10"][1] > 0.0
    assert found["conditions"]["noise-20"]["share_cut_off"] == [cut["noise-20"][0]]


def test_the_share_cut_off_of_a_section_is_the_mean_over_its_tiles(monkeypatch):
    black = textured()
    black[:, :32] = 0
    plain = np.full((64, 64), 128, np.uint8)  # noise of 20 never reaches either end of the range
    tiles_of(monkeypatch, {("initial", 0): black, ("initial", 2): plain}, {"initial": (0, 2)})
    noisy = single("noise-20", ("noise", 20))
    found = read_conditions("initial", three_classes, [noisy], 3)
    seen = [
        degrade.apply(image, noisy, tile_seed(3, cracks.Tile("initial", n)), 22.3, count=True)[1][0]
        for n, image in ((0, black), (2, plain))
    ]
    assert seen[0] > 0.2 and seen[1] == 0.0
    assert found["conditions"]["noise-20"]["share_cut_off"] == [pytest.approx(sum(seen) / 2)]


# ---------------------------------------------------------------- the three sections


def test_the_totals_over_the_sections_are_summed_before_the_ratio_is_made(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "RESULTS", tmp_path / "results")
    made = lay_models(tmp_path / "results")
    images = {"initial": strips((8, 2), (20, 4)), "cycled": strips((8, 4), (20, 4), (32, 8))}
    built(monkeypatch, images)
    at_native(monkeypatch, 20.0)
    by_four = [single("coarsen-4", (COARSEN, 80))]
    asked = []

    def load(section, file):
        asked.append((section, file.name))
        return dark_lines

    result = coarse_reading.run_conditions(["cycled", "initial"], 5, load=load, conditions=by_four)
    assert asked == [("initial", "initial-seed0.pt"), ("cycled", "cycled-seed0.pt")]
    assert list(result["sections"]) == ["initial", "cycled"]
    for section in ("initial", "cycled"):
        assert result["sections"][section]["model"] == {
            "file": f"{section}-seed0.pt",
            "sha256": hashlib.sha256(made[section]).hexdigest(),
        }
    assert result["seed"] == 5
    json.dumps(result)  # everything in it can be written to the results file
    over = result["over_sections"]
    assert over["sections"] == ["initial", "cycled"]
    assert over["full_sharpness"]["in_grain"]["count"] == 2 + 3
    assert over["conditions"]["coarsen-4"]["totals"]["in_grain"]["count"] == 1 + 3  # one 2 px lost
    cell = over["conditions"]["coarsen-4"]["against_full_sharpness"]["in_grain"]["count"]
    assert cell == {"ratio": 4 / 5, "holds": True}  # not the mean of 1 / 2 and 3 / 3, 0.75
    one = result["sections"]["initial"]["conditions"]["coarsen-4"]["against_full_sharpness"]
    assert one["in_grain"]["count"]["ratio"] == 1 / 2


def test_the_sections_that_cannot_be_read_are_refused_before_any_model_is_loaded():
    def load(section, file):
        raise AssertionError("no model should be loaded")

    for bad in ([], ["initial", "initial"], ["initial", "elsewhere"]):
        with pytest.raises(ValueError, match="section"):
            coarse_reading.run_conditions(bad, 0, load=load)
    with pytest.raises(ValueError, match="seed"):
        coarse_reading.run_conditions(["initial"], -1, load=load)


def test_a_missing_model_file_stops_the_run(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "RESULTS", tmp_path / "results")
    lay_models(tmp_path / "results", sections=["initial"])
    built(monkeypatch, {s: strip_image(10) for s in cracks.SECTIONS})
    with pytest.raises(FileNotFoundError):
        coarse_reading.run_conditions(
            ["initial", "cycled"], 0, load=lambda s, f: three_classes, conditions=[]
        )


# ---------------------------------------------------------------- the command and the table


def test_the_command_writes_conditions_read_json_with_the_seed_and_prints_the_table(
    monkeypatch, tmp_path, capsys
):
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    asked = []

    def fake(sections, seed):
        asked.append((sections, seed))
        return {"seed": seed, "sections": {}}

    monkeypatch.setattr(coarse_reading, "run_conditions", fake)
    monkeypatch.setattr(coarse_reading, "conditions_table", lambda found: "THE TABLE")
    assert cli.main(["read-conditions", "initial", "cycled", "--seed", "7"]) == 0
    assert asked == [(["initial", "cycled"], 7)]
    written = json.loads((tmp_path / "conditions-read.json").read_text(encoding="utf-8"))
    assert written["command"] == "errorbudget read-conditions initial cycled --seed 7"
    assert written["exit_code"] == 0
    assert written["result"]["seed"] == 7
    for key in ("commit", "start", "end", "output_sha256"):
        assert key in written
    assert "THE TABLE" in capsys.readouterr().out


def test_the_command_records_the_length_it_used_and_names_the_file_for_any_but_the_default(
    monkeypatch, tmp_path, capsys
):
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    named = []

    def fake(sections, seed, length="2026-12-18"):
        named.append(length)
        return {"seed": seed, "sections": {}}

    monkeypatch.setattr(coarse_reading, "run_conditions", fake)
    monkeypatch.setattr(coarse_reading, "conditions_table", lambda found: "THE TABLE")
    assert cli.main(["read-conditions", "initial", "--seed", "7"]) == 0
    written = json.loads((tmp_path / "conditions-read.json").read_text(encoding="utf-8"))
    assert written["result"]["length"] == "2026-12-18"
    assert cli.main(["read-conditions", "initial", "--seed", "7", "--length", "2026-12-20"]) == 0
    assert named == ["2026-12-18", "2026-12-20"]
    later = json.loads(
        (tmp_path / "conditions-read-length-2026-12-20.json").read_text(encoding="utf-8")
    )
    assert later["command"] == ("errorbudget read-conditions initial --seed 7 --length 2026-12-20")
    assert later["result"]["length"] == "2026-12-20"
    capsys.readouterr()


def test_the_command_has_no_default_seed(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    with pytest.raises(SystemExit) as stopped:
        cli.main(["read-conditions", "initial"])
    assert stopped.value.code == 2
    assert not list(tmp_path.iterdir())


def test_the_table_lists_every_condition_in_order_and_derives_no_limit(monkeypatch):
    built(monkeypatch, {"initial": textured()})
    section = read_conditions("initial", three_classes, degrade.conditions(), 0)
    shown = coarse_reading.conditions_table({"seed": 0, "sections": {"initial": section}})
    positions = [shown.index(name) for name in NAMES]
    assert positions == sorted(positions)
    assert "no limit" in shown.lower()
    assert "initial" in shown and "seed 0" in shown


# ---------------------------------------------------------------- real tiles, where the data are


@pytest.mark.data
@pytest.mark.skipif(not (DATA / "cracks").exists(), reason="images not downloaded")
@pytest.mark.parametrize("section", ["initial", "cycled"])
def test_a_real_tile_is_read_under_every_condition_and_the_share_is_degrades_own(
    monkeypatch, section
):
    real = cracks.tiles
    tile = next(t for t in real(section) if t.row % 2 == 0 and t.col % 2 == 0)
    monkeypatch.setattr(cracks, "tiles", lambda s, labels="assisted": [tile])
    image = cracks.tile_image(tile)
    native = cracks.SECTIONS[section].nm_per_px
    start = time.thread_time()  # the test thread's own processor time, not the wall clock
    found = read_conditions(section, three_classes, degrade.conditions(), 2)
    seconds = time.thread_time() - start
    assert seconds < 120  # a loose bound: the time itself is reported by hand, not tested
    assert found["tiles_used"] == 1
    assert list(found["conditions"]) == NAMES
    seed = tile_seed(2, tile)
    for condition in degrade.conditions():
        _, shares = degrade.apply(image, condition, seed, native, count=True)
        assert found["conditions"][condition.name]["share_cut_off"] == list(shares)
