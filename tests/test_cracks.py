"""The data checks on a small made-up dataset, where every answer is known."""

import dataclasses

import numpy as np
import pytest
import tifffile
from PIL import Image

from errorbudget import checks, cracks
from errorbudget.cracks import Tile

SMALL = dataclasses.replace(cracks.SECTIONS["cycled"], coatings=((0, 768), (768, 1536)))


@pytest.fixture
def small(tmp_path, monkeypatch):
    """Two full columns of one section, with one crack labelled alike by every tile."""
    rng = np.random.default_rng(0)
    whole = rng.integers(0, 255, (1536, 17000), dtype=np.uint8)
    truth = np.zeros((3, *whole.shape), bool)
    truth[0, 600:604, 560:960] = True
    truth[2, 700:710, 1100:1400] = True
    base = tmp_path / "cracks" / "annotated_tiles"
    (tmp_path / "cracks" / "sem_images").mkdir(parents=True)
    tifffile.imwrite(
        tmp_path / "cracks" / "sem_images" / "cycled_aged.tif", whole, photometric="minisblack"
    )
    for labels in ("assisted", "manual"):
        folder = base / labels / "cycled_aged"
        (folder / "images").mkdir(parents=True)
        (folder / "masks").mkdir()
        for number in (0, 1, 2, 32, 33):
            tile = Tile("cycled", number)
            Image.fromarray(whole[tile.box]).save(folder / "images" / f"{tile.stem}.png")
            mask = truth[(slice(None), *tile.box)].astype(np.uint8) * 255
            tifffile.imwrite(
                folder / "masks" / f"{tile.stem}_mask.tif", mask, photometric="minisblack"
            )
    monkeypatch.setattr(cracks, "DATA", tmp_path)
    monkeypatch.setattr(checks, "SECTIONS", {"cycled": SMALL})
    cracks.panorama.cache_clear()
    yield base
    cracks.panorama.cache_clear()


def test_a_tile_number_gives_its_place():
    tile = Tile("stored", 70)
    assert (tile.row, tile.col) == (2, 6)
    assert tile.box == (slice(1024, 2048), slice(3072, 4096))
    assert tile.stem == "187_0000_00070"


def test_tiles_are_exact_cuts(small):
    assert checks.positions() == {"cycled": {"tiles": 5, "exact": 5}}


def test_a_moved_tile_is_noticed(small):
    path = small / "assisted" / "cycled_aged" / "images" / "100_0000_00001.png"
    Image.fromarray(np.roll(np.asarray(Image.open(path)), 1, 1)).save(path)
    assert checks.positions()["cycled"]["exact"] == 4


def test_gaps_in_the_grid_are_noticed(small):
    found = checks.coverage()["cycled"]
    assert found["unbroken_from_first"] is False
    assert sum(found["pixels_seen_1_2_3_4_times"]) == pytest.approx(1, abs=1e-3)


def test_equal_labels_agree_fully_and_changed_ones_do_not(small):
    found = checks.double_labels()["cycled_first_hand_labels"]
    assert found["identical"] == found["overlaps"] == 5
    assert found["dice"]["any_crack"] == 1
    assert found["scatter"]["any_crack"] == 0
    path = small / "manual" / "cycled_aged" / "masks" / "100_0000_00000_mask.tif"
    tifffile.imwrite(path, np.roll(tifffile.imread(path), 2, 1), photometric="minisblack")
    assert np.isnan(found["dice"]["hairline"])  # no hairline was drawn
    moved = checks.double_labels()["cycled_first_hand_labels"]
    assert moved["dice"]["any_crack"] < 0.9
    assert moved["found_nearby"] > 0.99


def test_separate_tiles_share_no_pixel():
    kept = checks._separate([Tile("initial", n) for n in range(162)])
    seen = np.zeros((4096, 17000), int)
    for tile in kept:
        seen[tile.box] += 1
    assert seen.max() == 1
