"""Known answers for look-alikes counted apart from cracks, on pictures drawn here.

No model, no graphics card, no real image and no real label: every picture is built by hand (bright
solid on a dark ground, dark features drawn into it) and the labels are drawn too. The stored
section is never read.
"""

import numpy as np
import pytest
from scipy import ndimage
from test_coarse_reading import built
from test_conditions_reading import at_native

from errorbudget import checks, cli, coarse_reading, cracks, look_alikes, paths
from errorbudget.look_alikes import BANDS, KINDS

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
    monkeypatch.setattr(
        cracks, "panorama", lambda section: images[section]
    )  # a tile is a cut of it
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
    monkeypatch.setattr(
        cracks, "panorama", lambda section: np.full((1024, 1536), 7, np.uint8)
    )  # the whole picture is built here too: no real image is read
    assert cli.main(["look-alikes", "initial", "--layout-only"]) == 0
    shown = capsys.readouterr()
    assert shown.out == (
        "initial: 1 tile that does not overlap\n"
        "images that load: 1 of 1\n"
        "labels that load: 1 of 1\n"
        "the whole picture loads: 1024 rows by 1536 columns\n"
    )
    assert "the one dark/bright split of the whole picture took" in shown.err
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


# ---------------------------------------------------------------- size bands, not a smallest size


def mixed_picture() -> np.ndarray:
    """Three discs and a block with a cut, a dot, a hole and a few specks: every kind, and
    features of several sizes. Its totals were given by the function before the bands were added."""
    image = ground()
    disc(image, 20, 20, 14)
    image[18:23, 18:23] = DARK
    disc(image, 20, 56, 12)
    disc(image, 20, 84, 12)
    block(image, 50, 90, 10, 86)
    image[69:73, 10:40] = DARK
    image[54:66, 50:62] = DARK
    return image


def by_size_of_the_pixels(found, kind: str) -> list[int]:
    """The sizes of the features of a kind, read from its mask (a feature is a piece of eight
    neighbours), as the check that does not use the bands."""
    pieces, many = ndimage.label(found.masks[kind], structure=np.ones((3, 3)))
    return sorted(np.bincount(pieces.ravel(), minlength=many + 1)[1:].tolist())


def test_the_total_of_a_built_picture_is_what_the_function_gave_before_the_bands():
    # worked out by the function of `main` at 9b1d311, before the bands, on this picture
    found = sort_them(mixed_picture(), nothing())
    assert counts(found) == only(gap_between_particles=1, enclosed=1, dead_end=5, wide_enclosed=1)
    assert found.area_px == {GAP: 49, ENCLOSED: 24, DEAD_END: 125, WIDE: 132}
    assert found.near_a_label == {"count": 0, "area_px": 0}


def test_the_bands_of_a_built_picture_add_to_its_total_and_are_the_sizes_of_its_features():
    found = sort_them(mixed_picture(), nothing())
    assert set(found.bands) == set(KINDS)
    for kind in KINDS:
        assert list(found.bands[kind]) == list(BANDS)
        assert sum(c["count"] for c in found.bands[kind].values()) == found.count[kind]
        assert sum(c["area_px"] for c in found.bands[kind].values()) == found.area_px[kind]
        sizes = by_size_of_the_pixels(found, kind)
        for band in BANDS:  # the sizes of the mask's own pieces, sorted into the bands
            here = [n for n in sizes if look_alikes.band_of(n) == band]
            assert found.bands[kind][band] == {"count": len(here), "area_px": sum(here)}
    assert by_size_of_the_pixels(found, DEAD_END) == [2, 3, 3, 3, 114]
    assert found.bands[DEAD_END]["under_5"] == {"count": 4, "area_px": 11}
    assert found.bands[DEAD_END]["100_and_more"] == {"count": 1, "area_px": 114}
    assert found.bands[GAP]["20_to_99"] == {"count": 1, "area_px": 49}
    assert found.bands[ENCLOSED]["20_to_99"] == {"count": 1, "area_px": 24}
    assert found.bands[WIDE]["100_and_more"] == {"count": 1, "area_px": 132}


@pytest.mark.parametrize(
    ("size", "band"),
    [
        (1, "under_5"),
        (4, "under_5"),
        (5, "5_to_19"),
        (19, "5_to_19"),
        (20, "20_to_99"),
        (99, "20_to_99"),
        (100, "100_and_more"),
        (123456, "100_and_more"),
    ],
)
def test_the_four_bands_are_under_5_5_to_19_20_to_99_and_100_and_more(size, band):
    assert look_alikes.band_of(size) == band
    assert look_alikes.BANDS == ("under_5", "5_to_19", "20_to_99", "100_and_more")


def drawn_split(kind: str, size: int) -> tuple[np.ndarray, np.ndarray]:
    """The closed solid and the narrow dark places of a picture with one feature of `kind` of
    exactly `size` pixels (3 or more), drawn directly: a split is a pair of boolean arrays, so a
    feature of three pixels can be drawn, which no blurred picture would keep."""
    width = min(size, 20)
    closed = np.ones((40, 60), bool)
    thin = np.zeros((40, 60), bool)
    if kind == WIDE:  # a hole of the solid, inside it, away from the edge of the picture
        closed[3 : 3 + size // width, 3 : 3 + width] = False
        closed[3 + size // width, 3 : 3 + size % width] = False
        return closed, thin
    for place in range(size):
        thin[3 + place // width, 3 + place % width] = True
    closed[:, :3] = False  # the dark outside the solid, which reaches the edge of the picture
    if kind == ENCLOSED:
        closed[:, :3] = True
    if kind == GAP:
        closed[:, 3 + width :] = False  # and on the other side too
    return closed, thin


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize(
    ("size", "band"),
    [
        (3, "under_5"),
        (4, "under_5"),
        (5, "5_to_19"),
        (10, "5_to_19"),
        (19, "5_to_19"),
        (20, "20_to_99"),
        (50, "20_to_99"),
        (99, "20_to_99"),
        (100, "100_and_more"),
        (200, "100_and_more"),
    ],
)
def test_a_feature_at_and_inside_each_band_edge_lands_in_its_band_for_every_kind(kind, size, band):
    """The sizes at each edge of a band (4 and 5, 19 and 20, 99 and 100) are here as well, for every
    kind, wide holes included: the count is what is tested, not the helper beside it."""
    closed, thin = drawn_split(kind, size)
    found = look_alikes.look_alikes(
        np.zeros(closed.shape, np.uint8), nothing_of(closed), split=(closed, thin)
    )
    assert found.count == only(**{kind: 1})
    assert found.area_px == only(**{kind: size})
    for other in BANDS:
        assert found.bands[kind][other] == (
            {"count": 1, "area_px": size} if other == band else {"count": 0, "area_px": 0}
        )
    for other in KINDS:
        if other != kind:
            assert all(c == {"count": 0, "area_px": 0} for c in found.bands[other].values())


def nothing_of(picture: np.ndarray) -> np.ndarray:
    return np.zeros((3, *picture.shape), bool)


def test_four_features_of_one_kind_in_one_picture_are_each_in_their_own_band_and_add_to_the_total():
    closed = np.ones((40, 60), bool)
    thin = np.zeros((40, 60), bool)
    row = 1
    for size in (3, 10, 50, 200):  # a feature of each size, a blank row between
        for place in range(size):
            thin[row + place // 20, 1 + place % 20] = True
        row += -(-size // 20) + 1
    found = look_alikes.look_alikes(
        np.zeros(closed.shape, np.uint8), nothing_of(closed), split=(closed, thin)
    )
    assert found.count == only(enclosed=4) and found.area_px[ENCLOSED] == 263
    cells = found.bands[ENCLOSED]
    assert [cells[b]["count"] for b in BANDS] == [1, 1, 1, 1]
    assert [cells[b]["area_px"] for b in BANDS] == [3, 10, 50, 200]
    assert sum(cells[b]["area_px"] for b in BANDS) == found.area_px[ENCLOSED]


def test_nothing_is_left_out_of_the_count_a_speck_of_one_pixel_is_counted():
    closed, thin = np.ones((20, 20), bool), np.zeros((20, 20), bool)
    thin[5, 5] = thin[12, 12] = True
    found = look_alikes.look_alikes(
        np.zeros((20, 20), np.uint8), nothing_of(closed), split=(closed, thin)
    )
    assert found.count == only(enclosed=2)
    assert found.bands[ENCLOSED]["under_5"] == {"count": 2, "area_px": 2}


def test_a_split_that_is_not_of_the_pictures_shape_is_refused():
    with pytest.raises(ValueError, match="split"):
        look_alikes.look_alikes(
            ground(), nothing(), split=(np.ones((5, 5), bool), np.zeros((5, 5), bool))
        )


# ---------------------------------------------------------------- one split for each section

TILE_PX = 48


def two_tile_section(
    monkeypatch, whole: np.ndarray, labels: np.ndarray | None = None, numbers=(0, 1, 2)
) -> list:
    """A section of tiles 48 pixels across, every 24 (the real proportions, 1,024 every 512), cut
    from the picture `whole`: tiles 0 and 2 do not overlap and lie side by side, tile 1 overlaps
    both. The labels are those of `labels` (three planes of the section's size) cut to each tile's
    box, or none. Returns the list that records each label that is opened."""
    monkeypatch.setattr(cracks, "TILE", TILE_PX)
    monkeypatch.setattr(cracks, "STRIDE", TILE_PX // 2)
    monkeypatch.setattr(
        cracks,
        "tiles",
        lambda section, labels="assisted": [cracks.Tile(section, n) for n in numbers],
    )
    monkeypatch.setattr(cracks, "panorama", lambda section: whole)
    monkeypatch.setattr(cracks, "tile_image", lambda tile, which="assisted": whole[tile.box])
    opened = []

    def mask(tile, which="assisted"):
        opened.append(tile.number)
        if labels is None:
            return np.zeros((3, TILE_PX, TILE_PX), bool)
        return labels[(slice(None), *tile.box)]

    monkeypatch.setattr(cracks, "tile_mask", mask)
    return opened


def line_across_two_tiles() -> np.ndarray:
    """Tiles 0 and 2 side by side (48 rows, 96 columns); a block of solid across the edge between
    them (columns 33 to 62) and a dark cut through it, from its left edge in the first tile to its
    right edge in the second: 4 pixels wide, 30 long, 15 in each tile."""
    image = np.full((TILE_PX, 2 * TILE_PX), DARK, np.uint8)
    image[6:42, 33:63] = BRIGHT
    image[22:26, 33:63] = DARK
    return noisy(image)


def test_a_dark_line_touching_the_solids_edge_once_in_one_tile_and_once_in_the_next_is_a_gap(
    monkeypatch,
):
    whole = line_across_two_tiles()
    # each tile alone cuts the feature in two and counts both halves (each a gap: the rule's
    # closing leaves a frame of wide dark 4 pixels deep at the edge of any picture, so the half
    # that ends at the tile's edge touches it)
    alone = [
        look_alikes.look_alikes(whole[:, a:b], nothing_of(whole[:, a:b]))
        for a, b in ((0, 48), (48, 96))
    ]
    assert [sum(found.count.values()) for found in alone] == [1, 1]
    assert [found.bands[GAP]["20_to_99"]["count"] for found in alone] == [1, 1]  # halves of 60
    at_native(monkeypatch, 20.0)
    two_tile_section(monkeypatch, whole)
    found = look_alikes.read_section("initial")
    assert found["tiles_used"] == 2
    assert {kind: cell["count"] for kind, cell in found["kinds"].items()} == only(
        gap_between_particles=1
    )
    # its whole shape is 4 pixels by 30: the band is that of the whole feature, not of a half
    assert found["bands"][GAP]["100_and_more"]["count"] == 1
    assert found["bands"][GAP]["20_to_99"]["count"] == 0
    assert found["bands"][DEAD_END]["20_to_99"]["count"] == 0


def test_the_pixels_of_that_gap_are_cut_into_the_two_tiles_and_are_one_feature(monkeypatch):
    whole = line_across_two_tiles()
    two_tile_section(monkeypatch, whole)
    masks = [
        look_alikes.tile_kinds(cracks.Tile("initial", n), whole[cracks.Tile("initial", n).box])
        for n in (0, 2)
    ]
    assert masks[0][GAP][23, 40] and masks[1][GAP][23, 5]  # a pixel of the line in each tile
    assert (
        masks[0].bands[GAP]["100_and_more"][23, 40] and masks[1].bands[GAP]["100_and_more"][23, 5]
    )
    for each in masks:
        assert not each[DEAD_END].any()


def tile_all_solid_next_to_tile_with_dark() -> np.ndarray:
    """Tile 0 has dark ground and a block of solid; tile 2 is solid from edge to edge."""
    image = np.full((TILE_PX, 2 * TILE_PX), BRIGHT, np.uint8)
    image[:, :TILE_PX] = DARK
    image[6:42, 6:42] = BRIGHT
    image[22:26, 6:30] = DARK  # a cut from the block's edge: a dead end in tile 0
    return noisy(image)


def test_the_split_is_made_once_on_the_whole_picture_and_a_tile_all_solid_gets_its_threshold(
    monkeypatch,
):
    whole = tile_all_solid_next_to_tile_with_dark()
    solid_tile = whole[:, TILE_PX:]
    assert solid_tile.mean() > 180  # solid from edge to edge
    # alone, the all-solid tile has a threshold of its own, inside its noise: many features
    assert sum(look_alikes.look_alikes(solid_tile, nothing_of(solid_tile)).count.values()) > 20
    at_native(monkeypatch, 20.0)
    two_tile_section(monkeypatch, whole)
    seen = []
    real = checks.solid_and_thin
    monkeypatch.setattr(
        checks, "solid_and_thin", lambda image: (seen.append(image), real(image))[1]
    )
    found = look_alikes.read_section("initial")
    assert len(seen) == 1 and seen[0] is whole  # once, on the whole picture
    kinds = [
        look_alikes.tile_kinds(cracks.Tile("initial", n), whole[cracks.Tile("initial", n).box])
        for n in (0, 2)
    ]
    # the type-change reading asks tile by tile: one more split in all, of the whole picture
    assert len(seen) == 2 and seen[1] is whole
    assert not any(mask.any() for mask in kinds[1].values())  # the solid tile: nothing
    assert kinds[0][DEAD_END].any()
    for kind in KINDS:  # what the section has, all of it is in tile 0
        assert found["kinds"][kind]["area_px"] == int(kinds[0][kind].sum())
    assert found["kinds"][DEAD_END]["area_px"] > 90  # the cut of 4 by 24 pixels, and a speck


def test_the_tiles_pixels_of_each_band_add_up_to_the_sections_bands(monkeypatch):
    whole = line_across_two_tiles()
    at_native(monkeypatch, 20.0)
    two_tile_section(monkeypatch, whole)
    found = look_alikes.read_section("initial")
    tiles = [
        look_alikes.tile_kinds(cracks.Tile("initial", n), whole[cracks.Tile("initial", n).box])
        for n in (0, 2)
    ]
    for kind in KINDS:
        for band in BANDS:
            pixels = sum(int(t.bands[kind][band].sum()) for t in tiles)
            assert pixels == found["bands"][kind][band]["area_px"]
        assert sum(int(t[kind].sum()) for t in tiles) == found["kinds"][kind]["area_px"]


def test_the_bands_are_in_the_section_in_pixels_and_nanometres_and_add_to_the_total(monkeypatch):
    at_native(monkeypatch, 20.0)
    labelled_tiles(monkeypatch, {"initial": noisy(mixed_picture())}, {"initial": nothing()})
    found = look_alikes.read_section("initial")
    for kind in KINDS:
        assert list(found["bands"][kind]) == list(BANDS)
        for key in ("count", "area_px", "area_nm2"):
            assert sum(found["bands"][kind][b][key] for b in BANDS) == found["kinds"][kind][key]
        assert all(c["area_nm2"] == c["area_px"] * 20.0**2 for c in found["bands"][kind].values())
    assert found["kinds"][DEAD_END]["count"] == 5
    assert found["bands"][DEAD_END]["under_5"]["count"] == 4
    assert found["kinds"][GAP]["area_px"] == 49  # unchanged by the bands


def test_a_label_in_the_next_tile_is_within_3_pixels_of_a_feature_across_the_edge(monkeypatch):
    # the line of the previous tests, but the only label is in tile 2, 2 pixels from the line's end
    whole = line_across_two_tiles()
    labels = np.zeros((3, TILE_PX, 2 * TILE_PX), bool)
    labels[0, 23, 64] = True
    at_native(monkeypatch, 20.0)
    two_tile_section(monkeypatch, whole, labels)
    found = look_alikes.read_section("initial")
    assert sum(cell["count"] for cell in found["kinds"].values()) == 0
    assert found["near_a_label"]["count"] == 1  # one feature, not two halves


def test_the_sorting_of_a_one_tile_section_is_the_sorting_of_its_picture(monkeypatch):
    at_native(monkeypatch, 20.0)
    image = noisy(mixed_picture())
    labelled_tiles(monkeypatch, {"initial": image}, {"initial": nothing()})
    found = look_alikes.read_section("initial")
    alone = look_alikes.look_alikes(image, nothing())
    assert {k: c["count"] for k, c in found["kinds"].items()} == alone.count
    assert {k: c["area_px"] for k, c in found["kinds"].items()} == alone.area_px


def test_the_stored_section_is_refused_before_its_picture_or_any_label_is_opened(monkeypatch):
    def opened(*args, **kwargs):
        raise AssertionError("something of the stored section was opened")

    for name in ("panorama", "tile_mask", "tile_image", "tiles"):
        monkeypatch.setattr(cracks, name, opened)
    monkeypatch.setattr(checks, "solid_and_thin", opened)
    for call in (
        lambda: look_alikes.read_section("stored"),
        lambda: look_alikes.run(["initial", "stored"]),
        lambda: look_alikes.tile_kinds(cracks.Tile("stored", 0), ground()),
        lambda: look_alikes.layout("stored"),
        lambda: look_alikes.whole_picture("stored"),
    ):
        with pytest.raises(ValueError, match="stored"):
            call()


def test_the_table_gives_each_total_with_its_four_bands_beneath_it(monkeypatch):
    at_native(monkeypatch, 20.0)
    labelled_tiles(monkeypatch, {"initial": noisy(mixed_picture())}, {"initial": nothing()})
    text = look_alikes.table(look_alikes.run(["initial"]))
    for kind in KINDS:
        lines = text.splitlines()
        first = next(
            i for i, line in enumerate(lines) if line.lstrip().startswith(look_alikes.WORDS[kind])
        )
        for offset, band in enumerate(BANDS, start=1):
            assert look_alikes.BAND_WORDS[band] in lines[first + offset]
    assert "the bands add to the total" in text


# ---------------------------------------------------------------- the type-change reading


def marks_dark_pixels(image: np.ndarray) -> np.ndarray:
    """A stand-in reader: every pixel under 100 is marked as in-grain, none as the other types."""
    return np.stack([image < 100, np.zeros(image.shape, bool), np.zeros(image.shape, bool)])


def test_the_type_change_reading_counts_the_marks_on_the_same_features_in_the_same_bands(
    monkeypatch,
):
    at_native(monkeypatch, 20.0)
    image = noisy(mixed_picture())
    labelled_tiles(monkeypatch, {"initial": image}, {"initial": nothing()})
    found = coarse_reading.transitions(
        "initial", marks_dark_pixels, [], 0, pixel_nm=(), kinds=look_alikes.tile_kinds
    )
    look = found["look_alikes"]
    assert look["bands"] == list(BANDS)
    sorted_alone = look_alikes.look_alikes(image, nothing())  # the sorting, without the bands
    dark = marks_dark_pixels(image)[0]
    on = look["readings"]["full sharpness"]["on_by_band"]["in_grain"]
    for kind in KINDS:
        assert look["area_px"][kind] == sorted_alone.area_px[kind]
        assert look["readings"]["full sharpness"]["on"]["in_grain"][kind] == int(
            (dark & sorted_alone.masks[kind]).sum()
        )
        pieces, many = ndimage.label(sorted_alone.masks[kind], structure=np.ones((3, 3)))
        sizes = np.bincount(pieces.ravel(), minlength=many + 1)
        for band in BANDS:  # the marks on the features of this size, worked out from the masks
            owners = [n for n in range(1, many + 1) if look_alikes.band_of(int(sizes[n])) == band]
            assert on[kind][band] == int((dark & np.isin(pieces, owners)).sum())
            assert look["area_px_by_band"][kind][band] == int(sizes[owners].sum())
    assert (
        sum(on[DEAD_END].values()) > 0
    )  # the picture's dead ends hold marks: the counts are not all 0


def test_the_type_change_reading_asks_for_a_tile_that_does_not_overlap_only(monkeypatch):
    at_native(monkeypatch, 20.0)
    image = noisy(mixed_picture())
    labelled_tiles(monkeypatch, {"initial": image}, {"initial": nothing()})
    with pytest.raises(ValueError, match="does not overlap"):
        look_alikes.tile_kinds(cracks.Tile("initial", 1), image)  # tile 1 overlaps tile 0


def hole_across_the_edge_between_two_tiles() -> np.ndarray:
    """A block of solid (rows 6 to 41, columns 6 to 89) with a hole 24 pixels wide and 18 high
    (columns 36 to 59), across the edge between tile 0 and tile 2, inside the solid."""
    image = np.full((TILE_PX, 2 * TILE_PX), DARK, np.uint8)
    image[6:42, 6:90] = BRIGHT
    image[15:33, 36:60] = DARK
    return noisy(image)


def test_a_wide_hole_across_the_edge_between_two_tiles_is_one_hole_inside_the_solid(monkeypatch):
    at_native(monkeypatch, 20.0)
    two_tile_section(monkeypatch, hole_across_the_edge_between_two_tiles(), numbers=(0, 1, 2))
    both = look_alikes.read_section("initial")
    assert both["tiles_used"] == 2
    assert both["kinds"][WIDE]["count"] == 1  # one hole, entire, not two cut halves
    assert both["bands"][WIDE]["100_and_more"]["count"] == 1


def test_a_wide_hole_that_reaches_a_part_no_tile_covers_is_not_counted_as_enclosed(monkeypatch):
    # the same picture, but only tile 0 is read: the hole runs on into columns nobody read, so the
    # part inside reaches the edge of what was read, as a hole cut by the edge of a picture does
    at_native(monkeypatch, 20.0)
    two_tile_section(monkeypatch, hole_across_the_edge_between_two_tiles(), numbers=(0, 1))
    alone = look_alikes.read_section("initial")
    assert alone["tiles_used"] == 1
    assert alone["kinds"][WIDE]["count"] == 0


# ---------------------------------------------------------------- the count itself, over sections
# and at the edge of the part read. Each picture is a split drawn directly (the closed solid and its
# narrow dark places), so a feature has the size said and the kind said, and what is tested is the
# count of `look_alikes`, not a helper beside it.

SIZES_A = (3, 10, 50, 200)
SIZES_B = (4, 19, 99, 100)  # the sizes either side of the edges of the bands, 4 and 5 apart
THREE_KINDS_OF_PIECE = (ENCLOSED, DEAD_END, GAP)


def one_of_each_kind_and_band(sizes: tuple[int, ...]) -> tuple[np.ndarray, np.ndarray]:
    """A split with one feature of each kind in each band: for each of the four `sizes` (one for
    each band, in order), an enclosed piece, a dead end touching the dark on its left, a gap
    touching it on both sides, and a wide hole inside the solid. Features are drawn as strips of at
    most 20 pixels across, one blank row between, in 30 columns."""
    closed = np.ones((200, 30), bool)
    thin = np.zeros((200, 30), bool)
    row = 1
    for kind in THREE_KINDS_OF_PIECE:
        for size in sizes:
            width = min(size, 20)
            rows = -(-size // width)
            for place in range(size):
                thin[row + place // width, 3 + place % width] = True
            if kind != ENCLOSED:
                closed[row : row + rows, :3] = False  # dark that reaches the edge of the picture
            if kind == GAP:
                closed[row : row + rows, 3 + width :] = False  # and on the other side too
            row += rows + 1
    for size in sizes:
        width = min(size, 20)
        closed[row : row + size // width, 3 : 3 + width] = False
        closed[row + size // width, 3 : 3 + size % width] = False
        row += -(-size // width) + 1
    return closed[: row + 1], thin[: row + 1]


def sections_with_drawn_splits(monkeypatch, splits: dict, labels: dict | None = None) -> None:
    """Sections whose one picture is all dark grey and whose dark/bright split is the drawn one
    (each section its own), with no label, or the labels given (three planes each)."""
    images = {s: np.zeros(closed.shape, np.uint8) for s, (closed, _) in splits.items()}
    labelled_tiles(
        monkeypatch,
        images,
        labels or {s: nothing_of(image) for s, image in images.items()},
    )
    monkeypatch.setattr(
        checks,
        "solid_and_thin",
        lambda image: next(splits[s] for s, shown in images.items() if shown is image),
    )


def test_the_bands_over_two_sections_are_the_sums_of_each_sections_bands_for_every_kind(
    monkeypatch,
):
    at_native(monkeypatch, 20.0)
    sections_with_drawn_splits(
        monkeypatch,
        {
            "initial": one_of_each_kind_and_band(SIZES_A),
            "cycled": one_of_each_kind_and_band(SIZES_B),
        },
    )
    found = look_alikes.run(["initial", "cycled"])
    over = found["over_sections"]
    for section, sizes in (("initial", SIZES_A), ("cycled", SIZES_B)):
        for kind in KINDS:  # the drawing: one feature of each kind in each band, of that size
            for band, size in zip(BANDS, sizes, strict=True):
                cell = found["sections"][section]["bands"][kind][band]
                assert (cell["count"], cell["area_px"]) == (1, size), (section, kind, band)
    for kind in KINDS:
        for band, size_a, size_b in zip(BANDS, SIZES_A, SIZES_B, strict=True):
            for key in ("count", "area_px", "area_nm2"):
                each = [found["sections"][s]["bands"][kind][band][key] for s in found["sections"]]
                assert over["bands"][kind][band][key] == sum(each), (kind, band, key)
            assert over["bands"][kind][band]["count"] == 2
            assert over["bands"][kind][band]["area_px"] == size_a + size_b
            assert over["bands"][kind][band]["area_nm2"] == (size_a + size_b) * 20.0**2
        assert over["kinds"][kind]["count"] == 8
        assert over["kinds"][kind]["area_px"] == sum(SIZES_A) + sum(SIZES_B)


MARGIN_ROWS, MARGIN_COLUMNS = 60, 110


def beyond_the_part_read(side: str) -> tuple[np.ndarray, np.ndarray]:
    """With tiles 48 pixels across (`two_tile_section`, numbers 0, 1 and 2) the part read is rows 0
    to 47 and columns 0 to 95. A piece of 4 pixels lies on the last row (`below`), or the last
    column (`right`), of it; the wide dark begins on the very next row, or column: outside the part
    read, one pixel beyond it."""
    closed = np.ones((MARGIN_ROWS, MARGIN_COLUMNS), bool)
    thin = np.zeros_like(closed)
    if side == "below":
        thin[47, 10:14] = True
        closed[48:, :] = False
    else:
        thin[20:24, 95] = True
        closed[:, 96:] = False
    return closed, thin


@pytest.mark.parametrize("side", ["below", "right"])
def test_a_thin_piece_on_the_last_row_or_column_of_the_part_read_touches_wide_dark_beyond_it(
    monkeypatch, side
):
    at_native(monkeypatch, 20.0)
    closed, thin = beyond_the_part_read(side)
    two_tile_section(monkeypatch, np.zeros(closed.shape, np.uint8), numbers=(0, 1, 2))
    monkeypatch.setattr(checks, "solid_and_thin", lambda image: (closed, thin))
    found = look_alikes.read_section("initial")
    assert found["tiles_used"] == 2
    # it touches the dark in one place, so it is a dead end; read without that one pixel it would
    # touch nothing, and be an enclosed pore
    assert {k: found["kinds"][k]["count"] for k in KINDS} == only(dead_end=1)
    assert found["kinds"][DEAD_END]["area_px"] == 4
    assert found["bands"][DEAD_END]["under_5"]["count"] == 1


def far_and_near_a_label() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """A split with a wide hole of 400 pixels and an enclosed piece of 6, each 3 pixels from a
    labelled pixel (one of the second class, one of the third), and a hole of 100 and a piece of 4
    far from any."""
    closed = np.ones((60, 80), bool)
    thin = np.zeros_like(closed)
    closed[10:30, 10:30] = False
    thin[45, 10:16] = True
    closed[10:20, 50:60] = False
    thin[55, 40:44] = True
    labels = np.zeros((3, *closed.shape), bool)
    labels[1, 20, 32] = True  # 3 pixels from the hole's edge at column 29
    labels[2, 45, 18] = True  # 3 pixels from the piece's end at column 15
    return closed, thin, labels


def test_a_wide_hole_near_a_labelled_crack_is_left_out_and_counted_as_left_out_like_a_piece():
    closed, thin, labels = far_and_near_a_label()
    found = look_alikes.look_alikes(np.zeros(closed.shape, np.uint8), labels, split=(closed, thin))
    assert found.count == only(enclosed=1, wide_enclosed=1)  # the far ones only
    assert found.area_px == {GAP: 0, ENCLOSED: 4, DEAD_END: 0, WIDE: 100}
    assert found.near_a_label == {"count": 2, "area_px": 400 + 6}  # the hole and the piece


def test_the_features_left_out_near_a_label_are_counted_for_a_section_too_holes_included(
    monkeypatch,
):
    at_native(monkeypatch, 20.0)
    closed, thin, labels = far_and_near_a_label()
    sections_with_drawn_splits(monkeypatch, {"initial": (closed, thin)}, {"initial": labels})
    found = look_alikes.read_section("initial")
    assert {k: found["kinds"][k]["count"] for k in KINDS} == only(enclosed=1, wide_enclosed=1)
    assert found["near_a_label"] == {"count": 2, "area_px": 400 + 6}


def test_in_the_type_change_reading_a_band_of_one_pixel_of_a_tile_is_counted_on_a_drawn_split(
    monkeypatch,
):
    # one enclosed feature of a single pixel and a wide hole of 6: the reader marks every pixel
    # (all are dark), so the mark on each band is the band's own pixels, 1 and 6
    at_native(monkeypatch, 20.0)
    closed, thin = np.ones((30, 30), bool), np.zeros((30, 30), bool)
    thin[12, 12] = True
    closed[20, 5:11] = False
    sections_with_drawn_splits(monkeypatch, {"initial": (closed, thin)})
    found = coarse_reading.transitions(
        "initial", marks_dark_pixels, [], 0, pixel_nm=(), kinds=look_alikes.tile_kinds
    )
    look = found["look_alikes"]
    assert look["area_px_by_band"][ENCLOSED]["under_5"] == 1
    assert look["area_px_by_band"][WIDE]["5_to_19"] == 6
    on = look["readings"]["full sharpness"]["on_by_band"]["in_grain"]
    assert on[ENCLOSED] == {"under_5": 1, "5_to_19": 0, "20_to_99": 0, "100_and_more": 0}
    assert on[WIDE] == {"under_5": 0, "5_to_19": 6, "20_to_99": 0, "100_and_more": 0}
