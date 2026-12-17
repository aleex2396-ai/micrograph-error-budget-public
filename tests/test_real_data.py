"""Facts about the downloaded images that the rest of the project rests on.

Skipped when the images are not on this machine: run `errorbudget fetch` to get them.
"""

import pytest

from errorbudget import checks, cracks
from errorbudget.paths import DATA

pytestmark = [
    pytest.mark.data,
    pytest.mark.skipif(not (DATA / "cracks").exists(), reason="images not downloaded"),
]


def test_tiles_and_panoramas_are_as_many_and_as_large_as_published():
    found = checks.counts()
    assert found["as_paper"]
    assert found["panorama_sizes_as_paper"]
    assert found["first_hand_labels"] == 79


def test_every_tile_is_an_exact_cut_of_its_panorama():
    assert all(s["tiles"] == s["exact"] for s in checks.positions().values())


def test_tiles_were_labelled_in_order_not_picked():
    found = checks.coverage()
    assert all(s["unbroken_from_first"] for s in found.values())
    assert found["cycled"]["coating_share"]["bottom"] == 0
    assert found["stored"]["coating_share"]["top"] == pytest.approx(0.53, abs=0.01)
    hand = [t.number for t in cracks.tiles("cycled", "manual")]
    assert hand == list(range(79))


def test_seed_tiles_have_the_same_images_and_different_labels():
    found = checks.seeds()
    assert (found["same_image"], found["different_mask"]) == (79, 79)
    assert found["dice_mean"] == pytest.approx(0.373, abs=0.001)  # the value the paper gives


def test_mask_pages_are_in_the_stated_order():
    match = checks.channels()["tiles_whose_page_total_equals_the_published_class_total"]
    assert [match[i][i] for i in range(3)] == [403] * 3


def test_the_published_table_repeats_the_seed_tiles_hand_labels_first():
    assert checks.repeats() == {
        "rows": 482,
        "different_images": 403,
        "earlier_copy_is_hand_label": 79,
        "later_copy_is_corrected_label": 79,
    }


def test_the_same_area_labelled_twice_by_hand_agrees_by_half():
    found = checks.double_labels()["cycled_first_hand_labels"]
    assert found["overlaps"] == 123
    assert found["identical"] == 0
    assert found["dice"]["any_crack"] == pytest.approx(0.51, abs=0.01)
