"""Known answers for one picture of a section's labels, measured in separate blocks.

Built mosaics, built pictures and stand-in readers: no trained model, no graphics card. The tests
numbered 1 to 6 need no data. The last two (7) use the downloaded tiles of the initial and cycled
sections, only to compare the picture with the one `checks.depth` built before `label_picture`
existed (a hash fixed on `main` at 9ac686d) and to time the two functions; they print no figure
of any label, and they are skipped when the images are absent.
"""

import hashlib
import inspect
import json
import math
import time

import numpy as np
import pytest
from scipy import ndimage
from skimage.draw import line

from errorbudget import blocks, checks, cracks, paths
from errorbudget.blocks import Block, label_picture, layout, marks_picture, measure_blocks, spread
from errorbudget.cracks import CLASSES, TILE, Tile
from errorbudget.measure import (
    DEFAULT_LENGTH,
    DIAGONAL_STEP,
    LENGTHS,
    measure,
    skeleton,
    skeleton_length,
)
from errorbudget.paths import DATA


def needs_data(test):
    """Marked like the other data tests, and skipped when the images are not downloaded."""
    test = pytest.mark.skipif(not (DATA / "cracks").exists(), reason="images not downloaded")(test)
    return pytest.mark.data(test)


# ------------------------------------------------------------------ built things


def tiles_at(*places):
    """Tiles of the initial section from (row, column) places in the tile grid, in this order."""
    return [Tile("initial", row * cracks.COLUMNS + col) for row, col in places]


def loader(truth):
    """Hands each tile the part of a built section that it covers."""
    return lambda tile: truth[(slice(None), *tile.box)]


def random_truth(rows, cols, seed, density=0.03):
    """A built section of random pixels, as large as `rows` by `cols` tiles half a tile apart."""
    height = (rows - 1) * cracks.STRIDE + TILE
    width = (cols - 1) * cracks.STRIDE + TILE
    return np.random.default_rng(seed).random((3, height, width)) < density


def bar(shape, r0, c0, r1, c1, thick=3):
    """A crack drawn as a line from (r0, c0) to (r1, c1), `thick` pixels wide, on a blank plane."""
    plane = np.zeros(shape, dtype=bool)
    rr, cc = line(r0, c0, r1, c1)
    plane[np.clip(rr, 0, shape[0] - 1), np.clip(cc, 0, shape[1] - 1)] = True
    return ndimage.binary_dilation(plane, np.ones((thick, thick), dtype=bool))


def picture_of(*planes):
    """The three class planes (those not given are empty), as one picture."""
    shape = planes[0].shape
    return np.stack([*planes, *[np.zeros(shape, dtype=bool)] * (3 - len(planes))])


def tiling(height, width, size_rows, size_cols):
    """Blocks that tile a picture exactly."""
    return [
        Block(r, r + size_rows, c, c + size_cols, 1.0)
        for r in range(0, height, size_rows)
        for c in range(0, width, size_cols)
    ]


# ------------------------------------------------------------------ test 1: the mosaic


def test_a_mosaic_of_half_overlapping_tiles_comes_back_exactly_and_overlaps_are_counted():
    truth = random_truth(3, 3, seed=1)
    places = [(r, c) for r in range(3) for c in range(3)]
    found = label_picture(tiles_at(*places), loader(truth))
    assert found.classes.shape == (3, 2048, 2048)
    assert found.classes.dtype == bool and found.labelled.dtype == bool
    assert np.array_equal(found.classes, truth)
    assert found.labelled.all()
    # By hand: along one axis 1,024 pixels are under one tile and 1,024 under two, so a pixel is
    # under two tiles or more unless it is under one in both directions.
    assert found.covered_more_than_once == 2048 * 2048 - 1024 * 1024 == 3 * 2**20
    assert found.labels_differ == 0


def test_pixels_no_tile_covers_are_not_labelled_and_never_crack():
    truth = random_truth(2, 2, seed=2, density=0.5)
    found = label_picture(tiles_at((0, 0), (0, 1), (1, 0)), loader(truth))
    assert found.classes.shape == (3, 1536, 1536)
    # The fourth tile is missing: its own quarter (rows and columns 1,024 to 1,535) is not
    # labelled; by hand 512 * 512 pixels.
    assert (~found.labelled).sum() == 512 * 512
    assert not found.labelled[1024:, 1024:].any()
    assert not found.classes[:, ~found.labelled].any()
    assert np.array_equal(found.classes[:, found.labelled], truth[:, found.labelled])
    # Union of the three: 1,024 * 1,536 (the two upper tiles) + 512 * 1,024 (the left one's lower
    # strip) = 2,097,152; checked against the hand count of the unlabelled part.
    assert found.labelled.sum() == 1024 * 1536 + 512 * 1024
    # Pixels under two tiles or more: the first two tiles share 1,024 x 512, the first and third
    # 512 x 1,024, the second and third 512 x 512, which lies in both of the others.
    assert found.covered_more_than_once == 1024 * 512 + 512 * 1024 - 512 * 512 == 786432
    assert found.labels_differ == 0


def disagreeing_masks():
    """Two tiles side by side (columns 0 and 1) whose labels differ on one patch of 10 x 10
    pixels of their overlap, in two classes, and agree on another patch."""
    first = np.zeros((3, TILE, TILE), dtype=bool)
    second = np.zeros((3, TILE, TILE), dtype=bool)
    # Panorama columns 600 to 609, rows 100 to 109: the first tile says class 0, the second 1.
    first[0, 100:110, 600:610] = True
    second[1, 100:110, 600 - 512 : 610 - 512] = True
    # Panorama columns 700 to 704, rows 200 to 202: both say class 2 (agreement; not counted).
    first[2, 200:203, 700:705] = True
    second[2, 200:203, 700 - 512 : 705 - 512] = True
    # Outside the overlap each tile has a mark of its own (not a disagreement).
    first[0, 5, 5] = True
    second[0, 5, 1000] = True
    return {0: first, 1: second}


def test_where_two_tiles_disagree_the_first_tiles_label_is_used_and_the_pixels_are_counted():
    masks = disagreeing_masks()

    def read(tile):
        return masks[tile.number]

    forward = label_picture(tiles_at((0, 0), (0, 1)), read)
    assert forward.classes[0, 100:110, 600:610].all()
    assert not forward.classes[1, 100:110, 600:610].any()
    assert forward.classes[2, 200:203, 700:705].all()
    assert forward.labels_differ == 100  # pixels, not pixel-classes: 10 * 10, once each
    assert forward.covered_more_than_once == 1024 * 512

    backward = label_picture(tiles_at((0, 1), (0, 0)), read)
    assert backward.classes[1, 100:110, 600:610].all()
    assert not backward.classes[0, 100:110, 600:610].any()
    assert backward.labels_differ == 100
    assert not np.array_equal(forward.classes, backward.classes)
    # The marks outside the overlap are in both.
    for found in (forward, backward):
        assert found.classes[0, 5, 5] and found.classes[0, 5, 1000 + 512]


def test_a_tile_of_another_shape_or_a_loader_that_returns_other_than_three_planes_is_refused():
    with pytest.raises(ValueError, match="shape"):
        label_picture(tiles_at((0, 0)), lambda tile: np.zeros((3, 10, 10), dtype=bool))
    with pytest.raises(ValueError, match="shape"):
        label_picture(tiles_at((0, 0)), lambda tile: np.zeros((2, TILE, TILE), dtype=bool))
    with pytest.raises(ValueError, match="section"):
        label_picture(
            [Tile("initial", 0), Tile("cycled", 1)],
            lambda tile: np.zeros((3, TILE, TILE), dtype=bool),
        )


def test_a_given_shape_sets_the_picture_and_a_tile_beyond_it_is_refused():
    quiet = lambda tile: np.zeros((3, TILE, TILE), dtype=bool)  # noqa: E731
    found = label_picture(tiles_at((0, 0)), quiet, shape=(1500, 3000))
    assert found.classes.shape == (3, 1500, 3000)
    assert found.labelled.sum() == TILE * TILE
    with pytest.raises(ValueError, match="beyond"):
        label_picture(tiles_at((0, 0)), quiet, shape=(1000, 3000))


# ------------------------------------------------------------------ test 2: one crack on an edge


@pytest.mark.parametrize("name", LENGTHS)
def test_a_crack_across_a_block_edge_is_counted_once_in_the_block_with_two_thirds_of_it(name):
    # A bar 5 pixels high from column 100 to 399, across the edge at column 300: 200 columns in
    # the left block (two thirds of its 1,500 pixels), 100 in the right one.
    plane = np.zeros((200, 600), dtype=bool)
    plane[100:105, 100:400] = True
    left, right = Block(0, 200, 0, 300, 1.0), Block(0, 200, 300, 600, 1.0)
    found = measure_blocks(picture_of(plane), [left, right], 1.0, length=name)
    first, second = (b["classes"][CLASSES[0]] for b in found["blocks"])
    assert (first["count"], second["count"]) == (1, 0)
    assert (first["area_nm2"], second["area_nm2"]) == (1000.0, 500.0)
    whole = measure(plane, length=name)
    assert whole.count == 1 and whole.area == 1500
    assert first["area_nm2"] + second["area_nm2"] == whole.area
    assert first["length_nm"] > 0 and second["length_nm"] > 0
    total = first["length_nm"] + second["length_nm"]
    assert abs(total / whole.length - 1) <= 0.03
    # Stronger than the stated 3%: a step of the centre line belongs to the block holding its upper
    # end (its left end along a row), so the parts add up to the whole.
    assert total == pytest.approx(whole.length, rel=1e-12)
    assert first["length_nm"] > second["length_nm"]


@pytest.mark.parametrize("name", LENGTHS)
def test_a_slanted_crack_across_a_corner_is_counted_once_and_its_parts_add_up(name):
    plane = bar((400, 400), 120, 100, 300, 330, thick=5)  # runs across both edges at 200
    plane = plane | bar((400, 400), 190, 395, 210, 395, thick=3)  # a second, on the right edge
    boxes = tiling(400, 400, 200, 200)
    found = measure_blocks(picture_of(plane), boxes, 1.0, length=name)
    per = [b["classes"][CLASSES[0]] for b in found["blocks"]]
    whole = measure(plane, length=name)
    assert sum(p["count"] for p in per) == whole.count == 2
    assert sum(p["area_nm2"] for p in per) == whole.area
    assert sum(p["length_nm"] for p in per) == pytest.approx(whole.length, rel=1e-12)


def two_blocks_around_an_edge(plane, blocks):
    found = measure_blocks(picture_of(plane), blocks, 1.0)
    return [b["classes"][CLASSES[0]]["count"] for b in found["blocks"]]


def test_a_crack_with_equal_parts_goes_to_the_left_block_then_the_upper_whatever_the_list_order():
    plane = np.zeros((200, 600), dtype=bool)
    plane[100:105, 200:400] = True  # 100 columns each side of the edge at 300
    left, right = Block(0, 200, 0, 300, 1.0), Block(0, 200, 300, 600, 1.0)
    assert two_blocks_around_an_edge(plane, [left, right]) == [1, 0]
    assert two_blocks_around_an_edge(plane, [right, left]) == [0, 1]
    # Stacked blocks: a column of 100 rows each side of the edge at row 300.
    tall = np.zeros((600, 200), dtype=bool)
    tall[200:400, 100:105] = True
    upper, lower = Block(0, 300, 0, 200, 1.0), Block(300, 600, 0, 200, 1.0)
    for order in ([upper, lower], [lower, upper]):
        found = measure_blocks(picture_of(tall), order, 1.0)
        counts = {b["top"]: b["classes"][CLASSES[0]]["count"] for b in found["blocks"]}
        assert counts == {0: 1, 300: 0}
    # Four equal parts at a corner: left before right, then upper before lower: the upper left.
    corner = np.zeros((400, 400), dtype=bool)
    corner[150:250, 150:250] = True
    found = measure_blocks(picture_of(corner), tiling(400, 400, 200, 200), 1.0)
    assert [b["classes"][CLASSES[0]]["count"] for b in found["blocks"]] == [1, 0, 0, 0]


@pytest.mark.parametrize("name", LENGTHS)
def test_two_pixels_touching_at_a_corner_are_one_crack_in_the_left_block_and_the_step_is_the_uppers(
    name,
):
    # Pixels (99, 100) and (100, 99) touch at a corner and lie in two of four blocks of 100 by 100
    # pixels, one pixel each: equal parts, so the crack is counted in the left block, the lower
    # left, which is the third of the four (upper left, upper right, lower left, lower right). The
    # one diagonal step between them belongs to the block holding its upper end, the upper right.
    plane = np.zeros((200, 200), dtype=bool)
    plane[99, 100] = plane[100, 99] = True
    found = measure_blocks(picture_of(plane), tiling(200, 200, 100, 100), 1.0, length=name)
    per = [b["classes"][CLASSES[0]] for b in found["blocks"]]
    assert [p["length_nm"] for p in per] == [0, DIAGONAL_STEP, 0, 0]
    assert [p["count"] for p in per] == [0, 0, 1, 0]
    assert [p["area_nm2"] for p in per] == [0, 1, 1, 0]


# ------------------------------------------------------------------ test 3: forty cracks


def forty_cracks():
    """Forty cracks, none touching another, on a picture of four blocks of 256 pixels, some on
    the block edges and one at the corner where all four meet."""
    rng = np.random.default_rng(3)
    plane = np.zeros((512, 512), dtype=bool)
    xs = [32, 88, 144, 200, 256, 312, 368, 424]  # one column of cracks on the edge at 256
    ys = [64, 160, 256, 352, 448]  # one row of them on the edge at 256
    for y in ys:
        for x in xs:
            jitter = rng.integers(-3, 4, 2)
            angle, radius = rng.uniform(0, np.pi), rng.uniform(14, 24)
            dy, dx = radius * np.sin(angle), radius * np.cos(angle)
            cy, cx = y + jitter[0], x + jitter[1]
            plane |= bar(
                plane.shape, round(cy - dy), round(cx - dx), round(cy + dy), round(cx + dx), 3
            )
    return plane


@pytest.mark.parametrize("name", LENGTHS)
def test_over_forty_cracks_in_four_blocks_counts_and_areas_add_up_to_the_whole_picture(name):
    plane = forty_cracks()
    other = bar((512, 512), 250, 100, 262, 400, thick=3)  # class 1: one long crack on the edge
    boxes = tiling(512, 512, 256, 256)
    assert measure(plane).count == 40  # built so that none touches another
    found = measure_blocks(picture_of(plane, other), boxes, 0.5, length=name)
    assert found["length"] == name and found["nm_per_px"] == 0.5
    for index, cls in enumerate(CLASSES):
        whole = measure((plane, other, np.zeros_like(plane))[index], length=name)
        per = [b["classes"][cls] for b in found["blocks"]]
        assert sum(p["count"] for p in per) == whole.count
        assert sum(p["area_nm2"] for p in per) == whole.area * 0.5**2
        assert sum(p["length_nm"] for p in per) == pytest.approx(whole.length * 0.5, rel=1e-12)
    counts = [b["classes"][CLASSES[0]]["count"] for b in found["blocks"]]
    assert sum(counts) == 40 and all(c > 0 for c in counts)
    assert [b["classes"][CLASSES[2]]["count"] for b in found["blocks"]] == [0, 0, 0, 0]


def test_a_block_with_no_crack_on_its_edge_measures_the_same_as_the_measure_of_its_own_part():
    plane = np.zeros((400, 400), dtype=bool)
    plane[50:54, 40:150] = True
    plane[300:304, 220:380] = True
    plane[330:360, 250:253] = True
    boxes = tiling(400, 400, 200, 200)
    for name in LENGTHS:
        found = measure_blocks(picture_of(plane), boxes, 1.0, length=name)
        for block, box in zip(found["blocks"], boxes, strict=True):
            own = measure(plane[box.top : box.bottom, box.left : box.right], length=name)
            here = block["classes"][CLASSES[0]]
            assert here["count"] == own.count
            assert here["area_nm2"] == own.area
            assert here["length_nm"] == pytest.approx(own.length, rel=1e-12)


def test_the_step_weights_of_the_blocks_are_those_of_measure_so_a_whole_picture_block_is_measure():
    plane = forty_cracks()
    whole = Block(0, 512, 0, 512, 1.0)
    for name in LENGTHS:
        found = measure_blocks(picture_of(plane), [whole], 1.0, length=name)
        one = measure(plane, length=name)
        here = found["blocks"][0]["classes"][CLASSES[0]]
        assert here["length_nm"] == pytest.approx(skeleton_length(skeleton(plane, name)), rel=1e-12)
        assert here["length_nm"] == pytest.approx(one.length, rel=1e-12)
        assert (here["count"], here["area_nm2"]) == (one.count, one.area)


def test_the_length_name_defaults_as_in_measure_is_recorded_and_a_wrong_one_is_refused():
    default = inspect.signature(measure_blocks).parameters["length"].default
    assert default == DEFAULT_LENGTH == inspect.signature(measure).parameters["length"].default
    plane = np.zeros((50, 50), dtype=bool)
    found = measure_blocks(picture_of(plane), [Block(0, 50, 0, 50, 1.0)], 1.0)
    assert found["length"] == DEFAULT_LENGTH
    with pytest.raises(ValueError, match="length"):
        measure_blocks(picture_of(plane), [Block(0, 50, 0, 50, 1.0)], 1.0, length="2026-12-19")


def test_blocks_outside_the_picture_or_overlapping_are_refused_and_no_blocks_give_none():
    picture = picture_of(np.zeros((100, 100), dtype=bool))
    with pytest.raises(ValueError, match="outside"):
        measure_blocks(picture, [Block(0, 101, 0, 50, 1.0)], 1.0)
    with pytest.raises(ValueError, match="overlap"):
        measure_blocks(picture, [Block(0, 50, 0, 60, 1.0), Block(0, 50, 50, 100, 1.0)], 1.0)
    assert measure_blocks(picture, [], 1.0)["blocks"] == []


def test_a_crack_with_no_part_in_any_block_is_in_none_of_them():
    plane = np.zeros((200, 600), dtype=bool)
    plane[100:105, 450:550] = True
    found = measure_blocks(picture_of(plane), [Block(0, 200, 0, 300, 1.0)], 1.0)
    assert found["blocks"][0]["classes"][CLASSES[0]] == {
        "count": 0,
        "length_nm": 0.0,
        "area_nm2": 0.0,
    }


def test_the_blocks_take_a_label_picture_or_its_planes_alike():
    plane = np.zeros((100, 100), dtype=bool)
    plane[10:15, 10:60] = True
    stack = picture_of(plane)
    wrapped = blocks.LabelPicture(stack, np.ones((100, 100), dtype=bool), 0, 0)
    box = [Block(0, 100, 0, 100, 1.0)]
    assert measure_blocks(wrapped, box, 1.0) == measure_blocks(stack, box, 1.0)


# ------------------------------------------------------------------ test 4: the layout


def labelled_area(columns_wide, left=300, rows=100, total=6000):
    labelled = np.zeros((rows, total), dtype=bool)
    labelled[:, left : left + columns_wide] = True
    return labelled


def test_a_labelled_area_5000_wide_gives_two_blocks_of_2048_and_904_pixels_are_left_over():
    labelled = labelled_area(5000)
    found = layout(labelled, 2048, 0, 100, 0.9)
    assert [(b.left, b.right) for b in found.blocks] == [(300, 2348), (2348, 4396)]
    assert all((b.top, b.bottom, b.share) == (0, 100, 1.0) for b in found.blocks)
    assert found.leftover == 904 == 5000 - 2 * 2048
    assert (found.left, found.right) == (300, 5300)
    assert found.dropped == ()


def test_a_block_half_unlabelled_is_dropped_at_a_share_of_0_9_and_kept_at_0_4_with_its_share():
    labelled = labelled_area(5000)
    labelled[50:100, 2348:4396] = False  # the second block: half of its pixels
    strict = layout(labelled, 2048, 0, 100, 0.9)
    assert [(b.left, b.share) for b in strict.blocks] == [(300, 1.0)]
    assert [(b.left, b.share) for b in strict.dropped] == [(2348, 0.5)]
    loose = layout(labelled, 2048, 0, 100, 0.4)
    assert [(b.left, b.share) for b in loose.blocks] == [(300, 1.0), (2348, 0.5)]
    assert loose.dropped == ()
    assert strict.leftover == loose.leftover == 904
    # A share equal to the limit is kept: "at least a stated share".
    assert len(layout(labelled, 2048, 0, 100, 0.5).blocks) == 2


def test_rows_limit_the_blocks_and_the_left_edge_is_that_of_the_labelled_pixels_in_those_rows():
    labelled = np.zeros((300, 4000), dtype=bool)
    labelled[0:100, 0:4000] = True  # an upper band that begins at column 0
    labelled[100:300, 700:3000] = True  # a lower one that begins at 700 and is 2,300 wide
    upper = layout(labelled, 1000, 0, 100, 1.0)
    assert [b.left for b in upper.blocks] == [0, 1000, 2000, 3000] and upper.leftover == 0
    lower = layout(labelled, 1000, 100, 300, 1.0)
    assert [(b.top, b.bottom, b.left) for b in lower.blocks] == [(100, 300, 700), (100, 300, 1700)]
    assert (lower.left, lower.right, lower.leftover) == (700, 3000, 300)
    both = layout(labelled, 1000, 50, 250, 0.4)  # share counted over the rows asked for
    assert both.blocks[0].left == 0


def test_the_layout_has_no_default_for_width_rows_or_share_and_looks_only_at_the_labelled_picture():
    parameters = inspect.signature(layout).parameters
    for name in ("width", "top", "bottom", "min_share"):
        assert parameters[name].default is inspect.Parameter.empty, name
    assert list(parameters)[:2] == ["labelled", "width"]
    assert not hasattr(blocks, "DEFAULT_WIDTH") and not hasattr(blocks, "DEFAULT_SHARE")
    labelled = labelled_area(5000)
    with pytest.raises(TypeError):
        layout(labelled, 2048)
    with pytest.raises(ValueError, match="plane"):
        layout(np.stack([labelled] * 3), 2048, 0, 100, 0.9)  # the crack classes are not its input


def test_a_layout_refuses_nonsense_and_a_band_with_nothing_labelled_has_no_block():
    labelled = labelled_area(5000)
    for args in ((0, 0, 100, 0.9), (2048, 50, 50, 0.9), (2048, 0, 101, 0.9), (2048, -1, 50, 0.9)):
        with pytest.raises(ValueError):
            layout(labelled, *args)
    for share in (-0.1, 1.1):
        with pytest.raises(ValueError, match="share"):
            layout(labelled, 2048, 0, 100, share)
    nothing = layout(np.zeros((100, 3000), dtype=bool), 1000, 0, 100, 0.5)
    assert nothing.blocks == () and nothing.dropped == () and nothing.leftover == 0
    narrow = layout(labelled_area(900), 2048, 0, 100, 0.5)
    assert narrow.blocks == () and narrow.leftover == 900


# ------------------------------------------------------------------ test 5: the spread


def test_the_spread_of_eight_built_values_equals_a_hand_calculation():
    values = [7, 8, 9, 10, 10, 11, 12, 13]
    # By hand: the mean is 80 / 8 = 10; the deviations are -3 -2 -1 0 0 1 2 3, their squares
    # add up to 28, the variance with n - 1 is 28 / 7 = 4, so the deviation is 2, which over the
    # root of 8 is 2 / 2.828... = 0.7071..., and as a share of the mean 0.07071...
    found = spread(values)
    assert found.blocks == 8
    assert found.mean == 10.0
    assert found.sd == pytest.approx(2.0, abs=1e-12)
    assert found.sd_over_root_n == pytest.approx(math.sqrt(0.5), abs=1e-12)
    assert found.share_of_mean == pytest.approx(math.sqrt(0.5) / 10, abs=1e-12)
    assert found.why is None
    assert spread([7.0, 8, 9, 10, 10, 11, 12, 13]) == found
    assert spread(np.array(values)) == found  # an array is as good as a list


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_a_value_that_is_not_finite_is_refused_wherever_it_is_and_however_many_there_are(bad):
    for values in ([1.0, bad], [bad, 2.0, 3.0], [bad], np.array([1.0, 2.0, bad])):
        with pytest.raises(ValueError, match="finite"):
            spread(values)
    assert spread([1.0, 2.0]).mean == 1.5  # finite values are not refused


def test_one_value_or_none_gives_no_spread_and_says_why():
    one = spread([5.0])
    assert one.blocks == 1 and one.mean == 5.0
    assert one.sd is None and one.sd_over_root_n is None and one.share_of_mean is None
    assert "fewer than two" in one.why
    none = spread([])
    assert none.blocks == 0 and none.mean is None and "fewer than two" in none.why


def test_a_mean_of_zero_gives_the_absolute_figures_and_no_share():
    found = spread([-1.0, 1.0, -1.0, 1.0])
    assert found.mean == 0.0
    assert found.sd == pytest.approx(math.sqrt(4 / 3), abs=1e-12)
    assert found.sd_over_root_n == pytest.approx(math.sqrt(4 / 3) / 2, abs=1e-12)
    assert found.share_of_mean is None and "zero" in found.why


def test_two_equal_values_have_a_spread_of_zero_not_none():
    found = spread([3.0, 3.0])
    assert (found.sd, found.sd_over_root_n, found.share_of_mean) == (0.0, 0.0, 0.0)


def test_a_column_of_the_block_results_goes_straight_into_the_spread():
    planes = np.zeros((400, 400), dtype=bool)
    for k, (r, c) in enumerate([(50, 50), (50, 250), (250, 50), (250, 250)]):
        planes[r : r + 2 + k, c : c + 60] = True  # areas 120, 180, 240, 300
    found = measure_blocks(picture_of(planes), tiling(400, 400, 200, 200), 1.0)
    areas = blocks.column(found, CLASSES[0], "area_nm2")
    assert areas == [120.0, 180.0, 240.0, 300.0]
    assert spread(areas).mean == 210.0
    with pytest.raises(KeyError):
        blocks.column(found, "nope", "area_nm2")


# ------------------------------------------------------------------ test 6: readings


def encode(masks):
    """A stand-in 'image' that holds the labels themselves, one bit a class."""
    return (masks[0] * 1 + masks[1] * 2 + masks[2] * 4).astype(np.uint8)


def marks_exactly_the_labels(image):
    return np.stack([(image >> k) & 1 > 0 for k in range(3)])


def test_a_reader_that_marks_exactly_the_labels_gives_the_label_picture():
    masks = disagreeing_masks()
    places = [(0, 0), (0, 1), (1, 0), (1, 1)]
    for number in (32, 33):
        masks[number] = random_truth(1, 1, seed=number)
    by_number = lambda tile: masks[tile.number]  # noqa: E731
    image = lambda tile: encode(masks[tile.number])  # noqa: E731
    for order in (places, places[::-1]):
        expected = label_picture(tiles_at(*order), by_number)
        found = marks_picture(tiles_at(*order), marks_exactly_the_labels, image)
        assert np.array_equal(found.classes, expected.classes)
        assert np.array_equal(found.labelled, expected.labelled)
        assert found.covered_more_than_once == expected.covered_more_than_once > 0
        assert found.labels_differ == expected.labels_differ > 0
        assert found.classes.shape == expected.classes.shape == (3, 1536, 1536)


def test_the_first_tile_wins_for_marks_too_and_a_wrong_reader_is_refused():
    masks = disagreeing_masks()
    image = lambda tile: encode(masks[tile.number])  # noqa: E731
    found = marks_picture(tiles_at((0, 0), (0, 1)), marks_exactly_the_labels, image)
    assert found.classes[0, 100:110, 600:610].all() and found.labels_differ == 100
    with pytest.raises(ValueError, match="shape"):
        marks_picture(tiles_at((0, 0)), lambda a: np.zeros((3, 5, 5), dtype=bool), image)
    with pytest.raises(ValueError, match="boolean"):
        marks_picture(tiles_at((0, 0)), lambda a: np.zeros((3, TILE, TILE)), image)


def test_the_readers_see_each_tiles_own_image_and_the_default_images_are_the_packages(monkeypatch):
    seen = []

    def image(tile):
        seen.append(tile)
        return np.zeros((TILE, TILE))

    monkeypatch.setattr(cracks, "tile_image", image)
    quiet = lambda image: np.zeros((3, TILE, TILE), dtype=bool)  # noqa: E731
    marks_picture(tiles_at((0, 0), (0, 1)), quiet)
    assert seen == tiles_at((0, 0), (0, 1))
    monkeypatch.setattr(cracks, "tile_mask", lambda tile: np.zeros((3, TILE, TILE), dtype=bool))
    assert label_picture(tiles_at((0, 0))).classes.shape == (3, TILE, TILE)


# ------------------------------------------------------------------ test 7: the real tiles

PINNED = {
    # Fixed on `main` at 9ac686d, from the loop that `checks.depth` then held inline: the SHA-256
    # of np.packbits of the label picture (3, rows, columns) and of the labelled picture, and the
    # shape of the panorama.
    "initial": (
        (7015, 17137),
        "ed50749dc7e66c2c4f2d75a006524861ad7df83eaf171b8a2b7220f31121540b",
        "2f3bf9c89de0c5caee58f9433ad47dd0a3eee6899e4a7e49398bc0c9aab486cf",
    ),
    "cycled": (
        (6595, 17088),
        "108f9a27d8d3fa9513cc6220f9e98f71ecb3bb1e834413cf9ad368d3814d4225",
        "cc43da220aad7cac16d3408d8047a6b2ace5009b3cdaa3fbd5dc67b3b9e9a394",
    ),
}
DEPTH_SHA256 = "4a256f056b216617b34c3a66f3cd0cce848ed9984e6b8b4694972f6e2a00e230"
"""The SHA-256 of `json.dumps(checks.depth(), sort_keys=True)` on `main` at 9ac686d."""


def sha(array):
    return hashlib.sha256(np.packbits(array).tobytes()).hexdigest()


def old_inline_picture(section):
    """The loop that `checks.depth` held before `label_picture`, kept here as it was."""
    whole = cracks.panorama(section)
    label = np.zeros((3, *whole.shape), dtype=bool)
    seen = np.zeros(whole.shape, dtype=bool)
    for tile in cracks.tiles(section):
        place = (slice(None), *tile.box)
        label[place] |= cracks.tile_mask(tile) & ~seen[tile.box]
        seen[tile.box] = True
    return label, seen


@needs_data
@pytest.mark.parametrize("section", ["initial", "cycled"])
def test_the_picture_of_a_real_section_is_the_one_depth_built_before_and_both_are_timed(section):
    shape, label_hash, seen_hash = PINNED[section]
    started = time.perf_counter()
    found = label_picture(cracks.tiles(section), shape=cracks.panorama(section).shape)
    built = time.perf_counter() - started
    assert found.classes.shape == (3, *shape) and found.labelled.shape == shape
    assert sha(found.classes) == label_hash
    assert sha(found.labelled) == seen_hash
    # Timed on a layout made for this test alone (it is no layout of the real section and its
    # figures are not looked at): blocks of 2,048 columns over the rows of the top coating.
    top, bottom = cracks.SECTIONS[section].coatings[0]
    made = layout(found.labelled, 2048, top, bottom, 0.5)
    assert made.blocks
    started = time.perf_counter()
    result = measure_blocks(found, made.blocks, cracks.SECTIONS[section].nm_per_px)
    measured = time.perf_counter() - started
    assert len(result["blocks"]) == len(made.blocks)
    print(f"timed {section}: label_picture {built:.1f} s, measure_blocks {measured:.1f} s")


@needs_data
def test_label_picture_equals_the_inline_loop_it_replaced_on_the_initial_section():
    label, seen = old_inline_picture("initial")
    found = label_picture(cracks.tiles("initial"), shape=cracks.panorama("initial").shape)
    assert np.array_equal(found.classes, label)
    assert np.array_equal(found.labelled, seen)


@needs_data
def test_checks_depth_gives_what_it_gave_on_main_through_the_report_and_writes_only_where_told(
    monkeypatch, tmp_path
):
    """`checks.run` is what `errorbudget check` calls. Every check but `depth` is a stand-in, the
    report is written to a temporary folder, and the package's own results folder is pointed at
    another temporary one that must stay empty."""
    package = tmp_path / "package"
    package.mkdir()
    monkeypatch.setattr(paths, "RESULTS", package)
    for name in (
        *("counts", "positions", "coverage", "seeds", "channels", "repeats"),
        *("double_labels", "shared_pixels", "evenness", "grey_levels"),
    ):

        def stand_in(length=None, name=name):
            return {name: True}

        stand_in.__name__, stand_in.__doc__ = name, "A stand-in."
        monkeypatch.setattr(checks, name, stand_in)
    given = tmp_path / "given"
    started = time.perf_counter()
    report = checks.run(DEFAULT_LENGTH, folder=given)
    took = time.perf_counter() - started
    print(f"checks.run with depth alone: {took:.1f} s")
    assert hashlib.sha256(json.dumps(report["depth"], sort_keys=True).encode()).hexdigest() == (
        DEPTH_SHA256
    )
    written = json.loads((given / "data-checks.json").read_text(encoding="utf-8"))
    assert written["depth"] == report["depth"]
    assert list(package.iterdir()) == []
