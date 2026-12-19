"""Known answers for picking crops at random with known odds, exporting them blind, and weighting
hand labels back to a total. Nothing here loads a model, so nothing here needs PyTorch."""

import json
import re
import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from errorbudget import cracks, crops
from errorbudget.crops import Crop, Pick, draw, estimate, export, frame, groups
from errorbudget.paths import DATA
from errorbudget.record import recorded

# ---- the frame -------------------------------------------------------------------------------

SHAPE = (2000, 1000)
ROWS = ((100, 1000), (1200, 1900))


def small_frame(size=256, **more):
    return frame("initial", size, shape=SHAPE, rows=ROWS, **more)


def test_frame_has_as_many_squares_as_fit_whole_in_each_coating():
    found = small_frame()
    # top: 900 rows hold 3 squares of 256; bottom: 700 rows hold 2; 1000 columns hold 3.
    assert [c.coating for c in found].count("top") == 3 * 3
    assert [c.coating for c in found].count("bottom") == 2 * 3
    assert len(found) == 15


def test_every_square_lies_inside_its_coating_and_the_image():
    for c in small_frame(100):
        r0, r1 = ROWS[0] if c.coating == "top" else ROWS[1]
        assert r0 <= c.row and c.row + c.size <= r1
        assert c.col >= 0 and c.col + c.size <= SHAPE[1]


def test_no_two_squares_overlap():
    found = small_frame(100)
    taken = np.zeros(SHAPE, int)
    for c in found:
        taken[c.row : c.row + c.size, c.col : c.col + c.size] += 1
    assert taken.max() == 1
    assert taken.sum() == len(found) * 100 * 100


def test_the_grid_starts_at_the_coatings_first_row_and_the_left_edge():
    found = small_frame()
    assert found[0] == Crop("initial", "top", 100, 0, 256)
    assert {c.row for c in found if c.coating == "bottom"} == {1200, 1456}
    assert {c.col for c in found} == {0, 256, 512}


def test_order_is_top_before_bottom_then_row_then_column():
    found = small_frame()
    order = [(c.coating != "top", c.row, c.col) for c in found]
    assert order == sorted(order)


def test_one_coating_only():
    only = small_frame(coatings=("top",))
    assert len(only) == 9
    assert {c.coating for c in only} == {"top"}
    assert {c.coating for c in small_frame(coatings=("bottom",))} == {"bottom"}


def test_an_unknown_coating_is_refused():
    with pytest.raises(ValueError):
        small_frame(coatings=("middle",))


# ---- the groups ------------------------------------------------------------------------------


def test_a_score_on_a_cut_goes_to_the_upper_group_and_zeros_to_group_zero():
    scores = np.array([0.0, 0.0, 0.009, 0.01, 0.05, 0.2, 0.9])
    assert groups(scores, [0.01, 0.2]).tolist() == [0, 0, 0, 1, 1, 2, 2]


def test_no_cuts_is_one_group():
    assert groups(np.array([0.0, 0.5]), []).tolist() == [0, 0]


@pytest.mark.parametrize("cuts", [[0.2, 0.01], [0.1, 0.1]])
def test_cuts_that_do_not_increase_are_refused(cuts):
    with pytest.raises(ValueError):
        groups(np.array([0.0]), cuts)


# ---- the draw --------------------------------------------------------------------------------

GROUP_OF = np.repeat([0, 1, 2], [10, 20, 5])
TAKE = [2, 5, 5]


def test_draw_takes_exactly_the_asked_number_in_each_group():
    picks = draw(GROUP_OF, TAKE, seed=1)
    assert [sum(p.group == g for p in picks) for g in range(3)] == TAKE
    assert all(GROUP_OF[p.index] == p.group for p in picks)


def test_no_crop_is_picked_twice_and_picks_are_sorted_by_index():
    for seed in range(50):
        indexes = [p.index for p in draw(GROUP_OF, TAKE, seed)]
        assert len(set(indexes)) == len(indexes)
        assert indexes == sorted(indexes)


def test_a_group_taken_whole_is_picked_whole():
    assert {p.index for p in draw(GROUP_OF, TAKE, 0) if p.group == 2} == set(range(30, 35))


def test_same_seed_same_picks_another_seed_other_picks():
    assert draw(GROUP_OF, TAKE, 7) == draw(GROUP_OF, TAKE, 7)
    assert draw(GROUP_OF, TAKE, 7) != draw(GROUP_OF, TAKE, 8)


def test_odds_are_taken_over_held_and_weight_is_their_inverse():
    by_group = {p.group: p for p in draw(GROUP_OF, TAKE, 3)}
    assert by_group[0].odds == pytest.approx(2 / 10)
    assert by_group[1].odds == pytest.approx(5 / 20)
    assert by_group[2].odds == pytest.approx(1.0)
    assert [by_group[g].weight for g in range(3)] == pytest.approx([5.0, 4.0, 1.0])


def test_asking_for_more_than_a_group_holds_is_refused():
    with pytest.raises(ValueError):
        draw(GROUP_OF, [11, 5, 5], 0)
    with pytest.raises(ValueError):
        draw(GROUP_OF, [2, 5, 5, 1], 0)  # a fourth group that holds nothing


def test_a_group_that_holds_crops_must_be_given_some_odds():
    with pytest.raises(ValueError):
        draw(GROUP_OF, [2, 0, 5], 0)
    with pytest.raises(ValueError):
        draw(GROUP_OF, [2, 5], 0)  # nothing said about group 2


# ---- the estimate ----------------------------------------------------------------------------


def population():
    """1,000 crops in three groups; the biggest group holds nothing but zeros."""
    rng = np.random.default_rng(12)
    group_of = np.repeat([0, 1, 2], [600, 300, 100])
    values = np.concatenate([np.zeros(600), rng.integers(1, 6, 300), rng.integers(10, 21, 100)])
    return group_of, values.astype(float)


def estimates(group_of, values, take, seeds=4000, weigh=None):
    found = []
    for seed in range(seeds):
        picks = draw(group_of, take, seed)
        if weigh is not None:
            picks = [replace(p, weight=weigh) for p in picks]
        found.append(estimate(values[[p.index for p in picks]], picks))
    return np.array(found)


def test_estimate_is_values_times_weights_added_up():
    picks = [Pick(0, 0, 0.5, 2.0), Pick(4, 1, 0.25, 4.0)]
    assert estimate([3.0, 5.0], picks) == pytest.approx(3 * 2 + 5 * 4)
    assert estimate([], []) == 0.0
    with pytest.raises(ValueError):
        estimate([1.0], picks)


def test_the_average_estimate_is_the_true_total_also_with_a_group_of_zeros():
    group_of, values = population()
    take = [5, 30, 40]  # unequal: 0.8% of the zeros, 10% of the middle, 40% of the largest
    truth = values.sum()
    found = estimates(group_of, values, take)
    standard_error = found.std(ddof=1) / np.sqrt(len(found))
    assert standard_error > 0
    assert abs(found.mean() - truth) < 4 * standard_error


def test_one_weight_for_every_pick_misses_the_total_by_far_more():
    group_of, values = population()
    take = [5, 30, 40]
    truth = values.sum()
    right = estimates(group_of, values, take)
    right_miss = abs(right.mean() - truth)
    # The same picks, every one weighted as if the whole frame had been sampled at one rate.
    same = estimates(group_of, values, take, weigh=len(values) / sum(take))
    standard_error = same.std(ddof=1) / np.sqrt(len(same))
    assert abs(same.mean() - truth) > 0.5 * truth
    assert abs(same.mean() - truth) > 20 * standard_error
    assert abs(same.mean() - truth) > 50 * right_miss


# ---- the scores ------------------------------------------------------------------------------

TOP_BOTTOM = ((0, 1300), (1300, 2100))


def built_image():
    """2,100 x 1,300 grey image with three blocks: 200 grey twice, 255 grey once."""
    image = np.zeros((2100, 1300), np.uint8)
    image[0:100, 0:100] = 200  # wholly inside the crop at (0, 0)
    image[200:312, 1100:1200] = 255  # cut by a crop boundary at row 256
    image[1400:1500, 1200:1300] = 200  # reaches 20 px past the last whole crop column (1280)
    return image


def classes_by_grey(window):
    """Stand-in reader: class 0 and 1 mark 129..229 grey, class 2 marks 230 and above."""
    return np.stack([window > 128, (window > 128) & (window < 230), window >= 230])


def test_scores_agree_with_the_shares_counted_by_hand():
    image = built_image()
    seen = []

    def reader(window):
        seen.append(window.shape)
        return classes_by_grey(window)

    found = crops.scores(
        "initial",
        frame("initial", 256, shape=image.shape, rows=TOP_BOTTOM),
        reader,
        image,
        rows=TOP_BOTTOM,
    )
    area = 256 * 256
    key = ("in_grain", "hairline", "open", "any")
    expected = {
        (0, 0): (10000 / area, 10000 / area, 0.0, 10000 / area),
        (0, 1024): (5600 / area, 0.0, 5600 / area, 5600 / area),
        (256, 1024): (5600 / area, 0.0, 5600 / area, 5600 / area),
        (1300, 1024): (8000 / area, 8000 / area, 0.0, 8000 / area),
    }
    assert len(found) == 25 + 15
    for crop, shares in found.items():
        assert tuple(shares) == key
        want = expected.get((crop.row, crop.col), (0.0, 0.0, 0.0, 0.0))
        assert [shares[k] for k in key] == pytest.approx(want), crop
    assert set(seen) == {(1024, 1024)}
    assert len(seen) == 6  # top: rows 0 and 1024 by columns 0 and 276; bottom: row 1076 by both


def marks_the_first_512(window):
    """Stand-in reader that depends on where in the window a pixel is, not on the image."""
    marks = np.zeros((3, *window.shape), bool)
    marks[0, :512, :] = True
    marks[1, :, :512] = True
    return marks


def test_the_window_that_scores_a_crop_is_the_first_one_that_holds_it_whole():
    image = built_image()
    found = crops.scores(
        "initial",
        frame("initial", 256, shape=image.shape, rows=TOP_BOTTOM),
        marks_the_first_512,
        image,
        rows=TOP_BOTTOM,
    )
    # Row windows start at 0 and 1024 on top, and the bottom one starts at 1300 but runs past
    # row 2100, so it is shifted back to 1076. A crop at row r is r - start into its window.
    by_row = {0: 1.0, 256: 1.0, 512: 0.0, 768: 0.0, 1024: 1.0, 1300: 1.0, 1556: 32 / 256, 1812: 0.0}
    # Column windows start at 0 and 1024 shifted back to 276, so the two overlap: a crop at
    # column 512 or 768 lies in both and belongs to the first (start 0); 1024 only to the second.
    by_column = {0: 1.0, 256: 1.0, 512: 0.0, 768: 0.0, 1024: 0.0}
    for crop, shares in found.items():
        assert shares["in_grain"] == pytest.approx(by_row[crop.row]), crop
        assert shares["hairline"] == pytest.approx(by_column[crop.col]), crop
        assert shares["open"] == 0.0


def test_a_crop_that_no_window_holds_whole_is_refused():
    image = built_image()
    too_big = Crop("initial", "top", 0, 0, 2000)
    with pytest.raises(ValueError):
        crops.scores("initial", [too_big], classes_by_grey, image, rows=TOP_BOTTOM)


def test_a_reader_that_answers_in_the_wrong_shape_is_refused():
    image = built_image()
    one = [Crop("initial", "top", 0, 0, 256)]
    with pytest.raises(ValueError):
        crops.scores("initial", one, lambda w: w > 128, image, rows=TOP_BOTTOM)


# ---- the export ------------------------------------------------------------------------------

EXPORT_SHAPE = (1100, 800)
EXPORT_ROWS = ((0, 512), (600, 1100))


def export_setup(tmp_path, seed=3):
    rng = np.random.default_rng(5)
    image = rng.integers(0, 256, EXPORT_SHAPE, dtype=np.uint8)
    every = frame("initial", 128, shape=EXPORT_SHAPE, rows=EXPORT_ROWS)  # 24 + 18 crops
    group_of = np.arange(len(every)) % 3
    picks = draw(group_of, [4, 3, 3], seed=2)

    def cut(crop):
        return image[crop.row : crop.row + crop.size, crop.col : crop.col + crop.size]

    folder = tmp_path / "crops"
    key_path = tmp_path / "key.json"
    key = export(picks, every, cut, folder, key_path, seed)
    return image, every, picks, folder, key_path, key, cut


def test_names_are_numbered_from_one_and_say_nothing_else(tmp_path):
    *_, folder, _, key, _ = export_setup(tmp_path)
    names = sorted(p.name for p in folder.iterdir())
    assert names == [f"crop-{i:04d}.png" for i in range(1, 11)]
    assert all(re.fullmatch(r"crop-\d{4}\.png", n) for n in names)
    assert sorted(key) == names


def test_the_number_does_not_follow_the_frame_order(tmp_path):
    _, every, picks, _, _, key, _ = export_setup(tmp_path)
    frame_position = {(c.row, c.col, c.coating): i for i, c in enumerate(every)}
    in_numbered_order = [
        frame_position[(key[n]["row"], key[n]["col"], key[n]["coating"])] for n in sorted(key)
    ]
    assert in_numbered_order != sorted(in_numbered_order)
    # The same seed gives the same numbering, another seed another one.
    again = export_setup(tmp_path / "again")[5]
    other = export_setup(tmp_path / "other", seed=4)[5]
    assert again == key
    assert other != key


def test_each_file_holds_exactly_the_cut_pixels(tmp_path):
    *_, folder, _, key, cut = export_setup(tmp_path)
    for name, about in key.items():
        crop = Crop(about["section"], about["coating"], about["row"], about["col"], about["size"])
        with Image.open(folder / name) as picture:
            assert picture.mode == "L"
            assert np.array_equal(np.asarray(picture), cut(crop))


def png_chunks(data):
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    found, at = [], 8
    while at < len(data):
        length = int.from_bytes(data[at : at + 4], "big")
        found.append(data[at + 4 : at + 8].decode("ascii"))
        at += 12 + length
    return found


def test_files_hold_no_text_and_no_name_of_a_section(tmp_path):
    *_, folder, _, key, _ = export_setup(tmp_path)
    for name in key:
        data = (folder / name).read_bytes()
        chunks = png_chunks(data)
        assert set(chunks) <= {"IHDR", "PLTE", "IDAT", "IEND"}, chunks
        assert not {"tEXt", "iTXt", "zTXt", "eXIf"} & set(chunks)
        for word in (b"initial", b"cycled", b"stored", b"top", b"bottom", b"crop"):
            assert word not in data


def test_the_key_maps_every_name_back_to_its_crop_and_its_odds(tmp_path):
    _, every, picks, _, key_path, key, _ = export_setup(tmp_path)
    assert json.loads(key_path.read_text(encoding="utf-8")) == key
    want = {every[p.index]: p for p in picks}
    got = {}
    for about in key.values():
        crop = Crop(about["section"], about["coating"], about["row"], about["col"], about["size"])
        got[crop] = about
    assert set(got) == set(want)
    for crop, pick in want.items():
        assert (got[crop]["group"], got[crop]["odds"], got[crop]["weight"]) == (
            pick.group,
            pick.odds,
            pick.weight,
        )


def test_a_key_inside_the_folder_of_pictures_is_refused(tmp_path):
    every = frame("initial", 128, shape=EXPORT_SHAPE, rows=EXPORT_ROWS)
    picks = draw(np.zeros(len(every), int), [2], 0)
    folder = tmp_path / "crops"
    with pytest.raises(ValueError):
        export(
            picks,
            every,
            lambda c: np.zeros((c.size, c.size), np.uint8),
            folder,
            folder / "key.json",
            0,
        )
    assert not folder.exists() or not any(folder.iterdir())


def test_a_folder_that_already_holds_files_is_refused(tmp_path):
    export_setup(tmp_path)
    with pytest.raises(ValueError):
        export_setup(tmp_path)


# ---- the labels and the weighted totals ------------------------------------------------------


def key_of(*rows, size=256):
    return {
        name: {
            "section": section,
            "coating": "top",
            "row": 0,
            "col": 0,
            "size": size,
            "group": 0,
            "odds": 1 / weight,
            "weight": weight,
        }
        for name, section, weight in rows
    }


def grey_of(size=256, shift=0):
    """A built crop that runs through dark and bright greys, 0 and 255 among them."""
    row, col = np.mgrid[0:size, 0:size]
    return ((3 * row + col + shift) % 256).astype(np.uint8)


PURE = {"red": (255, 0, 0), "green": (0, 255, 0), "blue": (0, 0, 255)}


def write_crop(folder, name, shift=0, size=256):
    Image.fromarray(grey_of(size, shift)).save(folder / name)


def label(folder, name, red=None, green=None, blue=None, size=256, shift=0):
    """Write the crop and its label: the crop in colour with boxes painted over in pure colour."""
    write_crop(folder, name, shift, size)
    picture = np.repeat(grey_of(size, shift)[..., None], 3, axis=2)
    for channel, box in enumerate((red, green, blue)):
        if box is not None:
            picture[(*box, slice(None))] = 0
            picture[(*box, channel)] = 255
    Image.fromarray(picture).save(folder / name.replace(".png", "-label.png"))


def spoil(folder, name, pixels, shift=0):
    """Write the crop and a label whose painted-over pixels are given as {(x, y): (r, g, b)}."""
    write_crop(folder, name, shift)
    picture = np.repeat(grey_of(256, shift)[..., None], 3, axis=2)
    for (x, y), value in pixels.items():
        picture[y, x] = value
    Image.fromarray(picture).save(folder / name.replace(".png", "-label.png"))


def test_a_drawn_label_reads_back_as_the_three_classes(tmp_path):
    key = key_of(("crop-0001.png", "initial", 2.0))
    label(
        tmp_path,
        "crop-0001.png",
        red=(slice(10, 13), slice(8, 248)),
        green=(slice(50, 54), slice(0, 100)),
        blue=(slice(200, 210), slice(200, 210)),
    )
    found = crops.read_labels(tmp_path, key)
    assert found["missing"] == []
    mask = found["labels"]["crop-0001.png"]
    assert mask.shape == (3, 256, 256) and mask.dtype == bool
    assert [int(m.sum()) for m in mask] == [3 * 240, 4 * 100, 100]
    assert (
        mask[0, 10:13, 8:248].all()
        and mask[1, 50:54, :100].all()
        and mask[2, 200:210, 200:210].all()
    )
    assert tuple(cracks.CLASSES) == ("in_grain", "hairline", "open")


def test_a_label_identical_to_its_crop_is_no_crack_and_not_missing(tmp_path):
    key = key_of(("crop-0001.png", "initial", 2.0), ("crop-0002.png", "initial", 2.0))
    label(tmp_path, "crop-0001.png")  # an RGB copy of the crop
    write_crop(tmp_path, "crop-0002.png", shift=7)
    # a greyscale copy of the crop is the same thing
    Image.fromarray(grey_of(256, 7)).save(tmp_path / "crop-0002-label.png")
    crop = np.asarray(Image.open(tmp_path / "crop-0001.png"))
    assert crop.min() == 0 and crop.max() == 255  # dark and bright greys are in the test
    found = crops.read_labels(tmp_path, key)
    assert found["missing"] == []
    for mask in found["labels"].values():
        assert mask.shape == (3, 256, 256) and not mask.any()
    totals = crops.weighted_totals(found, key)
    assert totals["initial"]["crops"] == 2 and totals["initial"]["any"]["area_nm2"] == 0.0


def test_grey_within_two_of_the_crop_is_unpainted_and_three_away_is_refused(tmp_path):
    key = key_of(("crop-0001.png", "initial", 2.0))
    for off in (-2, 2):
        picture = np.repeat(grey_of()[..., None].astype(int), 3, axis=2)
        picture = np.clip(picture + off, 0, 255).astype(np.uint8)
        write_crop(tmp_path, "crop-0001.png")
        Image.fromarray(picture).save(tmp_path / "crop-0001-label.png")
        found = crops.read_labels(tmp_path, key)
        assert not found["labels"]["crop-0001.png"].any()
    # 3 away: use pixels in the middle of the range so that no clipping is involved
    spoil(tmp_path, "crop-0001.png", {(9, 9): (grey_of()[9, 9] + 3,) * 3})
    with pytest.raises(ValueError, match=r"1 pixel\(s\) .*x=9, y=9"):
        crops.read_labels(tmp_path, key)


def test_the_colour_rule_is_a_channel_at_200_and_the_other_two_at_60(tmp_path):
    key = key_of(("crop-0001.png", "initial", 2.0))
    accepted = {(1, 1): (200, 60, 60), (3, 1): (60, 200, 60), (5, 1): (60, 60, 255)}
    spoil(tmp_path, "crop-0001.png", accepted)
    mask = crops.read_labels(tmp_path, key)["labels"]["crop-0001.png"]
    assert [int(m.sum()) for m in mask] == [1, 1, 1]
    assert mask[0, 1, 1] and mask[1, 1, 3] and mask[2, 1, 5]
    for refused in [(199, 0, 0), (255, 61, 0), (255, 0, 61), (255, 255, 0), (255, 120, 0)]:
        spoil(tmp_path, "crop-0001.png", {(4, 2): refused})
        with pytest.raises(ValueError, match=r"x=4, y=2"):
            crops.read_labels(tmp_path, key)


def test_a_smoothed_edge_is_refused_with_the_file_the_count_and_the_first_place(tmp_path):
    key = key_of(("crop-0001.png", "initial", 2.0))
    soft = {  # red blended into grey, as a smoothing brush leaves it
        (7, 3): (230, 128, 128),
        (9, 3): (200, 100, 100),
        (2, 5): (255, 130, 130),
        (20, 20): (255, 0, 0),  # a clean painted pixel among them
    }
    spoil(tmp_path, "crop-0001.png", soft)
    with pytest.raises(ValueError) as why:
        crops.read_labels(tmp_path, key)
    message = str(why.value)
    assert "crop-0001-label.png" in message
    assert "3 pixel(s)" in message
    assert "x=7, y=3" in message  # first in reading order: row 3 comes before row 5


def test_a_label_painted_on_a_different_crop_is_refused(tmp_path):
    key = key_of(("crop-0001.png", "initial", 2.0))
    label(tmp_path, "crop-0001.png", shift=40, red=(slice(10, 12), slice(10, 50)))
    # the label is for another picture: put this crop's own picture beside it instead
    write_crop(tmp_path, "crop-0001.png", shift=0)
    with pytest.raises(
        ValueError, match=r"crop-0001-label.png holds \d+ pixel\(s\) that are neither"
    ) as why:
        crops.read_labels(tmp_path, key)
    wrong = int(re.search(r"holds (\d+) pixel", str(why.value)).group(1))
    # every pixel differs from the crop by 40 (mod 256) except the 2 x 40 painted ones
    assert wrong == 256 * 256 - 2 * 40
    # the right crop beside it reads fine
    write_crop(tmp_path, "crop-0001.png", shift=40)
    assert crops.read_labels(tmp_path, key)["labels"]["crop-0001.png"].sum() == 80


def test_a_label_with_no_crop_beside_it_cannot_be_checked(tmp_path):
    key = key_of(("crop-0001.png", "initial", 2.0))
    label(tmp_path, "crop-0001.png", red=(slice(0, 3), slice(0, 100)))
    (tmp_path / "crop-0001.png").unlink()
    with pytest.raises(ValueError, match="crop-0001.png"):
        crops.read_labels(tmp_path, key)


def test_a_missing_label_is_reported_not_skipped(tmp_path):
    key = key_of(("crop-0001.png", "initial", 2.0), ("crop-0002.png", "initial", 4.0))
    label(tmp_path, "crop-0001.png", red=(slice(0, 3), slice(0, 100)))
    write_crop(tmp_path, "crop-0002.png")  # a crop with no label file is missing, not empty
    found = crops.read_labels(tmp_path, key)
    assert found["missing"] == ["crop-0002.png"]
    assert list(found["labels"]) == ["crop-0001.png"]
    with pytest.raises(ValueError, match="crop-0002.png"):
        crops.weighted_totals(found, key)


def test_a_label_of_the_wrong_size_is_refused(tmp_path):
    key = key_of(("crop-0001.png", "initial", 2.0))
    write_crop(tmp_path, "crop-0001.png")
    Image.fromarray(np.zeros((100, 100, 3), np.uint8)).save(tmp_path / "crop-0001-label.png")
    with pytest.raises(ValueError, match=r"100 x 100, not 256 x 256"):
        crops.read_labels(tmp_path, key)
    label(tmp_path, "crop-0001.png", size=100)  # a crop of the wrong size is refused as well
    with pytest.raises(ValueError, match=r"crop-0001.png is 100 x 100, not 256 x 256"):
        crops.read_labels(tmp_path, key)


def test_a_label_that_is_not_the_crop_in_grey_or_colour_is_refused(tmp_path):
    key = key_of(("crop-0001.png", "initial", 2.0))
    write_crop(tmp_path, "crop-0001.png")
    Image.fromarray(np.zeros((256, 256), np.uint8)).save(tmp_path / "crop-0001-label.png")
    with pytest.raises(ValueError, match="neither pure red"):
        crops.read_labels(tmp_path, key)
    rgba = np.dstack(
        [np.repeat(grey_of()[..., None], 3, axis=2), np.full((256, 256), 255, np.uint8)]
    )
    Image.fromarray(rgba).save(tmp_path / "crop-0001-label.png")
    with pytest.raises(ValueError, match="RGBA"):
        crops.read_labels(tmp_path, key)
    Image.fromarray(grey_of()).convert("P").save(tmp_path / "crop-0001-label.png")
    with pytest.raises(ValueError, match="is P"):
        crops.read_labels(tmp_path, key)


def test_a_dark_green_pixel_over_a_black_crop_pixel_is_refused_as_not_grey(tmp_path):
    """(0, 40, 0) is within 2 of the crop's 0 in the red channel alone, and is not painted: only
    the rule that the three channels are equal refuses it."""
    key = key_of(("crop-0001.png", "initial", 2.0))
    assert grey_of()[0, 0] == 0
    spoil(tmp_path, "crop-0001.png", {(0, 0): (0, 40, 0)})
    with pytest.raises(ValueError, match="neither pure red") as why:
        crops.read_labels(tmp_path, key)
    assert "1 pixel(s)" in str(why.value) and "x=0, y=0" in str(why.value)


def test_a_crop_saved_as_an_rgb_picture_is_refused(tmp_path):
    key = key_of(("crop-0001.png", "initial", 2.0))
    label(tmp_path, "crop-0001.png", red=(slice(0, 3), slice(0, 100)))
    rgb = np.repeat(grey_of()[..., None], 3, axis=2)
    Image.fromarray(rgb).save(tmp_path / "crop-0001.png")
    with Image.open(tmp_path / "crop-0001.png") as saved:
        assert saved.mode == "RGB"
    with pytest.raises(ValueError, match="a crop is an 8-bit greyscale picture") as why:
        crops.read_labels(tmp_path, key)
    assert "crop-0001.png is RGB" in str(why.value)


def test_a_crop_saved_at_16_bits_is_refused_by_the_picture_type_alone(tmp_path):
    """The size is right, so only the check on the crop's picture type can refuse it."""
    key = key_of(("crop-0001.png", "initial", 2.0))
    label(tmp_path, "crop-0001.png", red=(slice(0, 3), slice(0, 100)))
    Image.fromarray(grey_of().astype(np.uint16)).save(tmp_path / "crop-0001.png")
    with Image.open(tmp_path / "crop-0001.png") as saved:
        assert saved.mode == "I;16"
    with pytest.raises(ValueError, match="crop-0001.png is I;16"):
        crops.read_labels(tmp_path, key)


FIXTURE = Path(__file__).parent / "imagej_fixture"


def test_labels_painted_by_imagej_itself_are_read_as_painted(tmp_path):
    """The files in tests/imagej_fixture were written by ImageJ through tools/label-crops.ijm,
    run by make_fixture.py (see there): three crops of 64 x 64, painted with the macro's pencil."""
    key = key_of(*[(f"crop-000{n}.png", "initial", 3.0) for n in (1, 2, 3)], size=64)
    found = crops.read_labels(FIXTURE, key)
    assert found["missing"] == []
    one, two, three = (found["labels"][f"crop-000{n}.png"] for n in (1, 2, 3))
    # crop 1: a width-2 stroke along row 5 from x=5 to x=50 draws rows 4 and 5, columns 4 to 50
    # (47 columns); a width-3 stroke down column 10 from y=20 to y=40 draws columns 9 to 11, rows 19
    # to 41 (23 rows); a width-1 stroke from (30, 30) to (55, 55) is 26 pixels; a fourth stroke
    # was undone and left no pixel
    assert [int(m.sum()) for m in one] == [47 * 2, 3 * 23, 26]
    assert one[0, 4:6, 4:51].all() and one[1, 19:42, 9:12].all()
    assert one[2][np.arange(30, 56), np.arange(30, 56)].all()
    assert not (one.sum(0) > 1).any()  # no pixel carries two classes
    assert not one[:, 8:14, 58:63].any()  # where the undone stroke was
    # crop 2 was passed over: its label is the crop and holds no crack
    assert not two.any()
    # crop 3: a red stroke was started again and discarded; one blue stroke of 11 pixels is left
    assert [int(m.sum()) for m in three] == [0, 0, 11]
    assert three[2, 40, 40:51].all()
    for n in (1, 2, 3):  # everything not painted is the crop's own grey, exactly
        crop = np.asarray(Image.open(FIXTURE / f"crop-000{n}.png")).astype(int)
        picture = np.asarray(Image.open(FIXTURE / f"crop-000{n}-label.png"))
        assert picture.shape == (64, 64, 3)
        unpainted = ~found["labels"][f"crop-000{n}.png"].any(0)
        assert (picture[unpainted] == crop[unpainted][:, None]).all()
    # the pictures are small, and weighted by hand: 69 pixels of hairline at weight 3
    assert sum(f.stat().st_size for f in FIXTURE.iterdir()) < 12_000
    totals = crops.weighted_totals(found, key)["initial"]
    nm = cracks.SECTIONS["initial"].nm_per_px
    assert totals["hairline"]["area_nm2"] == pytest.approx(69 * 3 * nm**2)
    assert totals["open"]["area_nm2"] == pytest.approx((26 + 11) * 3 * nm**2)


def test_the_fixtures_label_is_refused_beside_another_crop(tmp_path):
    for n in (1, 2, 3):
        shutil.copy(FIXTURE / f"crop-000{n}-label.png", tmp_path)
    for n, m in ((1, 2), (2, 3), (3, 1)):  # each label beside the next crop's picture
        shutil.copy(FIXTURE / f"crop-000{m}.png", tmp_path / f"crop-000{n}.png")
    key = key_of(("crop-0001.png", "initial", 3.0), size=64)
    with pytest.raises(ValueError, match="crop-0001-label.png holds"):
        crops.read_labels(tmp_path, key)


def test_the_log_the_macro_wrote_has_one_line_per_visit():
    lines = (FIXTURE / "labelling-log.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "crop,opened,saved"
    visits = [line.split(",") for line in lines[1:]]
    # crop 1, crop 2, crop 3, back to crop 2, on to crop 3 again
    assert [v[0] for v in visits] == ["crop-0001.png", "crop-0002.png", "crop-0003.png"] + [
        "crop-0002.png",
        "crop-0003.png",
    ]
    for _, opened, saved in visits:
        assert re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", opened)
        assert re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", saved)
        assert opened <= saved
    assert not any(name in line for line in lines for name in ("/", "\\", "key"))


def test_weighted_totals_add_up_area_and_length_by_hand(tmp_path):
    key = key_of(
        ("crop-0001.png", "initial", 2.0),
        ("crop-0002.png", "initial", 4.0),
        ("crop-0003.png", "stored", 10.0),
    )
    label(tmp_path, "crop-0001.png", red=(slice(100, 103), slice(8, 248)))  # 3 x 240 straight
    label(tmp_path, "crop-0002.png", green=(slice(20, 23), slice(20, 140)))  # 3 x 120 straight
    label(tmp_path, "crop-0003.png", blue=(slice(30, 40), slice(30, 40)))  # a 10 x 10 block
    totals = crops.weighted_totals(crops.read_labels(tmp_path, key), key)
    initial, stored = 22.28, 22.38  # nm per pixel, from cracks.SECTIONS
    assert cracks.SECTIONS["initial"].nm_per_px == initial
    assert cracks.SECTIONS["stored"].nm_per_px == stored
    one = totals["initial"]
    assert one["crops"] == 2
    assert one["in_grain"]["area_nm2"] == pytest.approx(720 * 2 * initial**2)
    assert one["hairline"]["area_nm2"] == pytest.approx(360 * 4 * initial**2)
    assert one["open"]["area_nm2"] == 0.0
    assert one["any"]["area_nm2"] == pytest.approx((720 * 2 + 360 * 4) * initial**2)
    assert one["in_grain"]["length_nm"] == pytest.approx(240 * 2 * initial, rel=0.1)
    assert one["hairline"]["length_nm"] == pytest.approx(120 * 4 * initial, rel=0.1)
    assert one["any"]["length_nm"] == pytest.approx(
        one["in_grain"]["length_nm"] + one["hairline"]["length_nm"]
    )
    assert [one[k]["crops_marked"] for k in ("in_grain", "hairline", "open", "any")] == [1, 1, 0, 2]
    other = totals["stored"]
    assert other["crops"] == 1
    assert other["open"]["area_nm2"] == pytest.approx(100 * 10 * stored**2)
    assert other["any"]["area_nm2"] == pytest.approx(100 * 10 * stored**2)
    assert other["in_grain"]["area_nm2"] == 0.0


# ---- the commands, without the model ---------------------------------------------------------


def write_map(results, section, size, shares):
    """A map file as `errorbudget map` writes it, with built shares instead of a model's."""
    every = frame(section, size, shape=EXPORT_SHAPE, rows=EXPORT_ROWS)
    rows = [
        {
            "coating": c.coating,
            "row": c.row,
            "col": c.col,
            "in_grain": s,
            "hairline": 0.0,
            "open": 0.0,
            "any": s,
        }
        for c, s in zip(every, shares, strict=True)
    ]
    recorded(
        f"map-{section}",
        ["errorbudget", "map", section],
        lambda: {
            "section": section,
            "size": size,
            "model": {"file": "x.pt", "sha256": "0" * 64},
            "crops": rows,
        },
        results=results,
    )
    return every


def test_pick_draws_exports_and_records_without_the_key(tmp_path):
    results, out = tmp_path / "results", tmp_path / "out"
    shares = np.where(np.arange(42) % 3 == 0, 0.0, 0.1)  # a third of the crops marked nowhere
    every = write_map(results, "initial", 128, shares)
    plan = {
        "size": 128,
        "coatings": ["top", "bottom"],
        "seed": 9,
        "sections": {"initial": {"cuts": [0.05], "take": [4, 6]}},
    }
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    image = np.random.default_rng(1).integers(0, 256, EXPORT_SHAPE, dtype=np.uint8)

    def cut(c):
        return image[c.row : c.row + c.size, c.col : c.col + c.size]

    done = recorded(
        "pick",
        ["errorbudget", "pick"],
        lambda: crops.pick(plan_path, out, results=results, image_of=cut),
        results=results,
    )["result"]
    key = json.loads((out / "key.json").read_text(encoding="utf-8"))
    assert len(key) == 10 and len(list((out / "crops").iterdir())) == 10
    assert sorted(a["group"] for a in key.values()) == [0] * 4 + [1] * 6
    odds = {a["group"]: a["odds"] for a in key.values()}
    assert odds == {0: pytest.approx(4 / 14), 1: pytest.approx(6 / 28)}
    assert done["counts"]["initial"] == [
        {"group": 0, "crops": 14, "taken": 4},
        {"group": 1, "crops": 28, "taken": 6},
    ]
    # A crop the model marks nowhere stays in the frame (in group 0, with odds above zero).
    for about in key.values():
        crop = Crop("initial", about["coating"], about["row"], about["col"], 128)
        assert (shares[every.index(crop)] == 0) == (about["group"] == 0)
        assert about["odds"] > 0
    written = json.loads((results / "pick.json").read_text(encoding="utf-8"))
    assert written["exit_code"] == 0 and written["result"]["plan"] == plan
    assert written["result"]["maps"]["initial"]["sha256"]
    text = (results / "pick.json").read_text(encoding="utf-8")
    assert "crop-0001" not in text and "weight" not in text


def write_two_maps(results):
    """Maps of two sections of 42 crops each, where the share marked as in_grain differs from the
    share marked as any class: the model is said to see any crack in half the crops of one section
    (the even frame positions) and in a third of the other (the multiples of three)."""
    for section, step in (("initial", 2), ("cycled", 3)):
        every = frame(section, 128, shape=EXPORT_SHAPE, rows=EXPORT_ROWS)
        rows = []
        for i, c in enumerate(every):
            seen = i % step == 0
            rows.append(
                {
                    "coating": c.coating,
                    "row": c.row,
                    "col": c.col,
                    "in_grain": 0.1 if seen else 0.9,  # the other way round from "any"
                    "hairline": 0.0,
                    "open": 0.0,
                    "any": 0.9 if seen else 0.1,
                }
            )
        recorded(
            f"map-{section}",
            ["errorbudget", "map", section],
            lambda section=section, rows=rows: {
                "section": section,
                "size": 128,
                "model": {"file": "x.pt", "sha256": "0" * 64},
                "crops": rows,
            },
            results=results,
        )


def test_pick_from_two_sections_and_one_coating_gives_the_hand_worked_answer(tmp_path):
    results, out = tmp_path / "results", tmp_path / "out"
    write_two_maps(results)
    plan = {
        "size": 128,
        "coatings": ["bottom"],
        "seed": 5,
        "sections": {
            "initial": {"cuts": [0.5], "take": [3, 2]},
            "cycled": {"cuts": [0.5], "take": [4, 2]},
        },
    }
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    rng = np.random.default_rng(8)
    images = {s: rng.integers(0, 256, EXPORT_SHAPE, dtype=np.uint8) for s in ("initial", "cycled")}

    def cut(c):
        return images[c.section][c.row : c.row + c.size, c.col : c.col + c.size]

    crops.pick(plan_path, out, results=results, image_of=cut)
    key = json.loads((out / "key.json").read_text(encoding="utf-8"))

    # By hand. The bottom coating is rows 600 to 1100: three rows of squares (600, 728, 856) and
    # six columns, 18 crops, numbered 24 to 41 in a frame of 42. A crop is in the upper group
    # where the model marks "any" in it: frame positions that are even (initial), or multiples
    # of three (cycled). So initial has 9 + 9 crops in its two groups, cycled has 12 + 6.
    expected_odds = {
        ("initial", 0): 3 / 9,
        ("initial", 1): 2 / 9,
        ("cycled", 0): 4 / 12,
        ("cycled", 1): 2 / 6,
    }
    step = {"initial": 2, "cycled": 3}
    seen = set()
    for name, about in key.items():
        assert about["coating"] == "bottom" and about["size"] == 128
        assert about["row"] in (600, 728, 856) and about["col"] in range(0, 768, 128)
        position = 24 + (about["row"] - 600) // 128 * 6 + about["col"] // 128
        group = int(position % step[about["section"]] == 0)
        assert about["group"] == group, name
        odds = expected_odds[(about["section"], group)]
        assert about["odds"] == pytest.approx(odds) and about["weight"] == pytest.approx(1 / odds)
        crop = Crop(about["section"], "bottom", about["row"], about["col"], 128)
        assert crop not in seen
        seen.add(crop)
        with Image.open(out / "crops" / name) as picture:
            assert np.array_equal(np.asarray(picture), cut(crop))
    found = sorted((a["section"], a["group"]) for a in key.values())
    want = [("cycled", 0)] * 4 + [("cycled", 1)] * 2 + [("initial", 0)] * 3 + [("initial", 1)] * 2
    assert found == want
    assert len(list((out / "crops").iterdir())) == 11


def test_pick_will_not_write_into_a_folder_that_already_holds_files(tmp_path):
    results, out = tmp_path / "results", tmp_path / "out"
    write_map(results, "initial", 128, np.where(np.arange(42) % 3 == 0, 0.0, 0.1))
    plan = {
        "size": 128,
        "coatings": ["top", "bottom"],
        "seed": 1,
        "sections": {"initial": {"cuts": [0.05], "take": [2, 2]}},
    }
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    out.mkdir()
    (out / "key.json").write_text("an earlier key", encoding="utf-8")
    with pytest.raises(ValueError, match="already holds files"):
        crops.pick(
            plan_path, out, results=results, image_of=lambda c: np.zeros((128, 128), np.uint8)
        )
    assert (out / "key.json").read_text(encoding="utf-8") == "an earlier key"
    assert not (out / "crops").exists()
    (out / "key.json").unlink()
    done = crops.pick(
        plan_path, out, results=results, image_of=lambda c: np.zeros((128, 128), np.uint8)
    )
    assert done["exported"] == 4  # an existing but empty folder is fine


def test_pick_refuses_a_map_made_for_another_crop_size(tmp_path):
    write_map(tmp_path / "results", "initial", 128, np.zeros(42))
    plan = {
        "size": 256,
        "coatings": ["top"],
        "seed": 0,
        "sections": {"initial": {"cuts": [], "take": [3]}},
    }
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan), encoding="utf-8")
    with pytest.raises(ValueError, match="size"):
        crops.pick(path, tmp_path / "out", results=tmp_path / "results")


def test_the_two_commands_are_there_and_the_module_needs_no_pytorch():
    from errorbudget.cli import main

    for name in ("map", "pick"):
        with pytest.raises(SystemExit) as stopped:
            main([name, "--help"])
        assert stopped.value.code == 0
    code = "import sys, errorbudget.crops, errorbudget.cli; sys.exit('torch' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


# ---- with the images -------------------------------------------------------------------------


@pytest.mark.data
@pytest.mark.skipif(not (DATA / "cracks").exists(), reason="images not downloaded")
def test_the_frame_of_a_real_section_has_the_predicted_number_of_crops():
    height, width = cracks.panorama("initial").shape
    found = frame("initial", 256)
    top, bottom = cracks.SECTIONS["initial"].coatings
    want = sum((r1 - r0) // 256 for r0, r1 in (top, bottom)) * (width // 256)
    assert len(found) == want
    assert all(c.row >= 0 and c.row + 256 <= height and c.col + 256 <= width for c in found)
    assert {c.coating for c in found} == {"top", "bottom"}


@pytest.mark.data
@pytest.mark.skipif(not (DATA / "cracks").exists(), reason="images not downloaded")
def test_an_exported_real_crop_is_the_same_cut_of_the_section(tmp_path):
    every = frame("initial", 256)
    picks = draw(np.zeros(len(every), int), [1], seed=4)
    key = export(picks, every, crops.cut_of_panorama, tmp_path / "crops", tmp_path / "key.json", 0)
    ((name, about),) = key.items()
    row, col = about["row"], about["col"]
    with Image.open(tmp_path / "crops" / name) as picture:
        assert np.array_equal(
            np.asarray(picture), cracks.panorama("initial")[row : row + 256, col : col + 256]
        )
