"""Known answers for drawing cracks into a section at a set share of its area.

Every test uses a stand-in reader (a function from an image to a boolean array), never a trained
model and never the graphics card. Tests on built images need no data; the two at the end draw into
one real tile each of the initial and cycled sections and are skipped when the images are absent.
"""

import json
from functools import cache

import numpy as np
import pytest
from scipy import ndimage

from errorbudget import cracks, rarity
from errorbudget.appearance import Blur, Look
from errorbudget.cracks import Tile
from errorbudget.crops import Crop
from errorbudget.implant import Line, boundary_cost, draw, tapered
from errorbudget.paths import DATA
from errorbudget.place import CLEAR, Place, room_around
from errorbudget.record import output_hash

LOOK = Look(Blur(0.9, 2.2, 0.4), -0.28)
SIZE = 256
TILE = cracks.TILE


def pattern(kind, length, width):
    return rarity.Pattern(kind, float(length), np.full(30, float(width)))


def patterns():
    return [pattern("in_grain", 80, 2.0), pattern("hairline", 70, 1.5), pattern("open", 60, 3.0)]


@cache
def built(number=0, shut=False):
    """One built 1,024 px tile: grey, a dark patch, and (if `shut`) labels nearly everywhere."""
    rng = np.random.default_rng(number)
    image = np.clip(rng.normal(180, 4, (TILE, TILE)), 0, 255).astype(np.uint8)
    image[300:310, 300:340] = 0
    labels = np.zeros((TILE, TILE), bool)
    if shut:
        labels[:] = True
        labels[300:420, 400:520] = False
    room = room_around(image, labels, 180)
    return Place(Tile("initial", number), image, room, boundary_cost(image)), labels


def crops_of(tile: Tile) -> tuple[Crop, ...]:
    """Twelve 256 px crops in the tile, the way the frame of a real section lays them."""
    y, x = tile.row * cracks.STRIDE, tile.col * cracks.STRIDE
    return tuple(
        Crop(tile.section, "top", y + 64 + SIZE * i, x + SIZE * j, SIZE)
        for i in range(3)
        for j in range(4)
    )


def inside_of(field) -> np.ndarray:
    y, x = field.tile.row * cracks.STRIDE, field.tile.col * cracks.STRIDE
    mask = np.zeros((TILE, TILE), bool)
    for c in field.crops:
        mask[c.row - y : c.row - y + c.size, c.col - x : c.col - x + c.size] = True
    return mask


def field_of(number=0, shut=False):
    where = built(number, shut)[0]
    return rarity.Field(where.tile, crops_of(where.tile), lambda: where)


def marks_zero(image):
    """Stand-in reader: class 1 marks every pixel that is exactly 0, the others mark nothing."""
    marks = np.zeros((3, *image.shape), bool)
    marks[1] = image == 0
    return marks


def marks_nothing(image):
    return np.zeros((3, *image.shape), bool)


def paint_zero(image, drawn, rng, levels):
    """Stand-in painter: the ideal label, set to 0 wherever a pixel is at least half covered."""
    return np.where(drawn.mask, 0, image).astype(np.uint8)


def inputs_of(numbers=(0, 2), painter=paint_zero, kinds=None, shut=False):
    return rarity.Inputs(
        "initial", [field_of(n, shut) for n in numbers], kinds or patterns(), painter, {}
    )


# ---- 1 ------------------------------------------------------------------------------------------


def test_a_reader_that_marks_exactly_the_drawn_mask_gives_a_difference_equal_to_the_truth():
    """In each crop the difference is the truth within half a pixel for every pixel the crack only
    part covers: a pixel is marked whole or not at all, while the truth counts the part of it."""
    covers = []

    def painter(image, drawn, rng, levels):
        covers.append(drawn.cover)
        return paint_zero(image, drawn, rng, levels)

    found = rarity.draw_map(inputs_of((2,), painter=painter), 0.003, 5, marks_zero)
    assert found["drawn"]["cracks"] >= 5
    partial = np.zeros((TILE, TILE))
    for cover in covers:
        partial += (cover > 0) & (cover < 1)
    total_truth = total_gap = 0.0
    for row in found["crops"]:
        tile = Tile("initial", row["tile"])
        y, x = tile.row * cracks.STRIDE, tile.col * cracks.STRIDE
        edge = partial[row["row"] - y :, row["col"] - x :][:SIZE, :SIZE].sum()
        gap = abs(row["marked_difference_px"] - row["truth_area_px"])
        assert gap <= 0.5 * edge + 1e-6
        total_truth += row["truth_area_px"]
        total_gap += gap
    assert total_truth > 1000
    assert total_gap < 0.05 * total_truth


def test_the_dark_patch_the_reader_already_marks_is_kept_as_the_marked_area_before():
    found = rarity.draw_map(inputs_of((0,)), 0.003, 5, marks_zero)
    before = {(r["row"], r["col"]): r["marked_before_px"] for r in found["crops"]}
    # The patch (rows 300 to 309, columns 300 to 339) lies in the crop at row 64, column 256.
    assert before[(64, 256)] == 400
    assert sum(before.values()) == 400
    after = {(r["row"], r["col"]): r["marked_after_px"] for r in found["crops"]}
    assert after[(64, 256)] >= 400


# ---- 2 ------------------------------------------------------------------------------------------


def test_a_straight_crack_of_300_px_across_a_crop_edge_is_split_by_its_length_and_area():
    t = np.deg2rad(15)
    start = np.array([50.0, 255.5 - 100 * np.cos(t)])  # 100 px along the crack to the edge
    points = start + np.linspace(0, 300, 301)[:, None] * [np.sin(t), np.cos(t)]
    crack = rarity.Crack("hairline", draw([tapered(points, 2.0, 0)], (TILE, TILE)))
    left = rarity.crop_truth([crack], 0, 0, SIZE)
    right = rarity.crop_truth([crack], 0, SIZE, SIZE)
    assert left["length_px"] == pytest.approx(100, abs=1e-6)
    assert right["length_px"] == pytest.approx(200, abs=1e-6)
    assert left["length_px_by_kind"]["hairline"] == pytest.approx(100, abs=1e-6)
    assert left["length_px_by_kind"]["open"] == 0
    # The area is the length times the width (2) and a round end at each end: 1/3 and 2/3.
    whole = left["area_px"] + right["area_px"]
    assert whole == pytest.approx(300 * 2 + np.pi, rel=0.015)
    assert left["area_px"] / whole == pytest.approx(1 / 3, rel=0.02)
    assert right["area_px"] / whole == pytest.approx(2 / 3, rel=0.02)


def test_the_length_cut_by_a_box_is_exact_for_a_line_through_a_corner():
    points = np.array([[-0.5 - 3.0, -0.5 - 4.0], [-0.5 + 6.0, -0.5 + 8.0]])
    # The box is the pixels 0 to 9: it starts at -0.5 on both axes. The line enters at the corner.
    assert rarity.length_in_box(points, 0, 0, 10) == pytest.approx(10.0)  # 6, 8 -> 10
    assert rarity.length_in_box(points, 100, 100, 10) == 0


def test_a_centre_line_lying_exactly_on_a_crop_edge_is_counted_in_one_crop_only():
    top = SIZE + 64  # the first row of the lower crop; its edge is half a pixel above it
    line = np.array([[top - 0.5, 10.0], [top - 0.5, 160.0]])  # 150 px along the edge
    upper = rarity.length_in_box(line, top - SIZE, 0, SIZE)
    lower = rarity.length_in_box(line, top, 0, SIZE)
    assert (upper, lower) == (0.0, pytest.approx(150.0))  # the edge belongs to the crop below
    across = np.array([[10.0, top - 0.5], [160.0, top - 0.5]])  # the same, along the other axis
    left = rarity.length_in_box(across, 0, top - SIZE, SIZE)
    right = rarity.length_in_box(across, 0, top, SIZE)
    assert (left, right) == (0.0, pytest.approx(150.0))


# ---- 3 ------------------------------------------------------------------------------------------


def test_crop_areas_and_lengths_add_up_to_those_of_the_drawn_cracks():
    field = field_of(0)
    inside = inside_of(field)
    made = rarity.draw_in_tile(
        built(0)[0], patterns(), 0.01 * inside.sum(), inside, np.random.default_rng(3)
    )
    assert len(made.cracks) >= 15
    area = length = 0.0
    for c in field.crops:
        found = rarity.crop_truth(made.cracks, c.row, c.col, c.size)
        area += found["area_px"]
        length += found["length_px"]
        assert found["area_px"] == pytest.approx(sum(found["area_px_by_kind"].values()))
        assert found["length_px"] == pytest.approx(sum(found["length_px_by_kind"].values()))
    assert area == pytest.approx(
        sum(k.drawn.area for k in made.cracks), rel=1e-6
    )  # the drawn cover is held in 32-bit floats
    assert length == pytest.approx(
        sum(k.drawn.length for k in made.cracks), rel=1e-6
    )  # the drawn cover is held in 32-bit floats
    crossing = [
        k
        for k in made.cracks
        if sum(rarity.crop_truth([k], c.row, c.col, c.size)["area_px"] > 0 for c in field.crops) > 1
    ]
    assert crossing, "the check means nothing unless some crack crosses an edge between crops"


def test_each_kinds_area_over_the_crops_equals_the_drawn_area_of_that_kind():
    field = field_of(0)
    inside = inside_of(field)
    made = rarity.draw_in_tile(
        built(0)[0], patterns(), 0.01 * inside.sum(), inside, np.random.default_rng(3)
    )
    for kind in cracks.CLASSES:
        cracks_of_kind = [k for k in made.cracks if k.kind == kind]
        assert cracks_of_kind, f"the check means nothing unless some {kind} crack is drawn"
        over_crops = sum(
            rarity.crop_truth(made.cracks, c.row, c.col, c.size)["area_px_by_kind"][kind]
            for c in field.crops
        )
        assert over_crops == pytest.approx(sum(k.drawn.area for k in cracks_of_kind), rel=1e-6)


def test_the_result_sums_equal_the_drawn_totals_it_states():
    found = rarity.draw_map(inputs_of(), 0.003, 1, marks_nothing)
    drawn = found["drawn"]
    assert sum(r["truth_area_px"] for r in found["crops"]) == pytest.approx(drawn["area_px"])
    assert drawn["area_in_crops_px"] == pytest.approx(drawn["area_px"])
    assert drawn["length_in_crops_px"] == pytest.approx(drawn["length_px"])
    assert sum(r["truth_length_px"] for r in found["crops"]) == pytest.approx(drawn["length_px"])
    kinds = drawn["by_kind"]
    assert sum(k["cracks"] for k in kinds.values()) == drawn["cracks"]
    assert sum(k["area_px"] for k in kinds.values()) == pytest.approx(drawn["area_px"])


def test_no_crack_is_drawn_outside_the_crops_of_the_frame():
    field = field_of(0)
    inside = inside_of(field)
    made = rarity.draw_in_tile(
        built(0)[0], patterns(), 0.02 * inside.sum(), inside, np.random.default_rng(8)
    )
    assert made.cracks
    for k in made.cracks:
        assert not ((k.drawn.cover > 0) & ~inside).any()


# ---- 4 ------------------------------------------------------------------------------------------


def test_the_share_reached_is_within_one_crack_of_the_share_asked_when_there_is_room():
    for share in (0.002, 0.005):
        found = rarity.draw_map(inputs_of(), share, 11, marks_nothing)
        area = found["frame"]["area_px"]
        one = found["drawn"]["largest_crack_area_px"]
        assert found["share_asked"] == share
        assert not found["shortfall"]
        assert found["share_reached"] * area >= share * area - 1e-6
        assert abs(found["share_reached"] - share) * area <= one


def test_when_there_is_no_room_the_share_reached_is_stated_and_called_a_shortfall():
    found = rarity.draw_map(inputs_of((0,), shut=True), 0.2, 11, marks_nothing)
    assert found["shortfall"]
    assert 0 < found["share_reached"] < found["share_asked"]
    assert found["share_reached"] == pytest.approx(
        found["drawn"]["area_px"] / found["frame"]["area_px"]
    )
    said = rarity.summary(found)
    assert "shortfall" in said and f"{found['share_reached']:.4g}" in said
    assert "0.2" in said
    # the tiles drawn last are the ones that ran out; the tiles drawn before are not revisited
    assert (
        "the tiles drawn last stopped after 40 cracks in a row could not be placed; "
        "tiles already drawn are not revisited"
    ) in said
    assert "no room was left" not in said


def test_a_share_outside_zero_to_one_is_refused():
    for share in (0, -0.1, 1.5):
        with pytest.raises(ValueError, match="share"):
            rarity.draw_map(inputs_of((0,)), share, 0, marks_nothing)


# ---- 5 ------------------------------------------------------------------------------------------


def test_no_crack_touches_another_or_a_labelled_crack():
    where, _ = built(0)
    labels = np.zeros((TILE, TILE), bool)
    labels[200:700, 500] = True
    labels[400, 100:900] = True
    where = Place(where.tile, where.image, room_around(where.image, labels, 180), where.cost)
    field = rarity.Field(where.tile, crops_of(where.tile), lambda: where)
    inside = inside_of(field)
    wide = pattern("open", 70, 4.0)
    made = rarity.draw_in_tile(
        where, [*patterns()[:2], wide], 0.02 * inside.sum(), inside, np.random.default_rng(2)
    )
    assert len(made.cracks) >= 15
    far = ndimage.distance_transform_edt(~labels)
    # A centre line lies at least CLEAR from a label; the crack is at most 4 px wide, so its edge
    # is at least CLEAR - 2 - 1 (a pixel of rounding) from it.
    least = CLEAR - 3
    supports = [k.drawn.cover > 0 for k in made.cracks]
    smallest_label = min(far[s].min() for s in supports)
    assert smallest_label >= least
    smallest_other = np.inf
    for i, s in enumerate(supports):
        away = ndimage.distance_transform_edt(~s)
        for j, other in enumerate(supports):
            if i != j:
                smallest_other = min(smallest_other, away[other].min())
    assert smallest_other >= least
    assert made.clear["between_cracks"] == pytest.approx(smallest_other, abs=1e-6)
    assert made.clear["to_label_or_dark"] >= smallest_label


# ---- 6 ------------------------------------------------------------------------------------------


def test_same_seed_same_table_and_another_seed_another():
    a = rarity.draw_map(inputs_of(), 0.003, 4, marks_zero)
    b = rarity.draw_map(inputs_of(), 0.003, 4, marks_zero)
    c = rarity.draw_map(inputs_of(), 0.003, 5, marks_zero)
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    assert json.dumps(a["crops"], sort_keys=True) != json.dumps(c["crops"], sort_keys=True)
    assert a["crops"] != c["crops"]


def test_the_result_is_written_through_the_results_file_and_named_by_section_share_and_seed(
    tmp_path,
):
    done = rarity.run(
        "initial", 0.003, 4, results=tmp_path, reader=marks_zero, inputs=inputs_of((0,))
    )
    path = tmp_path / "draw-map-initial-0.003-seed4.json"
    on_disk = json.loads(path.read_text(encoding="utf-8"))
    assert on_disk["exit_code"] == 0
    assert on_disk["command"] == "errorbudget draw-map initial --share 0.003 --seed 4"
    assert on_disk["output_sha256"] == output_hash(on_disk["result"])
    assert on_disk["result"] == json.loads(json.dumps(done["result"]))
    assert {"commit", "start", "end"} <= set(on_disk)
    again = rarity.run(
        "initial", 0.003, 4, results=tmp_path, reader=marks_zero, inputs=inputs_of((0,))
    )
    assert again["output_sha256"] == done["output_sha256"]


# ---- 7 ------------------------------------------------------------------------------------------


def test_a_reader_that_marks_nothing_gives_no_difference_while_the_truth_is_not_zero():
    found = rarity.draw_map(inputs_of(), 0.003, 6, marks_nothing)
    assert found["drawn"]["cracks"] > 0
    assert sum(r["truth_area_px"] for r in found["crops"]) > 500
    assert any(r["truth_length_px"] > 0 for r in found["crops"])
    for row in found["crops"]:
        assert row["marked_before_px"] == row["marked_after_px"] == 0
        assert row["marked_difference_px"] == 0


# ---- more ----------------------------------------------------------------------


def test_the_mix_of_kinds_reached_and_the_tries_are_written_into_the_result():
    found = rarity.draw_map(inputs_of(), 0.004, 3, marks_nothing)
    kinds = found["drawn"]["by_kind"]
    assert set(kinds) == set(cracks.CLASSES)
    assert sum(k["cracks"] for k in kinds.values()) == len(found["cracks"])
    assert sum(k["placed"] for k in found["attempts"].values()) == len(found["cracks"])
    assert all(k["tried"] >= k["placed"] for k in found["attempts"].values())
    assert {c["kind"] for c in found["cracks"]} >= {"in_grain", "hairline"}
    assert all(c["mean_width_px"] > 0 for c in found["cracks"])


def test_the_real_painter_changes_the_image_only_near_the_crack():
    paint = rarity.painter_for(LOOK)
    image = built(0)[0].image
    points = np.c_[np.full(81, 500.0), np.linspace(400, 480, 81)]
    drawn = draw([Line(points, np.full(81, 3.0))], image.shape)
    after = paint(image, drawn, np.random.default_rng(0), np.unique(image))
    changed = after != image
    assert changed.sum() > 100
    rows, cols = np.nonzero(changed)
    assert rows.min() >= 500 - 20 and rows.max() <= 500 + 20
    assert cols.min() >= 400 - 20 and cols.max() <= 480 + 20
    assert after[500, 440] < 100  # the middle of a 3 px crack is dark
    assert set(np.unique(after)) <= set(np.unique(image))


def test_the_command_takes_a_section_and_a_share_that_has_no_default(capsys):
    from errorbudget.cli import main

    with pytest.raises(SystemExit):
        main(["draw-map", "initial"])
    assert "--share" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        main(["draw-map", "nowhere", "--share", "0.01"])
    assert "invalid choice: 'nowhere'" in capsys.readouterr().err


def test_the_stored_section_is_refused_with_a_plain_message_and_nothing_is_written(
    tmp_path, capsys
):
    from errorbudget.cli import main

    with pytest.raises(ValueError, match="kept aside"):
        rarity.run(
            "stored", 0.01, 0, results=tmp_path, reader=marks_nothing, inputs=inputs_of((0,))
        )
    assert list(tmp_path.iterdir()) == []
    with pytest.raises(ValueError, match="kept aside"):
        rarity.fields_of("stored")
    with pytest.raises(ValueError, match="kept aside"):
        rarity.real_inputs("stored")
    assert main(["draw-map", "stored", "--share", "0.01", "--seed", "0"]) == 1
    assert "kept aside" in capsys.readouterr().err


# ---- real tiles --------------------------------------------------------------------

data = pytest.mark.skipif(not (DATA / "cracks").exists(), reason="images not downloaded")


@pytest.mark.data
@data
@pytest.mark.parametrize("section", ["initial", "cycled"])
def test_cracks_drawn_into_a_real_tile_keep_clear_of_its_labels(section):
    field = rarity.fields_of(section)[0]
    where = field.place()
    labels = cracks.tile_mask(field.tile).any(0)
    inside = inside_of(field)
    made = rarity.draw_in_tile(
        where, patterns(), 0.005 * inside.sum(), inside, np.random.default_rng(1)
    )
    assert len(made.cracks) >= 5
    far = ndimage.distance_transform_edt(~labels)
    supports = [k.drawn.cover > 0 for k in made.cracks]
    assert min(far[s].min() for s in supports) >= CLEAR - 3
    for k in made.cracks:
        assert not ((k.drawn.cover > 0) & ~inside).any()


@pytest.mark.data
@data
@pytest.mark.parametrize("section", ["initial", "cycled"])
def test_a_real_tile_is_drawn_and_read_with_the_real_painter(section):
    field = rarity.fields_of(section)[0]
    inputs = rarity.Inputs(section, [field], patterns(), rarity.painter_for(LOOK), {})
    seen = []

    def reader(image):
        seen.append(image)
        return np.stack([image < 40] * 3)  # stand-in: the dark pixels, in every class

    found = rarity.draw_map(inputs, 0.005, 2, reader)
    assert len(seen) == 2  # drawn once, read twice
    assert not np.array_equal(seen[0], seen[1])
    assert found["drawn"]["cracks"] >= 5
    assert sum(r["marked_difference_px"] for r in found["crops"]) > 0
