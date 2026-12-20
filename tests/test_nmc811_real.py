"""Facts about the three downloaded files of the second electrode image.

Skipped, with the reason, where the files are not on this machine: run `errorbudget fetch` to get
them. The image and its segmentation are read once for the whole module. Nothing here computes a
pore share, a ratio or a Dice score of the real image: the question of this file is only what the
files are and how their classes are read (the pore area is read by the recorded run of
`errorbudget nmc811`).
"""

import functools

import numpy as np
import pytest
import tifffile

from errorbudget import accept, fetch, nmc811, paths

FOLDER = paths.RAW / "nmc811"

pytestmark = [
    pytest.mark.data,
    pytest.mark.skipif(
        not all((FOLDER / name).is_file() for name in nmc811.PUBLISHED),
        reason="the files of the second electrode image are not downloaded: errorbudget fetch",
    ),
]

COLOURS = {"pore": "#009f4f", "dim": "#cecece", "bright": "#395ee3"}
"""The three colours of the segmentation, and the class the rule of `nmc811.CLASSES` gives each: the
record page of the dataset does not say which is which, so the pore is the colour whose pixels are
darkest in the image."""


@functools.cache
def layout() -> dict:
    return nmc811.layout()


@functools.cache
def read() -> tuple[np.ndarray, np.ndarray, dict[str, str]]:
    grey = nmc811.image()
    classes, colour_of = nmc811._segment(None, None, grey)
    return grey, classes, colour_of


def test_each_file_has_the_published_shape_type_and_md5():
    found = layout()["files"]
    for name, want in nmc811.PUBLISHED.items():
        assert found[name] == {
            "shape": list(want.shape),
            "type": want.type,
            "md5_as_published": True,
        }
        assert fetch.md5sum(FOLDER / name) == want.md5


def test_the_published_shapes_are_those_of_the_dataset():
    assert nmc811.PUBLISHED[nmc811.IMAGE_FILE].shape == (2664, 5922)
    assert nmc811.PUBLISHED[nmc811.SEGMENTATION_FILE].shape == (2664, 5922)
    assert nmc811.PUBLISHED[nmc811.DECURTAINED_FILE].shape == (3868, 5928)


def test_the_image_is_an_8_bit_plane_of_the_published_shape():
    grey = read()[0]
    assert grey.dtype == np.uint8 and grey.shape == (2664, 5922)


def test_the_segmentation_has_exactly_three_colours_and_the_shape_of_the_image():
    grey, classes, colour_of = read()
    assert classes.shape == grey.shape
    assert sorted(layout()["colours"]) == sorted(COLOURS.values())
    assert colour_of == COLOURS


def test_the_share_of_each_class_is_between_0_and_1_and_the_three_add_to_1():
    shares = nmc811.class_shares(read()[1])
    assert list(shares) == list(nmc811.CLASSES)
    assert all(0 < share < 1 for share in shares.values())
    assert sum(shares.values()) == pytest.approx(1.0, abs=1e-12)
    assert nmc811.reference_share(read()[1]) == shares["pore"]


def test_the_pore_class_is_the_darkest_in_the_image_and_the_classes_are_in_order_of_grey():
    grey, classes, _ = read()
    means = [float(grey[classes == code].mean()) for code in range(len(nmc811.CLASSES))]
    assert means[0] < means[1] < means[2]


def test_the_image_has_no_resolution_tag_and_the_record_gives_no_pixel_size():
    with tifffile.TiffFile(FOLDER / nmc811.IMAGE_FILE) as tif:
        tags = tif.pages[0].tags
        assert "XResolution" not in tags and "YResolution" not in tags
        assert not (tif.imagej_metadata or {}).get("unit")
    assert accept.pixel_size(FOLDER / nmc811.IMAGE_FILE) is None
    assert nmc811.RECORD_PIXEL_NM is None
    assert nmc811.pixel_size() is None
    assert layout()["pixel_size_nm"] is None


def test_the_decurtained_file_is_another_crop_and_is_read_for_its_shape_only():
    shape = nmc811.decurtained()
    assert shape == (3868, 5928)
    assert shape != read()[0].shape
