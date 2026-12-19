"""Known answers for coarsening (blocks of known grey, strips of known size, one real tile) and for
the other ways an image falls short (a step edge, flat grey, two levels, a single step in a row).

Every expected value here can be worked out by hand; the comment says how where it is not obvious.
"""

from pathlib import Path

import numpy as np
import pytest
from scipy import ndimage, optimize
from test_measure import strip

from errorbudget import cracks, degrade
from errorbudget.appearance import Blur, Look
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


# ================================================================ other ways an image falls short
#
# Built images only: a step edge, flat grey, two levels, one step in a row, noise from a seed.
# Nothing here reads a real image, so nothing says a degraded image is what a worse microscope
# would give.

PAGE = Path(__file__).resolve().parents[1] / "docs" / "image-quality.md"
NM = 22.28  # nanometres per pixel of the initial section, only to turn nanometres into a factor


def textured(seed: int, shape=(48, 64), low: int = 0, high: int = 256) -> np.ndarray:
    return np.random.default_rng(seed).integers(low, high, shape).astype(np.uint8)


def flat(level: int, shape=(64, 64)) -> np.ndarray:
    return np.full(shape, level, np.uint8)


def one_step_in_a_row(length: int, at: int, before: int, after: int, rows: int = 3) -> np.ndarray:
    """Row 1 steps from `before` to `after` between columns at - 1 and at; other rows are flat."""
    image = np.full((rows, length), before, np.uint8)
    image[1, at:] = after
    return image


def delta(after: np.ndarray, before: np.ndarray) -> np.ndarray:
    return after.astype(float) - before.astype(float)


# ---------------------------------------------------------------- 1: zero returns the input


ALL_FIVE_AT_ZERO = [
    ("blur", lambda image: degrade.blur(image, 0)),
    ("noise", lambda image: degrade.noise(image, 0, 5)),
    ("low_contrast", lambda image: degrade.low_contrast(image, 0)),
    ("streaks", lambda image: degrade.streaks(image, 0)),
    ("stripes", lambda image: degrade.stripes(image, 0, 5)),
]


@pytest.mark.parametrize("name,function", ALL_FIVE_AT_ZERO, ids=[n for n, _ in ALL_FIVE_AT_ZERO])
def test_a_dial_of_zero_returns_the_input_bit_for_bit(name, function):
    for image in (textured(1, low=0, high=256), np.random.default_rng(2).random((40, 50)) * 255):
        out = function(image)
        assert out.dtype == image.dtype
        assert np.array_equal(out, image)
        assert not np.shares_memory(out, image)  # a copy: changing the result leaves the input


def test_a_dial_of_zero_reports_no_clipping_and_leaves_the_generator_alone():
    image = textured(3)
    for out, share in (
        degrade.blur(image, 0, count=True),
        degrade.noise(image, 0, 5, count=True),
        degrade.low_contrast(image, 0, count=True),
        degrade.streaks(image, 0, count=True),
        degrade.stripes(image, 0, 5, count=True),
    ):
        assert np.array_equal(out, image) and share == 0.0
    rng = np.random.default_rng(7)
    degrade.noise(image, 0, rng)
    assert rng.random() == np.random.default_rng(7).random()


@pytest.mark.parametrize(
    "call",
    [
        lambda image: degrade.blur(image, -0.1),
        lambda image: degrade.noise(image, -1, 0),
        lambda image: degrade.low_contrast(image, -0.1),
        lambda image: degrade.low_contrast(image, 1.1),
        lambda image: degrade.streaks(image, -1),
        lambda image: degrade.stripes(image, -1, 0),
        lambda image: degrade.blur(image[None], 1),  # three axes
        lambda image: degrade.streaks(image[0], 1),  # one axis
    ],
)
def test_a_dial_outside_its_range_or_an_image_that_is_not_flat_is_refused(call):
    with pytest.raises(ValueError):
        call(textured(4))


# ---------------------------------------------------------------- 2: blur


def fitted_width(profile: np.ndarray) -> float:
    """Width of the Gaussian that best fits the slope of an edge profile (its line spread).

    The slope of a blurred step is the blur's own shape, one value per pixel step. Fitting an
    error function to the step itself reads 4% low at a blur of 1 pixel and 20% low at 0.5, only
    because the step is sampled on a grid; the slope has no such error.
    """
    slope = np.diff(profile.astype(float))
    x = np.arange(len(slope), dtype=float)

    def bell(x, height, centre, width):
        return height * np.exp(-((x - centre) ** 2) / (2 * width**2))

    start = [slope.max(), float(slope.argmax()), 1.0]
    best, _ = optimize.curve_fit(bell, x, slope, p0=start)
    return abs(float(best[2]))


@pytest.mark.parametrize("sigma", [0.5, 1.0, 2.0, 4.0])
def test_a_sharp_edge_blurred_by_s_has_a_fitted_width_of_s_within_three_per_cent(sigma):
    edge = np.zeros((16, 128), np.uint8)
    edge[:, 64:] = 255  # the step lies between columns 63 and 64
    assert np.count_nonzero(np.diff(edge[8].astype(int))) == 1  # one sharp step to begin with
    out = degrade.blur(edge, sigma)
    assert (out == out[0]).all()  # constant down the columns: only the edge is blurred
    assert fitted_width(out[8]) == pytest.approx(sigma, rel=0.03)


def test_the_weights_of_a_blur_have_the_spread_asked_but_a_little_less_at_half_a_pixel():
    # The slope of a blurred step is the blur's weights. At 0.5 pixel the Gaussian sampled at whole
    # pixels has weights 1 : exp(-2) : exp(-8) : ..., whose spread (root of the weighted mean of the
    # squared distance) is 0.4637 by hand; from 0.75 up it is the dial.
    weights = np.exp(-(np.arange(-5, 6) ** 2) / (2 * 0.5**2))
    by_hand = float(np.sqrt((weights * np.arange(-5, 6) ** 2).sum() / weights.sum()))
    assert by_hand == pytest.approx(0.4637, abs=1e-4)
    for sigma, expected in ((0.5, by_hand), (0.75, 0.75), (1.0, 1.0), (2.0, 2.0)):
        edge = np.zeros((4, 128), np.uint8)
        edge[:, 64:] = 255
        slope = np.diff(degrade.blur(edge, sigma)[2].astype(float))
        at = np.arange(len(slope)) - (slope * np.arange(len(slope))).sum() / slope.sum()
        assert np.sqrt((slope * at**2).sum() / slope.sum()) == pytest.approx(expected, rel=0.02)


def test_blurring_by_s1_then_s2_equals_blurring_by_the_root_of_the_sum_of_squares():
    image = textured(5, shape=(80, 80))
    first, second = 1.2, 1.6
    twice = degrade.blur(degrade.blur(image, first), second)
    once = degrade.blur(image, np.hypot(first, second))
    inside = (slice(16, -16), slice(16, -16))  # away from the borders
    assert np.abs(delta(twice, once)[inside]).max() <= 1


def test_blur_keeps_a_flat_image_and_uses_reflecting_borders():
    assert np.array_equal(degrade.blur(flat(90), 3), flat(90))
    # Reflecting borders: the same as padding by mirroring the image (edge pixel repeated), blurring
    # and cutting the padding off. A ramp makes the border matter.
    ramp = np.tile(np.arange(0, 256, 4, dtype=np.uint8), (8, 1))
    padded = np.pad(ramp.astype(float), ((0, 0), (20, 20)), mode="symmetric")
    inside = ndimage.gaussian_filter(padded, 2)[:, 20:-20]
    out = degrade.blur(ramp, 2)
    assert np.array_equal(out, np.floor(inside + 0.5).astype(np.uint8))
    assert out[0, 0] > 0  # the dark end is pulled up by its own mirror image


# ---------------------------------------------------------------- 3: noise


@pytest.mark.parametrize("sigma", [5, 10, 20])
def test_noise_on_flat_grey_has_the_asked_spread_and_no_shift(sigma):
    grey = flat(128, (256, 256))
    out = degrade.noise(grey, sigma, 11)
    assert float(out.astype(float).std()) == pytest.approx(sigma, rel=0.02)
    assert abs(float(out.astype(float).mean()) - 128) < 0.5


def test_noise_from_the_same_seed_is_the_same_image_and_from_another_seed_another():
    grey = flat(128, (64, 64))
    assert np.array_equal(degrade.noise(grey, 10, 1), degrade.noise(grey, 10, 1))
    assert not np.array_equal(degrade.noise(grey, 10, 1), degrade.noise(grey, 10, 2))
    # A generator passed in is the same as the seed that makes it, and moves on when used.
    assert np.array_equal(
        degrade.noise(grey, 10, np.random.default_rng(1)), degrade.noise(grey, 10, 1)
    )
    rng = np.random.default_rng(1)
    first, second = degrade.noise(grey, 10, rng), degrade.noise(grey, 10, rng)
    assert not np.array_equal(first, second)


def test_noise_is_independent_from_pixel_to_pixel():
    out = degrade.noise(flat(128, (256, 256)), 20, 3).astype(float) - 128
    for shift in ((0, 1), (1, 0)):
        a = out[: 256 - shift[0], : 256 - shift[1]]
        b = out[shift[0] :, shift[1] :]
        assert abs(float(np.corrcoef(a.ravel(), b.ravel())[0, 1])) < 0.02


# ---------------------------------------------------------------- 4: low contrast


@pytest.mark.parametrize("share", [0.25, 0.5, 0.75])
def test_low_contrast_by_c_scales_the_difference_of_two_levels_and_keeps_the_mean(share):
    a, b = 40, 200
    image = np.full((40, 40), a, np.uint8)
    image[:, :10] = b  # a quarter at b: the mean is 80, not the middle of the two levels
    out = degrade.low_contrast(image, share)
    levels = np.unique(out)
    assert len(levels) == 2
    assert float(levels[1] - levels[0]) == pytest.approx((1 - share) * (b - a), abs=1)
    assert abs(float(out.mean()) - float(image.mean())) < 0.5


def test_low_contrast_of_one_gives_the_mean_everywhere():
    image = textured(6)
    out = degrade.low_contrast(image, 1)
    assert (out == out.flat[0]).all()
    assert abs(float(out.flat[0]) - float(image.mean())) <= 0.5


def test_a_grey_level_exactly_halfway_between_two_is_rounded_away_from_zero():
    # Mean 3. Pulled halfway to it: 0 -> 1.5 and 6 -> 4.5. Round half away from zero: 2 and 5
    # (round half to even would give 2 and 4).
    out = degrade.low_contrast(np.array([[0, 6]], np.uint8), 0.5)
    assert out.tolist() == [[2, 5]]


# ---------------------------------------------------------------- 5: stripes


@pytest.mark.parametrize("strength", [5, 10, 20])
def test_stripes_change_whole_columns_by_one_value_with_the_asked_spread(strength):
    grey = flat(128, (64, 512))
    change = delta(degrade.stripes(grey, strength, 21), grey)
    assert (change == change[0]).all()  # every row changes alike: each column by one value
    assert float(change[0].std()) == pytest.approx(strength, rel=0.05)


def test_stripes_leave_everything_else_of_a_textured_image_as_it_was():
    image = textured(7, shape=(40, 200), low=60, high=190)  # no pixel reaches 0 or 255
    change = delta(degrade.stripes(image, 10, 5), image)
    assert (change == change[0]).all()
    assert np.ptp(change[0]) > 0  # the columns do differ from one another


def test_the_stripe_pattern_varies_smoothly_from_column_to_column_and_comes_from_the_seed():
    grey = flat(128, (8, 512))
    pattern = delta(degrade.stripes(grey, 20, 4), grey)[0]
    assert float(np.diff(pattern).std()) < 0.2 * 20  # white noise would give about 1.4 * 20
    assert np.array_equal(degrade.stripes(grey, 20, 4), degrade.stripes(grey, 20, 4))
    assert not np.array_equal(degrade.stripes(grey, 20, 4), degrade.stripes(grey, 20, 5))
    assert degrade.STRIPE_SMOOTHING == 16  # a width of 4 passes the smoothness test above too


@pytest.mark.parametrize("shape", [(5, 1), (5, 0)])
@pytest.mark.parametrize("strength", [0, 10])
def test_stripes_refuse_an_image_narrower_than_two_columns(shape, strength):
    # One column has no spread across columns, so the stripes would change nothing and say nothing.
    for call in (
        lambda: degrade.stripes(np.full(shape, 100, np.uint8), strength, 0),
        lambda: degrade.stripes(np.full(shape, 100, np.uint8), strength, 0, count=True),
    ):
        with pytest.raises(ValueError, match="two columns"):
            call()


def test_stripes_work_on_an_image_two_columns_wide():
    out = degrade.stripes(np.full((5, 2), 100, np.uint8), 10, 0)
    assert out.shape == (5, 2) and (out == out[0]).all() and out[0, 0] != out[0, 1]


# ---------------------------------------------------------------- 6: streaks


def test_after_a_step_the_trail_starts_at_the_strength_times_the_relative_height():
    # A full-range step (255 to 0 or back) leaves exactly the strength in the first pixel after
    # it. The sum is checked before it is cut off, since at 0 or 255 the result cannot show it.
    for before, after, sign in ((0, 255, 1), (255, 0, -1)):
        image = one_step_in_a_row(300, 50, before, after)
        trail = degrade._streaks_values(image, 40) - image
        assert trail[1, 50] == pytest.approx(sign * 40, abs=1e-9)
    # A step of 100 grey levels, with room to move both ways: 40 * 100 / 255 = 15.69 -> 16.
    image = one_step_in_a_row(300, 50, 50, 150)
    assert delta(degrade.streaks(image, 40), image)[1, 50] == 16
    # Down, 150 to 50: the trail is dark.
    image = one_step_in_a_row(300, 50, 150, 50)
    assert delta(degrade.streaks(image, 40), image)[1, 50] == -16


def test_the_trail_dies_away_as_the_exponential_of_the_distance_over_the_fixed_length():
    image = one_step_in_a_row(300, 20, 0, 255)
    trail = (degrade._streaks_values(image, 40) - image)[1]
    length = degrade.STREAK_LENGTH
    assert length == 32
    for distance in (0, 1, 10, 32, 64, 150):
        assert trail[20 + distance] == pytest.approx(40 * np.exp(-distance / length), abs=1e-9)
    assert trail[20 + 3 * length] < 0.05 * trail[20]  # exp(-3) = 0.0498
    # And as whole grey levels, a step of 100 at strength 100: the first pixel changes by 39
    # (39.2) and the one 116 pixels later (3 lengths and a bit more, 1.04) by 1: under 5%.
    mid = one_step_in_a_row(300, 20, 50, 150)
    seen = delta(degrade.streaks(mid, 100), mid)[1]
    assert seen[20] == 39
    assert 0 < seen[20 + 3 * length + 20] < 0.05 * seen[20]


def test_the_trails_of_every_earlier_step_in_the_row_are_added_and_sign_follows_the_step():
    up = one_step_in_a_row(400, 30, 50, 150)  # +100 at column 30
    both = up.copy()
    both[1, 130:] = 90  # then a step of -60 at column 130
    single = degrade._streaks_values(up, 40)[1] - up[1]
    twice = degrade._streaks_values(both, 40)[1] - both[1]
    down = np.zeros(400)
    down[130:] = -40 * 60 / 255 * np.exp(-np.arange(270) / degrade.STREAK_LENGTH)
    assert np.allclose(twice, single + down, atol=1e-9)
    assert twice[130] < single[130]  # the dark step cut into the bright one's trail
    assert (single[30:] > 0).all() and (down[130:] < 0).all()


def test_streaks_change_only_pixels_after_a_step_in_the_same_row():
    rng = np.random.default_rng(8)
    rows, length = 40, 300
    image = np.zeros((rows, length), np.uint8)
    first = rng.integers(20, 250, rows)  # the first step in each row; the row is flat before it
    for row in range(rows):
        base = int(rng.integers(60, 190))
        image[row] = base
        tail = rng.integers(60, 190, length - first[row])
        tail[0] = base + 1 + int(rng.integers(0, 3))  # make sure the step is there
        image[row, first[row] :] = tail
    flat_rows = [3, 17, 29]
    for row in flat_rows:
        image[row] = rng.integers(60, 190)  # a row with no step at all
    out = degrade.streaks(image, 40)
    change = delta(out, image)
    for row in range(rows):
        if row in flat_rows:
            assert not change[row].any()  # never in a row without a step
        else:
            assert not change[row, : first[row]].any()  # never before the first step
    assert change[[r for r in range(rows) if r not in flat_rows]].any()
    # A step in one row changes no other row.
    single = one_step_in_a_row(120, 40, 60, 160, rows=5)
    moved = delta(degrade.streaks(single, 40), single)
    assert not moved[[0, 2, 3, 4]].any()
    assert not moved[1, :40].any() and moved[1, 40:].any()


# ---------------------------------------------------------------- 7: clipping is counted


def test_on_mid_grey_nothing_is_clipped_by_any_condition():
    grey = flat(128, (96, 96))
    for condition in degrade.conditions():
        image, shares = degrade.apply(grey, condition, 1, NM, count=True)
        assert all(share == 0.0 for share in shares), condition.name
    for _, share in (
        degrade.blur(grey, 2, count=True),
        degrade.noise(grey, 20, 1, count=True),
        degrade.low_contrast(grey, 0.75, count=True),
        degrade.streaks(grey, 40, count=True),
        degrade.stripes(grey, 20, 1, count=True),
    ):
        assert share == 0.0


class Fixed(np.random.Generator):
    """A generator whose normal draw is a given array, so that a count can be done by hand."""

    def __init__(self, values):
        super().__init__(np.random.PCG64())
        self.values = np.asarray(values, float)

    def normal(self, loc=0.0, scale=1.0, size=None):
        assert size == self.values.shape
        return self.values


def test_noise_reports_the_share_cut_off_and_it_equals_a_hand_count():
    # Rows 0 and 1 are black (0), rows 2 and 3 are grey 128. The draw, by hand:
    #   row 0: -3.0 and -0.5 are cut off (-0.5 rounds to -1); -0.4 gives 0 and 2.0 gives 2: not
    #   row 1: -9.0 is cut off; 0.5 gives 1, 0.0 gives 0 and -0.2 gives 0: not
    #   row 2: 128 - 200 and 128 + 200 are cut off; 128.5 gives 129 and 127.5 gives 128 (half
    #          away from zero): not
    #   row 3: 128 - 128.5 = -0.5 gives -1: cut off; 128 - 127.5 = 0.5 gives 1: not
    # Cut off: (0,0) (0,1) (1,2) (2,0) (2,1) (3,3) = 6 of 16.
    image = np.zeros((4, 4), np.uint8)
    image[2:] = 128
    draw = [
        [-3.0, -0.5, -0.4, 2.0],
        [0.5, 0.0, -9.0, -0.2],
        [-200.0, 200.0, 0.5, -0.5],
        [0.0, 1.0, -127.5, -128.5],
    ]
    out, share = degrade.noise(image, 10, Fixed(draw), count=True)
    assert share == 6 / 16
    assert out.tolist() == [[0, 0, 0, 2], [1, 0, 0, 0], [0, 255, 129, 128], [128, 129, 1, 0]]


def test_noise_on_an_image_with_a_black_region_cuts_off_about_half_of_that_region():
    image = np.zeros((128, 128), np.uint8)
    image[:, 64:] = 128  # the left half is black
    out, share = degrade.noise(image, 10, 5, count=True)
    drawn = np.random.default_rng(5).normal(0.0, 10, image.shape)
    # By hand: a black pixel is cut off when its draw rounds to -1 or below, that is, when it is
    # at most -0.5; a grey one needs a draw beyond 6 spreads, which does not happen here.
    expected = float((drawn[:, :64] <= -0.5).sum()) / image.size
    assert share == expected
    assert 0.4 < share / 0.5 < 0.56  # about half of the black half (P(draw <= -0.5) = 0.48)
    assert out[:, :64].min() == 0


def test_streaks_report_the_share_cut_off_and_it_equals_a_hand_count():
    # Row 0: bright (255) for columns 0 to 4, black from column 5. The trail is -40 * exp(-d / 32)
    # at distance d after the step, and every pixel after it is already 0, so a pixel is cut off
    # when its trail rounds to -1 or below: 40 * exp(-d / 32) >= 0.5, d <= 32 * ln(80) = 140.2.
    # That is d = 0 to 140, 141 pixels. Row 1 is flat and untouched.
    image = np.zeros((2, 200), np.uint8)
    image[0, :5] = 255
    image[1] = 90
    out, share = degrade.streaks(image, 40, count=True)
    assert share == 141 / 400
    assert np.array_equal(out[0], image[0])  # the first five are untouched, the rest cut to 0
    assert np.array_equal(out[1], image[1])


def test_low_contrast_and_blur_never_clip_and_stripes_clip_only_what_they_push_out():
    image = textured(9, low=0, high=256)
    assert degrade.low_contrast(image, 0.5, count=True)[1] == 0
    assert degrade.blur(image, 2, count=True)[1] == 0
    # Stripes of 100 grey levels on mid-grey push some columns out at both ends; the share is the
    # share of columns whose pattern takes 128 beyond what rounds into 0 to 255.
    grey = flat(128, (8, 400))
    out, share = degrade.stripes(grey, 100, 3, count=True)
    pattern = degrade._stripe_pattern(400, 100, np.random.default_rng(3))
    assert pattern.std() == pytest.approx(100) and abs(pattern.mean()) < 1e-9
    beyond = (128 + pattern <= -0.5) | (128 + pattern >= 255.5)
    assert 0 < beyond.sum() < 400
    assert share == beyond.sum() / 400
    assert out.min() == 0 and out.max() == 255


# ---------------------------------------------------------------- 8: the list of conditions

SINGLES = [
    ("blur-0.5", [("blur", 0.5)]),
    ("blur-1", [("blur", 1)]),
    ("blur-2", [("blur", 2)]),
    ("noise-5", [("noise", 5)]),
    ("noise-10", [("noise", 10)]),
    ("noise-20", [("noise", 20)]),
    ("low-contrast-0.25", [("low_contrast", 0.25)]),
    ("low-contrast-0.5", [("low_contrast", 0.5)]),
    ("low-contrast-0.75", [("low_contrast", 0.75)]),
    ("streaks-10", [("streaks", 10)]),
    ("streaks-20", [("streaks", 20)]),
    ("streaks-40", [("streaks", 40)]),
    ("stripes-5", [("stripes", 5)]),
    ("stripes-10", [("stripes", 10)]),
    ("stripes-20", [("stripes", 20)]),
]
PAIRS = [
    ("coarsen-45+noise-10", [("coarsen", 45), ("noise", 10)]),
    ("coarsen-45+blur-1", [("coarsen", 45), ("blur", 1)]),
    ("streaks-20+noise-10", [("streaks", 20), ("noise", 10)]),
]


def listed(found) -> list:
    return [(c.name, [(s.function, s.strength) for s in c.steps]) for c in found]


def test_conditions_are_the_same_list_every_time_and_it_is_the_list_fixed_in_advance():
    assert degrade.conditions() == degrade.conditions()
    assert listed(degrade.conditions()) == SINGLES + PAIRS


def test_every_name_is_unique_and_names_what_is_applied_in_order():
    names = [c.name for c in degrade.conditions()]
    assert len(names) == len(set(names)) == 18
    for condition in degrade.conditions():
        spelled = "+".join(
            f"{s.function.replace('_', '-')}-{s.strength:g}" for s in condition.steps
        )
        assert condition.name == spelled


@pytest.mark.parametrize("condition", degrade.conditions(), ids=lambda c: c.name)
def test_every_condition_can_be_applied_to_a_built_image_and_is_seeded(condition):
    image = textured(10, shape=(96, 96), low=30, high=220)
    out = degrade.apply(image, condition, 3, NM)
    assert out.dtype == np.uint8
    steps = [s.function for s in condition.steps]
    if "coarsen" in steps:
        assert out.shape == (int(96 // (45 / NM)),) * 2  # 47: the coarsened grid
    else:
        assert out.shape == image.shape
    assert np.array_equal(out, degrade.apply(image, condition, 3, NM))
    assert not np.array_equal(out, image) or condition.name.startswith("blur")
    if set(steps) & {"noise", "stripes"}:
        assert not np.array_equal(out, degrade.apply(image, condition, 4, NM))
    out2, shares = degrade.apply(image, condition, 3, NM, count=True)
    assert np.array_equal(out2, out)
    assert len(shares) == len(condition.steps) and all(0 <= s <= 1 for s in shares)


def test_a_pair_with_coarsening_coarsens_first_and_works_on_the_coarsened_grid():
    image = textured(11, shape=(96, 96), low=30, high=220)
    pair = next(c for c in degrade.conditions() if c.name == "coarsen-45+noise-10")
    seeds = np.random.SeedSequence(5).spawn(2)
    by_hand = degrade.noise(degrade.coarsen(image, 45 / NM), 10, np.random.default_rng(seeds[1]))
    assert np.array_equal(degrade.apply(image, pair, 5, NM), by_hand)
    blurred = next(c for c in degrade.conditions() if c.name == "coarsen-45+blur-1")
    assert np.array_equal(
        degrade.apply(image, blurred, 5, NM), degrade.blur(degrade.coarsen(image, 45 / NM), 1)
    )


def test_a_condition_that_coarsens_needs_the_pixel_size():
    pair = next(c for c in degrade.conditions() if c.name == "coarsen-45+noise-10")
    with pytest.raises(ValueError):
        degrade.apply(textured(12), pair, 1)


def test_blur_in_multiples_of_a_sections_fitted_blur():
    look = Look(Blur(narrow=1.25, wide=4.0, tail=0.2), black=-0.1)
    assert degrade.fitted_multiple(1, look) == pytest.approx(0.8)
    assert degrade.fitted_multiple(0.5, look) == pytest.approx(0.4)
    assert degrade.fitted_multiple(2, look) == pytest.approx(1.6)


def test_the_page_names_every_condition_and_says_simulated_in_its_first_line():
    page = PAGE.read_text(encoding="utf-8")
    start = page.index("## Other ways an image falls short")
    end = page.index("## Result of Prediction 2")
    assert start < end
    section = page[start:end]
    first_line = section.split("\n\n", 2)[1].splitlines()[0]  # the first line under the heading
    assert "simulated" in first_line.lower()
    for condition in degrade.conditions():
        assert f"`{condition.name}`" in section
    assert page.count("each written by one run at commit `92699d9`") == 1
    assert "each run once at commit" not in page


def test_the_page_gives_the_trail_of_a_steady_slope_at_the_kth_pixel_not_only_far_along():
    page = PAGE.read_text(encoding="utf-8")
    new = (
        "On a steady slope of g grey levels per pixel this comes to 32.5 × (1 − exp(−k/32)) "
        "times the strength times g / 255 at the k-th pixel, about 32.5 × from 100 pixels on."
    )
    assert page.count(new) == 1
    assert "this comes to about 32.5 times the strength" not in page
