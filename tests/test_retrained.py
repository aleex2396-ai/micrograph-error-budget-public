"""Training at coarser pixels, and reading with the models that were so trained.

No test trains a real model, loads trained weights, uses the graphics card or reads the stored
section's images: tiles are built, the network is one convolution (or a function that marks bright
pixels), and every file is written under pytest's temporary folder. What a model is fed is checked
through the same functions the trainer calls.

The pixel size of the built sections is set to 22.5 nm, so that 45 nm is exactly twice and 90 nm
exactly four times larger, and a block of the original can be taken by reshaping.
"""

import dataclasses
import hashlib
import json
import os
import re
import types
from functools import cache

import numpy as np
import pytest

from errorbudget import cli, coarse_reading, cracks, paths
from errorbudget.measure import measure
from errorbudget.record import output_hash, recorded

torch = pytest.importorskip("torch")
pytest.importorskip("timm")

from errorbudget import train  # noqa: E402  (needs torch)

NATIVE = 22.5
LEVEL = 100.0  # the stand-in for a section's particle level
SECTIONS = tuple(cracks.SECTIONS)
NUMBERS = (0, 1, 32)  # tile 0 does not overlap the others


# ---------------------------------------------------------------- built tiles


@cache
def built_image(section: str, number: int) -> np.ndarray:
    """A 1,024 square image of its own for each tile: a ramp, a bright diagonal and noise."""
    rng = np.random.default_rng([number, *section.encode()])
    i, j = np.mgrid[:1024, :1024]
    ramp = (i * 0.1 + j * 0.05) % 200
    image = np.clip(
        ramp + 30 * ((i - j) % 97 < 5) + rng.integers(0, 25, (1024, 1024)), 0, 255
    ).astype(np.uint8)
    image.setflags(write=False)
    return image


@cache
def built_mask(number: int) -> np.ndarray:
    """Labels that shift with the tile number, in three classes: a band 8 pixels wide; a band 3
    wide and a line 1 wide; a block 4 by 4 and one 10 by 10. A quarter of a block of 4 pixels is
    covered by the line, so at factor 4 the line has gone and the others stay."""
    mask = np.zeros((3, 1024, 1024), bool)
    mask[0, 100 + number : 108 + number, 100:500] = True
    mask[1, 300 + number : 303 + number, 0:700] = True
    mask[1, 400 + number, 100:501] = True  # 401 pixels, one wide
    mask[2, 600:604, 200 + number : 204 + number] = True
    mask[2, 800 + number : 810 + number, 400:410] = True
    mask.setflags(write=False)
    return mask


@pytest.fixture
def tiles(monkeypatch):
    """Tiles 0, 1 and 32 of every section, at 22.5 nm a pixel, and a fixed particle level."""
    monkeypatch.setattr(
        cracks,
        "tiles",
        lambda section, labels="assisted": [cracks.Tile(section, n) for n in NUMBERS],
    )
    monkeypatch.setattr(
        cracks, "tile_image", lambda tile, labels="assisted": built_image(tile.section, tile.number)
    )
    monkeypatch.setattr(
        cracks, "tile_mask", lambda tile, labels="assisted": built_mask(tile.number)
    )
    monkeypatch.setattr(train, "_level", lambda section: np.float32(LEVEL))
    for name in SECTIONS:
        monkeypatch.setitem(
            cracks.SECTIONS, name, dataclasses.replace(cracks.SECTIONS[name], nm_per_px=NATIVE)
        )


def blocks(array: np.ndarray, factor: int) -> np.ndarray:
    """The mean of each factor x factor block of the last two axes (a 1,024 side divides evenly)."""
    *front, rows, cols = array.shape
    shaped = array.astype(float).reshape(*front, rows // factor, factor, cols // factor, factor)
    return shaped.mean(axis=(-3, -1))


def by_hand(tile: cracks.Tile, factor: int) -> tuple[np.ndarray, np.ndarray]:
    """What the trainer should be fed for a tile at this factor, worked out by reshaping."""
    mean = blocks(built_image(tile.section, tile.number), factor)
    image = ((mean / LEVEL - 0.6) / 0.35).astype(np.float32)
    return image, blocks(built_mask(tile.number), factor) >= 0.5


# ---------------------------------------------------------------- what the trainer is fed


@pytest.mark.parametrize(("size", "factor"), [(45, 2), (90, 4)])
def test_the_trainer_is_fed_images_and_labels_of_a_fraction_of_the_side(tiles, size, factor):
    """Half the side at 45 nm and a quarter at 90 nm; each image pixel is the mean of its block of
    the original (then shifted by the section's level as at full sharpness); each label pixel is
    marked where at least half of its block is; the labels are the tile's own."""
    for number in NUMBERS:
        tile = cracks.Tile("cycled", number)
        image, mask = train.training_tile(tile, size)
        expected_image, expected_mask = by_hand(tile, factor)
        assert image.shape == (1024 // factor,) * 2 and image.dtype == np.float32
        assert mask.shape == (3, 1024 // factor, 1024 // factor) and mask.dtype == bool
        assert np.allclose(image, expected_image, rtol=0, atol=2e-5)
        assert np.array_equal(mask, expected_mask)


def test_a_thin_label_vanishes_at_90_nm_and_the_thick_ones_stay(tiles):
    for number in NUMBERS:
        mask = train.training_tile(cracks.Tile("initial", number), 90)[1]
        assert not mask[
            1, (400 + number) // 4
        ].any()  # the line one pixel wide: a quarter of a block
        assert mask[1, (300 + number) // 4, :175].all()  # the band 3 wide stays: 700 / 4 blocks
        assert mask[0].any() and mask[2].any()
        assert mask[1].sum() == (blocks(built_mask(number), 4)[1] >= 0.5).sum() > 0


def test_at_full_sharpness_the_trainer_is_fed_the_tile_as_it_is(tiles):
    tile = cracks.Tile("initial", 1)
    image, mask = train.training_tile(tile)
    assert np.array_equal(image, train.standard(built_image("initial", 1), "initial"))
    assert np.array_equal(mask, built_mask(1))
    assert image.shape == (1024, 1024)


def candidates(image: np.ndarray, mask: np.ndarray):
    """The eight turns and mirrors the trainer may apply, as it applies them."""
    for turn in range(4):
        for flip in (False, True):
            a, b = np.rot90(image, turn), np.rot90(mask, turn, (1, 2))
            yield (a[:, ::-1], b[:, :, ::-1]) if flip else (a, b)


def source_of(x: np.ndarray, y: np.ndarray, fed: dict):
    """Which tile of the two training sections, turned and mirrored one way, this crop came from,
    by exact match of the labels and a perfect straight-line fit of the grey levels."""
    for tile, (image, mask) in fed.items():
        for a, b in candidates(image, mask):
            same = a.shape == x.shape and np.array_equal(b, y)
            if same and np.corrcoef(a.ravel(), x.ravel())[0, 1] > 0.99999:
                return tile
    return None


@pytest.mark.parametrize(("size", "factor"), [(45, 2), (90, 4)])
def test_every_crop_the_trainer_draws_is_a_coarse_image_with_its_own_coarse_labels(
    tiles, size, factor
):
    """Crops are taken from the coarse tiles themselves: a coarse image with the labels of full
    sharpness (the crop of 512 at 45 nm is the whole tile; at 90 nm, 256) cannot match."""
    drawn = train.batches(["cycled", "stored"], 4, 0, pixel_nm=size)
    x, y = next(drawn)
    side = min(1024 // factor, train.CROP)
    assert x.shape == (4, 1, side, side) and y.shape == (4, 3, side, side)
    fed = {
        tile: train.training_tile(tile, size)
        for tile in (cracks.Tile(s, n) for s in ("cycled", "stored") for n in NUMBERS)
    }
    for k in range(4):
        found = source_of(x[k, 0].numpy(), y[k].numpy(), fed)
        assert found is not None, f"crop {k} is not a coarse tile with its coarse labels"


def at_real_pixel_sizes(monkeypatch) -> None:
    for name, real in (("initial", 22.28), ("cycled", 22.29), ("stored", 22.38)):
        monkeypatch.setitem(
            cracks.SECTIONS, name, dataclasses.replace(cracks.SECTIONS[name], nm_per_px=real)
        )


@pytest.mark.parametrize(
    ("side", "crop"),
    [(1024, 512), (512, 512), (509, 480), (507, 480), (506, 480), (480, 480), (479, 448)]
    + [(254, 224), (253, 224), (224, 224), (223, 192), (32, 32)],
)
def test_the_crop_is_the_largest_multiple_of_32_that_fits_in_the_smallest_tile(side, crop):
    """32 is the network's total stride (five halvings), so a crop that is a multiple of it
    keeps every level of the network aligned with the one below; full sharpness keeps 512."""
    assert train.crop_side([side, side + 5, side + 100]) == crop


def test_the_crop_at_the_real_pixel_sizes_is_480_at_45_nm_and_224_at_90_nm(monkeypatch, tiles):
    """The real tiles are 1,024 square and the real pixel sizes 22.3 to 22.4 nm: a tile at 45 nm
    has 506 to 509 pixels, fewer than the 512 of a full-sharpness crop, and 253 or 254 at 90 nm."""
    at_real_pixel_sizes(monkeypatch)
    for held_out, size, tile_side, crop in (
        ("initial", 45, 507, 480),  # cycled 507, stored 509
        ("cycled", 45, 506, 480),  # initial 506, stored 509
        ("initial", 90, 253, 224),
        ("cycled", 90, 253, 224),
    ):
        sections = [s for s in SECTIONS if s != held_out]
        prepared = train.prepare(sections, size)
        assert min(image.shape[0] for image in prepared.images) == tile_side
        assert prepared.crop == crop
        x, y = next(train.batches(sections, 2, 0, prepared=prepared))
        assert x.shape == (2, 1, crop, crop) and y.shape == (2, 3, crop, crop)
    assert train.prepare(["cycled", "stored"]).crop == 512  # full sharpness


class Recording:
    """A random generator that notes the bounds of every position it is asked to draw."""

    def __init__(self, seed):
        self.inner = np.random.default_rng(seed)
        self.bounds: list = []

    def integers(self, *args, **kwargs):
        self.bounds.append((args, kwargs))
        return self.inner.integers(*args, **kwargs)

    def uniform(self, *args, **kwargs):
        return self.inner.uniform(*args, **kwargs)


def test_crops_are_drawn_at_random_positions_inside_the_coarse_tile(monkeypatch, tiles):
    """A tile of 506 pixels and a crop of 480: the top left corner is drawn from 0 to 26, both
    ways (the bound given to the generator is 27); at full sharpness from 0 to 512 (bound 513)."""
    at_real_pixel_sizes(monkeypatch)
    for size, sections, crop in (
        (45, ["initial", "stored"], 480),  # tiles of 506 and 509
        (90, ["initial", "stored"], 224),  # tiles of 253 and 254
        (None, ["cycled", "stored"], 512),
    ):
        recorder = Recording(0)
        monkeypatch.setattr(train.np.random, "default_rng", lambda seed, r=recorder: r)
        prepared = train.prepare(sections, size)
        next(train.batches(sections, 6, 0, prepared=prepared))
        corners = [args[0] for args, kwargs in recorder.bounds if kwargs.get("size") == 2]
        sides = {image.shape[0] for image in prepared.images}
        assert len(corners) == 6
        assert set(corners) <= {side - crop + 1 for side in sides}
        assert min(corners) > 1  # more than one place to draw from, not the whole tile


PINNED_BATCHES_HASH = "0f870dbc97c8fc39269f685a79e51ca96c920a27fea0415d59b4e5073aacc58b"


def test_the_batches_at_full_sharpness_are_what_they_were_before_pixel_sizes_were_added(tiles):
    """Pinned: the first two batches (x and y, as bytes) for the built tiles, computed before the
    change on the unchanged `batches`. Crops, turns, mirrors, brightness and the draws are fixed."""
    digest = hashlib.sha256()
    drawn = train.batches(["cycled", "stored"], 3, 0)
    for _ in range(2):
        x, y = next(drawn)
        digest.update(x.numpy().tobytes())
        digest.update(y.numpy().tobytes())
        assert x.shape == (3, 1, 512, 512) and y.shape == (3, 3, 512, 512)
    assert digest.hexdigest() == PINNED_BATCHES_HASH


# ---------------------------------------------------------------- training, with stand-ins


class OneConvolution(torch.nn.Module):
    """The stand-in network: one 1 by 1 convolution, set to fixed numbers."""

    def __init__(self):
        super().__init__()
        self.conv = torch.nn.Conv2d(1, 3, 1)
        with torch.no_grad():
            self.conv.weight.fill_(0.1)
            self.conv.bias.copy_(torch.tensor([-1.0, -0.5, 0.5]))

    def forward(self, x):
        return self.conv(x)


class Clock:
    """A clock that moves a quarter of a second each time it is read."""

    def __init__(self):
        self.now = 0.0

    def perf_counter(self):
        self.now += 0.25
        return self.now


@pytest.fixture
def trained_on_the_processor(monkeypatch, tiles, tmp_path):
    """`train.run` with the card, the clock and the network replaced; its files go to tmp_path."""
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    monkeypatch.setattr(train, "UNet", OneConvolution)
    monkeypatch.setattr(train, "time", types.SimpleNamespace(perf_counter=Clock().perf_counter))
    real = torch
    card = types.SimpleNamespace(
        is_available=lambda: True,
        get_device_name=lambda: "stand-in card",
        max_memory_reserved=lambda: 3 * 2**30,
    )
    stand_in = types.SimpleNamespace(
        cuda=card,
        device=lambda name: real.device("cpu"),
        autocast=lambda name, **kwargs: real.autocast("cpu", enabled=False),
        amp=types.SimpleNamespace(GradScaler=lambda: real.amp.GradScaler("cpu", enabled=False)),
    )

    class Proxy:
        def __getattr__(self, name):
            return getattr(stand_in, name) if hasattr(stand_in, name) else getattr(real, name)

    monkeypatch.setattr(train, "torch", Proxy())
    return tmp_path / "models"


PINNED_DESCRIPTION = """{
  "held_out": "initial",
  "encoder": "resnet50.a1_in1k",
  "steps": 4,
  "batch": 2,
  "crop": 512,
  "seed": 0,
  "card": "stand-in card",
  "seconds_per_step": 0.25,
  "training_minutes": 0.0,
  "peak_memory_GB": 3.0,
  "log": [
    {
      "step": 1,
      "minutes": 0.0,
      "loss": 1.635,
      "dice": {
        "in_grain": 0.0,
        "hairline": 0.0,
        "open": 0.0,
        "any": 0.011
      },
      "area_ratio": {
        "in_grain": 0.0,
        "hairline": 0.0,
        "open": 9039.448,
        "any": 180.261
      }
    },
    {
      "step": 2,
      "minutes": 0.0,
      "loss": 1.635,
      "dice": {
        "in_grain": 0.0,
        "hairline": 0.0,
        "open": 0.0,
        "any": 0.011
      },
      "area_ratio": {
        "in_grain": 0.0,
        "hairline": 0.0,
        "open": 9039.448,
        "any": 180.261
      }
    },
    {
      "step": 3,
      "minutes": 0.0,
      "loss": 1.628,
      "dice": {
        "in_grain": 0.0,
        "hairline": 0.0,
        "open": 0.0,
        "any": 0.011
      },
      "area_ratio": {
        "in_grain": 0.0,
        "hairline": 0.0,
        "open": 9039.448,
        "any": 180.261
      }
    },
    {
      "step": 4,
      "minutes": 0.0,
      "loss": 1.625,
      "dice": {
        "in_grain": 0.0,
        "hairline": 0.0,
        "open": 0.0,
        "any": 0.011
      },
      "area_ratio": {
        "in_grain": 0.0,
        "hairline": 0.0,
        "open": 9039.448,
        "any": 180.261
      }
    }
  ]
}"""


def test_training_at_full_sharpness_writes_the_description_it_wrote_before(
    trained_on_the_processor, capsys
):
    """Pinned: the model's description, field for field, and its file names, on built tiles with the
    stand-in network, computed before the change on the unchanged `run`."""
    about = train.run("initial", steps=4, batch=2, seed=0)
    folder = trained_on_the_processor
    assert sorted(p.name for p in folder.iterdir()) == ["initial-seed0.json", "initial-seed0.pt"]
    text = (folder / "initial-seed0.json").read_text(encoding="utf-8")
    assert json.loads(text)["result"] == about  # the description is the record's result
    figures = {k: v for k, v in about.items() if k != "weights"}
    assert figures == json.loads(PINNED_DESCRIPTION)  # what it described before, field for field
    assert json.dumps(figures, indent=2) == PINNED_DESCRIPTION.strip()  # types and order too
    assert "pixel_nm" not in about and "labelled_pixels" not in about


def test_training_writes_where_the_package_results_folder_points_when_it_writes(
    trained_on_the_processor,
):
    """`train` holds no copy of the results folder taken when it was imported: the fixture points
    only the package's folder at a temporary one, and that is where the files go."""
    assert not hasattr(train, "RESULTS")
    train.run("initial", steps=1, batch=2, seed=0)
    assert sorted(p.name for p in trained_on_the_processor.iterdir()) == [
        "initial-seed0.json",
        "initial-seed0.pt",
    ]


@pytest.mark.parametrize(("size", "factor", "side"), [(45, 2, 512), (90, 4, 256)])
def test_a_model_trained_at_a_coarser_size_says_so_and_counts_what_its_labels_lost(
    trained_on_the_processor, size, factor, side
):
    about = train.run("initial", steps=2, batch=2, seed=0, pixel_nm=size)
    folder = trained_on_the_processor
    assert sorted(p.name for p in folder.iterdir()) == [
        f"initial-seed0-{size}nm.json",
        f"initial-seed0-{size}nm.pt",
    ]
    written = json.loads((folder / f"initial-seed0-{size}nm.json").read_text(encoding="utf-8"))
    assert written["result"] == about
    assert about["pixel_nm"] == size and about["held_out"] == "initial"
    assert about["factor"] == {"cycled": factor, "stored": factor}
    assert about["crop"] == side and about["steps"] == 2 and about["batch"] == 2
    full, coarse = {}, {}
    for section in ("cycled", "stored"):
        for number in NUMBERS:
            tile = cracks.Tile(section, number)
            _, mask = by_hand(tile, factor)
            for k, name in enumerate(cracks.CLASSES):
                full[name] = full.get(name, 0) + int(built_mask(number)[k].sum())
                coarse[name] = coarse.get(name, 0) + int(mask[k].sum())
    counts = about["labelled_pixels"]
    assert counts["full_sharpness"] == full
    assert counts["coarse"] == coarse
    assert counts["coarse_as_full_sharpness_pixels"] == {
        k: v * factor**2 for k, v in coarse.items()
    }
    assert counts["share_kept"] == {k: round(coarse[k] * factor**2 / full[k], 4) for k in full}
    assert all(counts["share_kept"][k] > 0 for k in full)
    assert about["log"][-1]["step"] == 2 and set(about["log"][-1]["dice"]) >= set(cracks.CLASSES)


def test_the_monitor_scores_of_a_coarse_model_are_on_the_coarse_held_out_tiles(
    trained_on_the_processor, monkeypatch
):
    """The scores noted along the way read the held-out section as the model was trained to."""
    shapes = []
    real = train.predict

    def spy(net, image, section):
        shapes.append(image.shape)
        return real(net, image, section)

    monkeypatch.setattr(train, "predict", spy)
    train.run("initial", steps=1, batch=2, seed=0, pixel_nm=45)
    assert shapes and set(shapes) == {(512, 512)}


# ---------------------------------------------------------------- what may be trained


@pytest.mark.parametrize("size", [32, 44.9, 60, 64, 128, 180, 0, -45, 135])
def test_no_pixel_size_but_45_and_90_is_trained(size):
    with pytest.raises(ValueError, match="fixed"):
        paths.check_retrained("initial", 0, size)


@pytest.mark.parametrize("section", ["initial", "cycled"])
@pytest.mark.parametrize("size", [45, 90, 45.0])
def test_the_four_models_are_allowed(section, size):
    paths.check_retrained(section, 0, size)


def test_the_stored_section_and_other_seeds_are_not_trained_at_a_coarser_size():
    with pytest.raises(ValueError, match="stored"):
        paths.check_retrained("stored", 0, 45)
    with pytest.raises(ValueError, match="seed"):
        paths.check_retrained("initial", 1, 90)
    paths.check_retrained("stored", 1, None)  # full sharpness is as it was: any section, any seed


def test_the_command_refuses_a_size_the_stored_section_and_another_seed(capsys):
    for argv, word in (
        (["train", "initial", "--pixel-nm", "60"], "fixed"),
        (["train", "stored", "--pixel-nm", "45"], "stored"),
        (["train", "cycled", "--pixel-nm", "90", "--seed", "1"], "seed"),
    ):
        assert cli.main(argv) == 1
        assert word in capsys.readouterr().err


def test_the_command_passes_the_size_to_the_trainer_and_none_without_one(monkeypatch):
    asked = []
    monkeypatch.setattr(train, "run", lambda *args: asked.append(args))
    assert cli.main(["train", "cycled", "--pixel-nm", "90", "--steps", "3", "--batch", "2"]) == 0
    assert cli.main(["train", "initial"]) == 0
    assert asked == [("cycled", 3, 2, 0, 90.0), ("initial", 6000, 6, 0, None)]


def test_the_trainer_itself_refuses_what_may_not_be_trained():
    with pytest.raises(ValueError, match="stored"):
        train.run("stored", 1, 1, 0, pixel_nm=45)
    with pytest.raises(ValueError, match="fixed"):
        train.run("initial", 1, 1, 0, pixel_nm=60)


# ---------------------------------------------------------------- the names


def test_a_retrained_model_has_its_size_in_its_name_and_the_others_keep_theirs(tmp_path):
    assert paths.model_file("initial", 0, results=tmp_path) == tmp_path / "models/initial-seed0.pt"
    assert paths.model_file("initial", 2, None, tmp_path) == tmp_path / "models/initial-seed2.pt"
    assert paths.model_file("cycled", 0, 45, tmp_path) == tmp_path / "models/cycled-seed0-45nm.pt"
    assert paths.model_file("cycled", 0, 90.0, tmp_path).name == "cycled-seed0-90nm.pt"
    assert paths.model_name("cycled", 0, 45) == "cycled-seed0-45nm"
    assert coarse_reading.model_file("stored", tmp_path) == tmp_path / "models" / "stored-seed0.pt"
    assert coarse_reading.model_file("initial", tmp_path, 45).name == "initial-seed0-45nm.pt"


def test_the_lookup_for_full_sharpness_models_never_returns_a_retrained_one_and_back(tmp_path):
    """Only retrained files in the folder: the scored reading finds no model. Only full-sharpness
    files: the retrained reading finds none either."""
    folder = tmp_path / "models"
    folder.mkdir()
    for section in cracks.SECTIONS:
        for size in (45, 90):
            (folder / f"{section}-seed0-{size}nm.pt").write_bytes(b"retrained")
    for section in cracks.SECTIONS:
        assert not coarse_reading.model_file(section, tmp_path).exists()
    for p in folder.iterdir():
        p.unlink()
    for section in cracks.SECTIONS:
        (folder / f"{section}-seed0.pt").write_bytes(b"full sharpness")
    for section in cracks.SECTIONS:
        for size in (45, 90):
            assert not coarse_reading.model_file(section, tmp_path, size).exists()


def test_only_one_function_builds_a_model_file_name():
    from pathlib import Path

    here = Path(paths.__file__).parent
    made = re.compile(r"\{(section|held_out)\}-seed\{")
    found = [p.name for p in sorted(here.glob("*.py")) if made.search(p.read_text("utf-8"))]
    assert found == ["paths.py"]


# ---------------------------------------------------------------- reading with retrained models


def stand_in(image: np.ndarray) -> np.ndarray:
    """Marks bright pixels: class 0 above 60, class 1 never, class 2 above 200."""
    image = np.asarray(image, dtype=float)
    return np.stack([image > 60, np.zeros(image.shape, bool), image > 200])


def strip_image(length: int) -> np.ndarray:
    """64 x 64 black, with the row 30 white (255) over `length` columns from column 8."""
    image = np.zeros((64, 64), np.uint8)
    image[30, 8 : 8 + length] = 255
    return image


def built_strips(monkeypatch, images: dict[str, np.ndarray], numbers=NUMBERS) -> None:
    monkeypatch.setattr(
        cracks,
        "tiles",
        lambda section, labels="assisted": [cracks.Tile(section, n) for n in numbers],
    )
    monkeypatch.setattr(cracks, "tile_image", lambda tile, labels="assisted": images[tile.section])
    for name in SECTIONS:
        monkeypatch.setitem(
            cracks.SECTIONS, name, dataclasses.replace(cracks.SECTIONS[name], nm_per_px=NATIVE)
        )


def lay(folder, full=SECTIONS, retrained=(), described=True) -> None:
    """Model files: the full-sharpness ones of `full` and the `(section, size)` ones of
    `retrained`, each with a description in its own folder as `train.run` writes it."""
    models = folder / "models"
    models.mkdir(parents=True, exist_ok=True)
    for section in full:
        (models / f"{section}-seed0.pt").write_bytes(f"{section} sharp".encode())
        (models / f"{section}-seed0.json").write_text(
            json.dumps({"held_out": section, "seed": 0}), encoding="utf-8"
        )
    for section, size in retrained:
        (models / f"{section}-seed0-{size}nm.pt").write_bytes(f"{section} at {size}".encode())
        about = {"held_out": section, "seed": 0}
        if described:
            about["pixel_nm"] = size
        (models / f"{section}-seed0-{size}nm.json").write_text(json.dumps(about), encoding="utf-8")


def scored_by_stand_in(length="2026-12-20") -> dict:
    return coarse_reading.run(
        list(cracks.SECTIONS), load=lambda s, f: stand_in, pixel_nm=(45,), length=length
    )


def test_the_retrained_reading_is_on_the_coarse_grid_and_converted_to_full_sharpness_pixels(
    monkeypatch, tmp_path
):
    """A line of 48 pixels in row 30, 22.5 nm pixels.

    Full sharpness: 48 pixels, area 48 * 22.5^2, length of the line 47 steps * 0.948 pixels.
    At 45 nm (factor 2) the coarse tile is 32 x 32 and the row pair 30 and 31 averages to 127.5,
    above 60: a line of 24 coarse pixels in coarse row 15. Its length is 23 steps * 0.948 coarse
    pixels, converted to full-sharpness pixels by the factor 2, its area 24 coarse pixels converted
    by 2^2, then in nanometres of the section's own pixel. At 90 nm (factor 4) the rows 28 to 31
    average to 63.75, above 60, and the 12 coarse columns 2 to 13 are marked: 12 coarse pixels.
    """
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    lay(tmp_path, retrained=[("initial", 45), ("initial", 90)])
    built_strips(monkeypatch, {s: strip_image(48) for s in SECTIONS})
    scored = scored_by_stand_in()
    found = coarse_reading.run_retrained(["initial"], scored, load=lambda s, f: stand_in)
    sharp = scored["sections"]["initial"]["full_sharpness"]["in_grain"]
    assert sharp["count"] == 1 and sharp["area_nm2"] == 48 * NATIVE**2
    for size, factor, n in ((45, 2, 24), (90, 4, 12)):
        here = found["sections"]["initial"][f"{size}"]
        assert here["status"] == "read" and here["factor"] == factor
        line = np.zeros((32 // (factor // 2), 32 // (factor // 2)), bool)
        line[30 // factor, 8 // factor : 8 // factor + n] = True
        steps = measure(line).length  # coarse pixels
        assert steps == pytest.approx(0.948 * (n - 1))
        mine = here["totals"]["in_grain"]
        assert mine["count"] == 1
        assert mine["length_nm"] == pytest.approx(steps * factor * NATIVE, rel=1e-12)
        assert mine["area_nm2"] == pytest.approx(n * factor**2 * NATIVE**2, rel=1e-12)
        ratios = here["against_full_sharpness"]["in_grain"]
        assert ratios["count"]["ratio"] == 1.0
        assert ratios["length_nm"]["ratio"] == pytest.approx(
            steps * factor / (0.948 * 47), rel=1e-12
        )
        assert ratios["area_nm2"]["ratio"] == pytest.approx(n * factor**2 / 48, rel=1e-12)
        raw = here["on_the_coarse_grid"]["in_grain"]  # before the conversion, in coarse pixels
        assert raw["length_px"] == pytest.approx(steps) and raw["area_px"] == n
    json.dumps(found)


def test_a_size_without_a_model_is_reported_as_no_model_and_not_as_zero(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    lay(tmp_path, retrained=[("initial", 45)])
    built_strips(monkeypatch, {s: strip_image(48) for s in SECTIONS})
    scored = scored_by_stand_in()
    asked = []

    def load(section, file):
        asked.append(file.name)
        return stand_in

    found = coarse_reading.run_retrained(list(SECTIONS), scored, load=load)
    assert asked == ["initial-seed0-45nm.pt"]  # nothing else is loaded, the full models included
    sections = found["sections"]
    assert sections["initial"]["45"]["status"] == "read"
    for where in (("initial", "90"), ("cycled", "45"), ("cycled", "90"), ("stored", "45"),
                  ("stored", "90")):  # fmt: skip
        assert sections[where[0]][where[1]] == {"status": "no model"}
    assert found["over_sections"]["45"]["sections"] == ["initial"]
    assert found["over_sections"]["90"] == {"status": "no model"}
    shown = coarse_reading.retrained_table(found)
    assert "no model" in shown and "initial" in shown


def test_the_total_over_the_sections_uses_only_those_that_have_a_model(monkeypatch, tmp_path):
    """Initial (line of 48) and cycled (line of 24) at 45 nm: the ratios are over those two, each
    against full sharpness of the same two, and the stored section is not in them."""
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    lay(tmp_path, retrained=[("initial", 45), ("cycled", 45)])
    images = {"initial": strip_image(48), "cycled": strip_image(24), "stored": strip_image(56)}
    built_strips(monkeypatch, images)
    scored = scored_by_stand_in()
    found = coarse_reading.run_retrained(list(SECTIONS), scored, load=lambda s, f: stand_in)
    both = found["over_sections"]["45"]
    assert both["sections"] == ["initial", "cycled"]
    sharp = both["full_sharpness"]["in_grain"]
    assert sharp["area_nm2"] == (48 + 24) * NATIVE**2
    assert both["totals"]["in_grain"]["area_nm2"] == (24 + 12) * 4 * NATIVE**2
    assert both["against_full_sharpness"]["in_grain"]["area_nm2"]["ratio"] == pytest.approx(
        (24 + 12) * 4 / (48 + 24)
    )
    assert both["totals"]["in_grain"]["count"] == 2


@pytest.mark.parametrize("what", ["description", "mismatched", "none"])
def test_a_model_is_taken_as_retrained_only_if_its_description_says_the_size(
    monkeypatch, tmp_path, what
):
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    built_strips(monkeypatch, {s: strip_image(48) for s in SECTIONS})
    lay(tmp_path, retrained=[("initial", 45)], described=(what != "description"))
    scored = scored_by_stand_in()
    if what == "mismatched":
        (tmp_path / "models/initial-seed0-45nm.json").write_text(
            json.dumps({"held_out": "initial", "seed": 0, "pixel_nm": 90}), encoding="utf-8"
        )
    if what == "none":
        (tmp_path / "models/initial-seed0-45nm.json").unlink()
    with pytest.raises(ValueError, match="description"):
        coarse_reading.run_retrained(["initial"], scored, load=lambda s, f: stand_in)


def test_a_model_description_that_says_the_size_is_found_and_the_model_hash_is_kept(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    built_strips(monkeypatch, {s: strip_image(48) for s in SECTIONS})
    lay(tmp_path, retrained=[("cycled", 90)])
    scored = scored_by_stand_in()
    found = coarse_reading.run_retrained(["cycled"], scored, load=lambda s, f: stand_in)
    here = found["sections"]["cycled"]["90"]
    assert here["model"] == {
        "file": "cycled-seed0-90nm.pt",
        "sha256": hashlib.sha256(b"cycled at 90").hexdigest(),
    }
    assert here["pixel_nm"] == 90.0 and found["seed"] == 0
    assert found["sections"]["cycled"]["45"] == {"status": "no model"}


def test_nothing_but_the_four_models_is_looked_for(monkeypatch, tmp_path):
    """Models of other sizes, seeds or the stored section lie in the folder and are not read."""
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    built_strips(monkeypatch, {s: strip_image(48) for s in SECTIONS})
    lay(tmp_path, retrained=[("stored", 45), ("initial", 64)])
    models = tmp_path / "models"
    (models / "initial-seed1-45nm.pt").write_bytes(b"another seed")
    scored = scored_by_stand_in()
    found = coarse_reading.run_retrained(list(SECTIONS), scored, load=lambda s, f: 1 / 0)
    assert all(v == {"status": "no model"} for s in found["sections"].values() for v in s.values())
    assert set(found["pixel_nm"]) == {45.0, 90.0}


# ---------------------------------------------------------------- the command


def pinned_image(n: int) -> np.ndarray:
    ramp = np.add.outer(np.arange(64) * 3, np.arange(64) * 5) % 256
    return np.maximum(ramp.astype(np.uint8), strip_image(n))


@pytest.fixture
def command(monkeypatch, tmp_path):
    """`coarsen-read` on built tiles, a stand-in reader, and models laid under tmp_path."""
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    lengths = {"initial": 20, "cycled": 30, "stored": 40}
    built_strips(monkeypatch, {s: pinned_image(n) for s, n in lengths.items()}, (0, 1, 2, 32, 66))
    lay(tmp_path, retrained=[("initial", 45), ("cycled", 90)])
    real_run = coarse_reading.run
    monkeypatch.setattr(
        coarse_reading,
        "run",
        lambda sections, **kwargs: real_run(sections, load=lambda s, f: stand_in, **kwargs),
    )
    return tmp_path


@pytest.fixture
def retrained_command(command, monkeypatch):
    """The same, with the retrained reading given the stand-in reader too."""
    real_retrained = coarse_reading.run_retrained
    monkeypatch.setattr(
        coarse_reading,
        "run_retrained",
        lambda sections, scored, **kwargs: real_retrained(
            sections, scored, load=lambda s, f: stand_in, **kwargs
        ),
    )
    return command


PINNED_COMMAND_RESULT_HASH = "b08f17969048e1c8e4f4711d6d460b6981f6f0e260eb419a96d5a12f9180485e"

READINGS = (  # (words after the sections, the length, the results file's name)
    ([], "2026-12-18", "coarsen-read"),
    (["--length", "2026-12-20"], "2026-12-20", "coarsen-read-length-2026-12-20"),
)


def written(folder, name):
    return json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))


def test_the_command_without_retrained_gives_the_result_it_gave_before(command, capsys):
    """Pinned: the hash of the result of the whole command on built tiles with no `--length`,
    computed before the change; the command line recorded is as it was."""
    for words, length, name in READINGS:
        assert cli.main(["coarsen-read", *SECTIONS, *words]) == 0
        record = written(command, name)
        assert record["command"] == " ".join(["errorbudget coarsen-read", *SECTIONS, *words])
        assert "retrained" not in record["result"] and record["result"]["length"] == length
        assert record["output_sha256"] == output_hash(record["result"])
        if not words:
            assert record["output_sha256"] == PINNED_COMMAND_RESULT_HASH
    assert "Prediction 2" in capsys.readouterr().out


def test_with_retrained_the_scored_part_is_the_same_and_the_retrained_part_is_beside_it(
    retrained_command, capsys
):
    command = retrained_command
    for words, _length, base in READINGS:
        assert cli.main(["coarsen-read", *SECTIONS, *words]) == 0
        plain = written(command, base)
        capsys.readouterr()
        assert cli.main(["coarsen-read", *SECTIONS, *words, "--retrained"]) == 0
        more = written(command, f"{base}-retrained")
        shown = capsys.readouterr().out
        assert more["command"] == plain["command"] + " --retrained"
        scored = {k: v for k, v in more["result"].items() if k != "retrained"}
        assert scored == plain["result"]
        assert output_hash(scored) == plain["output_sha256"]
        assert more["output_sha256"] == output_hash(more["result"])
        found = more["result"]["retrained"]
        assert found["sections"]["initial"]["45"]["status"] == "read"
        assert found["sections"]["cycled"]["90"]["status"] == "read"
        assert found["sections"]["initial"]["90"] == {"status": "no model"}
        assert "Prediction 2" in shown and "retrained" in shown and "no model" in shown
        assert (command / f"{base}.json").read_text(encoding="utf-8") == json.dumps(
            plain, indent=2
        ) + "\n"  # the file of the run without --retrained was not touched


def test_a_run_with_retrained_never_takes_the_name_of_a_run_without(retrained_command):
    """With no `--length` the names are the ones `main` uses and the same with `-retrained`; with
    `--length 2026-12-20` the length is in the name, and so again `-retrained` after it."""
    command = retrained_command
    cli.main(["coarsen-read", *SECTIONS])
    cli.main(["coarsen-read", *SECTIONS, "--retrained"])
    cli.main(["coarsen-read", *SECTIONS, "--length", "2026-12-20"])
    cli.main(["coarsen-read", *SECTIONS, "--length", "2026-12-20", "--retrained"])
    assert sorted(p.name for p in command.glob("coarsen-read*.json")) == [
        "coarsen-read-length-2026-12-20-retrained.json",
        "coarsen-read-length-2026-12-20.json",
        "coarsen-read-retrained.json",
        "coarsen-read.json",
    ]


def test_with_no_length_none_is_handed_on_and_with_one_it_is_handed_to_both_readings(
    retrained_command, monkeypatch
):
    asked = []
    for name in ("run", "run_retrained"):
        real = getattr(coarse_reading, name)
        monkeypatch.setattr(
            coarse_reading,
            name,
            lambda *a, real=real, name=name, **kw: asked.append((name, kw)) or real(*a, **kw),
        )
    cli.main(["coarsen-read", *SECTIONS, "--retrained"])
    cli.main(["coarsen-read", *SECTIONS, "--retrained", "--length", "2026-12-20"])
    assert asked == [
        ("run", {}),
        ("run_retrained", {}),
        ("run", {"length": "2026-12-20"}),
        ("run_retrained", {"length": "2026-12-20"}),
    ]


def test_the_reading_with_retrained_models_uses_the_length_it_is_given(monkeypatch, tmp_path):
    """Diagonal bands that the thinning of 2026-12-18 reads at about half: the retrained reading
    measures with the named length, as the scored one does."""
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    i, j = np.mgrid[:64, :64]
    band = (i - j >= 0) & (i - j < 2) & (i + j >= 11) & (i + j < 51)
    image = np.where(band, 255, 0).astype(np.uint8)
    built_strips(monkeypatch, {s: image for s in SECTIONS}, (0,))
    lay(tmp_path, retrained=[("initial", 45)])
    totals = {}
    for length in ("2026-12-18", "2026-12-20"):
        scored = coarse_reading.run(list(SECTIONS), load=lambda s, f: stand_in, length=length)
        found = coarse_reading.run_retrained(
            ["initial"], scored, load=lambda s, f: stand_in, length=length
        )
        totals[length] = found["sections"]["initial"]["45"]["totals"]["in_grain"]["length_nm"]
    assert totals["2026-12-18"] != totals["2026-12-20"]


# ---------------------------------------------------------------- training writes a record


RECORD_FIELDS = {
    "commit",
    "uncommitted_changes",
    "command",
    "start",
    "end",
    "set_aside",
    "exit_code",
    "output_sha256",
    "result",
}


class Trained:
    """The trainer replaced by one that takes no step: the "network" is one convolution whose
    weight is the number of the run, so that each run has weights of its own, and `during` is
    called while it "trains"."""

    def __init__(self):
        self.runs = 0
        self.during = lambda: None

    def __call__(self, held_out, steps, batch, seed, pixel_nm=None):
        self.runs += 1
        self.during()
        net = torch.nn.Conv2d(1, 1, 1)
        net.weight.data.fill_(float(self.runs))
        about = {
            "held_out": held_out,
            "seed": seed,
            "steps": steps,
            "batch": batch,
            "run": self.runs,
        }
        return net, about | ({} if pixel_nm is None else {"pixel_nm": float(pixel_nm)})


@pytest.fixture
def quick(monkeypatch, tmp_path):
    """`train.run` with `train.train` replaced (`Trained`) and a card that is there; the files go
    to `tmp_path`. Its `folder` is where the models are written."""
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    real = torch
    cuda = types.SimpleNamespace(is_available=lambda: True)

    class Proxy:
        def __getattr__(self, name):
            return cuda if name == "cuda" else getattr(real, name)

    monkeypatch.setattr(train, "torch", Proxy())
    stand_in_trainer = Trained()
    monkeypatch.setattr(train, "train", stand_in_trainer)
    stand_in_trainer.folder = tmp_path / "models"
    stand_in_trainer.cuda = cuda
    return stand_in_trainer


def sha_of(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def kept_names(folder, name, ending):
    return sorted(p.name for p in folder.glob(f"{name}.*{ending}"))


def test_training_writes_a_record_with_every_field_and_the_hash_of_its_weights(quick, capsys):
    about = train.run("initial", steps=3, batch=2, seed=0)
    found = json.loads((quick.folder / "initial-seed0.json").read_text(encoding="utf-8"))
    assert set(found) >= RECORD_FIELDS
    assert found["command"] == "errorbudget train initial --steps 3 --batch 2 --seed 0"
    assert found["exit_code"] == 0 and "error" not in found and found["set_aside"] is None
    assert found["output_sha256"] == output_hash(found["result"])
    assert found["result"] == about
    weights = quick.folder / "initial-seed0.pt"
    assert about["weights"] == {"file": "initial-seed0.pt", "sha256": sha_of(weights)}
    assert about["steps"] == 3 and about["held_out"] == "initial"


def test_the_record_of_a_coarser_model_carries_the_size_in_its_name_and_command(quick):
    about = train.run("cycled", steps=2, batch=2, seed=0, pixel_nm=90)
    found = json.loads((quick.folder / "cycled-seed0-90nm.json").read_text(encoding="utf-8"))
    assert found["command"] == "errorbudget train cycled --steps 2 --batch 2 --seed 0 --pixel-nm 90"
    assert about["weights"]["file"] == "cycled-seed0-90nm.pt" and about["pixel_nm"] == 90.0
    assert about["weights"]["sha256"] == sha_of(quick.folder / "cycled-seed0-90nm.pt")


def test_a_second_training_sets_the_first_weights_aside_with_their_record(quick):
    first = train.run("initial", steps=1, batch=2, seed=0)
    old_weights = (quick.folder / "initial-seed0.pt").read_bytes()
    old_record = (quick.folder / "initial-seed0.json").read_bytes()
    earlier = (quick.folder / "initial-seed0.pt").stat().st_mtime - 3600
    os.utime(quick.folder / "initial-seed0.pt", (earlier, earlier))  # a stamp from it would differ
    second = train.run("initial", steps=1, batch=2, seed=0)
    assert first["weights"]["sha256"] != second["weights"]["sha256"]
    [kept_weights] = kept_names(quick.folder, "initial-seed0", ".pt")
    [kept_record] = kept_names(quick.folder, "initial-seed0", ".json")
    assert (quick.folder / kept_weights).read_bytes() == old_weights  # byte for byte, not deleted
    assert (quick.folder / kept_record).read_bytes() == old_record
    assert kept_weights.removesuffix(".pt") == kept_record.removesuffix(".json")  # one stamp
    now = json.loads((quick.folder / "initial-seed0.json").read_text(encoding="utf-8"))
    assert now["set_aside"] == kept_record
    assert now["result"]["weights"]["sha256"] == sha_of(quick.folder / "initial-seed0.pt")
    again = json.loads((quick.folder / kept_record).read_text(encoding="utf-8"))
    assert again["result"]["weights"]["sha256"] == sha_of(quick.folder / kept_weights)


def test_a_training_that_fails_leaves_exit_code_1_no_result_and_no_weights(quick):
    train.run("initial", steps=1, batch=2, seed=0)
    old_weights = (quick.folder / "initial-seed0.pt").read_bytes()

    def fail():
        raise MemoryError("the card ran out of memory")

    quick.during = fail
    with pytest.raises(MemoryError, match="ran out"):
        train.run("initial", steps=1, batch=2, seed=0)
    found = json.loads((quick.folder / "initial-seed0.json").read_text(encoding="utf-8"))
    assert set(found) >= RECORD_FIELDS
    assert found["exit_code"] == 1 and found["result"] is None
    assert found["error"] == "MemoryError: the card ran out of memory"
    assert not (quick.folder / "initial-seed0.pt").exists()  # nothing stands for a model
    [kept_weights] = kept_names(quick.folder, "initial-seed0", ".pt")
    assert (quick.folder / kept_weights).read_bytes() == old_weights  # the earlier one is kept


def test_training_without_a_card_refuses_before_it_sets_anything_aside(quick):
    train.run("initial", steps=1, batch=2, seed=0)
    before = {p.name: p.read_bytes() for p in quick.folder.iterdir()}
    quick.cuda.is_available = lambda: False
    with pytest.raises(RuntimeError, match="no graphics card"):
        train.run("initial", steps=1, batch=2, seed=0)
    assert {p.name: p.read_bytes() for p in quick.folder.iterdir()} == before


def test_weights_that_appear_while_a_run_trains_are_kept_not_replaced(quick):
    quick.during = lambda: (quick.folder / "initial-seed0.pt").write_bytes(b"another run's weights")
    about = train.run("initial", steps=1, batch=2, seed=0)
    [kept] = kept_names(quick.folder, "initial-seed0", ".pt")
    assert (quick.folder / kept).read_bytes() == b"another run's weights"
    assert about["weights"]["sha256"] == sha_of(quick.folder / "initial-seed0.pt")


def test_a_refused_pixel_size_writes_nothing(quick):
    with pytest.raises(ValueError, match="fixed"):
        train.run("initial", steps=1, batch=2, seed=0, pixel_nm=60)
    assert not quick.folder.exists()


# ---------------------------------------------------------------- reading a description


def recorded_description(folder, section, size, weights: bytes, **changes):
    """A description in the new form, written by the recorder itself, beside weights that `lay`
    wrote (`weights` is what they hold)."""
    name = f"{section}-seed0-{size}nm"
    result = {
        "held_out": section,
        "seed": 0,
        "pixel_nm": size,
        "weights": {"file": f"{name}.pt", "sha256": hashlib.sha256(weights).hexdigest()},
    } | changes
    return recorded(name, ["errorbudget", "train", section], lambda: result, folder / "models")


def test_a_recorded_description_is_read_and_says_it_is_recorded(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    lay(tmp_path, retrained=[("initial", 45)])
    recorded_description(tmp_path, "initial", 45, b"initial at 45")
    file, about = coarse_reading.retrained_model("initial", 45)
    assert file.name == "initial-seed0-45nm.pt"
    assert about["held_out"] == "initial" and about["pixel_nm"] == 45  # the result, not the record
    assert coarse_reading.read_description(file)[1] is True


def test_an_old_form_description_is_still_read_and_says_it_is_unrecorded(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    lay(tmp_path, retrained=[("initial", 45)])
    file, about = coarse_reading.retrained_model("initial", 45)
    assert about == {"held_out": "initial", "seed": 0, "pixel_nm": 45}
    assert coarse_reading.read_description(file) == (about, False)


@pytest.mark.parametrize("what", ["failed", "changed", "other weights"])
def test_a_recorded_description_that_does_not_hold_up_is_refused(monkeypatch, tmp_path, what):
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    lay(tmp_path, retrained=[("initial", 45)])
    description = tmp_path / "models/initial-seed0-45nm.json"
    if what == "failed":

        def stop():
            raise RuntimeError("stopped")

        with pytest.raises(RuntimeError):
            recorded("initial-seed0-45nm", ["errorbudget", "train"], stop, description.parent)
        match = "exit code 1"
    elif what == "other weights":
        recorded_description(tmp_path, "initial", 45, b"not what was trained")
        match = "weights"
    else:
        recorded_description(tmp_path, "initial", 45, b"initial at 45")
        record = json.loads(description.read_text(encoding="utf-8"))
        record["result"]["steps"] = 9  # the result is changed after it was written
        description.write_text(json.dumps(record), encoding="utf-8")
        match = "changed"
    with pytest.raises(ValueError, match=match):
        coarse_reading.retrained_model("initial", 45)


def test_the_retrained_reading_says_for_each_model_whether_its_description_is_recorded(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    built_strips(monkeypatch, {s: strip_image(48) for s in SECTIONS})
    lay(tmp_path, retrained=[("initial", 45), ("cycled", 90)])
    recorded_description(tmp_path, "cycled", 90, b"cycled at 90")
    scored = scored_by_stand_in()
    found = coarse_reading.run_retrained(["initial", "cycled"], scored, load=lambda s, f: stand_in)
    assert found["sections"]["initial"]["45"]["description"] == {
        "file": "initial-seed0-45nm.json",
        "recorded": False,
    }
    assert found["sections"]["cycled"]["90"]["description"] == {
        "file": "cycled-seed0-90nm.json",
        "recorded": True,
    }
    assert found["sections"]["cycled"]["90"]["model"]["file"] == "cycled-seed0-90nm.pt"
