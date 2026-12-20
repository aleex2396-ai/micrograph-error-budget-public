"""A built section for the tests of the crops of the published labels.

Nothing here reads a real image, label, map or model. `build` puts a made-up section, its labelled
tiles and its map file in pytest's temporary folder and points the package at them: the section's
whole image is an array of zeros of a made-up shape, the labelled tiles are arrays held in memory,
and the results folder is a temporary one.

The built section is called "initial" and is laid out like it: a top coating whose crop rows start
at 64 (so the rows 320, 576, 832 and 1,088 are those inside rows 320 to 1,536), five crop columns,
and a bottom coating made to overlap rows 320 to 1,536 on purpose, so that a crop of the bottom
coating inside those rows could be picked up by mistake.
"""

import dataclasses
from dataclasses import dataclass, field

import numpy as np

from errorbudget import cracks, paths
from errorbudget.crops import SCORE_NAMES, _file_hash, frame
from errorbudget.record import recorded

SIZE = 256
SHAPE = (2400, 1280)
ROWS = ((64, 1856), (320, 1600))
SECTION = "initial"
TILE_NUMBERS = (
    0,
    1,
    32,
)  # tile 0: rows 0-1024, columns 0-1024; 1: columns 512-1536; 32: rows 512-1536

# the crop a hand worked answer is given for: row 320, column 0, in tile 0 only
HAND = (320, 0)
HAND_LABELS = {"in_grain": 200, "hairline": 256, "open": 200, "any": 556}
HAND_SHARES = {"in_grain": 0.25, "hairline": 0.125, "open": 0.0625, "any": 0.5}
# the crop that three tiles hold, with a different mark in each: row 576, column 512
OVERLAPPED = (576, 512)


@dataclass
class Built:
    results: object
    masks: dict[int, np.ndarray]
    shares: dict[tuple[int, int], dict[str, float]]
    wanted: list[tuple[int, int]]  # (row, column) of the crops the set must hold, in frame order
    asked: list = field(default_factory=list)  # what the stand-ins for the readers were asked


def _empty() -> np.ndarray:
    return np.zeros((3, 1024, 1024), bool)


def tile_masks() -> dict[int, np.ndarray]:
    """The built labels of tiles 0, 1 and 32, in tile coordinates."""
    masks = {n: _empty() for n in TILE_NUMBERS}
    m = masks[0]
    # the hand worked crop: rows 320-575, columns 0-255 of the section (tile 0 starts at 0, 0)
    m[0, 330:340, 10:30] = True  # in_grain: 10 x 20 = 200
    m[2, 330:340, 20:40] = True  # open: 200, overlapping the in_grain mark on 10 x 10 = 100
    m[1, 400, 0:256] = True  # hairline: 256
    # the crop held by three tiles: rows 576-831, columns 512-767
    m[0, 600:610, 520:530] = True  # tile 0 marks 100 pixels of in_grain here
    masks[1][2, 600:620, 8:18] = True  # tile 1 (columns start at 512): 200 pixels of open
    masks[32][1, 64:74, 520:530] = True  # tile 32 (rows start at 512): 100 pixels of hairline
    return masks


def map_shares(seed: int = 5) -> dict[tuple[int, int], dict[str, float]]:
    """The share each built top crop is marked as, by class, in multiples of 1/64 (so exact)."""
    rng = np.random.default_rng(seed)
    shares = {}
    for crop in frame(SECTION, SIZE, shape=SHAPE, rows=ROWS, coatings=("top",)):
        one = {name: float(rng.integers(0, 9)) / 64 for name in ("in_grain", "hairline", "open")}
        one["any"] = min(1.0, one["in_grain"] + one["hairline"] + one["open"])
        shares[(crop.row, crop.col)] = one
    shares[HAND] = dict(HAND_SHARES)
    return shares


def write_map(
    results, shares, section=SECTION, model_file=None, size=SIZE, drop=None, sha256=None, model=True
):
    """The results file `errorbudget map` writes, built; `drop` is a crop (row, column) left out.

    A few bytes stand in for the section's seed-0 model file (`model=False` leaves it out) and the
    map records their hash, unless `sha256` says another."""
    model_file = f"{section}-seed0.pt" if model_file is None else model_file
    stand_in = paths.model_file(section, 0, results=results)
    if model:
        stand_in.parent.mkdir(parents=True, exist_ok=True)
        stand_in.write_bytes(f"stand-in for the model of the {section} section".encode())
    crops = []
    for crop in frame(SECTION, SIZE, shape=SHAPE, rows=ROWS, coatings=("top", "bottom")):
        if drop is not None and (crop.row, crop.col) == drop and crop.coating == "top":
            continue
        # the bottom coating's crops, whose rows repeat the top coating's, are marked unlike them
        one = (
            dict.fromkeys(SCORE_NAMES, 0.75)
            if crop.coating == "bottom"
            else shares.get((crop.row, crop.col), dict.fromkeys(SCORE_NAMES, 0.0))
        )
        crops.append({"coating": crop.coating, "row": crop.row, "col": crop.col, **one})
    result = {
        "section": section,
        "size": size,
        "model": {
            "file": model_file,
            "sha256": sha256 or (_file_hash(stand_in) if model else "0" * 64),
        },
        "marked_above": 0.5,
        "crops": crops,
    }
    recorded(f"map-{section}", ["errorbudget", "map", section], lambda: result, results)


def build(tmp_path, monkeypatch, **map_options) -> Built:
    """Point the package at the built section, tiles and map. Returns what to compare with."""
    results = tmp_path / "results"
    monkeypatch.setattr(paths, "RESULTS", results)
    monkeypatch.setattr(cracks, "panorama", lambda section: np.zeros(SHAPE, np.uint8))
    for name in cracks.SECTIONS:  # the three sections are laid out alike
        monkeypatch.setitem(
            cracks.SECTIONS, name, dataclasses.replace(cracks.SECTIONS[name], coatings=ROWS)
        )
    masks = tile_masks()
    built = Built(results, masks, map_shares(), [])
    monkeypatch.setattr(cracks, "tiles", lambda name: [cracks.Tile(name, n) for n in TILE_NUMBERS])

    def tile_mask(tile):
        built.asked.append(tile.number)
        return masks[tile.number]

    monkeypatch.setattr(cracks, "tile_mask", tile_mask)
    for name in cracks.SECTIONS:
        write_map(results, built.shares, name, **(map_options if name == SECTION else {}))
    inside = [
        (c.row, c.col)
        for c in frame(SECTION, SIZE, coatings=("top",))
        if c.row >= 320 and c.row + SIZE <= 1536
    ]
    # the two crops of column 1024 at rows 832 and 1088 are held by no built tile
    built.wanted = [rc for rc in inside if not (rc[1] == 1024 and rc[0] >= 832)]
    return built
