"""Known answers for how often real and drawn cracks are still found under each image condition.

No trained weights and no graphics card: the model is a function that marks dark pixels, and the
tiles are built. Two kinds of built tile are used. In the first the drawing is a stand-in that
paints a strip of a known width at a known column, so that every share found can be worked out by
hand; in the second the real drawing code (`place.copy_of`, `place.rooted_crack`,
`implant.implant`) draws on a tile with dark margins, and the tests compare what is found with the
arithmetic of `detect.run` as it was before this module existed. Only a test marked so imports
PyTorch, and only to run `detect.run` itself with a stand-in network.
"""

import dataclasses
import json
import subprocess
import sys

import numpy as np
import pytest
from test_coarse_reading import at_pixel, built, lay_models
from test_tables import lay_results

from errorbudget import cli, coarse_reading, cracks, degrade, detection, paths
from errorbudget.appearance import Blur, Look, Trace
from errorbudget.coarse_reading import limit, read_conditions, tile_seed
from errorbudget.cracks import Tile
from errorbudget.degrade import COARSEN, Condition, Step
from errorbudget.implant import Drawn, Line, boundary_cost, draw
from errorbudget.place import Place, real_widths, room_around

NATIVE = 20.0


def single(name: str, *steps: tuple[str, float]) -> Condition:
    return Condition(name, tuple(Step(function, strength) for function, strength in steps))


def dark_lines(image) -> np.ndarray:
    """Marks grey below 60 as class 0 only: a reader of dark lines."""
    image = np.asarray(image, dtype=float)
    nothing = np.zeros(image.shape, bool)
    return np.stack([image < 60, nothing, nothing])


@dataclasses.dataclass(frozen=True)
class Plain(Look):
    """A look that reads a width as the darkness it is given: a trace's width is its `dark`."""

    def width(self, summed):
        return summed


LOOK = Plain(Blur(0.9, 2.2, 0.4), -0.28)


def trace(tile: Tile, column: float, width: float, top: int = 6, bottom: int = 58) -> Trace:
    """A real crack along a column, from row `top` to row `bottom`, of one width all along."""
    rows = np.arange(top, bottom + 1, dtype=float)
    n = len(rows)
    points = np.c_[rows, np.full(n, column + (width - 1) / 2)]
    return Trace(tile, "in_grain", points, np.full(n, width), np.zeros((n, 1)), np.full(n, width))


# ---------------------------------------------------------------- the first kind of built tile
# A tile 64 rows by 160 columns of grey 200. Real strips of grey 0, 2, 4 and 8 wide, start at the
# columns 8, 20 and 32; the copied cracks are stand-ins at the columns 48, 60 and 72 and the cracks
# on a new path at 92, 104 and 116. Every start is a multiple of 4, so each lies on whole blocks
# of four columns. The drawing paints nothing but those strips and uses no random number.

STRIPS = ((8, 2), (20, 4), (32, 8))
COPIED = {2.0: 48, 4.0: 60, 8.0: 72}
NEW = {2.0: 92, 4.0: 104, 8.0: 116}


def strip_image() -> np.ndarray:
    image = np.full((64, 160), 200, np.uint8)
    for start, width in STRIPS:
        image[:, start : start + width] = 0
    return image


def standing_drawing(column: int, width: float) -> Drawn:
    n = 53
    points = np.c_[np.arange(6.0, 6.0 + n), np.full(n, column + (width - 1) / 2)]
    return draw([Line(points, np.full(n, width))], (64, 160))


def stand_ins(monkeypatch, tiles: dict[tuple[str, int], list[tuple[float, float]]], images=None):
    """Built tiles, with the stand-in drawing. `tiles` gives each tile's real strips as (column,
    width); `images` the picture of the tile (the strips by default)."""
    for section in {s for s, _ in tiles}:
        at_pixel(monkeypatch, section, NATIVE)
    tile_list = [Tile(s, n) for s, n in tiles]
    pictures = {}
    for (section, number), strips in tiles.items():
        image = np.full((64, 160), 200, np.uint8)
        for start, width in strips:
            image[:, int(start) : int(start) + int(width)] = 0
        pictures[(section, number)] = image if images is None else images[(section, number)]
    found = {
        s: [trace(t, c, w) for t in tile_list if t.section == s for c, w in tiles[(s, t.number)]]
        for s in {t.section for t in tile_list}
    }
    monkeypatch.setattr(detection, "traces", lambda section: (found[section], LOOK))
    monkeypatch.setattr(detection, "match_look", lambda traced, look: look)
    monkeypatch.setattr(detection, "particle_level", lambda section: 200.0)
    monkeypatch.setattr(
        cracks, "tile_image", lambda t, labels="assisted": pictures[(t.section, t.number)]
    )
    monkeypatch.setattr(
        cracks, "tile_mask", lambda t, labels="assisted": np.zeros((3, 64, 160), bool)
    )
    monkeypatch.setattr(
        detection,
        "place",
        lambda t: Place(
            t, pictures[(t.section, t.number)], np.zeros((64, 160)), np.zeros((64, 160))
        ),
    )

    def copy(t, where, rng, middle=None):
        return standing_drawing(COPIED[float(real_widths(t).mean())], float(real_widths(t).mean()))

    def new(kind, widths, where, rng):
        return standing_drawing(NEW[float(widths.mean())], float(widths.mean()))

    def paint(image, drawn, look, rng, ragged=0.25, levels=None):
        return np.where(drawn.mask, 0, image).astype(np.uint8)

    monkeypatch.setattr(detection, "copy_of", copy)
    monkeypatch.setattr(detection, "rooted_crack", new)
    monkeypatch.setattr(detection, "implant", paint)


def world(monkeypatch, section: str = "initial", number: int = 0) -> Tile:
    stand_ins(monkeypatch, {(section, number): list(STRIPS)})
    return Tile(section, number)


COARSEN4 = single("coarsen-4", (COARSEN, 4 * NATIVE))
STRIPE_LINES = ("real", "copied", "new")
UNDRAWN = ("copied, undrawn", "new, undrawn")


def read_strips(monkeypatch, conditions, pixel_sizes, seed=0, mark=dark_lines, **more):
    world(monkeypatch)
    return detection.found_under("initial", mark, conditions, pixel_sizes, seed, **more)


def by_width(found: dict) -> dict[float, dict[str, list[float]]]:
    """The shares found of each crack of the built tile by its width: {width: {line: [shares]}}."""
    out: dict = {}
    for row in found["cracks"]:
        out[row["gap"]] = row["found"]
    return out


# ---------------------------------------------------------------- 1: drawn first, then the picture


def test_at_full_sharpness_every_strip_is_found_and_coarsening_by_four_loses_the_thin_one(
    monkeypatch,
):
    # Strip 2 shares its block of four columns with grey 200 (block mean 100, above 60) and the
    # blocks beside it are 200: nothing is marked within 3 px of it. Strip 4 is one block of 0
    # between two of 200; enlarged, the columns 21 and 22 are 25 and are marked. Strip 8 is two
    # blocks of 0, marked on the columns 33 to 38. The copied and the new strips lie on blocks
    # in the same way, and the drawing is done before the picture is coarsened, so a strip of 2
    # is lost and the others are kept for every line.
    found = read_strips(monkeypatch, [COARSEN4], [4 * NATIVE])
    shares = by_width(found)
    assert set(shares) == {2.0, 4.0, 8.0}
    for width, kept in ((2.0, 0.0), (4.0, 1.0), (8.0, 1.0)):
        for line in STRIPE_LINES:
            assert shares[width][line] == [1.0, kept, kept], (width, line)
        for line in UNDRAWN:  # nothing is there before something is drawn
            assert shares[width][line] == [0.0, 0.0, 0.0], (width, line)


def test_the_ratio_and_whether_it_holds_follow_from_the_shares_found(monkeypatch):
    summary = read_strips(monkeypatch, [COARSEN4], [4 * NATIVE])["found"]
    for line in STRIPE_LINES:
        thin = summary[line]["1.5 to 2.5 px"]  # the strip of 2: found at full sharpness only
        assert thin["conditions"]["coarsen-4"]["found"] == 0.0
        assert thin["conditions"]["coarsen-4"]["ratio"] == 0.0
        assert thin["conditions"]["coarsen-4"]["holds"] is False
        wide = summary[line]["4 to 99 px"]  # the strips of 4 and 8: both kept
        assert wide["conditions"]["coarsen-4"]["found"] == 1.0
        assert wide["conditions"]["coarsen-4"]["holds"] is True
        every = summary[line]["0 to 99 px"]  # two of three
        assert every["cracks"] == 3
        assert every["conditions"]["coarsen-4"]["ratio"] == pytest.approx(2 / 3)
        assert every["conditions"]["coarsen-4"]["holds"] is False
        assert every["full_sharpness"]["found"] == 1.0
    luck = summary["new, undrawn"]["0 to 99 px"]
    assert luck["full_sharpness"]["found"] == 0.0
    assert luck["conditions"]["coarsen-4"]["ratio"] is None  # no ratio where the mean is zero


def test_a_pixel_size_gives_what_the_condition_that_only_coarsens_gives(monkeypatch):
    found = read_strips(monkeypatch, [COARSEN4], [4 * NATIVE])
    for klass in found["found"]["real"]:
        for line in found["found"]:
            entry = found["found"][line][klass]
            assert entry["pixel_nm"]["80"] == entry["conditions"]["coarsen-4"]


def test_the_picture_is_drawn_into_before_the_condition_is_applied(monkeypatch):
    # What the reader is handed for a drawn crack is the picture with the crack drawn in at full
    # sharpness, coarsened as a whole: not the coarsened picture with a sharp crack painted on it.
    world(monkeypatch)
    seen = []

    def spy(image):
        seen.append(np.array(image, dtype=float))
        return dark_lines(image)

    detection.found_under("initial", spy, [COARSEN4], [], 0)
    # per step the reader is handed the tile, then for each of the three cracks the tile with its
    # copied crack and the tile with its crack on a new path: seven pictures; the first crack is
    # the strip of 2
    plain, copied, new = seen[7], seen[8], seen[9]  # the second step, the first crack
    sharp = np.where(standing_drawing(48, 2.0).mask, 0, strip_image()).astype(np.uint8)
    expected = coarse_reading.at_pixel_size(sharp, 4.0, "average")
    assert np.array_equal(copied, expected)
    assert copied[6:59, 48:52].min() > 60  # a painted-on-after crack would be black here
    assert np.array_equal(plain, coarse_reading.at_pixel_size(strip_image(), 4.0, "average"))
    assert not np.array_equal(copied, new)


# ---------------------------------------------------------------- the picture handed to the reader


def noisy_world(monkeypatch):
    stand_ins(monkeypatch, {("initial", 0): list(STRIPS)})


CONDITIONS = [
    single("blur-1", ("blur", 1)),
    single("noise-10", ("noise", 10)),
    single("coarsen-45+noise-10", (COARSEN, 45), ("noise", 10)),
]


def test_the_reader_is_handed_what_read_conditions_hands_for_three_conditions_and_two_sizes(
    monkeypatch,
):
    noisy_world(monkeypatch)
    ours: list[np.ndarray] = []

    def spy_ours(image):
        ours.append(np.array(image, dtype=float))
        return dark_lines(image)

    sizes = [45.0, 80.0]
    detection.found_under("initial", spy_ours, CONDITIONS, sizes, 7)
    steps = 1 + len(CONDITIONS) + len(sizes)
    plains = ours[::7][:steps]  # the tile as read at each step: the first of its seven pictures
    theirs: list[np.ndarray] = []

    def spy_theirs(image):
        theirs.append(np.array(image, dtype=float))
        return dark_lines(image)

    built(monkeypatch, {"initial": strip_image()}, numbers=(0,))
    read_conditions("initial", spy_theirs, CONDITIONS, 7)
    assert len(theirs) == 1 + len(CONDITIONS)
    for mine, handed in zip(plains[: 1 + len(CONDITIONS)], theirs, strict=True):
        assert np.array_equal(mine, handed)
    for size, mine in zip(sizes, plains[1 + len(CONDITIONS) :], strict=True):
        expected = coarse_reading.at_pixel_size(strip_image(), size / NATIVE, "average")
        assert np.array_equal(mine, expected)
    # a drawn tile is handed the same way: the same condition, the same noise
    drawn_tile = ours[1]  # full sharpness, the copied crack of strip 2 drawn in
    assert drawn_tile[6:59, 48:50].max() == 0
    for k, condition in enumerate(CONDITIONS):
        got = ours[7 * (k + 1) + 1]
        again, _ = coarse_reading._under(
            np.where(standing_drawing(48, 2.0).mask, 0, strip_image()).astype(np.uint8),
            condition,
            tile_seed(7, Tile("initial", 0)),
            NATIVE,
        )
        assert np.array_equal(got, again)


# ---------------------------------------------------------------- 2: the seed and the tile


def read_tiles(monkeypatch, tiles: dict, conditions, seed=3) -> dict[int, list[np.ndarray]]:
    """What the reader is handed for each tile, by tile number, in the order it was handed."""
    stand_ins(monkeypatch, tiles)
    current: list[int] = []
    real = detection.place

    def noted(tile):
        current.append(tile.number)
        return real(tile)

    monkeypatch.setattr(detection, "place", noted)
    handed: dict[int, list[np.ndarray]] = {}

    def spy(image):
        handed.setdefault(current[-1], []).append(np.array(image))
        return dark_lines(image)

    detection.found_under("initial", spy, conditions, [], seed)
    return handed


TILE_A = {("initial", 0): [(8, 2), (20, 4), (32, 8)]}
TILE_B = {("initial", 2): [(12, 4), (24, 4), (40, 8)]}


def test_the_drawn_crack_and_the_noise_of_a_tile_do_not_depend_on_the_other_tiles(monkeypatch):
    noisy = [single("noise-20", ("noise", 20))]
    alone = read_tiles(monkeypatch, TILE_A, noisy)
    both = read_tiles(monkeypatch, {**TILE_A, **TILE_B}, noisy)
    other_first = read_tiles(monkeypatch, {**TILE_B, **TILE_A}, noisy)
    only_b = read_tiles(monkeypatch, TILE_B, noisy)
    assert set(alone) == {0} and set(only_b) == {2} and set(both) == {0, 2}
    for result in (both, other_first):
        assert len(result[0]) == len(alone[0])
        assert all(np.array_equal(a, b) for a, b in zip(result[0], alone[0], strict=True))
        assert all(np.array_equal(a, b) for a, b in zip(result[2], only_b[2], strict=True))
    # the noise of the two tiles is not the same noise
    assert not np.array_equal(both[0][1] - both[0][0], both[2][1] - both[2][0])


def test_two_runs_with_one_seed_are_equal_field_for_field_and_another_seed_gives_other_noise(
    monkeypatch,
):
    noisy = [single("noise-20", ("noise", 20)), single("stripes-10", ("stripes", 10))]
    world(monkeypatch)
    pictures: dict[int, list[np.ndarray]] = {}

    def run(seed: int) -> dict:
        pictures[seed] = []

        def spy(image):
            pictures[seed].append(np.array(image))
            return dark_lines(image)

        return detection.found_under("initial", spy, noisy, [45.0], seed)

    first, again, other = run(11), run(11), run(12)
    assert first == again
    assert json.dumps(first, sort_keys=True) == json.dumps(again, sort_keys=True)
    assert first["seed"] == 11 and other["seed"] == 12
    same = [np.array_equal(a, b) for a, b in zip(pictures[11], pictures[12], strict=True)]
    assert any(same) and not all(same)  # full sharpness and the size are the same; the noise is not


def test_a_conditions_noise_is_the_seed_of_the_tile_and_does_not_depend_on_the_conditions_read(
    monkeypatch,
):
    noisy = [single("noise-20", ("noise", 20))]
    more = [single("blur-1", ("blur", 1)), *noisy, single("stripes-10", ("stripes", 10))]
    alone = read_tiles(monkeypatch, TILE_A, noisy)
    with_others = read_tiles(monkeypatch, TILE_A, more)
    # per step seven pictures: the tile, then for each of three cracks its copied and its new one
    for k in range(7):  # noise-20 is the second step alone and the third with the others
        assert np.array_equal(alone[0][7 + k], with_others[0][14 + k])
    assert len(alone[0]) == 2 * 7 and len(with_others[0]) == 4 * 7


# ---------------------------------------------------------------- 3: pooled over the sections


def row(gap: float, *shares: float, line: str = "real") -> dict:
    return {"tile": 0, "kind": "in_grain", "gap": gap, "found": {line: list(shares)}}


def section(rows: list[dict], standing: int | None = None) -> dict:
    return {
        "conditions_read": ["c"],
        "pixel_nm": [],
        "cracks": rows,
        "cracks_standing_alone": len(rows) if standing is None else standing,
    }


def test_pooled_means_over_two_sections_are_means_over_all_cracks_not_means_of_section_means():
    one = section([row(3.0, 1.0, 1.0)])  # one crack, always found
    three = section([row(3.0, 0.0, 0.0), row(3.0, 0.0, 0.0), row(3.0, 0.0, 0.0)])  # three, never
    both = detection.pooled({"initial": one, "cycled": three})
    mean = both["found"]["real"]["0 to 99 px"]
    assert mean["cracks"] == 4
    assert mean["full_sharpness"]["found"] == 0.25  # 1 of 4 cracks; the mean of the means is 0.5
    assert mean["full_sharpness"]["found"] != (1.0 + 0.0) / 2
    # the standard error is that of the four cracks together: sd 0.433 over root 4
    assert mean["full_sharpness"]["error"] == pytest.approx(np.std([1, 0, 0, 0]) / 2)
    # at the condition: the one crack is found half the time, the three still not at all
    alone = detection.pooled({"initial": section([row(3.0, 1.0, 0.5)])})
    assert alone["found"]["real"]["0 to 99 px"]["conditions"]["c"]["ratio"] == 0.5
    assert both["sections"] == ["initial", "cycled"]
    assert both["cracks_standing_alone"] == 4 and both["cracks_read"] == 4


def test_pooling_adds_the_sections_in_the_order_of_the_project_and_needs_the_same_grid():
    one, two = section([row(3.0, 1.0, 1.0)]), section([row(1.0, 0.0, 0.0)])
    assert detection.pooled({"cycled": two, "initial": one}) == detection.pooled(
        {"initial": one, "cycled": two}
    )
    other = dict(two, conditions_read=["d"])
    with pytest.raises(ValueError, match="same"):
        detection.pooled({"initial": one, "cycled": other})


def test_the_pooled_total_over_two_read_sections_is_made_from_their_cracks(monkeypatch, tmp_path):
    # the initial section holds the strips 2, 4 and 8; the cycled one a strip of 2 only. Coarsening
    # by 4 loses strip 2 in both: found 2 of 3 and 0 of 1 are 2 of 4 together, not (2/3 + 0) / 2.
    stand_ins(monkeypatch, {("initial", 0): list(STRIPS), ("cycled", 0): [(8, 2)]})
    monkeypatch.setattr(paths, "RESULTS", tmp_path / "results")
    lay_models(tmp_path / "results")
    found = detection.run_detection(
        ["initial", "cycled"], 0, load=lambda s, f: dark_lines, conditions=[COARSEN4], pixel_nm=[]
    )
    over = found["over_sections"]
    every = over["found"]["real"]["0 to 99 px"]
    assert every["cracks"] == 4
    assert every["full_sharpness"]["found"] == 1.0
    assert every["conditions"]["coarsen-4"]["found"] == 0.5
    assert every["conditions"]["coarsen-4"]["holds"] is False
    assert found["sections"]["initial"]["found"]["real"]["0 to 99 px"]["cracks"] == 3
    assert found["sections"]["cycled"]["found"]["real"]["0 to 99 px"]["cracks"] == 1
    assert over["sections"] == ["initial", "cycled"]
    for name in ("initial", "cycled"):
        assert found["sections"][name]["model"]["file"] == f"{name}-seed0.pt"
        assert len(found["sections"][name]["model"]["sha256"]) == 64


# ---------------------------------------------------------------- 4: no ratio, and the band edge


def test_a_kind_whose_mean_at_full_sharpness_is_zero_has_no_ratio_and_does_not_hold():
    rows = [row(3.0, 0.0, 0.0, line="new, undrawn"), row(3.0, 0.0, 1.0, line="new, undrawn")]
    entry = detection.summarise(rows, ["c"], [])["new, undrawn"]["0 to 99 px"]
    assert entry["full_sharpness"]["found"] == 0.0
    assert entry["conditions"]["c"] == {
        "found": 0.5,
        "error": 0.5 / np.sqrt(2),
        "ratio": None,
        "holds": False,
    }


def test_a_ratio_of_exactly_three_quarters_and_one_and_a_quarter_hold_and_just_outside_does_not():
    def at(*values: float) -> dict:
        rows = [row(3.0, 1.0, v) for v in values]
        return detection.summarise(rows, ["c"], [])["real"]["0 to 99 px"]["conditions"]["c"]

    assert at(1.0, 1.0, 1.0, 0.0)["ratio"] == 0.75  # 3 of 4
    assert at(1.0, 1.0, 1.0, 0.0)["holds"] is True
    assert at(1.0, 1.0, 0.0, 0.0)["holds"] is False  # 0.5

    full = [row(3.0, 0.8, 1.0), row(3.0, 0.8, 1.5)]  # mean 0.8 at full sharpness; 1.25 at c
    entry = detection.summarise(full, ["c"], [])["real"]["0 to 99 px"]["conditions"]["c"]
    assert entry["ratio"] == pytest.approx(1.5625)
    big = detection.summarise([row(3.0, 0.8, 1.0)], ["c"], [])["real"]["0 to 99 px"]
    assert big["conditions"]["c"]["ratio"] == 1.25 and big["conditions"]["c"]["holds"] is True
    just = detection.summarise([row(3.0, 0.8, 1.0001)], ["c"], [])["real"]["0 to 99 px"]
    assert just["conditions"]["c"]["holds"] is False


def test_a_line_with_no_cracks_in_a_class_has_no_entry_for_the_class():
    summary = detection.summarise([row(3.0, 1.0, 1.0)], ["c"], [])
    assert list(summary["real"]) == ["2.5 to 4 px", "0 to 99 px"]
    assert list(summary) == ["real"]


# ---------------------------------------------------------------- 5: the limit is the limit


def test_the_limit_over_the_pixel_sizes_is_coarse_readings_limit_on_the_same_list():
    # four cracks; the mean at full sharpness is 1, then at the sizes: 0.75 (the edge: holds), 1.0,
    # 0.5 (out), 1.0 (back inside the band: does not move the limit), 1.25 (the other edge), 0.25
    sizes = [32.0, 45.0, 64.0, 90.0, 128.0, 180.0]
    means = [1.0, 0.75, 1.0, 0.5, 1.0, 1.25, 0.25]
    rows = [row(3.0, *means) for _ in range(4)]
    entry = detection.summarise(rows, [], sizes)["real"]["0 to 99 px"]
    assert entry["limit"]["index"] == limit(means) == 2
    assert entry["limit"]["pixel_nm"] == "45"
    assert [entry["pixel_nm"][f"{p:g}"]["holds"] for p in sizes] == [
        True,
        True,
        False,
        True,
        True,
        False,
    ]


@pytest.mark.parametrize(
    "means", [[1.0, 0.5, 1, 1, 1, 1, 1], [1.0, 1, 1, 1, 1, 1, 1], [0.0, 1, 1, 1, 1, 1, 1]]
)
def test_the_limit_is_full_sharpness_the_last_size_or_none_as_coarse_reading_says(means):
    sizes = [32.0, 45.0, 64.0, 90.0, 128.0, 180.0]
    rows = [row(3.0, *means) for _ in range(2)]
    entry = detection.summarise(rows, [], sizes)["real"]["0 to 99 px"]
    expected = limit(means)
    assert entry["limit"]["index"] == expected
    label = None if expected is None else ["full sharpness", *(f"{p:g}" for p in sizes)][expected]
    assert entry["limit"]["pixel_nm"] == label


# ---------------------------------------------------------------- 6: the stored section, no model


def test_the_stored_section_is_refused_by_every_function_before_anything_is_read(monkeypatch):
    def nothing_may_be_read(*args, **kwargs):
        raise AssertionError("something of the stored section was read")

    monkeypatch.setattr(detection, "traces", nothing_may_be_read)
    monkeypatch.setattr(cracks, "tile_mask", nothing_may_be_read)
    monkeypatch.setattr(cracks, "tile_image", nothing_may_be_read)
    for call in (
        lambda: detection.found_under("stored", dark_lines, [], [], 0),
        lambda: detection.run_detection(["initial", "stored"], 0),
        lambda: detection.run_detection(["stored"], 0, layout_only=True),
        lambda: detection.layouts(["stored"]),
        lambda: detection.layout("stored", {}),
        lambda: detection.check_request(["stored"], 0),
    ):
        with pytest.raises(ValueError, match="stored section is refused"):
            call()


def test_the_command_refuses_the_stored_section_with_a_sentence_and_records_nothing(
    monkeypatch, tmp_path, capsys
):
    from errorbudget import record

    monkeypatch.setattr(paths, "RESULTS", tmp_path)

    def must_not_be_called(*args, **kwargs):
        raise AssertionError("something was read or recorded")

    monkeypatch.setattr(record, "recorded", must_not_be_called)
    monkeypatch.setattr(detection, "traces", must_not_be_called)
    monkeypatch.setattr(coarse_reading, "load_reader", must_not_be_called)
    for words in (["stored"], ["initial", "stored"], ["stored", "--layout-only"]):
        assert cli.main(["detect-conditions", *words]) == 1
        message = capsys.readouterr().err
        assert "stored section is refused" in message and "analysis-plan" in message
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("words", [["initial", "initial"], ["initial", "--seed", "-1"]])
def test_the_command_refuses_a_section_named_twice_and_a_negative_seed_before_recording(
    monkeypatch, tmp_path, capsys, words
):
    from errorbudget import record

    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    monkeypatch.setattr(record, "recorded", lambda *a, **k: pytest.fail("recorded"))
    assert cli.main(["detect-conditions", *words]) == 1
    assert capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def raising(section, file):
    raise AssertionError("a model was asked for")


def test_layout_only_loads_no_model_and_names_none(monkeypatch, tmp_path):
    stand_ins(monkeypatch, {("initial", 0): list(STRIPS), ("cycled", 0): [(8, 2)]})
    monkeypatch.setattr(paths, "RESULTS", tmp_path / "nothing-here")  # no model file, no folder
    found = detection.run_detection(["initial", "cycled"], 0, load=raising, layout_only=True)
    assert set(found) == {"seed", "layout", "plan"}
    assert found["layout"]["initial"]["cracks_standing_alone"] == 3
    assert found["layout"]["cycled"]["cracks_standing_alone"] == 1
    assert not (tmp_path / "nothing-here").exists()


def test_the_command_with_layout_only_prints_the_counts_loads_no_model_and_writes_nothing(
    monkeypatch, tmp_path, capsys
):
    from errorbudget import record

    stand_ins(monkeypatch, {("initial", 0): list(STRIPS), ("cycled", 0): [(8, 2)]})
    monkeypatch.setattr(paths, "RESULTS", tmp_path / "results")
    monkeypatch.setattr(coarse_reading, "load_reader", raising)
    monkeypatch.setattr(record, "recorded", lambda *a, **k: pytest.fail("recorded"))
    assert cli.main(["detect-conditions", "initial", "cycled", "--layout-only"]) == 0
    shown = capsys.readouterr().out
    # initial: strips of 2, 4 and 8 are below 1.5: 0; 1.5 to 2.5: 1; 2.5 to 4: 0; 4 or wider: 2
    assert (
        "initial: 1 tiles, 3 cracks (all widths 3, below 1.5 px 0, 1.5 to 2.5 px 1, "
        "2.5 to 4 px 0, 4 px or wider 2)"
    ) in shown
    assert "cycled: 1 tiles, 1 cracks (all widths 1, below 1.5 px 0, 1.5 to 2.5 px 1" in shown
    assert "4 cracks x 3 readings x 25 conditions and sizes x 0.24 s = 72 s" in shown
    assert "every crack that stands alone is read (share 1)" in shown
    assert "errorbudget detect-conditions initial cycled --seed 0" in shown
    assert not (tmp_path / "results").exists()


def test_the_command_records_through_the_recorder_under_its_own_name(monkeypatch, tmp_path, capsys):
    stand_ins(monkeypatch, {("initial", 0): list(STRIPS)})
    monkeypatch.setattr(paths, "RESULTS", tmp_path / "results")
    lay_models(tmp_path / "results", ["initial"])
    monkeypatch.setattr(coarse_reading, "load_reader", lambda section, file: dark_lines)
    monkeypatch.setattr(detection.degrade, "conditions", lambda: (COARSEN4,))
    assert cli.main(["detect-conditions", "initial", "--seed", "4"]) == 0
    written = json.loads((tmp_path / "results" / "detect-conditions.json").read_text("utf-8"))
    assert written["exit_code"] == 0
    assert written["command"] == "errorbudget detect-conditions initial --seed 4"
    assert written["result"]["seed"] == 4
    assert list(written["result"]["sections"]) == ["initial"]
    assert written["result"]["sections"]["initial"]["model"]["file"] == "initial-seed0.pt"
    assert "Share of cracks found, initial together" in capsys.readouterr().out


# ---------------------------------------------------------------- 7: the share of the cracks


def test_every_crack_is_read_when_the_estimate_does_not_pass_two_hours_and_a_share_when_it_does():
    # 3 readings x 25 steps x 0.24 s = 18 s a crack; two hours are 7200 s, so 400 cracks exactly
    assert detection.GRID_STEPS == 25 == 1 + len(degrade.conditions()) + len(degrade.PIXEL_NM)
    assert detection.estimated_seconds(400) == 7200.0
    whole = detection.reading_plan({"initial": 250, "cycled": 150})
    assert whole["share_taken"] is False and whole["cracks_read"] == {"initial": 250, "cycled": 150}
    assert whole["share"] == 1.0 and whole["estimate_seconds"] == 7200.0
    taken = detection.reading_plan({"initial": 251, "cycled": 150})  # 401: a second over
    assert taken["share_taken"] is True
    assert sum(taken["cracks_read"].values()) == 400
    assert taken["share"] == 400 / 401
    assert taken["estimate_seconds_read"] == 7200.0 and taken["estimate_seconds"] == 401 * 18.0


def test_the_cracks_read_are_shared_among_the_sections_by_their_numbers():
    plan = detection.reading_plan({"initial": 1200, "cycled": 800})  # 2000: a fifth is read
    assert plan["cracks_read"] == {"initial": 240, "cycled": 160}
    assert plan["share"] == 0.2
    odd = detection.reading_plan({"initial": 1001, "cycled": 999})  # 200.2 and 199.8
    assert odd["cracks_read"] == {"initial": 200, "cycled": 200}  # the larger remainder is taken
    third = detection.reading_plan({"initial": 1000, "cycled": 600, "stored": 401})  # 2001
    assert sum(third["cracks_read"].values()) == 400
    none = detection.reading_plan({"initial": 0, "cycled": 0})
    assert none["cracks_read"] == {"initial": 0, "cycled": 0} and none["share"] is None


def test_the_same_cracks_are_read_under_every_condition_and_the_share_stated_is_read_over_alone(
    monkeypatch,
):
    stand_ins(monkeypatch, {("initial", 0): list(STRIPS), ("initial", 2): [(12, 4), (24, 4)]})
    conditions = [single("blur-1", ("blur", 1)), COARSEN4]
    found = detection.found_under("initial", dark_lines, conditions, [45.0], 5, read=3)
    assert found["cracks_standing_alone"] == 5 and found["cracks_read"] == 3
    assert found["share_read"] == 3 / 5
    assert len(found["cracks"]) == 3
    for crack in found["cracks"]:  # each crack read has every step: one share for each of the 5
        for shares in crack["found"].values():
            assert len(shares) == 1 + 2 + 1
    # which three: taken by the seed, and the same every time, whatever else is read
    assert detection.chosen("initial", 5, 3, 5) == detection.chosen("initial", 5, 3, 5)
    again = detection.found_under("initial", dark_lines, conditions[:1], [], 5, read=3)
    assert [(r["tile"], r["gap"]) for r in again["cracks"]] == [
        (r["tile"], r["gap"]) for r in found["cracks"]
    ]
    whole = detection.found_under("initial", dark_lines, conditions, [45.0], 5)
    assert whole["cracks_read"] == 5 and whole["share_read"] == 1.0
    kept = {(r["tile"], r["gap"]): r for r in whole["cracks"]}
    for crack in found["cracks"]:  # what a read crack gets does not depend on the others read
        assert kept[(crack["tile"], crack["gap"])] == crack


def test_which_cracks_are_taken_depends_on_the_seed_and_the_section_and_is_without_repeats():
    picks = {detection.chosen("initial", 100, 10, seed) for seed in range(6)}
    assert len(picks) > 1
    assert all(len(p) == 10 and max(p) < 100 and min(p) >= 0 for p in picks)
    assert detection.chosen("initial", 100, 10, 1) != detection.chosen("cycled", 100, 10, 1)
    assert detection.chosen("initial", 7, None, 1) == frozenset(range(7))
    assert detection.chosen("initial", 7, 9, 1) == frozenset(range(7))
    assert detection.chosen("initial", 7, 0, 1) == frozenset()


def test_the_reader_is_not_handed_a_crack_that_is_not_read(monkeypatch):
    stand_ins(monkeypatch, {("initial", 0): list(STRIPS)})
    calls = []
    detection.found_under(
        "initial", lambda i: calls.append(1) or dark_lines(i), [COARSEN4], [], 0, read=1
    )
    assert len(calls) == 2 * (1 + 2 * 1)  # two steps: the tile and the two drawn tiles of one crack


def test_the_run_states_the_share_and_reads_only_that_many_cracks(monkeypatch, tmp_path):
    stand_ins(monkeypatch, {("initial", 0): list(STRIPS)})
    monkeypatch.setattr(paths, "RESULTS", tmp_path / "results")
    lay_models(tmp_path / "results", ["initial"])
    monkeypatch.setattr(detection, "LIMIT_SECONDS", 2 * 18 * 3 / 3)  # two cracks' worth
    found = detection.run_detection(
        ["initial"], 0, load=lambda s, f: dark_lines, conditions=degrade.conditions()
    )
    assert found["plan"]["share_taken"] is True
    assert found["plan"]["cracks_read"] == {"initial": 2}
    section_ = found["sections"]["initial"]
    assert section_["cracks_read"] == 2 and section_["cracks_standing_alone"] == 3
    assert section_["share_read"] == found["plan"]["share"] == 2 / 3
    assert found["over_sections"]["share_read"] == 2 / 3


# ---------------------------------------------------------------- 8: no model, no card


def test_the_module_and_the_command_need_no_pytorch_to_be_imported():
    code = "import sys, errorbudget.detection, errorbudget.cli; sys.exit('torch' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


# ---------------------------------------------------------------- the real drawing code, built tile

S = 200
FRAME = 30


def margined_tile(strips) -> np.ndarray:
    """A tile of grey 200 with a dark frame 30 px wide and dark strips: real cracks."""
    image = np.full((S, S), 200, np.uint8)
    image[:, :FRAME] = image[:, -FRAME:] = 20
    image[:FRAME, :] = image[-FRAME:, :] = 20
    for column, width in strips:
        image[70:132, column : column + width] = 0
    return image


def drawing_world(monkeypatch, tiles: dict[tuple[str, int], list[tuple[int, int]]]) -> None:
    """Tiles on which the real drawing code works: the strips are the real cracks."""
    monkeypatch.setattr(cracks, "TILE", S)
    for section in {s for s, _ in tiles}:
        at_pixel(monkeypatch, section, NATIVE)
    pictures = {key: margined_tile(strips) for key, strips in tiles.items()}
    found: dict[str, list[Trace]] = {}
    for (section, number), strips in tiles.items():
        for column, width in strips:
            found.setdefault(section, []).append(
                trace(Tile(section, number), column, width, top=70, bottom=131)
            )
    labels = np.zeros((S, S), bool)

    def where(tile):
        image = pictures[(tile.section, tile.number)]
        return Place(tile, image, room_around(image, labels, 200.0), boundary_cost(image))

    monkeypatch.setattr(detection, "traces", lambda section: (found[section], LOOK))
    monkeypatch.setattr(detection, "match_look", lambda traced, look: look)
    monkeypatch.setattr(detection, "particle_level", lambda section: 200.0)
    monkeypatch.setattr(detection, "place", where)
    monkeypatch.setattr(
        cracks, "tile_image", lambda t, labels="assisted": pictures[(t.section, t.number)]
    )
    monkeypatch.setattr(cracks, "tile_mask", lambda t, labels="assisted": np.zeros((3, S, S), bool))


DRAWING = {("initial", 0): [(60, 2), (100, 4), (140, 8)], ("initial", 2): [(50, 4), (110, 2)]}


def old_detect_rows(section: str, seed: int, mark) -> list[tuple]:
    """The arithmetic of `detect.run` as it was before `detection` existed, kept here as it was:
    (line, kind, mean gap, share found) for every line of every crack that stands alone."""
    from dataclasses import replace

    from scipy import ndimage

    from errorbudget.implant import implant
    from errorbudget.place import copy_of, rooted_crack
    from errorbudget.realism import MIDDLE, stands_alone

    def found_share(marked, points):
        at = np.rint(points).astype(int)
        at = at[max(len(at) // 2 - MIDDLE, 0) : len(at) // 2 + MIDDLE]
        near = ndimage.binary_dilation(marked, iterations=3)
        return float(near[at[:, 0], at[:, 1]].mean())

    rng = np.random.default_rng(seed)
    found, look = detection.traces(section)
    look = detection.match_look(found, look)
    found = [replace(t, gap=look.width(t.dark)) for t in found]
    level = detection.particle_level(section)
    rows = []
    by_tile: dict = {}
    for t in found:
        if np.isfinite(t.gap).mean() >= 0.6 and len(t.points) >= 26:
            by_tile.setdefault(t.tile, []).append(t)

    def marked(image):
        return mark(image).any(0)

    for tile, here in by_tile.items():
        where = detection.place(tile)
        labels = cracks.tile_mask(tile).any(0)
        plain = marked(where.image)
        for t in here:
            if not stands_alone(t, where.image, labels, level):
                continue
            widths = real_widths(t)
            gap = float(widths.mean())
            rows.append(("real", t.kind, gap, found_share(plain, t.points)))
            for name, drawn in (
                ("copied", copy_of(t, where, rng, MIDDLE)),
                ("new", rooted_crack(t.kind, widths, where, rng)),
            ):
                if drawn is None:
                    continue
                line = drawn.lines[0].points
                rows.append((f"{name}, undrawn", t.kind, gap, found_share(plain, line)))
                seen = marked(implant(where.image, drawn, look, rng))
                rows.append((name, t.kind, gap, found_share(seen, line)))
    return rows


def test_at_full_sharpness_the_shares_are_those_of_detect_runs_own_arithmetic_field_for_field(
    monkeypatch,
):
    drawing_world(monkeypatch, DRAWING)
    for seed in (0, 5):
        old = old_detect_rows("initial", seed, dark_lines)
        found = detection.found_under("initial", dark_lines, [], [], seed)
        assert found["cracks_standing_alone"] == found["cracks_read"] == 5
        drawn = [r for r in old if r[0] in ("copied", "new")]
        assert len(drawn) >= 6  # the drawing did draw (the two kinds, for most of the five cracks)
        new = [
            (line, row["kind"], row["gap"], share[0])
            for row in found["cracks"]
            for line, share in row["found"].items()
        ]
        assert new == old  # the same lines in the same order, the same widths, the same shares
        assert detection.rates(old) == detection.rates(new)


def test_the_drawn_cracks_depend_on_the_tiles_before_them_and_on_nothing_else(monkeypatch):
    drawing_world(monkeypatch, DRAWING)
    conditions = [single("blur-1", ("blur", 1)), single("noise-10", ("noise", 10))]
    whole = detection.found_under("initial", dark_lines, conditions, [], 2)
    reordered = detection.found_under("initial", dark_lines, conditions[::-1], [], 2)
    fewer = detection.found_under("initial", dark_lines, conditions[1:], [], 2)
    few = detection.found_under("initial", dark_lines, conditions, [], 2, read=2)

    def at_full(found):
        return [
            (r["tile"], r["gap"], {line: s[0] for line, s in r["found"].items()})
            for r in found["cracks"]
        ]

    assert at_full(whole) == at_full(reordered) == at_full(fewer)  # the conditions read
    mine = {(r["tile"], r["gap"]): r for r in whole["cracks"]}
    for crack in few["cracks"]:  # the number of cracks read
        want = mine[(crack["tile"], crack["gap"])]
        assert crack["found"]["real"][0] == want["found"]["real"][0]
        assert {k: v[0] for k, v in crack["found"].items()} == {
            k: v[0] for k, v in want["found"].items()
        }
    # a tile that comes first is drawn the same whether another follows it or not
    alone = detection.found_under("initial", dark_lines, [], [], 2, prepared=_only_first(whole))
    first = [r for r in whole["cracks"] if r["tile"] == 0]
    assert [(r["gap"], r["found"]["copied"][0]) for r in alone["cracks"]] == [
        (r["gap"], r["found"]["copied"][0]) for r in first
    ]


def _only_first(whole):
    prepared = detection.prepare("initial")
    first = next(iter(prepared.by_tile))
    return dataclasses.replace(prepared, by_tile={first: prepared.by_tile[first]})


def test_two_runs_with_one_seed_are_equal_on_the_real_drawing_and_the_seed_moves_the_drawing(
    monkeypatch,
):
    drawing_world(monkeypatch, DRAWING)
    noisy = [single("noise-20", ("noise", 20))]
    one = detection.found_under("initial", dark_lines, noisy, [45.0], 8)
    again = detection.found_under("initial", dark_lines, noisy, [45.0], 8)
    other = detection.found_under("initial", dark_lines, noisy, [45.0], 9)
    assert one == again
    assert one["cracks"] != other["cracks"]
    first = {(r["tile"], r["gap"]): r["found"]["copied"][0] for r in one["cracks"]}
    second = {(r["tile"], r["gap"]): r["found"]["copied"][0] for r in other["cracks"]}
    assert first.keys() == second.keys()


# ---------------------------------------------------------------- detect.run itself


class StandInNet:
    def __init__(self, pretrained=False):
        pass

    def to(self, device):
        return self

    def load_state_dict(self, weights):
        pass


class StandInTorch:
    cuda = type("Cuda", (), {"is_available": staticmethod(lambda: False)})

    @staticmethod
    def load(path, device):
        return {}


def test_detect_run_gives_the_same_rates_as_the_reading_at_full_sharpness(monkeypatch, tmp_path):
    pytest.importorskip("torch")
    pytest.importorskip("timm")
    from errorbudget import detect

    drawing_world(monkeypatch, DRAWING)
    monkeypatch.setattr(paths, "RESULTS", tmp_path / "results")
    (tmp_path / "results").mkdir()
    for name, value in (
        ("UNet", StandInNet),
        ("torch", StandInTorch),
        ("traces", detection.traces),
        ("match_look", detection.match_look),
        ("particle_level", detection.particle_level),
        ("place", detection.place),
        ("predict", lambda net, image, section: dark_lines(image).astype(float)),
    ):
        monkeypatch.setattr(detect, name, value)
    report = detect.run("initial", seed=3)
    found = detection.found_under("initial", dark_lines, [], [], 3)
    for line, classes in report["rates"].items():
        for klass, about in classes.items():
            entry = found["found"][line][klass]
            assert about["cracks"] == entry["cracks"]
            assert about["found"] == round(entry["full_sharpness"]["found"], 3)
            assert about["error"] == round(entry["full_sharpness"]["error"], 3)
    assert set(report["rates"]) == set(found["found"]) == set(detection.LINES)
    assert report["rates"] == detection.rates(old_detect_rows("initial", 3, dark_lines))
    assert detect.found_share is detection.found_share and detect.WIDTHS == detection.WIDTHS
    assert (tmp_path / "results" / "detect-initial.json").is_file()
    written = json.loads((tmp_path / "results" / "detect-initial.json").read_text("utf-8"))
    assert written["result"] == report and written["exit_code"] == 0  # the same figures, recorded


# ---------------------------------------------------------------- the tables


def hand_rows() -> list[dict]:
    """Two cracks, 1.0 and 3.0 px wide; the grid is full sharpness, `blur-1`, 32 nm and 45 nm."""
    first = {
        "real": [1, 0.5, 1, 0.5],
        "new": [1, 1, 0.5, 0],
        "copied": [0.5, 0.5, 0.5, 0.5],
    }
    second = {"real": [1, 1, 1, 0], "new": [1, 1, 1, 1], "copied": [0, 0, 0, 0]}
    return [
        {"tile": 0, "kind": "open", "gap": 1.0, "found": first},
        {"tile": 0, "kind": "open", "gap": 3.0, "found": second},
    ]


def hand_result() -> dict:
    rows = hand_rows()
    one = {
        "conditions_read": ["blur-1"],
        "pixel_nm": [32.0, 45.0],
        "cracks": rows,
        "cracks_standing_alone": 2,
    }
    return {"seed": 0, "sections": {"initial": one}}


HEAD = (
    "| Condition | All widths: real | All widths: new path | All widths: copied | "
    "Below 1.5 px: real | Below 1.5 px: new path | Below 1.5 px: copied |"
)


def test_the_share_table_equals_a_hand_made_one():
    both = detection.pooled(hand_result()["sections"])["found"]
    assert detection.found_markdown(both) == "\n".join(
        [
            HEAD,
            "| --- | --- | --- | --- | --- | --- | --- |",
            "| Cracks | 2 | 2 | 2 | 1 | 1 | 1 |",
            # all widths: real (1 + 1) / 2, new (1 + 1) / 2, copied (0.5 + 0) / 2; below 1.5 px:
            # the first crack alone
            "| Full sharpness | 1.00 | 1.00 | 0.25 | 1.00 | 1.00 | 0.50 |",
            # real (0.5 + 1) / 2 = 0.75 on the band's edge: holds, no star; below 1.5 px 0.5/1
            "| `blur-1` | 0.75 | 1.00 | 0.25 | 0.50* | 1.00 | 0.50 |",
            # new (0.5 + 1) / 2 = 0.75 holds, and 0.5 / 1 does not
            "| 32 nm | 1.00 | 0.75 | 0.25 | 1.00 | 0.50* | 0.50 |",
            "| 45 nm | 0.25* | 0.50* | 0.25 | 0.50* | 0.00* | 0.50 |",
        ]
    )


def test_the_limit_table_sets_the_three_lines_side_by_side_and_says_n_a_where_there_is_none():
    both = detection.pooled(hand_result()["sections"])["found"]
    assert detection.limits_markdown(both) == "\n".join(
        [
            "| Width | Cracks (real / new path / copied) | real | new path | copied |",
            "| --- | --- | --- | --- | --- |",
            # real over [full, 32, 45]: 1, 1, 0.25 fails at 45: limit 32; new 1, 0.75, 0.5 fails
            # at 45: limit 32; copied is 0.25 all along: never fails, so the last size
            "| All widths | 2 / 2 / 2 | 32 | 32 | 45 |",
            # the first crack alone: new falls to 0.5 at 32, the first size: full sharpness
            "| Below 1.5 px | 1 / 1 / 1 | 32 | full sharpness | 45 |",
            "| 1.5 to 2.5 px | 0 / 0 / 0 | n/a | n/a | n/a |",
            # the second crack alone: copied is zero at full sharpness, so no limit
            "| 2.5 to 4 px | 1 / 1 / 1 | 32 | 45 | n/a |",
            "| 4 px or wider | 0 / 0 / 0 | n/a | n/a | n/a |",
        ]
    )


def lay_detection(folder, result=None, **record) -> None:
    body = {"exit_code": 0, "result": hand_result() if result is None else result} | record
    (folder / "detect-conditions.json").write_text(json.dumps(body), encoding="utf-8")


def test_the_tables_of_the_command_say_not_yet_read_until_the_file_exists(tmp_path):
    lay_results(tmp_path)
    made = coarse_reading.result_tables(tmp_path)
    names = detection.TABLE_NAMES
    assert [n for n in made if n in names] == list(names)
    for name in names:
        assert made[name] == detection.NOT_YET_READ
        assert "Not yet read" in made[name]


def test_the_tables_are_made_from_the_file_once_it_exists(tmp_path):
    lay_results(tmp_path)
    lay_detection(tmp_path)
    made = coarse_reading.result_tables(tmp_path)
    both = detection.pooled(hand_result()["sections"])["found"]
    assert made[detection.TABLE_NAMES[0]] == detection.found_markdown(both)
    assert made[detection.TABLE_NAMES[1]] == detection.limits_markdown(both)


def test_a_run_that_did_not_finish_is_not_a_reading(tmp_path):
    lay_results(tmp_path)
    (tmp_path / "detect-conditions.json").write_text(
        json.dumps({"exit_code": 1, "error": "KeyboardInterrupt: ", "result": None}), "utf-8"
    )
    for text in coarse_reading.result_tables(tmp_path).items():
        if text[0] in detection.TABLE_NAMES:
            assert text[1] == detection.NOT_FINISHED


def test_the_names_of_the_two_tables_are_in_the_command_and_before_the_limits_tables():
    names = coarse_reading.TABLE_NAMES
    assert tuple(names[names.index(detection.TABLE_NAMES[0]) :][:2]) == detection.TABLE_NAMES
    assert set(detection.TABLE_NAMES) <= set(cli.TABLES) and names == cli.TABLES
    first = names.index("limits, initial and cycled")
    assert names[first : first + 3] == (
        "limits, initial and cycled",
        "limits, each section's own",
        "limits, disagreements",
    )
    assert names.index(detection.TABLE_NAMES[-1]) < names.index("limits, initial and cycled")


def test_the_table_command_prints_the_two_tables_and_writes_nothing(monkeypatch, tmp_path, capsys):
    lay_results(tmp_path)
    lay_detection(tmp_path)
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert cli.main(["result-tables", "--only", *detection.TABLE_NAMES]) == 0
    shown = capsys.readouterr().out
    assert shown == coarse_reading.marked(
        {n: coarse_reading.result_tables(tmp_path)[n] for n in detection.TABLE_NAMES}
    )
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


def test_the_text_the_run_prints_has_both_tables_and_the_share_read():
    text = detection.table_text(hand_result())
    assert "2 of 2 cracks that stand alone" in text
    assert HEAD in text and "| All widths | 2 / 2 / 2 | 32 | 32 | 45 |" in text
