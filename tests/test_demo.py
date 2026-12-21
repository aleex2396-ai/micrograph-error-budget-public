"""The demo: `errorbudget demo` on a built example, and `errorbudget demo --data` on the labels.

Everything here is built: the example is made from fixed seeds, and the stand-ins for the labels
of the initial and the cycled section are a few built files in pytest's temporary folder. Nothing
reads a real section, a real label folder or a results file other than the one the page test names,
and that one only when it is there.

The five tests of the issue are numbered 1 to 5 in their names. The tests of the front page's "How
to run" and of the table on `docs/commands.md` follow them.
"""

import builtins
import contextlib
import json
import os
import re
import time
from pathlib import Path

import numpy as np
import pytest
import tifffile

from errorbudget import cli, coarse_reading, cracks, degrade, demo, paths, record, verdict
from errorbudget.cracks import Tile
from errorbudget.degrade import PIXEL_NM, coarsen_mask
from errorbudget.measure import measure

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
COMMANDS = ROOT / "docs" / "commands.md"


# ---------------------------------------------------------------- built labels


SIZE = 256
"""The side of a built label, in pixels: the code does not need the dataset's 1,024, and a small
one keeps the tests fast."""


def square(top: int, left: int, rows: int, columns: int) -> np.ndarray:
    """A mask (SIZE x SIZE) of one filled rectangle."""
    mask = np.zeros((SIZE, SIZE), bool)
    mask[top : top + rows, left : left + columns] = True
    return mask


# A filled rectangle of the class "open" in tile 0 of each section, none of the other two classes.
# Tile 1 (a column that is odd) and tile 32 (a row that is odd) hold a much larger rectangle, and
# are not used: only the tiles that do not overlap are.
RECTANGLES = {"initial": (20, 20, 128, 128), "cycled": (50, 70, 64, 128)}
USED, NOT_USED = (0,), (1, 32)


def lay_labels(base: Path) -> None:
    """Stand-ins for the published labels of the initial and the cycled section under `base`, in
    the folders `cracks` reads. The images are empty files: only their names are read."""
    for section in demo.DATA_SECTIONS:
        folder = base / "cracks" / "annotated_tiles" / "assisted" / cracks.SECTIONS[section].folder
        (folder / "images").mkdir(parents=True)
        (folder / "masks").mkdir()
        for number in (*USED, *NOT_USED):
            tile = Tile(section, number)
            (folder / "images" / f"{tile.stem}.png").write_bytes(b"")
            mask = np.zeros((3, SIZE, SIZE), np.uint8)
            top, left, rows, columns = RECTANGLES[section]
            if number in NOT_USED:
                top, left, rows, columns = 0, 0, 200, 200
            mask[2] = square(top, left, rows, columns) * 255
            tifffile.imwrite(
                folder / "masks" / f"{tile.stem}_mask.tif", mask, photometric="minisblack"
            )


@pytest.fixture
def home(tmp_path, monkeypatch):
    """An empty home: no images, no results folder; `cracks` and `paths` look there."""
    monkeypatch.setattr(cracks, "DATA", tmp_path / "data")
    monkeypatch.setattr(paths, "RESULTS", tmp_path / "results")
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture
def stand_ins(home):
    lay_labels(home / "data")
    return home


def share(edges: np.ndarray, factor: float, first: int, count: int) -> np.ndarray:
    """For each coarse interval (between neighbouring `edges`, `factor` wide), the share of it that
    the run of `count` pixels from pixel `first` covers."""
    low, high = edges[:-1], edges[1:]
    covered = np.clip(np.minimum(high, first + count) - np.maximum(low, first), 0, None)
    return covered / factor


def hand_area_ratio(size_nm: float) -> float:
    """The area of the open crack of both sections at `size_nm` over its area at full sharpness,
    worked out here without `degrade`: a coarse pixel is marked when the rectangle covers at
    least half of it (its row share times its column share), and it counts as `size_nm` squared;
    a sharp pixel counts as its section's pixel size squared. A ratio of sums, not a mean."""
    coarse = sharp = 0.0
    for section, (top, left, rows, columns) in RECTANGLES.items():
        native = cracks.SECTIONS[section].nm_per_px
        factor = size_nm / native
        side = int(np.floor(SIZE / factor))
        edges = np.arange(side + 1) * factor

        marked = (
            np.outer(share(edges, factor, top, rows), share(edges, factor, left, columns)) >= 0.5
        )
        coarse += marked.sum() * size_nm**2
        sharp += rows * columns * native**2
    return coarse / sharp


def hand_open_length_ratios() -> list[float]:
    """The length of the open crack of both sections at each pixel size over its length at full
    sharpness, put together here from `degrade.coarsen_mask` and `measure.measure` (each tested on
    its own) and not from `labels_against_themselves`: a ratio of sums, in nanometres."""
    sharp = 0.0
    coarse = [0.0] * len(demo_sizes())
    for section, rectangle in RECTANGLES.items():
        native = cracks.SECTIONS[section].nm_per_px
        mask = square(*rectangle)
        sharp += measure(mask).length * native
        for i, size in enumerate(demo_sizes()):
            coarse[i] += measure(coarsen_mask(mask, size / native, "average")).length * size
    return [c / sharp for c in coarse]


def hand_limit(ratios: list[float]) -> int:
    """The last size before the first ratio outside 0.75 to 1.25 (the last size if none is)."""
    for i, ratio in enumerate(ratios):
        if not 0.75 <= ratio <= 1.25:
            return demo_sizes()[i - 1] if i else 0
    return demo_sizes()[-1]


def hand_made_table() -> str:
    """The table for the two stand-in sections, written out by hand: the in-grain and the hairline
    rows have no crack and are n/a; the open rows are the ratios worked out above, to two
    decimals, with the limit of the rule (the last size before a ratio leaves 0.75 to 1.25)."""
    sizes = [str(s) for s in demo_sizes()]
    rows = [
        "| Crack type | Quantity | " + " | ".join(sizes) + " | Limit (nm) |",
        "| --- | --- | " + " | ".join(["---"] * len(sizes)) + " | --- |",
    ]
    for name in ("in-grain", "hairline"):
        for quantity in ("length", "area"):
            rows.append(f"| {name} | {quantity} | " + " | ".join(["n/a"] * 6) + " | n/a |")
    for quantity, ratios in (
        ("length", hand_open_length_ratios()),
        ("area", [hand_area_ratio(s) for s in demo_sizes()]),
    ):
        cells = " | ".join(f"{r:.2f}" for r in ratios)
        rows.append(f"| open | {quantity} | {cells} | {hand_limit(ratios)} |")
    return "\n".join(rows)


def demo_sizes() -> list[int]:
    return list(PIXEL_NM)


def run(argv: list[str], capsys) -> tuple[int, str, str]:
    code = cli.main(argv)
    seen = capsys.readouterr()
    return code, seen.out, seen.err


# ---------------------------------------------------------------- 1. the built example


def test_1_demo_with_no_data_prints_the_built_example_with_the_known_total_inside_the_range(
    home, monkeypatch, capsys
):
    monkeypatch.setattr(cracks, "root", lambda: pytest.fail("the built example reads no image"))
    code, shown, error = run(["demo"], capsys)
    assert (code, error) == (0, "")
    lines = shown.splitlines()
    assert "invented" in lines[0]
    found = demo.built_example()
    for name in demo.SECTIONS:
        section = found["sections"][name]
        corrected = section["corrected"]
        assert corrected["lower"] <= section["known_total"] <= corrected["upper"]
        printed = re.search(
            rf"section {name}: ([\d,]+), range ([\d,]+) to ([\d,]+); the known total ([\d,]+) is "
            r"inside",
            " ".join(shown.split()),
        )
        assert printed, name
        _estimate, low, high, known = (int(g.replace(",", "")) for g in printed.groups())
        assert low <= known <= high
        assert known == round(section["known_total"])


def test_1_the_verdict_printed_is_verdict_across_on_the_same_range():
    found = demo.built_example()
    a, b = (found["sections"][n]["corrected"] for n in demo.SECTIONS)
    one = verdict.ratio_range(a, b)
    assert (found["ratio"].lower, found["ratio"].upper) == (one.lower, one.upper)
    by_hand = verdict.across(one.lower, one.upper, [1.1, 1.2, 1.3, 1.5])
    assert [x.answer for x in found["answers"]] == [x.answer for x in by_hand]
    assert found["flips"] == verdict.flips(one.lower, one.upper)
    text = demo.render_example(found)
    for tolerance, answer in zip((1.1, 1.2, 1.3, 1.5), by_hand, strict=True):
        who = f", section {answer.higher} higher" if answer.higher else ""
        assert f"tolerance {tolerance:g}: {answer.answer}{who}" in text
    assert len({x.answer for x in by_hand}) > 1  # the example shows more than one answer


def test_1_the_example_shows_the_correction_working_and_marks_its_costs_as_invented():
    found = demo.built_example()
    for name in demo.SECTIONS:
        over = found["sections"][name]["over_repeats"]
        assert over["corrected"]["repeats"] == demo.REPEATS
        assert 0.90 <= over["corrected"]["share_holding"] <= 0.99
        assert over["uncorrected"]["share_holding"] < 0.85
    text = demo.render_example(found)
    assert "Assumed costs, invented" in text
    assert "the first of the repeated draws" in text
    assert (
        text.splitlines()[-1]
        == "These figures are invented. Nothing here is a result of the project."
    )


def test_1_the_rule_that_shares_out_the_crops_is_said_in_a_few_words():
    text = " ".join(demo.render_example(demo.built_example()).split())
    assert (
        "shared out by the neyman rule: each group gets crops in proportion to its size times the "
        "spread of its scores"
    ) in text


def test_1_the_chance_beyond_the_tolerance_is_printed_to_the_digits_the_cost_needs():
    found = demo.built_example()
    chance = found["cost_table"].chance_beyond
    assert 0.99 < chance < 0.999  # the example's chance is not 100%, as it used to be printed
    text = " ".join(demo.render_example(found).split())
    assert f"beyond the tolerance: {chance:.2%}." in text and "tolerance: 100%" not in text
    # the cost of accepting is that chance times the cost of a wrong accept, to the digits shown
    shown = float(re.search(r"tolerance: ([\d.]+)%", text).group(1))
    assert round(found["cost_table"].cost_accept, 2) == round(
        shown / 100 * demo.COSTS["wrong_accept"], 2
    )


def test_1_a_chance_is_never_printed_as_certain_or_impossible_unless_it_is():
    assert demo._chance(0.4313) == "43%" and demo._chance(0.5) == "50%"
    assert demo._chance(0.9976) == "99.76%" and demo._chance(0.004) == "0.40%"
    assert demo._chance(0.999999) == "over 99.99%" and demo._chance(0.000001) == "under 0.01%"
    assert demo._chance(1.0) == "100%" and demo._chance(0.0) == "0%"


def test_1_every_printed_line_is_under_80_columns_and_the_command_is_the_same_every_time(
    home, capsys
):
    first = run(["demo"], capsys)[1]
    assert max(len(line) for line in first.splitlines()) < 80
    assert run(["demo"], capsys)[1] == first


# ---------------------------------------------------------------- 2. demo --data


def test_2_demo_data_with_no_data_exits_1_and_says_to_run_fetch(home, capsys):
    code, shown, error = run(["demo", "--data"], capsys)
    assert code == 1 and shown == ""
    assert "errorbudget fetch" in error
    assert max(len(line) for line in error.splitlines()) < 80


def test_2_with_built_labels_it_prints_a_table_equal_to_a_hand_made_one(stand_ins, capsys):
    code, shown, error = run(["demo", "--data"], capsys)
    assert (code, error) == (0, "")
    table = [line for line in shown.splitlines() if line.startswith("|")]
    printed = [re.sub(r"\s+(same|DIFFERS|none)$", "", line) for line in table]
    assert "\n".join(printed) == hand_made_table()
    assert all(line.endswith("none") for line in table)  # no recorded file here, and it says so
    assert "No recorded file here" in shown
    assert max(len(line) for line in shown.splitlines()) < 80


def test_2_each_line_says_whether_it_equals_the_recorded_files_line(stand_ins, capsys):
    files = {s: degrade.labels_against_themselves(s) for s in demo.DATA_SECTIONS}
    results = paths.RESULTS
    results.mkdir()
    for section, result in files.items():
        (results / f"coarsen-{section}.json").write_text(
            json.dumps({"result": result}), encoding="utf-8"
        )
    code, shown, _ = run(["demo", "--data"], capsys)
    marks = [line.split()[-1] for line in shown.splitlines() if line.startswith("|")]
    assert code == 0 and len(marks) == 8 and set(marks) == {"same"}
    assert "Every line equals the line made from the recorded files." in shown
    # one figure of one recorded line changed: that line, and only that line, differs
    changed = files["initial"]["classes"]["open"]["average"]["180"]
    changed["area_nm2"] = changed["area_nm2"] * 0.5
    (results / "coarsen-initial.json").write_text(
        json.dumps({"result": files["initial"]}), encoding="utf-8"
    )
    _code, shown, _ = run(["demo", "--data"], capsys)
    marks = [line.split()[-1] for line in shown.splitlines() if line.startswith("|")]
    assert marks.count("DIFFERS") == 1 and marks.count("same") == len(marks) - 1
    assert "1 line(s) differ" in shown


def test_2_a_line_made_and_a_line_recorded_are_compared_line_by_line():
    assert demo.compare_lines("a\nb\nc", "a\nx\nc") == ["same", "DIFFERS", "same"]
    assert demo.compare_lines("a\nb", None) == ["none", "none"]
    assert demo.compare_lines("a\nb", "a") == ["same", "DIFFERS"]


# ---------------------------------------------------------------- 3. the stored section


@pytest.mark.parametrize("asked", [["stored"], ["initial", "stored"], ["stored", "cycled"]])
def test_3_demo_data_refuses_the_stored_section_before_any_label_is_opened(
    stand_ins, monkeypatch, capsys, asked
):
    def opened(*_):
        pytest.fail("a label was opened")

    for name in ("root", "tiles", "tile_mask", "tile_image"):
        monkeypatch.setattr(cracks, name, opened)
    code, shown, error = run(["demo", "--data", *asked], capsys)
    assert code == 1 and shown == ""
    assert "stored" in error and "kept aside" in error
    assert max(len(line) for line in error.splitlines()) < 80


def test_3_a_name_that_is_no_section_is_refused_and_the_page_reads_two_sections(home, capsys):
    code, shown, error = run(["demo", "--data", "nowhere"], capsys)
    assert code == 1 and shown == "" and "initial and cycled" in error
    assert demo.DATA_SECTIONS == ("initial", "cycled")
    with pytest.raises(ValueError, match="at most once"):
        demo.refuse_stored(["initial", "initial"])
    with pytest.raises(ValueError, match="kept aside"):
        demo.refuse_stored(["stored"])


def test_3_sections_are_named_only_with_data(home, capsys):
    code, _, error = run(["demo", "initial"], capsys)
    assert code == 1 and "--data" in error


# ---------------------------------------------------------------- 4. nothing is written


def listing(*folders: Path) -> dict:
    found = {}
    for folder in folders:
        for here, names, files in os.walk(folder):
            names[:] = [
                n for n in names if n not in (".pytest_cache", "__pycache__", ".ruff_cache")
            ]
            for name in files:
                path = Path(here) / name
                stat = path.stat()
                found[str(path)] = (stat.st_size, stat.st_mtime_ns)
    return found


@contextlib.contextmanager
def forbidden_writing(monkeypatch):
    """Inside, opening a file to write, `write_text`, `write_bytes` and `record.recorded` fail."""
    real_open = builtins.open

    def guarded(file, mode="r", *args, **kwargs):
        if isinstance(mode, str) and set(mode) & set("wax+"):
            pytest.fail(f"the demo opened {file!r} to write")
        return real_open(file, mode, *args, **kwargs)

    def written(*_, **__):
        pytest.fail("the demo wrote a file")

    with monkeypatch.context() as m:
        m.setattr(builtins, "open", guarded)
        for name in ("write_text", "write_bytes"):
            m.setattr(Path, name, written)
        m.setattr(record, "recorded", written)
        yield


def test_4_demo_writes_nothing_anywhere_and_records_nothing(home, monkeypatch, capsys):
    scratch = home / "scratch"
    scratch.mkdir()
    for name in ("TMP", "TEMP", "TMPDIR"):
        monkeypatch.setenv(name, str(scratch))
    watched = [home, ROOT / "src", ROOT / "docs", ROOT / "tests", ROOT / "tools"]
    before = listing(*watched) | {f: None for f in (str(ROOT / "README.md"),)}
    before_top = sorted(p.name for p in ROOT.iterdir())
    with forbidden_writing(monkeypatch):
        assert run(["demo"], capsys)[0] == 0
    assert listing(*watched) | {f: None for f in (str(ROOT / "README.md"),)} == before
    assert sorted(p.name for p in ROOT.iterdir()) == before_top
    assert not paths.RESULTS.exists() and list(scratch.iterdir()) == []


def test_4_demo_data_writes_nothing_either_with_the_labels_and_the_recorded_files_there(
    stand_ins, monkeypatch, capsys
):
    results = paths.RESULTS
    results.mkdir()
    (results / "coarsen-initial.json").write_text("{}", encoding="utf-8")
    before = listing(stand_ins)
    with forbidden_writing(monkeypatch):
        assert run(["demo", "--data"], capsys)[0] == 0
    assert listing(stand_ins) == before


def test_4_the_guard_catches_a_demo_that_writes(home, monkeypatch):
    with forbidden_writing(monkeypatch):
        with pytest.raises(pytest.fail.Exception):
            Path("x.txt").write_text("y")
        with pytest.raises(pytest.fail.Exception):
            open("x.txt", "w")  # noqa: SIM115
    assert not Path("x.txt").exists()


# ---------------------------------------------------------------- 5. the time


def test_5_the_demo_on_the_built_example_takes_under_10_seconds(home, capsys):
    start = time.perf_counter()
    assert cli.main(["demo"]) == 0
    assert time.perf_counter() - start < 10
    capsys.readouterr()


# ---------------------------------------------------------------- the page and the table


def how_to_run() -> str:
    text = README.read_text(encoding="utf-8")
    return text.split("## How to run", 1)[1].split("\n## ", 1)[0]


def test_the_front_page_gives_three_levels_each_with_what_it_needs_runs_and_prints():
    section = how_to_run()
    levels = re.split(r"\n(?=### )", "\n" + section)[1:]
    assert len(levels) == 3
    names = [level.splitlines()[0] for level in levels]
    assert [n.startswith(("### First", "### Second", "### Third")) for n in names] == [True] * 3
    for level in levels:
        for label in ("Needs:", "Runs:", "Prints:", "Time:"):
            assert label in level, (level.splitlines()[0], label)
    first, second, third = levels
    # each level says what its time is: recorded, not yet timed, or not timed by the command
    assert "**Time:** `git clone`" in first and "not yet timed" not in first
    assert "**Time:** not yet timed." in second
    assert "**Time:** not timed: `errorbudget fresh-clone-timing`" in third
    assert "\nuv run errorbudget demo\n" in first and "uv run pytest" in first
    assert "uv run ruff check . && uv run pytest -q" in first
    assert "uv run errorbudget fetch" in second and "uv run errorbudget demo --data" in second
    assert "stored" in second and "uv run errorbudget check" in second
    assert "graphics card" in third and "uv sync --all-groups" in third and "training" in third
    assert "docs/commands.md" in third
    assert "no data" in first.lower() and "invented" in first


def test_the_commands_page_holds_the_recorded_two_section_table_between_markers():
    text = COMMANDS.read_text(encoding="utf-8")
    marked = re.search(r"<!-- demo table: (.+?) -->\n(.*?)\n<!-- end demo table -->", text, re.S)
    assert marked and marked.group(1) == demo.TABLE_NAME
    assert marked.group(2).startswith("| Crack type | Quantity |")
    assert "errorbudget demo --data" in text and re.search(r"errorbudget demo +#", text)
    made = demo.recorded_table()
    if made is None:
        pytest.skip("a recorded coarsen-initial.json or coarsen-cycled.json is not here")
    assert marked.group(2) == made
    assert made == coarse_reading.labels_markdown(
        demo.recorded_files(demo.DATA_SECTIONS), "average"
    )


def test_the_recorded_table_is_none_where_a_file_is_missing_or_unfinished(tmp_path):
    assert demo.recorded_table(tmp_path) is None
    (tmp_path / "coarsen-initial.json").write_text('{"result": null}', encoding="utf-8")
    (tmp_path / "coarsen-cycled.json").write_text("{}", encoding="utf-8")
    assert demo.recorded_files(demo.DATA_SECTIONS, tmp_path) is None
