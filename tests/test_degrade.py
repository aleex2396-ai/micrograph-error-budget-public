"""Known answers for coarsening: blocks of known grey, strips of known size, and one real tile.

Every expected value here can be worked out by hand; the comment says how where it is not obvious.
"""

import numpy as np
import pytest
from test_measure import strip

from errorbudget import cracks, degrade
from errorbudget.measure import measure
from errorbudget.paths import DATA


def needs_data(test):
    """Same marker as tests/test_real_data.py: skipped when the images are not on this machine."""
    test = pytest.mark.skipif(not (DATA / "cracks").exists(), reason="images not downloaded")(test)
    return pytest.mark.data(test)


def block_mean(image: np.ndarray, k: int) -> np.ndarray:
    h, w = image.shape
    return image.reshape(h // k, k, w // k, k).mean(axis=(1, 3))


# ---------------------------------------------------------------- images


@pytest.mark.parametrize("k", [2, 4])
def test_averaging_at_a_whole_factor_is_the_block_mean(k):
    image = np.random.default_rng(1).integers(0, 256, (32, 32)).astype(float)
    assert np.array_equal(degrade.coarsen(image, k), block_mean(image, k))


def test_averaging_at_factor_one_and_a_half_weights_part_covered_pixels():
    # Output pixel 0 covers [0, 1.5): all of pixel 0 and half of pixel 1: (0 + 0.5 * 6) / 1.5 = 2.
    # Output pixel 1 covers [1.5, 3): half of pixel 1 and all of pixel 2: (0.5 * 6 + 12) / 1.5 = 10.
    row = np.array([[0.0, 6.0, 12.0]])
    out = degrade.coarsen(np.repeat(row, 3, axis=0), 1.5)
    assert out.shape == (2, 2)
    assert out == pytest.approx(np.array([[2.0, 10.0]] * 2))


def test_averaging_keeps_the_mean_grey_when_the_size_divides_evenly():
    image = np.random.default_rng(2).integers(0, 256, (48, 48)).astype(float)
    for factor in (2, 3, 4, 6, 8):
        assert degrade.coarsen(image, factor).mean() == pytest.approx(image.mean(), abs=1e-9)


def test_sampling_takes_the_pixel_under_the_centre():
    # Output pixel j reads input pixel floor((j + 0.5) * 2): 1 and 3.
    out = degrade.coarsen(np.array([[0.0, 1.0, 2.0, 3.0]] * 4), 2, "sample")
    assert out.shape == (2, 2)
    assert np.array_equal(out, [[1.0, 3.0], [1.0, 3.0]])


@pytest.mark.parametrize("how", ["average", "sample"])
def test_factor_one_changes_nothing(how):
    image = np.random.default_rng(3).integers(0, 256, (20, 30)).astype(float)
    assert np.array_equal(degrade.coarsen(image, 1, how), image)


@pytest.mark.parametrize("factor", [0.99, 0.5, 0, -2])
def test_a_factor_below_one_is_refused(factor):
    with pytest.raises(ValueError):
        degrade.coarsen(np.zeros((8, 8)), factor)


def test_an_unknown_way_is_refused():
    with pytest.raises(ValueError):
        degrade.coarsen(np.zeros((8, 8)), 2, "nearest")


@pytest.mark.parametrize("how", ["average", "sample"])
def test_the_size_is_the_whole_number_of_larger_pixels_that_fit(how):
    # 10 / 3 = 3.33 -> 3; 10 / 1.5 = 6.67 -> 6; 7 / 2 = 3.5 -> 3; 7 / 7 = 1.
    assert degrade.coarsen(np.zeros((10, 10)), 3, how).shape == (3, 3)
    assert degrade.coarsen(np.zeros((10, 10)), 1.5, how).shape == (6, 6)
    assert degrade.coarsen(np.zeros((10, 7)), 2, how).shape == (5, 3)
    assert degrade.coarsen(np.zeros((7, 7)), 7, how).shape == (1, 1)


@pytest.mark.parametrize("how", ["average", "sample"])
def test_axes_before_the_last_two_are_kept_and_each_plane_is_coarsened_alone(how):
    stack = np.random.default_rng(4).random((3, 2, 12, 12))
    out = degrade.coarsen(stack, 2.5, how)
    assert out.shape == (3, 2, 4, 4)
    assert np.array_equal(out[2, 1], degrade.coarsen(stack[2, 1], 2.5, how))


# ---------------------------------------------------------------- masks


@pytest.mark.parametrize("how", ["average", "sample"])
def test_a_wide_strip_keeps_its_area_and_length_at_factor_two(how):
    mask = strip(300, 8, 0)
    full = measure(mask)
    coarse = measure(degrade.coarsen_mask(mask, 2, how))
    assert coarse.length * 2 == pytest.approx(full.length, rel=0.10)
    assert coarse.area * 2**2 == pytest.approx(full.area, rel=0.10)


def test_a_one_pixel_line_disappears_when_averaged_at_factor_four():
    mask = np.zeros((64, 64), bool)
    mask[2, :] = True  # a quarter of each 4-row block: below the half that marks a pixel
    assert not degrade.coarsen_mask(mask, 4, "average").any()


def test_a_block_covered_exactly_by_half_is_marked():
    mask = np.zeros((8, 8), bool)
    mask[:2, :] = True  # half of the first row of 4 x 4 blocks
    assert degrade.coarsen_mask(mask, 4, "average")[0].all()
    assert not degrade.coarsen_mask(mask, 4, "average")[1].any()


def test_sampling_at_factor_four_sees_a_line_on_row_two_but_not_on_row_three():
    on_two = np.zeros((64, 64), bool)
    on_two[2, :] = True
    on_three = np.zeros((64, 64), bool)
    on_three[3, :] = True
    seen = degrade.coarsen_mask(on_two, 4, "sample")  # centre of output row 0 is row 2
    assert seen[0].all() and seen.sum() == seen.shape[1]
    assert not degrade.coarsen_mask(on_three, 4, "sample").any()


# ---------------------------------------------------------------- units, on a built tile


def test_lengths_and_areas_are_in_nanometres_and_only_tiles_that_do_not_overlap_count(
    monkeypatch,
):
    """One open crack, 300 x 8 pixels, in the first tile of 'initial' (22.28 nm per pixel).

    Tiles 1 (next column) and 32 (next row) overlap tile 0 and must be left out.
    """
    nm = cracks.SECTIONS["initial"].nm_per_px
    crack = np.zeros((3, 420, 420), bool)
    crack[2] = strip(300, 8, 0)
    built = [cracks.Tile("initial", n) for n in (0, 1, 32)]
    monkeypatch.setattr(cracks, "tiles", lambda section, labels="assisted": built)
    monkeypatch.setattr(cracks, "tile_mask", lambda tile, labels="assisted": crack)
    size = f"{2 * nm:g}"
    found = degrade.labels_against_themselves("initial", pixel_nm=(2 * nm,))
    assert found["tiles_used"] == 1
    sharp = found["full_sharpness"]["open"]
    assert sharp["count"] == 1
    assert sharp["length_nm"] == pytest.approx(300 * nm, rel=0.07)
    assert sharp["area_nm2"] == 300 * 8 * nm**2
    assert found["full_sharpness"]["in_grain"]["count"] == 0
    for how in ("average", "sample"):
        entry = found["classes"]["open"][how][size]
        assert entry["factor"] == pytest.approx(2)
        assert entry["length_nm"] == pytest.approx(sharp["length_nm"], rel=0.10)
        assert entry["area_nm2"] == pytest.approx(sharp["area_nm2"], rel=0.10)
        # Area over length of the sharp crack, in coarse pixels: about 8 sharp pixels = 4 coarse
        # ones (a little more, because the skeleton stops short of the strip's ends).
        assert entry["width_px"] == pytest.approx(sharp["area_nm2"] / sharp["length_nm"] / (2 * nm))
        assert entry["width_px"] == pytest.approx(4.0, rel=0.10)
        assert found["classes"]["any"][how][size]["area_nm2"] == entry["area_nm2"]
        assert found["classes"]["in_grain"][how][size]["area_ratio"] is None


# ---------------------------------------------------------------- real tile


def one_tile_with_cracks(section: str = "initial") -> cracks.Tile:
    for tile in cracks.tiles(section):
        if tile.row % 2 == 0 and tile.col % 2 == 0 and cracks.tile_mask(tile).any():
            return tile
    raise AssertionError(f"no tile of {section} with cracks")


@needs_data
def test_on_a_real_tile_every_ratio_at_full_sharpness_is_exactly_one(monkeypatch):
    tile = one_tile_with_cracks()
    monkeypatch.setattr(cracks, "tiles", lambda section, labels="assisted": [tile])
    nm = cracks.SECTIONS["initial"].nm_per_px
    found = degrade.labels_against_themselves("initial", pixel_nm=(nm,))
    assert found["tiles_used"] == 1
    seen = 0
    for per_class in found["classes"].values():
        for per_how in per_class.values():
            entry = per_how[f"{nm:g}"]
            for key in ("count_ratio", "length_ratio", "area_ratio"):
                if entry[key] is not None:
                    assert entry[key] == 1.0
                    seen += 1
    assert seen >= 3  # the union of the classes has cracks, so at least its three ratios exist


@needs_data
def test_averaging_a_real_tile_to_45_nm_keeps_its_mean_grey_within_one_per_cent():
    tile = one_tile_with_cracks()
    image = cracks.tile_image(tile).astype(float)
    factor = 45 / cracks.SECTIONS["initial"].nm_per_px
    coarse = degrade.coarsen(image, factor)
    assert coarse.shape == (int(1024 // factor),) * 2
    assert coarse.mean() == pytest.approx(image.mean(), rel=0.01)
