"""The crops of a section's published labels, as a population of labels, model values and scores.

The section, its labelled tiles and its map file are built (`built_published.py`): nothing here
reads a real image, label, map or trained model.
"""

import built_published as world
import numpy as np
import pytest

from errorbudget import coverage, cracks, paths, plan, published
from errorbudget.crops import Crop

AREA = world.SIZE**2
CLASSES = ("in_grain", "hairline", "open", "any")


def where(set_, row_col):
    return [(c.row, c.col) for c in set_.crops].index(row_col)


# ---- 1. the crops of the set ----------------------------------------------------------------


def test_1_the_set_is_the_top_coating_crops_inside_the_rows_and_held_whole_by_a_labelled_tile(
    tmp_path, monkeypatch
):
    built = world.build(tmp_path, monkeypatch)
    found = published.crop_set("initial")
    assert [(c.row, c.col) for c in found] == built.wanted
    assert {c.coating for c in found} == {"top"}
    assert all(c.size == world.SIZE and c.section == "initial" for c in found)
    rows = {c.row for c in found}
    assert rows == {320, 576, 832, 1088}  # not 64 (above), 1,344 (it ends at 1,600) or 1,600
    assert (
        len(found) == 18
    )  # 4 rows x 5 columns, less the 2 crops of the last column that no tile holds
    assert (832, 1024) not in built.wanted and (1088, 1024) not in built.wanted
    # the bottom coating was built to overlap these rows: none of its crops came in
    bottom = [c for c in plan_frame("bottom") if c.row >= 320 and c.row + world.SIZE <= 1536]
    assert bottom and not set(bottom) & set(found)


def plan_frame(coating):
    from errorbudget.crops import frame

    return [c for c in frame("initial", world.SIZE) if c.coating == coating]


def test_1_the_limits_are_two_named_numbers_and_the_budgets_rows():
    assert (published.ROW_FIRST, published.ROW_STOP) == (320, 1536)
    assert published.COATING == "top" and published.SIZE == 256


def test_1_a_crop_held_by_two_tiles_is_read_from_the_first(tmp_path, monkeypatch):
    built = world.build(tmp_path, monkeypatch)
    got = published.read_set("initial")
    holders = published.holding_tiles("initial", got.crops)
    at = where(got, world.OVERLAPPED)
    assert holders[at].number == 0  # tiles 0, 1 and 32 all hold it whole
    # tile 0's marks (100 pixels of in-grain), not tile 1's (open) or tile 32's (hairline)
    assert got.label["in_grain"][at] == 100
    assert got.label["open"][at] == 0 and got.label["hairline"][at] == 0
    assert got.label["any"][at] == 100
    assert built.asked == [0, 1, 32]  # each tile that is a crop's first holder, read once


def test_1_the_stored_sections_labels_are_read_here_and_the_sampling_plans_rule_stays(
    tmp_path, monkeypatch
):
    world.build(tmp_path, monkeypatch)
    assert len(published.crop_set("stored")) == 18
    with pytest.raises(ValueError, match="stored are not read"):
        plan.published_areas("stored", [])
    assert plan.PUBLISHED_SECTIONS == ("initial", "cycled")


# ---- 2. the population ----------------------------------------------------------------------


@pytest.mark.parametrize("crack_class", CLASSES)
def test_2_label_model_value_and_score_of_a_hand_worked_crop(tmp_path, monkeypatch, crack_class):
    world.build(tmp_path, monkeypatch)
    population = published.population("initial", crack_class)
    at = where(published.read_set("initial"), world.HAND)
    assert population.truth[at] == world.HAND_LABELS[crack_class]
    assert population.model[at] == world.HAND_SHARES[crack_class] * AREA
    assert population.score[at] == world.HAND_SHARES["any"]  # the score is the share of any class
    assert isinstance(population, coverage.Population)  # the draw and count code takes it unchanged


def test_2_every_crop_of_the_set_has_its_own_values(tmp_path, monkeypatch):
    built = world.build(tmp_path, monkeypatch)
    for crack_class in CLASSES:
        population = published.population("initial", crack_class)
        assert len(population.truth) == len(built.wanted) == 18
        for i, (row, col) in enumerate(built.wanted):
            assert population.model[i] == built.shares[(row, col)][crack_class] * AREA
            assert population.score[i] == built.shares[(row, col)]["any"]
    # tile 0's marks in two crops; the marks of tiles 1 and 32 in a crop tile 0 holds are not read
    assert published.population("initial", "any").truth.sum() == 556 + 100


def test_2_the_population_carries_the_area_of_the_set(tmp_path, monkeypatch):
    world.build(tmp_path, monkeypatch)
    population = published.population("initial", "open")
    assert population.area_px == 18 * AREA
    nm = cracks.SECTIONS["initial"].nm_per_px
    assert population.area_um2 == pytest.approx(18 * AREA * nm**2 / 1e6)
    assert [(c.row, c.col) for c in population.crops] == [
        (c.row, c.col) for c in published.crop_set("initial")
    ]
    assert population.source["class"] == "open" and population.source["section"] == "initial"
    assert "published labels" in population.units


def test_2_a_map_of_another_model_is_refused(tmp_path, monkeypatch):
    world.build(tmp_path, monkeypatch, model_file="initial-seed1.pt")
    with pytest.raises(ValueError, match=r"initial-seed0\.pt"):
        published.population("initial", "open")


def test_2_a_map_of_the_model_of_another_section_is_refused(tmp_path, monkeypatch):
    world.build(tmp_path, monkeypatch, model_file="cycled-seed0.pt")
    with pytest.raises(ValueError, match="seed-0 model"):
        published.population("initial", "open")


def test_2_a_map_whose_recorded_hash_is_not_that_of_the_seed_0_model_file_is_refused(
    tmp_path, monkeypatch
):
    # the file name is the right one, but the file was replaced after the map was made
    world.build(tmp_path, monkeypatch, sha256="1" * 64)
    with pytest.raises(ValueError, match="another model") as bad:
        published.population("initial", "open")
    assert "1" * 64 in str(bad.value) and "hash" in str(bad.value)


def test_2_a_map_is_refused_in_a_sentence_when_the_model_file_is_not_there(tmp_path, monkeypatch):
    world.build(tmp_path, monkeypatch, model=False)
    with pytest.raises(ValueError, match=r"initial-seed0\.pt.*not in"):
        published.population("initial", "open")


def test_2_a_map_with_a_crop_of_the_set_missing_is_refused(tmp_path, monkeypatch):
    world.build(tmp_path, monkeypatch, drop=(576, 512))
    with pytest.raises(ValueError, match="does not hold"):
        published.population("initial", "open")


def test_2_a_map_for_crops_of_another_size_is_refused(tmp_path, monkeypatch):
    world.build(tmp_path, monkeypatch, size=128)
    with pytest.raises(ValueError, match="128"):
        published.population("initial", "open")


def test_2_a_map_with_a_share_that_is_not_a_number_at_or_above_zero_is_refused(
    tmp_path, monkeypatch
):
    built = world.build(tmp_path, monkeypatch)
    built.shares[world.HAND]["open"] = -0.25
    world.write_map(built.results, built.shares)
    with pytest.raises(ValueError, match="finite number at or above zero"):
        published.population("initial", "open")
    built.shares[world.HAND]["open"] = float("nan")
    world.write_map(built.results, built.shares)
    with pytest.raises(ValueError, match="finite number at or above zero"):
        published.population("initial", "any")


def test_2_a_class_that_is_not_one_is_refused(tmp_path, monkeypatch):
    world.build(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="crack class"):
        published.population("initial", "everything")


def test_2_the_population_goes_through_the_existing_draw_and_count_unchanged(tmp_path, monkeypatch):
    world.build(tmp_path, monkeypatch)
    population = published.population("initial", "any")
    found = coverage.coverage(
        population, 10, 0.0, "log-t", 5, 1, cuts_at=(0.7, 0.9), allocation="neyman"
    )
    assert found["true_total"] == population.truth.sum()


def test_the_crop_class_names_are_the_datasets_three_and_all_together():
    assert (*cracks.CLASSES, "any") == published.CLASSES
    assert published.CLASSES == ("in_grain", "hairline", "open", "any")


def test_a_crop_outside_the_frame_is_not_in_the_set_even_if_a_tile_holds_it(tmp_path, monkeypatch):
    world.build(tmp_path, monkeypatch)
    found = published.crop_set("initial")
    assert Crop("initial", "top", 64, 0, world.SIZE) not in found  # tile 0 holds it, row 64 < 320
    assert Crop("initial", "top", 1344, 0, world.SIZE) not in found  # it ends below row 1,536


def test_the_map_reader_looks_in_the_results_folder_it_is_given(tmp_path, monkeypatch):
    built = world.build(tmp_path, monkeypatch)
    elsewhere = tmp_path / "elsewhere"
    monkeypatch.setattr(paths, "RESULTS", elsewhere)  # nothing there: the default is not used
    with pytest.raises(FileNotFoundError):
        published.population("initial", "open")
    got = published.population("initial", "open", results=built.results)
    assert len(got.truth) == 18


def test_numpy_arrays_hold_floats(tmp_path, monkeypatch):
    world.build(tmp_path, monkeypatch)
    population = published.population("initial", "open")
    assert population.truth.dtype == float and np.isfinite(population.model).all()
