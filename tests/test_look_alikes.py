"""Known answers for look-alikes counted apart from cracks, on pictures drawn here.

No model, no graphics card, no real image and no real label: every picture is built by hand (bright
solid on a dark ground, dark features drawn into it) and the labels are drawn too. The stored
section is never read.
"""

import numpy as np
import pytest
from test_coarse_reading import built
from test_conditions_reading import at_native

from errorbudget import cli, coarse_reading, cracks, look_alikes, paths
from errorbudget.look_alikes import KINDS

GAP, ENCLOSED, DEAD_END, WIDE = KINDS
SIZE = 96
DARK, BRIGHT = 20, 200


def noisy(image: np.ndarray) -> np.ndarray:
    """The picture with seeded noise (40 grey levels), as every real one has some: a picture of two
    grey levels only has no middle, and the threshold between dark and bright would not find one."""
    rng = np.random.default_rng(1)
    return np.clip(image + rng.normal(0, 40, image.shape), 0, 255).astype(np.uint8)


def sort_them(image: np.ndarray, labels: np.ndarray, **kwargs):
    return look_alikes.look_alikes(noisy(image), labels, **kwargs)


def ground() -> np.ndarray:
    return np.full((SIZE, SIZE), DARK, np.uint8)


def disc(image: np.ndarray, row: float, col: float, radius: float) -> None:
    rows, cols = np.mgrid[:SIZE, :SIZE]
    image[np.hypot(rows - row, cols - col) <= radius] = BRIGHT


def block(image: np.ndarray, top: int, bottom: int, left: int, right: int) -> None:
    image[top:bottom, left:right] = BRIGHT


def nothing() -> np.ndarray:
    """A label with no crack in it, three planes as the data's are."""
    return np.zeros((3, SIZE, SIZE), bool)


def counts(found) -> dict[str, int]:
    return dict(found.count)


def only(**kinds: int) -> dict[str, int]:
    return {k: kinds.get(k, 0) for k in KINDS}


# ---------------------------------------------------------------- the sorting rule, on drawings


def two_touching_discs() -> np.ndarray:
    # two discs of radius 20 whose centres are 44 apart: the narrowest gap between them is 4 pixels
    image = ground()
    disc(image, 48, 27, 20)
    disc(image, 48, 71, 20)
    return image


def test_a_dark_line_between_two_touching_discs_is_a_gap_between_particles():
    found = sort_them(two_touching_discs(), nothing())
    assert counts(found) == only(gap_between_particles=1)
    assert found.area_px[GAP] > 0 and found.area_px[ENCLOSED] == 0


def test_a_dark_dot_inside_a_disc_is_enclosed():
    image = ground()
    disc(image, 48, 48, 30)
    image[45:51, 45:51] = DARK  # a dot 6 pixels across
    found = sort_them(image, nothing())
    assert counts(found)[ENCLOSED] == 1
    assert found.masks[ENCLOSED][48, 48]
    assert 20 <= found.area_px[ENCLOSED] <= 70  # about the dot's own 36 pixels
    assert counts(found)[GAP] == 0


def test_a_dark_line_that_enters_the_solid_from_its_edge_and_stops_is_a_dead_end():
    image = ground()
    block(image, 20, 76, 20, 76)
    image[46:50, 20:50] = DARK  # a cut 4 pixels wide, from the left edge to the middle
    found = sort_them(image, nothing())
    assert counts(found) == only(dead_end=1)
    assert found.masks[DEAD_END][47, 35]


def test_a_dark_line_across_the_whole_solid_touches_its_edge_in_two_places():
    image = ground()
    block(image, 20, 76, 20, 76)
    image[46:50, 20:76] = DARK  # a cut across: the block is two particles
    found = sort_them(image, nothing())
    assert counts(found) == only(gap_between_particles=1)
    assert found.masks[GAP][47, 48]


def test_the_three_kinds_in_one_picture_are_each_sorted_by_the_rule():
    image = ground()
    disc(image, 20, 20, 14)  # a disc with a dot in it: enclosed
    image[18:23, 18:23] = DARK
    disc(image, 20, 56, 12)  # two discs 28 apart, a gap of 4 between them: a gap
    disc(image, 20, 84, 12)
    block(image, 50, 90, 10, 86)  # a block with a cut from its edge: a dead end
    image[69:73, 10:40] = DARK
    found = sort_them(image, nothing())
    assert counts(found)[ENCLOSED] == 1 and found.masks[ENCLOSED][20, 20]
    assert counts(found)[GAP] == 1 and found.masks[GAP][20, 70]
    assert found.masks[DEAD_END][70, 25]
    for kind in KINDS:  # no pixel is two kinds
        for other in KINDS:
            if other != kind:
                assert not (found.masks[kind] & found.masks[other]).any()


def test_a_hole_wider_than_nine_pixels_inside_the_solid_is_a_wide_enclosed_dark_region():
    image = ground()
    block(image, 10, 86, 10, 86)
    image[40:60, 40:60] = DARK  # 20 pixels across
    found = sort_them(image, nothing())
    assert counts(found)[WIDE] == 1
    assert 300 <= found.area_px[WIDE] <= 400  # the hole's 400 pixels without its rounded corners
    assert found.masks[WIDE][50, 50]
    assert not found.masks[WIDE][0, 0]  # the ground around the block reaches the picture's edge


def test_a_dark_region_cut_by_the_edge_of_the_picture_is_not_counted_as_enclosed():
    image = ground()
    block(image, 0, 96, 0, 96)
    image[40:60, 0:20] = DARK  # a wide hole open to the left edge of the picture
    found = sort_them(image, nothing())
    assert counts(found)[WIDE] == 0


# ---------------------------------------------------------------- within 3 pixels of a label


def solid_with_a_line() -> np.ndarray:
    """A disc with a dark line 4 pixels wide inside it (rows 46 to 49, columns 38 to 58)."""
    image = ground()
    disc(image, 48, 48, 36)
    image[46:50, 38:59] = DARK
    return image


def label_at(row: int, col: int = 48) -> np.ndarray:
    labels = nothing()
    labels[1, row, col] = True  # one labelled crack pixel, in the second class
    return labels


def test_a_dark_line_with_no_label_near_it_is_a_look_alike():
    found = sort_them(solid_with_a_line(), nothing())
    assert counts(found) == only(enclosed=1) and found.area_px[ENCLOSED] > 0


@pytest.mark.parametrize("row", [49, 51, 52, 44, 43])
def test_a_dark_line_within_3_pixels_of_a_labelled_crack_is_not_a_look_alike(row):
    # the line is rows 46 to 49; the label is at `row`: 0, 2, 3, 2 and 3 pixels from the line
    found = sort_them(solid_with_a_line(), label_at(row))
    assert counts(found) == only()
    assert found.near_a_label["count"] == 1 and found.near_a_label["area_px"] > 0


@pytest.mark.parametrize("row", [53, 42])
def test_a_dark_line_4_pixels_from_a_labelled_crack_is_a_look_alike(row):
    # 4 pixels from row 49 (row 53) and from row 46 (row 42)
    found = sort_them(solid_with_a_line(), label_at(row))
    assert counts(found) == only(enclosed=1)
    assert found.near_a_label == {"count": 0, "area_px": 0}


def test_any_one_of_the_three_label_planes_is_a_labelled_crack():
    for plane in range(3):
        labels = nothing()
        labels[plane, 52, 48] = True
        assert counts(sort_them(solid_with_a_line(), labels)) == only()


def test_a_label_of_one_plane_and_not_three_is_taken_the_same_way():
    one = nothing().any(axis=0)
    one[52, 48] = True
    assert counts(sort_them(solid_with_a_line(), one)) == only()


def test_a_wide_hole_near_a_labelled_crack_is_not_a_look_alike_either():
    image = ground()
    block(image, 10, 86, 10, 86)
    image[40:60, 40:60] = DARK
    labels = nothing()
    labels[2, 50, 62] = True  # 3 pixels from the hole's edge at column 59
    assert counts(sort_them(image, labels))[WIDE] == 0
    labels = nothing()
    labels[2, 50, 63] = True  # 4 pixels
    assert counts(sort_them(image, labels))[WIDE] == 1


def test_the_masks_hold_exactly_the_pixels_of_the_features_of_each_kind():
    image = solid_with_a_line()
    found = sort_them(image, nothing())
    assert set(found.masks) == set(KINDS)
    assert found.masks[ENCLOSED].sum() == found.area_px[ENCLOSED]
    assert not (found.masks[ENCLOSED] & found.masks[GAP]).any()
    assert (noisy(image)[found.masks[ENCLOSED]] < 150).all()  # every pixel is dark


def test_labels_of_another_shape_than_the_image_are_refused():
    with pytest.raises(ValueError, match="shape"):
        sort_them(ground(), np.zeros((3, SIZE, SIZE - 1), bool))


# ---------------------------------------------------------------- 5: the stored section is refused


def test_the_stored_section_is_refused_by_the_function_that_reads_a_section(monkeypatch):
    def opened(*args, **kwargs):
        raise AssertionError("a tile of the stored section was opened")

    monkeypatch.setattr(cracks, "tile_mask", opened)
    monkeypatch.setattr(cracks, "tile_image", opened)
    monkeypatch.setattr(cracks, "tiles", opened)
    with pytest.raises(ValueError, match="stored"):
        look_alikes.read_section("stored")
    with pytest.raises(ValueError, match="stored"):
        look_alikes.layout("stored")
    with pytest.raises(ValueError, match="stored"):
        look_alikes.tile_kinds(cracks.Tile("stored", 0), ground())


def test_the_command_refuses_the_stored_section_before_anything_is_opened_or_recorded(
    monkeypatch, tmp_path, capsys
):
    from errorbudget import record

    monkeypatch.setattr(paths, "RESULTS", tmp_path)

    def opened(*args, **kwargs):
        raise AssertionError("something was opened or recorded")

    monkeypatch.setattr(cracks, "tile_mask", opened)
    monkeypatch.setattr(cracks, "tile_image", opened)
    monkeypatch.setattr(record, "recorded", opened)
    for sections in (["stored"], ["initial", "stored"]):
        assert cli.main(["look-alikes", *sections]) == 1
    assert cli.main(["look-alikes", "stored", "--layout-only"]) == 1
    assert "stored" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


# ---------------------------------------------------------------- a section, on built tiles


def labelled_tiles(monkeypatch, images: dict, labels: dict, numbers=(0, 1, 32)) -> list:
    """Tiles 0, 1 and 32 of every section, each section's image and label its own; the tile
    that does not overlap the others is tile 0."""
    built(monkeypatch, images, numbers)
    opened = []

    def mask(tile, which="assisted"):
        opened.append(tile.section)
        return labels[tile.section]

    monkeypatch.setattr(cracks, "tile_mask", mask)
    return opened


def test_a_section_is_counted_on_its_tiles_that_do_not_overlap_in_pixels_and_nanometres(
    monkeypatch,
):
    at_native(monkeypatch, 20.0)
    opened = labelled_tiles(
        monkeypatch, {"initial": noisy(solid_with_a_line())}, {"initial": nothing()}
    )
    found = look_alikes.read_section("initial")
    assert found["tiles_used"] == 1 and found["nm_per_px"] == 20.0
    assert found["kinds"][ENCLOSED]["count"] == 1
    area = found["kinds"][ENCLOSED]["area_px"]
    assert area > 0 and found["kinds"][ENCLOSED]["area_nm2"] == area * 20.0**2
    assert found["kinds"][GAP] == {"count": 0, "area_px": 0, "area_nm2": 0.0}
    assert found["near_a_label"] == {"count": 0, "area_px": 0}
    assert opened == ["initial"]  # one label, of the one tile, of the one section


def test_the_counts_over_two_sections_are_sums_and_the_stored_labels_are_not_opened(
    monkeypatch, tmp_path
):
    at_native(monkeypatch, 20.0)
    opened = labelled_tiles(
        monkeypatch,
        {"initial": noisy(solid_with_a_line()), "cycled": noisy(two_touching_discs())},
        {"initial": nothing(), "cycled": nothing()},
    )
    found = look_alikes.run(["cycled", "initial"])
    assert list(found["sections"]) == ["initial", "cycled"]
    over = found["over_sections"]
    assert over["sections"] == ["initial", "cycled"]
    assert over["kinds"][ENCLOSED]["count"] == 1
    assert over["kinds"][GAP]["count"] == 1
    for kind in KINDS:
        both = [found["sections"][s]["kinds"][kind] for s in ("initial", "cycled")]
        assert over["kinds"][kind]["area_px"] == sum(b["area_px"] for b in both)
    assert sorted(opened) == ["cycled", "initial"]
    with pytest.raises(ValueError, match="stored"):
        look_alikes.run(["initial", "stored"])
    assert sorted(opened) == ["cycled", "initial"]  # nothing more was opened


def test_the_sections_must_be_named_once_each():
    for bad in ([], ["initial", "initial"], ["initial", "elsewhere"]):
        with pytest.raises(ValueError, match="section"):
            look_alikes.run(bad)


def test_the_tile_kinds_are_the_masks_of_the_features_of_the_tile(monkeypatch):
    labelled_tiles(monkeypatch, {"initial": noisy(solid_with_a_line())}, {"initial": nothing()})
    tile = coarse_reading._not_overlapping("initial")[0]
    masks = look_alikes.tile_kinds(tile, noisy(solid_with_a_line()))
    assert set(masks) == set(KINDS)
    assert masks[ENCLOSED].sum() == sort_them(solid_with_a_line(), nothing()).area_px[ENCLOSED]


# ---------------------------------------------------------------- the layout


def test_the_layout_gives_the_number_of_tiles_and_how_many_images_and_labels_load(monkeypatch):
    built(monkeypatch, {"initial": np.zeros((1024, 1024), np.uint8)})
    monkeypatch.setattr(
        cracks, "tile_mask", lambda tile, which="assisted": np.zeros((3, 1024, 1024), bool)
    )
    found = look_alikes.layout("initial")
    assert found == {"section": "initial", "tiles": 1, "images_load": 1, "labels_load": 1}
    assert look_alikes.layout_lines(found) == [
        "initial: 1 tile that does not overlap",
        "images that load: 1 of 1",
        "labels that load: 1 of 1",
    ]


def test_a_label_that_does_not_load_or_is_of_the_wrong_shape_is_counted_as_not_loading(monkeypatch):
    built(monkeypatch, {"initial": np.zeros((1024, 1024), np.uint8)})

    def broken(tile, which="assisted"):
        raise OSError("no such file")

    monkeypatch.setattr(cracks, "tile_mask", broken)
    assert look_alikes.layout("initial")["labels_load"] == 0
    monkeypatch.setattr(
        cracks, "tile_mask", lambda tile, which="assisted": np.zeros((3, 8, 8), bool)
    )
    assert look_alikes.layout("initial")["labels_load"] == 0
    assert look_alikes.layout("initial")["images_load"] == 1


def test_the_layout_command_prints_counts_and_nothing_else_and_records_nothing(
    monkeypatch, tmp_path, capsys
):
    from errorbudget import record

    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    built(monkeypatch, {"initial": np.full((1024, 1024), 7, np.uint8)})
    monkeypatch.setattr(
        cracks, "tile_mask", lambda tile, which="assisted": np.zeros((3, 1024, 1024), bool)
    )

    def recorded(*args, **kwargs):
        raise AssertionError("the recorder was called")

    monkeypatch.setattr(record, "recorded", recorded)
    assert cli.main(["look-alikes", "initial", "--layout-only"]) == 0
    assert capsys.readouterr().out == (
        "initial: 1 tile that does not overlap\n"
        "images that load: 1 of 1\n"
        "labels that load: 1 of 1\n"
    )
    assert list(tmp_path.iterdir()) == []


# ---------------------------------------------------------------- the command


def test_the_command_writes_look_alikes_json_through_the_recorder_and_needs_no_model(
    monkeypatch, tmp_path, capsys
):
    import json

    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    at_native(monkeypatch, 20.0)
    labelled_tiles(
        monkeypatch,
        {"initial": noisy(solid_with_a_line()), "cycled": noisy(two_touching_discs())},
        {"initial": nothing(), "cycled": nothing()},
    )

    def no_model(*args, **kwargs):
        raise AssertionError("a model was asked for")

    monkeypatch.setattr(coarse_reading, "load_reader", no_model)
    monkeypatch.setattr(coarse_reading, "model_file", no_model)
    assert cli.main(["look-alikes", "initial", "cycled"]) == 0
    written = json.loads((tmp_path / "look-alikes.json").read_text(encoding="utf-8"))
    assert written["command"] == "errorbudget look-alikes initial cycled"
    assert written["exit_code"] == 0
    assert written["result"]["over_sections"]["kinds"][ENCLOSED]["count"] == 1
    out = capsys.readouterr().out
    assert "sorted by a rule, not checked by a person" in out
    for key in ("commit", "start", "end", "output_sha256"):
        assert key in written


def test_the_words_of_each_kind_are_the_rules_own():
    assert look_alikes.WORDS == {
        GAP: "gap between particles",
        ENCLOSED: "enclosed: pore or pulled-out grain, not told apart",
        DEAD_END: "dead end",
        WIDE: "wide enclosed dark region",
    }
    assert look_alikes.NEAR == 3
