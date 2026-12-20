"""Known answers for accepting or returning an incoming image.

Every image here is built by `built_accept.image` (bright discs of known grey levels, a known blur
and a known noise) and put through the dials of `degrade.py`; no real image, label or model is read,
and no file is written outside pytest's temporary folder. Each property must recover the dial that
makes it worse within the tolerance fixed in the issue before any real image was measured: blur 10%,
noise 10%, contrast 0.03 of its share, stripes 15%. Streaks are not measured by the check
(`STREAKS_MEASURED` is False): the streak function stays in the module, unused, and the tests that
read it say on which built images they do.
"""

import functools
import json
import math

import built_accept as built
import numpy as np
import pytest
import tifffile

from errorbudget import accept, cli, coarse_reading, cracks, degrade, paths

SIZE = 512
NM = 22.28
# noise must be able to be added without anything reaching 0 or 255
MIDDLE = {"solid": 150, "pore": 105}


@functools.cache
def base() -> np.ndarray:
    return built.image(SIZE)


@functools.cache
def middle() -> np.ndarray:
    return built.image(SIZE, **MIDDLE)


@functools.cache
def clean() -> np.ndarray:
    """The same image with no noise of its own, so that a dial that blurs it cannot blur noise."""
    return built.image(SIZE, noise=0)


def sharp(image) -> float:
    return accept.sharpness(image)["value"]


def grain(image) -> float:
    return accept.noise(image)["value"]


def hold(image) -> float:
    return accept.contrast(image, 1.0)["value"]


def spread(image) -> float:
    return accept.stripes(image, built.BLUR)["value"]


def trail(image) -> float:
    return accept.streaks(image, built.BLUR)["value"]


# ---------------------------------------------------------------- 1. each dial is recovered


@pytest.mark.parametrize("s", degrade.STRENGTHS["blur"])
def test_blur_by_s_gives_the_root_of_the_blur_squared_plus_s_squared_within_10_percent(s):
    expected = math.hypot(built.BLUR, s)
    assert sharp(degrade.blur(base(), s)) == pytest.approx(expected, rel=0.10)


@pytest.mark.parametrize("s", degrade.STRENGTHS["noise"])
def test_noise_by_sigma_gives_the_root_of_the_noise_squared_plus_sigma_squared_within_10_percent(
    s,
):
    image = degrade.noise(middle(), s, 3)
    assert image.min() > 0 and image.max() < 255  # nothing cut off at 0 or 255
    expected = math.hypot(built.own_noise(), s)
    assert grain(image) == pytest.approx(expected, rel=0.10)


def test_noise_is_read_only_where_no_pixel_is_at_0_or_255():
    # a black region, as the published images have (28% to 30% at 0): half of the noise added to
    # it is cut off, so it is not the noise of the image and must not be read
    image = middle().copy()
    image[100 : 100 + 270, 100 : 100 + 270] = 0
    image = degrade.noise(image, 10, 3)
    assert (image == 0).mean() > 0.10  # the dial cuts half of the black region off at 0
    found = accept.noise(image)
    expected = math.hypot(built.own_noise(), 10)
    assert found["value"] == pytest.approx(expected, rel=0.10)
    assert found["pixels"] > 0.01 * image.size


@pytest.mark.parametrize("c", degrade.STRENGTHS["low_contrast"])
def test_low_contrast_by_c_leaves_1_minus_c_of_the_contrast_within_0_03(c):
    before = hold(base())
    after = hold(degrade.low_contrast(base(), c))
    assert after / before == pytest.approx(1 - c, abs=0.03)


@pytest.mark.parametrize("a", degrade.STRENGTHS["stripes"])
def test_stripes_by_a_are_read_as_a_within_15_percent(a):
    assert spread(degrade.stripes(base(), a, 3)) == pytest.approx(a, rel=0.15)


@pytest.mark.parametrize("a", degrade.STRENGTHS["streaks"])
def test_the_unused_streak_function_reads_a_within_25_percent_on_these_built_images(a):
    assert trail(degrade.streaks(base(), a)) == pytest.approx(a, rel=0.25)


def test_every_measure_with_no_dial_applied_equals_its_known_value_within_the_same_tolerance():
    image = base()
    assert sharp(image) == pytest.approx(built.BLUR, rel=0.10)
    assert grain(image) == pytest.approx(built.own_noise(), rel=0.10)
    assert hold(image) / (built.SOLID - built.PORE) == pytest.approx(1.0, abs=0.03)
    assert spread(image) < 1.0  # no stripes
    assert trail(image) < 2.0  # no streaks, by the unused streak function on this image
    levels = accept.grey_levels(image)
    counted = np.bincount(image.ravel(), minlength=256)
    assert levels["levels_used"] == int((counted > image.size * 1e-5).sum())
    assert levels["share_at_0"] == 0.0 and levels["share_at_255"] == 0.0


def test_every_property_is_read_when_the_last_rows_hold_only_short_runs():
    # runs of 4 pixels, too short to read, at the end of the image: the last runs are left out
    image = base().copy()
    image[-8:] = np.tile(np.repeat(np.array([40, 200], np.uint8), 4), SIZE // 8)[None, :]
    measured = accept.measure(image, NM)
    for prop in ("sharpness_px", "noise_grey", "stripes_grey"):
        assert measured[prop]["value"] is not None, measured[prop]
    assert accept.streaks(image, built.BLUR)["value"] < 2.0  # the unused function, on this image


# ------------------------------------------------ 1b. images with many pixels at exactly 0


@functools.cache
def with_zeros(size: int, seed: int) -> np.ndarray:
    """The built image with its pore below 0 before the noise, so that about 29% of its pixels sit
    at exactly 0 as in the published images."""
    return built.image(size, seed=seed, pore=-4, discs=int(size * size / 2500))


ZEROS = [(512, 1), (512, 2), (512, 3), (512, 4), (1024, 1), (1024, 2)]


@pytest.mark.parametrize(("size", "seed"), ZEROS, ids=[f"{n}px-seed{s}" for n, s in ZEROS])
def test_stripes_and_the_unused_streak_function_recover_their_dials_where_about_29_percent_are_0(
    size, seed
):
    image = with_zeros(size, seed)
    assert 0.25 < (image == 0).mean() < 0.35
    for a in degrade.STRENGTHS["stripes"]:
        assert spread(degrade.stripes(image, a, seed)) == pytest.approx(a, rel=0.15)
    for a in degrade.STRENGTHS["streaks"]:
        assert trail(degrade.streaks(image, a)) == pytest.approx(a, rel=0.25)
    assert spread(image) < 1.0
    assert trail(image) < 2.0


# ------------------------------------------------ 1c. blurrier, denser images


def dense(size: int, seed: int, blur: float) -> np.ndarray:
    """Discs of radius 8 to 25 pixels, `size * size / 1000` of them, with an own blur of `blur`."""
    return built.image(size, seed=seed, blur=blur, radius=(8, 25), discs=int(size * size / 1000))


DENSE = [(n, b, s) for n in (512, 384) for b in (1.3, 2.0) for s in (1, 2, 3)]


@pytest.mark.parametrize(
    ("size", "blur", "seed"), DENSE, ids=[f"{n}px-blur{b}-seed{s}" for n, b, s in DENSE]
)
def test_the_unused_streak_function_reads_under_2_and_recovers_its_dial_on_these_blurrier_images(
    size, blur, seed
):
    image = dense(size, seed, blur)
    assert accept.streaks(image, blur)["value"] < 2.0
    for a in degrade.STRENGTHS["streaks"]:
        assert accept.streaks(degrade.streaks(image, a), blur)["value"] == pytest.approx(
            a, rel=0.25
        )


@pytest.mark.parametrize("seed", [24, 26, 27])
def test_the_unused_streak_function_reads_under_2_on_these_denser_brighter_images(
    seed,
):
    # grey 200 on 45, noise 5, blur 1.3, 260 discs of radius 8 to 25 on 512 pixels: three of the
    # ten seeds from 21 to 30 read 2.03, 2.14 and 2.21 grey levels with no streak added
    image = built.image(
        512, seed=seed, blur=1.3, noise=5, solid=200, pore=45, radius=(8, 25), discs=260
    )
    assert accept.streaks(image, 1.3)["value"] < 2.0
    for a in degrade.STRENGTHS["streaks"]:
        assert accept.streaks(degrade.streaks(image, a), 1.3)["value"] == pytest.approx(a, rel=0.25)


# ------------------------------------------------ 2. each property moves only with its own dial

# (what is said, the image, the dial applied to it, the property read, whether the move is counted
# as a share of the reading or in its own units, how far it may move)
CROSS = [
    ("noise 20 on sharpness", base, lambda x: degrade.noise(x, 20, 3), sharp, "rel", 0.10),
    ("noise 20 on stripes", base, lambda x: degrade.noise(x, 20, 3), spread, "abs", 1.0),
    ("noise 20 on contrast", base, lambda x: degrade.noise(x, 20, 3), hold, "rel", 0.03),
    ("blur 2 on noise", clean, lambda x: degrade.blur(x, 2), grain, "abs", 0.1),
    ("blur 2 on stripes", base, lambda x: degrade.blur(x, 2), spread, "abs", 1.0),
    ("blur 2 on contrast", base, lambda x: degrade.blur(x, 2), hold, "rel", 0.03),
    ("stripes 20 on noise", base, lambda x: degrade.stripes(x, 20, 3), grain, "rel", 0.10),
    ("streaks 40 on sharpness", base, lambda x: degrade.streaks(x, 40), sharp, "rel", 0.10),
    ("contrast 0.5 on sharpness", base, lambda x: degrade.low_contrast(x, 0.5), sharp, "rel", 0.10),
    ("contrast 0.5 on stripes", base, lambda x: degrade.low_contrast(x, 0.5), spread, "abs", 1.0),
]


@functools.cache
def unmoved(read, start) -> float:
    """What a property reads on the image before any dial is applied."""
    return read(start())


@pytest.mark.parametrize(
    ("say", "start", "dial", "read", "how", "limit"), CROSS, ids=[c[0] for c in CROSS]
)
def test_a_property_does_not_move_with_another_property_s_dial(say, start, dial, read, how, limit):
    before, after = unmoved(read, start), read(dial(start()))
    moved = abs(after - before) / (before if how == "rel" else 1.0)
    assert moved < limit, f"{say}: {before:g} became {after:g}"


# ---------------------------------------------------------------- 3. the pixel size


def write_tiff(path, **tags):
    tifffile.imwrite(path, built.image(64), photometric="minisblack", **tags)
    return path


def test_a_tiff_with_resolution_tags_gives_the_pixel_size_in_nanometres(tmp_path):
    per_cm = (448833, 448833)  # 1e7 nm per cm over 448,833 pixels per cm = 22.28 nm
    path = write_tiff(tmp_path / "cm.tif", resolution=per_cm, resolutionunit="CENTIMETER")
    assert accept.pixel_size(path) == pytest.approx(22.28, abs=0.01)
    per_inch = (1140000, 1140000)  # 25.4e6 nm over 1,140,000 pixels = 22.28 nm
    path = write_tiff(tmp_path / "inch.tif", resolution=per_inch, resolutionunit="INCH")
    assert accept.pixel_size(path) == pytest.approx(22.28, abs=0.01)


def test_an_imagej_file_gives_the_pixel_size_in_the_unit_its_description_holds(tmp_path):
    path = write_tiff(
        tmp_path / "ij.tif",
        imagej=True,
        resolution=(1 / 0.02228, 1 / 0.02228),
        metadata={"unit": "um"},
    )
    assert accept.pixel_size(path) == pytest.approx(22.28, abs=0.01)


def test_a_file_without_a_size_gives_none(tmp_path):
    assert accept.pixel_size(write_tiff(tmp_path / "none.tif")) is None
    plain = tmp_path / "plain.png"
    from PIL import Image

    Image.fromarray(built.image(64)).save(plain)
    assert accept.pixel_size(plain) is None


def test_a_given_size_wins_over_the_tags(tmp_path):
    path = write_tiff(tmp_path / "cm.tif", resolution=(448833, 448833), resolutionunit="CENTIMETER")
    assert accept.pixel_size(path, 30.0) == 30.0
    assert accept.pixel_size(tmp_path / "no-such-file.tif", 30.0) == 30.0
    with pytest.raises(ValueError, match="more than 0"):
        accept.pixel_size(path, 0.0)


def test_unequal_sizes_along_the_two_axes_are_refused_and_both_are_named(tmp_path):
    path = write_tiff(
        tmp_path / "unequal.tif", resolution=(448833, 224416), resolutionunit="CENTIMETER"
    )
    with pytest.raises(ValueError, match=r"unequal pixel sizes: 22\.28.* nm along x and 44\.56.*y"):
        accept.pixel_size(path)
    assert accept.pixel_size(path, 22.28) == 22.28  # a given size is the way out


# ---------------------------------------------------------------- 4 and 5. the verdict


@functools.cache
def published() -> dict:
    """The measurements of the base image, as a baseline holds them for both published sections."""
    measured = accept.measure(base(), NM)
    properties = {
        prop: {"median": v["value"], "mean": v["value"], "measured_tiles": 1}
        for prop, v in measured.items()
        if prop != "versions" and v["value"] is not None
    }
    properties["share_at_255"]["mean"] = 0.001  # as a published section might hold
    section = {"nm_per_px": NM, "tiles": 1, "properties": properties}
    return {"sections": {"initial": section, "cycled": section, "stored": section}}


def at(strength: float, status: str = "at") -> dict:
    return {"asked": {"status": status, "index": 0, "strength": strength}}


KINDS = {
    "pixel size": at(90.0),
    "blur": at(1.0),
    "noise": at(10.0),
    "low_contrast": at(0.5),
    "streaks": at(20.0),
    "stripes": at(10.0),
}
DATA_CHECKS = {
    "grey_levels": {
        "initial": {"levels_used": 20, "highest_used": 200, "share_at_0": 0.3},
        "cycled": {"levels_used": 30, "highest_used": 200, "share_at_0": 0.2},
        "stored": {"levels_used": 200, "highest_used": 250, "share_at_0": 0.0},
    }
}


def limits():
    return accept.property_limits(KINDS, published(), DATA_CHECKS)


def judged(image, nm=NM, given=None) -> dict:
    return accept.verdict(accept.measure(image, given or nm), limits())


def only(found: dict, prop: str) -> None:
    assert found["verdict"] == "returned"
    assert len(found["reasons"]) == 1, found["reasons"]
    assert accept.NAMES[prop].capitalize() in found["reasons"][0]
    assert prop not in found["within"]


def test_an_image_within_every_limit_is_accepted_with_no_reason():
    found = judged(base())
    assert found == {**found, "verdict": "accepted", "reasons": []}
    assert {"pixel_size_nm", "sharpness_px", "noise_grey", "contrast_grey", "stripes_grey"} <= set(
        found["within"]
    )
    assert "streaks_grey" not in found["within"] and "grey_levels_used" in found["within"]
    mild = degrade.noise(degrade.blur(base(), 0.5), 5, 3)
    assert judged(mild)["verdict"] == "accepted"


def test_blurred_past_the_limit_is_returned_with_exactly_that_reason():
    only(judged(degrade.blur(base(), 1.5)), "sharpness_px")


def test_noisy_past_the_limit_is_returned_with_exactly_that_reason():
    only(judged(degrade.noise(base(), 20, 3)), "noise_grey")


def test_contrast_lowered_past_the_limit_is_returned_with_exactly_that_reason():
    only(judged(degrade.low_contrast(base(), 0.75)), "contrast_grey")


def test_striped_past_the_limit_is_returned_with_exactly_that_reason():
    only(judged(degrade.stripes(base(), 20, 3)), "stripes_grey")


def test_with_streaks_left_out_an_image_with_streaks_of_60_is_judged_by_its_other_properties():
    assert accept.STREAKS_MEASURED is False
    image = degrade.streaks(base(), 60)
    measured = accept.measure(image, NM)
    assert measured["streaks_grey"] == {"value": None, "reason": "not measured"}
    assert "streaks" not in measured["versions"]
    # the limits file's streak entry (20 grey levels, in KINDS) is never among the limits checked
    assert "streaks_grey" not in limits()
    found = accept.verdict(measured, limits())
    assert not any(r.startswith("Streaks") for r in found["reasons"])
    assert "streaks_grey" not in found["within"]
    assert {"property": "streaks_grey", "why": "not measured"} in found["not_checked"]
    # judged as the other properties decide: without the streak entry nothing changes
    kinds = {k: v for k, v in KINDS.items() if k != "streaks"}
    assert found == accept.verdict(
        measured, accept.property_limits(kinds, published(), DATA_CHECKS)
    )
    # not even a limit put in by hand gives a streak reason
    by_hand = {
        **limits(),
        "streaks_grey": {
            "limit": 20.0, "direction": "most", "kind": "streaks", "unit": "grey levels",
            "dial": 20.0, "rule": "by hand",
        },
    }  # fmt: skip
    assert accept.verdict(measured, by_hand) == found


def test_flipping_streaks_measured_is_the_only_way_a_streak_reason_appears(monkeypatch):
    image = degrade.streaks(base(), 60)
    assert not any(r.startswith("Streaks") for r in judged(image)["reasons"])
    monkeypatch.setattr(accept, "STREAKS_MEASURED", True)
    assert accept.property_limits(KINDS, published(), DATA_CHECKS)["streaks_grey"]["limit"] == 20.0
    found = judged(image)
    assert any(r.startswith("Streaks is ") for r in found["reasons"]), found["reasons"]


def test_no_pixel_size_given_is_a_reason_to_return_and_the_only_one():
    found = accept.verdict(accept.measure(base(), None), limits())
    assert found["verdict"] == "returned"
    assert len(found["reasons"]) == 1 and found["reasons"][0].startswith("Pixel size not given")


def test_a_reason_names_the_property_the_value_the_limit_and_the_kind_of_fault():
    reason = judged(degrade.noise(base(), 20, 3))["reasons"][0]
    value = accept.noise(degrade.noise(base(), 20, 3))["value"]
    assert reason.startswith("Noise is ")
    assert f"{value:.3g} grey levels" in reason
    assert f"limit of {limits()['noise_grey']['limit']:.3g} grey levels" in reason
    assert "a limit on noise" in reason


def test_an_image_that_breaks_two_limits_is_returned_with_both_reasons_and_no_other():
    image = degrade.noise(degrade.blur(base(), 2), 20, 3)
    found = judged(image)
    assert found["verdict"] == "returned"
    assert len(found["reasons"]) == 2, found["reasons"]
    assert found["reasons"][0].startswith("Sharpness") and found["reasons"][1].startswith("Noise")


# ------------------------------------------------ 6. what cannot be given, and what is missing


def test_a_property_the_image_cannot_give_is_a_return_not_a_pass():
    flat = np.full((128, 128), 100, np.uint8)
    found = accept.verdict(accept.measure(flat, NM), limits())
    assert found["verdict"] == "returned"
    assert "sharpness_px" not in found["within"] and "contrast_grey" not in found["within"]
    assert any(r.startswith("Sharpness") and "could not be measured" in r for r in found["reasons"])
    assert any(r.startswith("Contrast") and "could not be measured" in r for r in found["reasons"])
    assert any("no edge between solid and pore" in r for r in found["reasons"])


def test_a_limits_file_missing_an_entry_gives_not_checked_never_a_pass():
    kinds = {k: v for k, v in KINDS.items() if k != "noise"}
    found = accept.verdict(
        accept.measure(degrade.noise(base(), 20, 3), NM),
        accept.property_limits(kinds, published(), DATA_CHECKS),
    )
    assert "noise_grey" not in found["within"]
    assert {"property": "noise_grey", "why": "the limits file gives no limit for it"} in found[
        "not_checked"
    ]
    assert not any(r.startswith("Noise") for r in found["reasons"])


def test_with_no_limit_at_all_nothing_is_accepted():
    found = accept.verdict(accept.measure(base(), NM), {})
    assert found["verdict"] == "returned"
    assert found["reasons"] == [
        "No limit could be checked: the limits file gave none for this image."
    ]
    assert found["within"] == []
    assert len(found["not_checked"]) == len(accept.PROPERTIES)


def test_a_property_left_out_as_not_measured_is_listed_apart():
    measured = accept.measure(base(), NM)
    assert measured["streaks_grey"] == {"value": None, "reason": "not measured"}
    found = accept.verdict(measured, accept.property_limits(KINDS, published(), DATA_CHECKS))
    assert {"property": "streaks_grey", "why": "not measured"} in found["not_checked"]
    assert "streaks_grey" not in accept.property_limits(KINDS, published(), DATA_CHECKS)


def test_stripes_that_move_a_reading_are_said_to_when_that_reading_breaks_its_limit():
    kinds = {**KINDS, "blur": at(0.5), "stripes": at(20.0, "at_least")}
    made = accept.property_limits(kinds, published(), DATA_CHECKS)
    striped = accept.measure(degrade.stripes(base(), 20, 3), NM)
    assert striped["stripes_grey"]["value"] >= 10
    found = accept.verdict(striped, made)
    # the sharpness read goes from 1.02 to 1.15 with these stripes, past the limit of blur 0.5
    assert [r.startswith("Sharpness") for r in found["reasons"]] == [True]
    assert found["reasons"][0].endswith(
        " Stripes of this image also move this reading (by up to 13% at 20 grey levels of stripes)."
    )
    blurred = accept.verdict(accept.measure(degrade.blur(base(), 1.0), NM), made)
    assert blurred["reasons"] and not any("Stripes of this image" in r for r in blurred["reasons"])


# ------------------------------------------------ 11 and 12. the limits on what is measured


def fake(blur=1.0, noise=3.0, contrast=100.0, stripes=0.5, streaks=0.5, pixel=22.28, at255=0.0):
    def entry(v):
        return {"median": v, "mean": v}

    return {
        "nm_per_px": pixel,
        "tiles": 1,
        "properties": {
            "pixel_size_nm": entry(pixel),
            "sharpness_px": entry(blur),
            "noise_grey": entry(noise),
            "contrast_grey": entry(contrast),
            "stripes_grey": entry(stripes),
            "streaks_grey": entry(streaks),
            "share_at_255": {"median": at255, "mean": at255},
        },
    }


def test_a_dial_limit_becomes_a_limit_on_what_is_measured_by_measuring_the_published_images():
    found = {
        "sections": {
            "initial": fake(blur=1.5, noise=4.0, contrast=90.0, at255=0.002),
            "cycled": fake(blur=1.2, noise=3.0, contrast=100.0, at255=0.004),
            # the stored section is better in every way and must not move anything
            "stored": fake(blur=0.5, noise=1.0, contrast=200.0, at255=0.9),
        }
    }
    got = accept.property_limits(KINDS, found, None)
    # the least faulty of the initial and cycled sections: 1.2 pixels of blur, 3 grey levels of
    # noise, 100 of contrast
    assert got["sharpness_px"]["limit"] == pytest.approx(math.sqrt(1.2**2 + 1.0**2))
    assert got["noise_grey"]["limit"] == pytest.approx(math.sqrt(3.0**2 + 10.0**2))
    assert got["contrast_grey"]["limit"] == pytest.approx(100.0 * (1 - 0.5))
    assert got["stripes_grey"]["limit"] == 10.0  # the limit itself
    assert "streaks_grey" not in got  # streaks are not measured, so their entry is never a limit
    assert got["pixel_size_nm"]["limit"] == 90.0
    assert got["share_at_255"]["limit"] == 0.004  # the largest of the two sections' means
    assert (
        got["sharpness_px"]["direction"] == "most" and got["contrast_grey"]["direction"] == "least"
    )
    assert "grey_levels_used" not in got  # no data checks were given


def test_where_even_the_weakest_strength_failed_the_limit_is_the_published_value_itself():
    below = {k: at(5.0, "below") | {"asked": {"status": "below", "index": None, "strength": None}}
             for k in KINDS}  # fmt: skip
    found = {"sections": {"initial": fake(), "cycled": fake(blur=1.2, pixel=22.29)}}
    got = accept.property_limits(below, found, None)
    assert got["sharpness_px"]["limit"] == pytest.approx(1.0)  # root of (1.0 squared + 0)
    assert got["noise_grey"]["limit"] == pytest.approx(3.0)
    assert got["contrast_grey"]["limit"] == pytest.approx(100.0)
    assert got["stripes_grey"]["limit"] == 0.5
    assert got["pixel_size_nm"]["limit"] == 22.28  # no coarser than the finest published
    # and with no baseline, nothing is made up
    assert accept.property_limits(below, None, None) == {}


def test_a_kind_with_no_limit_gives_no_entry():
    kinds = {**KINDS, "blur": {"asked": {"status": "none", "index": None, "strength": None}}}
    got = accept.property_limits(kinds, published(), None)
    assert "sharpness_px" not in got and "noise_grey" in got
    assert accept.property_limits({}, published(), None).keys() == {"share_at_255"}


def test_grey_levels_and_the_share_at_0_return_an_image_only_if_worse_than_every_section():
    got = accept.property_limits({}, None, DATA_CHECKS)
    # the fewest levels and the most at 0 of the initial and cycled sections, never the stored
    assert (
        got["grey_levels_used"]["limit"] == 20 and got["grey_levels_used"]["direction"] == "least"
    )
    assert got["share_at_0"]["limit"] == 0.3 and got["share_at_0"]["direction"] == "most"
    worst = np.zeros((64, 64), np.uint8)  # two grey levels, half of the pixels at 0
    worst[:, 32:] = 200
    found = accept.verdict(accept.measure(worst, NM), got)
    assert any(r.startswith("Grey levels used") for r in found["reasons"])
    assert any(r.startswith("Share of pixels at 0") for r in found["reasons"])


# ---------------------------------------------------------------- 7. the commands


def lay(folder, record=True):
    """A limits file as the recorder writes it, with its baseline and data checks beside it."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "limits.json").write_text(
        json.dumps({"exit_code": 0, "result": {"kinds": KINDS}}), encoding="utf-8"
    )
    (folder / "accept-baseline.json").write_text(
        json.dumps({"exit_code": 0, "result": published()}), encoding="utf-8"
    )
    (folder / "data-checks.json").write_text(json.dumps(DATA_CHECKS), encoding="utf-8")
    return folder / "limits.json"


def tree(folder):
    return {
        p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()
    }


def test_accept_prints_the_verdict_and_exits_0_for_accepted_and_2_for_returned(
    monkeypatch, tmp_path, capsys
):
    results = tmp_path / "results"
    limits_file = lay(results)
    monkeypatch.setattr(paths, "RESULTS", results)
    monkeypatch.chdir(tmp_path)
    good, bad = tmp_path / "good.tif", tmp_path / "bad.tif"
    tifffile.imwrite(good, base())
    tifffile.imwrite(bad, degrade.noise(base(), 20, 3))
    assert cli.main(["accept", str(good), "--nm-per-px", "22.28"]) == 0
    shown = capsys.readouterr().out
    assert "Verdict: accepted" in shown and "noise" in shown and "limit at most" in shown
    assert cli.main(["accept", str(bad), "--nm-per-px", "22.28", "--limits", str(limits_file)]) == 2
    shown = capsys.readouterr().out
    assert "Verdict: returned" in shown and "  - Noise is " in shown
    assert cli.main(["accept", str(good)]) == 2  # no pixel size, and none in the file
    assert "Pixel size not given" in capsys.readouterr().out


def test_accept_with_the_limits_file_absent_checks_nothing_and_returns_with_the_list(
    monkeypatch, tmp_path, capsys
):
    monkeypatch.setattr(paths, "RESULTS", tmp_path / "results")
    image = tmp_path / "tile.tif"
    tifffile.imwrite(image, base())
    code = cli.main(
        ["accept", str(image), "--nm-per-px", "22.28", "--limits", str(tmp_path / "x.json")]
    )
    shown = capsys.readouterr().out
    assert code == 2 and "No limit could be checked" in shown
    for name in accept.NAMES.values():
        assert name in shown
    # every property but streaks (which print as not measured), and the contrast to noise
    assert shown.count("no limit (not checked)") == len(accept.PROPERTIES)
    assert "streaks: not measured (" in shown


def test_a_limits_file_without_its_baseline_judges_nothing_and_never_accepts(
    monkeypatch, tmp_path, capsys
):
    results = tmp_path / "results"
    limits_file = lay(results)
    (results / "accept-baseline.json").unlink()
    monkeypatch.setattr(paths, "RESULTS", results)
    image = tmp_path / "blurred.tif"
    tifffile.imwrite(image, degrade.blur(base(), 3.0))
    for argv in (
        ["accept", str(image), "--nm-per-px", "22.28"],
        ["accept", str(image), "--nm-per-px", "22.28", "--limits", str(limits_file)],
    ):
        assert cli.main(argv) == 1
        shown = capsys.readouterr()
        assert (
            "limits.json is here but accept-baseline.json is not: the limits cannot be turned into "
            "limits on what is measured; run accept-baseline first" in shown.err
        )
        assert "accepted" not in shown.out + shown.err and "Verdict" not in shown.out
    # a limits file that truly gives no dial limit has nothing to turn: those kinds are listed
    # apart as not checked, as before (the grey-level limits of the data checks still apply)
    none = {"asked": {"status": "none", "index": None, "strength": None}}
    limits_file.write_text(
        json.dumps({"exit_code": 0, "result": {"kinds": dict.fromkeys(KINDS, none)}}),
        encoding="utf-8",
    )
    assert cli.main(["accept", str(image), "--nm-per-px", "22.28"]) == 0
    shown = capsys.readouterr().out
    assert "not checked: sharpness (blur of the edges) (the limits file gives no limit" in shown


def test_a_baseline_without_a_published_value_is_an_error_not_an_acceptance(
    monkeypatch, tmp_path, capsys
):
    empty = json.loads(json.dumps(published()))
    for section in empty["sections"].values():
        section["properties"]["sharpness_px"]["median"] = None
    with pytest.raises(ValueError) as refused:
        accept.property_limits(KINDS, empty, DATA_CHECKS)
    assert str(refused.value) == (
        "accept-baseline.json gives no published sharpness (blur of the edges): "
        "the limit on blur cannot be applied"
    )
    results = tmp_path / "results"
    limits_file = lay(results)
    (results / "accept-baseline.json").write_text(
        json.dumps({"exit_code": 0, "result": empty}), encoding="utf-8"
    )
    monkeypatch.setattr(paths, "RESULTS", results)
    image = tmp_path / "blurred.tif"
    tifffile.imwrite(image, degrade.blur(base(), 3.0))
    assert (
        cli.main(["accept", str(image), "--nm-per-px", "22.28", "--limits", str(limits_file)]) == 1
    )
    shown = capsys.readouterr()
    assert "the limit on blur cannot be applied" in shown.err
    assert "accepted" not in shown.out + shown.err and "Verdict" not in shown.out


def test_accept_says_that_streaks_are_not_measured_and_judges_by_the_other_properties(
    monkeypatch, tmp_path, capsys
):
    results = tmp_path / "results"
    lay(results)
    monkeypatch.setattr(paths, "RESULTS", results)
    image = tmp_path / "streaked.tif"
    tifffile.imwrite(image, degrade.streaks(base(), 60))
    other = tmp_path / "plain.tif"
    tifffile.imwrite(other, base())
    codes = [cli.main(["accept", str(p), "--nm-per-px", "22.28"]) for p in (image, other)]
    first, second = capsys.readouterr().out.split("Image plain.tif")
    assert "streaks: not measured (" in first and "streaks: not measured (" in second
    assert "Streaks is " not in first and "not checked: streaks" in first
    assert codes[0] == codes[1] == 0  # streaks of 60 are not seen: the other properties decide


def test_accept_writes_no_file_anywhere_without_record(monkeypatch, tmp_path, capsys):
    results = tmp_path / "results"
    limits_file = lay(results)
    monkeypatch.setattr(paths, "RESULTS", results)
    monkeypatch.chdir(tmp_path)
    image = tmp_path / "tile.tif"
    tifffile.imwrite(image, degrade.noise(base(), 20, 3))
    before = tree(tmp_path)
    folders = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*"))
    for argv in (["accept", str(image), "--nm-per-px", "22.28"], ["accept", str(image)]):
        assert cli.main([*argv, "--limits", str(limits_file)]) == 2
    assert tree(tmp_path) == before
    assert sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*")) == folders
    capsys.readouterr()


def test_accept_with_record_writes_accept_name_json_through_the_recorder(monkeypatch, tmp_path):
    results = tmp_path / "results"
    lay(results)
    monkeypatch.setattr(paths, "RESULTS", results)
    image = tmp_path / "tile-0007.tif"
    tifffile.imwrite(image, base())
    before = set(tree(results))
    assert cli.main(["accept", str(image), "--nm-per-px", "22.28", "--record"]) == 0
    assert set(tree(results)) - before == {"accept-tile-0007.json"}
    record = json.loads((results / "accept-tile-0007.json").read_text(encoding="utf-8"))
    assert record["exit_code"] == 0
    assert record["command"] == "errorbudget accept tile-0007.tif --nm-per-px 22.28 --record"
    assert record["result"]["verdict"] == "accepted" and record["output_sha256"]


def test_accept_refuses_a_file_that_is_not_one_8_bit_plane_with_exit_1(
    monkeypatch, tmp_path, capsys
):
    monkeypatch.setattr(paths, "RESULTS", tmp_path / "results")
    deep = tmp_path / "deep.tif"
    tifffile.imwrite(deep, base().astype(np.uint16))
    assert cli.main(["accept", str(deep), "--nm-per-px", "22.28"]) == 1
    assert "an 8-bit image of one plane" in capsys.readouterr().err
    assert cli.main(["accept", str(tmp_path / "missing.tif")]) == 1
    capsys.readouterr()
    odd = write_tiff(tmp_path / "odd.tif", resolution=(448833, 224416), resolutionunit="CENTIMETER")
    assert cli.main(["accept", str(odd)]) == 1
    assert "unequal pixel sizes" in capsys.readouterr().err
    assert not (tmp_path / "results").exists()


def test_accept_baseline_refuses_the_stored_section_and_writes_nothing(
    monkeypatch, tmp_path, capsys
):
    monkeypatch.setattr(paths, "RESULTS", tmp_path / "results")

    def never(*_):
        raise AssertionError("a section was read before the stored section was refused")

    monkeypatch.setattr(coarse_reading, "_not_overlapping", never)
    monkeypatch.setattr(cracks, "tile_image", never)
    assert cli.main(["accept-baseline", "initial", "stored"]) == 1
    assert "the stored section sets none" in capsys.readouterr().err
    assert not (tmp_path / "results").exists()
    with pytest.raises(ValueError, match="stored"):
        accept.baseline(["stored"])


def test_accept_baseline_measures_the_tiles_of_the_named_sections_and_records_them(
    monkeypatch, tmp_path
):
    small = {"initial": [built.image(256, seed=2), built.image(256, seed=3)],
             "cycled": [built.image(256, seed=4), built.image(256, seed=5)]}  # fmt: skip
    tiles = {s: [cracks.Tile(s, n) for n in range(2)] for s in small}
    monkeypatch.setattr(coarse_reading, "_not_overlapping", lambda s: tiles[s])
    monkeypatch.setattr(cracks, "tile_image", lambda t: small[t.section][t.number])
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    assert cli.main(["accept-baseline", "initial", "cycled"]) == 0
    assert sorted(p.name for p in tmp_path.iterdir()) == ["accept-baseline.json"]
    record = json.loads((tmp_path / "accept-baseline.json").read_text(encoding="utf-8"))
    assert record["command"] == "errorbudget accept-baseline initial cycled"
    result = record["result"]
    assert set(result["sections"]) == {"initial", "cycled"}
    initial = result["sections"]["initial"]
    assert initial["tiles"] == 2 and initial["nm_per_px"] == cracks.SECTIONS["initial"].nm_per_px
    blurs = [accept.measure(t, 22.28)["sharpness_px"]["value"] for t in small["initial"]]
    assert initial["properties"]["sharpness_px"]["median"] == pytest.approx(np.median(blurs))
    assert initial["properties"]["sharpness_px"]["least"] == pytest.approx(min(blurs))
    assert result["versions"] == {k: v for k, v in accept.VERSIONS.items() if k != "streaks"}
    # streaks are not measured, so no published streak value is recorded
    assert initial["properties"]["streaks_grey"]["measured_tiles"] == 0
    assert initial["properties"]["streaks_grey"]["median"] is None
    # and the limits can be made from it
    assert accept.property_limits(KINDS, result, None)["sharpness_px"]["limit"] > np.median(blurs)
