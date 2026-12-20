"""The two lengths, in the commands that measure length, and the command that compares them.

Built tiles only, except two tests that read one real tile each of the initial and the cycled
section where the images are on this machine. Nothing here writes under `results`: every test
sends the results folder to its own temporary folder first, and the stored section is never read.
"""

import json

import numpy as np
import pandas as pd
import pytest
from test_measure import CANVAS, drawn_band, random_mask

from errorbudget import checks, cli, coarse_reading, cracks, crops, degrade, length_check, paths
from errorbudget import measure as measuring
from errorbudget.measure import LENGTHS, measure
from errorbudget.record import output_hash

OLD, NEW = LENGTHS


@pytest.fixture(autouse=True)
def results_in_a_temporary_folder(tmp_path, monkeypatch):
    """Whatever a test runs, a results file goes here and never under the real `results`."""
    monkeypatch.setattr(paths, "RESULTS", tmp_path / "results")


def needs_data(test):
    """Same marker as tests/test_degrade.py: skipped when the images are not on this machine."""
    test = pytest.mark.skipif(not (paths.DATA / "cracks").exists(), reason="images not downloaded")(
        test
    )
    return pytest.mark.data(test)


# ---------------------------------------------------------------- the length of each crack


@pytest.mark.parametrize("name", LENGTHS)
def test_the_lengths_of_the_cracks_of_a_mask_add_up_to_the_length_of_the_mask(name):
    rng = np.random.default_rng(11)
    for _ in range(40):
        mask = random_mask(rng)
        each = length_check.crack_lengths(mask, name)
        assert each.sum() == pytest.approx(measure(mask, length=name).length, rel=1e-12, abs=1e-9)
        assert len(each) == measure(mask).count


def test_a_band_the_earlier_thinning_loses_is_one_crack_with_two_lengths():
    lost = drawn_band(1.41, 45, (0.1, 0.3))
    assert length_check.crack_lengths(lost, OLD).tolist() == [0.0]
    assert length_check.crack_lengths(lost, NEW)[0] == pytest.approx(100, rel=0.10)
    assert length_check.differ(np.array([0.0]), np.array([90.0])).tolist() == [True]
    assert length_check.differ(np.array([0.0]), np.array([0.0])).tolist() == [False]
    assert length_check.differ(np.array([100.0]), np.array([110.0])).tolist() == [False]  # not more
    assert length_check.differ(np.array([100.0]), np.array([110.5])).tolist() == [True]
    assert length_check.differ(np.array([100.0]), np.array([89.0])).tolist() == [True]


# ---------------------------------------------------------------- the comparison, on built tiles


def built_tiles(monkeypatch, numbers, masks, section="initial", nm=20.0):
    """Tiles of one section, each with its own three-class mask; the section is `nm` per pixel."""
    import dataclasses

    changed = dataclasses.replace(cracks.SECTIONS[section], nm_per_px=nm)
    monkeypatch.setitem(cracks.SECTIONS, section, changed)
    made = [cracks.Tile(section, n) for n in numbers]
    by_number = dict(zip(numbers, masks, strict=True))
    monkeypatch.setattr(cracks, "tiles", lambda s, labels="assisted": made)
    monkeypatch.setattr(cracks, "tile_mask", lambda tile, labels="assisted": by_number[tile.number])


def three_classes(open_=None, hairline=None, in_grain=None, shape=(2 * CANVAS + 10, CANVAS)):
    stack = np.zeros((3, *shape), bool)
    for plane, part in zip(stack, (in_grain, hairline, open_), strict=True):
        if part is not None:
            plane[: part.shape[0], : part.shape[1]] = part
    return stack


def test_the_comparison_adds_up_each_class_over_the_tiles_that_do_not_overlap(monkeypatch):
    lost = drawn_band(1.41, 45, (0.1, 0.3))  # old 0, new about 94
    kept = drawn_band(6, 0)  # the same by both: old and new agree
    stack = three_classes(open_=lost, hairline=kept)
    stack[2, CANVAS + 10 :, :] = kept  # a second crack in the open class, below the first
    quiet = three_classes(hairline=kept)
    # tiles 0 and 2 do not overlap; 1 and 32 overlap tile 0 and are left out
    built_tiles(monkeypatch, (0, 1, 2, 32), (stack, stack, quiet, stack), nm=20.0)
    found = length_check.compare("initial")
    assert found["tiles_used"] == 2 and found["nm_per_px"] == 20.0
    assert found["lengths"] == [OLD, NEW]
    open_ = found["classes"]["open"]
    old_kept = measure(kept, length=OLD).length * 20.0
    new_lost = measure(lost, length=NEW).length * 20.0
    assert open_["cracks"] == 2
    assert open_["length_nm"][OLD] == pytest.approx(old_kept, rel=1e-12)
    assert open_["length_nm"][NEW] == pytest.approx(new_lost + old_kept, rel=1e-12)
    assert open_["ratio"] == pytest.approx((new_lost + old_kept) / old_kept, rel=1e-12)
    assert open_["cracks_that_differ"] == 1
    assert open_["their_share_of_length"][OLD] == 0.0
    assert open_["their_share_of_length"][NEW] == pytest.approx(
        new_lost / (new_lost + old_kept), rel=1e-12
    )
    hairline = found["classes"]["hairline"]
    assert hairline["cracks"] == 2 and hairline["cracks_that_differ"] == 0
    assert hairline["ratio"] == pytest.approx(1.0, rel=1e-12)
    assert found["classes"]["in_grain"]["cracks"] == 0
    assert found["classes"]["in_grain"]["ratio"] is None
    assert found["classes"]["in_grain"]["their_share_of_length"] == {OLD: None, NEW: None}
    assert found["classes"]["any"]["cracks"] >= 3
    json.dumps(found)  # all of it can be written to a results file


def test_the_five_tiles_that_differ_most_come_first_by_nanometres_with_ties_by_number(
    monkeypatch,
):
    lost = drawn_band(1.41, 45, (0.1, 0.3))
    numbers = (0, 2, 4, 6, 8, 10, 12)  # all separate tiles: even row, even column
    masks = [
        three_classes(open_=lost) if n in (0, 6, 12) else three_classes(open_=drawn_band(6, 0))
        for n in numbers
    ]
    masks[3] = three_classes(open_=np.vstack([lost, lost]))  # tile 6 differs twice as much
    built_tiles(monkeypatch, numbers, masks)
    shown = length_check.compare("initial")["classes"]["open"]["tiles_that_differ_most"]
    assert [t["tile"] for t in shown] == [6, 0, 12]  # only tiles that differ at all, most first
    assert shown[0]["cracks"] == 2 and shown[0]["cracks_that_differ"] == 2
    assert shown[0]["length_nm"][OLD] == 0.0 and shown[0]["ratio"] is None
    assert shown[1]["cracks"] == 1 and shown[1]["ratio"] is None
    assert (
        len(length_check.compare("initial")["classes"]["hairline"]["tiles_that_differ_most"]) == 0
    )


def test_at_most_five_tiles_are_listed(monkeypatch):
    lost = drawn_band(1.41, 45, (0.1, 0.3))
    numbers = tuple(range(0, 16, 2))
    built_tiles(monkeypatch, numbers, [three_classes(open_=lost)] * len(numbers))
    shown = length_check.compare("initial")["classes"]["open"]["tiles_that_differ_most"]
    assert [t["tile"] for t in shown] == [0, 2, 4, 6, 8]


def test_the_table_has_a_line_for_each_class(monkeypatch):
    lost = drawn_band(1.41, 45, (0.1, 0.3))
    built_tiles(monkeypatch, (0,), [three_classes(open_=lost)])
    shown = length_check.table(length_check.compare("initial"))
    for name in (*cracks.CLASSES, "any"):
        assert any(line.startswith(name) for line in shown.splitlines())
    assert "n/a" in shown  # a class with no crack has no ratio


# ---------------------------------------------------------------- the commands


def test_the_command_writes_one_results_file_through_the_recorder(monkeypatch, tmp_path, capsys):
    lost = drawn_band(1.41, 45, (0.1, 0.3))
    built_tiles(monkeypatch, (0,), [three_classes(open_=lost)])
    monkeypatch.setattr(cracks, "tiles", lambda s, labels="assisted": [cracks.Tile(s, 0)])
    assert cli.main(["length-check", "initial", "cycled"]) == 0
    written = json.loads((tmp_path / "results" / "length-check.json").read_text(encoding="utf-8"))
    assert written["command"] == "errorbudget length-check initial cycled"
    assert written["exit_code"] == 0
    assert list(written["result"]) == ["initial", "cycled"]
    for section, found in written["result"].items():
        assert found["section"] == section
    assert written["output_sha256"] == output_hash(written["result"])
    for key in ("commit", "start", "end"):
        assert key in written
    assert [p.name for p in (tmp_path / "results").iterdir()] == ["length-check.json"]
    shown = capsys.readouterr().out
    assert "initial:" in shown and "cycled:" in shown and "open" in shown


def test_a_section_that_is_not_named_is_refused(tmp_path):
    with pytest.raises(SystemExit) as stopped:
        cli.main(["length-check", "other"])
    assert stopped.value.code == 2
    assert not (tmp_path / "results").exists()


def test_the_command_line_names_the_same_lengths_as_the_measurement():
    assert cli.LENGTHS == LENGTHS and LENGTHS[0] == measuring.DEFAULT_LENGTH == OLD


@pytest.mark.parametrize(
    ("words", "module", "function", "name"),
    [
        (["coarsen", "initial"], degrade, "labels_against_themselves", "coarsen-initial"),
        (["coarsen-read", "initial", "cycled", "stored"], coarse_reading, "run", "coarsen-read"),
        (
            ["read-conditions", "initial", "--seed", "3"],
            coarse_reading,
            "run_conditions",
            "conditions-read",
        ),
    ],
)
@pytest.mark.parametrize("given", [None, OLD, NEW])
def test_every_command_that_measures_length_takes_the_name_passes_it_on_and_records_it(
    monkeypatch, tmp_path, capsys, words, module, function, name, given
):
    asked = []

    def fake(*args, length=OLD, **kwargs):  # as the functions are: no length is the earlier one
        asked.append(length)
        return {"stand_in": True}

    monkeypatch.setattr(module, function, fake)
    for table_name in ("table", "conditions_table"):
        if hasattr(module, table_name):
            monkeypatch.setattr(module, table_name, lambda found: "A TABLE")
    option = [] if given is None else ["--length", given]
    assert cli.main([*words, *option]) == 0
    used = given or OLD  # the default is the earlier name
    # the earlier name keeps the file name the earlier results have; any other gains the length
    file = name if used == OLD else f"{name}-length-{used}"
    assert [p.name for p in (tmp_path / "results").iterdir()] == [f"{file}.json"]
    written = json.loads((tmp_path / "results" / f"{file}.json").read_text(encoding="utf-8"))
    assert asked == [used]
    if used == OLD:  # the command is written as `main` wrote it, which the same words re-run
        assert "--length" not in written["command"]
    else:
        assert written["command"].endswith(f"--length {used}")
    assert written["result"] == {"stand_in": True, "length": used}
    assert written["exit_code"] == 0
    capsys.readouterr()


@pytest.mark.parametrize(
    ("words", "module", "function", "name"),
    [
        (["coarsen", "initial"], degrade, "labels_against_themselves", "coarsen-initial"),
        (["coarsen-read", "initial", "cycled", "stored"], coarse_reading, "run", "coarsen-read"),
        (
            ["read-conditions", "initial", "--seed", "3"],
            coarse_reading,
            "run_conditions",
            "conditions-read",
        ),
    ],
)
def test_a_run_with_the_newer_length_never_takes_the_file_of_an_earlier_one(
    monkeypatch, tmp_path, words, module, function, name
):
    results = tmp_path / "results"
    results.mkdir()
    earlier = results / f"{name}.json"
    earlier.write_text('{"result": "scored with the earlier length"}', encoding="utf-8")
    monkeypatch.setattr(module, function, lambda *args, length=OLD, **kwargs: {"stand_in": True})
    for table_name in ("table", "conditions_table"):
        if hasattr(module, table_name):
            monkeypatch.setattr(module, table_name, lambda found: "A TABLE")
    assert cli.main([*words, "--length", NEW]) == 0
    assert earlier.read_text(encoding="utf-8") == '{"result": "scored with the earlier length"}'
    assert (results / f"{name}-length-{NEW}.json").exists()
    assert sorted(p.name for p in results.iterdir()) == sorted(
        [earlier.name, f"{name}-length-{NEW}.json"]
    )
    # a repeat under the same name keeps the recorder's rule: the earlier file is set aside
    assert cli.main([*words, "--length", NEW]) == 0
    assert len(list(results.glob(f"{name}-length-{NEW}.*.json"))) == 1
    # the earlier length writes the earlier name, setting aside what is there
    assert cli.main([*words, "--length", OLD]) == 0
    assert "--length" not in json.loads(earlier.read_text(encoding="utf-8"))["command"]
    assert len(list(results.glob(f"{name}.*.json"))) == 1


@pytest.mark.parametrize(
    "words", [["coarsen", "initial"], ["coarsen-read", "initial"], ["read-conditions", "initial"]]
)
def test_an_unknown_length_is_refused_before_anything_runs(tmp_path, words):
    extra = ["--seed", "1"] if words[0] == "read-conditions" else []
    with pytest.raises(SystemExit) as stopped:
        cli.main([*words, *extra, "--length", "2026-12-19"])
    assert stopped.value.code == 2
    assert not (tmp_path / "results").exists()


def test_commands_that_never_measure_length_have_no_length_option(tmp_path):
    for words in (["plan", "--crops", "3"], ["map", "initial"], ["detect", "initial"]):
        with pytest.raises(SystemExit) as stopped:
            cli.main([*words, "--length", NEW])
        assert stopped.value.code == 2


# ---------------------------------------------------------------- the functions that pass it on


def test_the_label_totals_of_labelled_crops_are_measured_by_the_name_given():
    lost = drawn_band(1.41, 45, (0.1, 0.3))
    labels = {"labels": {"crop-0001.png": three_classes(open_=lost)}, "missing": []}
    key = {"crop-0001.png": {"section": "initial", "weight": 2.0}}
    nm = cracks.SECTIONS["initial"].nm_per_px
    old = crops.weighted_totals(labels, key, length=OLD)["initial"]["open"]
    new = crops.weighted_totals(labels, key, length=NEW)["initial"]["open"]
    default = crops.weighted_totals(labels, key)["initial"]["open"]
    assert old["length_nm"] == 0.0
    assert new["length_nm"] == pytest.approx(2.0 * nm * measure(lost, length=NEW).length)
    assert default == old and old["area_nm2"] == new["area_nm2"]


def test_the_check_of_the_pages_reads_widths_at_the_skeleton_of_the_length_it_is_given(
    monkeypatch,
):
    lost = drawn_band(1.41, 45, (0.1, 0.3))
    stack = three_classes(open_=lost, hairline=lost, in_grain=lost, shape=lost.shape)
    monkeypatch.setattr(cracks, "tiles", lambda s, labels="assisted": [cracks.Tile(s, 0)])
    monkeypatch.setattr(cracks, "tile_mask", lambda tile, labels="assisted": stack)
    image = [f"{cracks.Tile(s, 0).stem}.png" for s in cracks.SECTIONS]
    labelled = int(lost.sum())
    table = pd.DataFrame(
        {
            "image": image,
            "first_version": 0,
            **{f"{c}_labelled": labelled for c in checks._CSV_CLASSES},
        }
    )
    monkeypatch.setattr(checks, "scores", lambda: table)
    default, new = checks.channels(), checks.channels(NEW)
    assert default["skeleton"] == OLD and new["skeleton"] == NEW
    assert checks.channels(OLD)["skeleton"] == OLD
    assert new["median_label_width_px"]["open"] == pytest.approx(2.0, abs=1.1)
    assert default["tiles_whose_page_total_equals_the_published_class_total"] == [[3] * 3] * 3


# ---------------------------------------------------------------- real tiles, where the data are


@needs_data
@pytest.mark.parametrize("section", ["initial", "cycled"])
def test_on_a_real_tile_the_two_lengths_agree_within_a_quarter_where_the_fault_is_not_at_work(
    section,
):
    """A tile's whole-tile length with the two names, 25% being a bound chosen here to show that
    the two agree to within what a thinning can change, not a result and not a pass mark."""
    tile = next(
        t
        for t in cracks.tiles(section)
        if t.row % 2 == 0 and t.col % 2 == 0 and cracks.tile_mask(t).any()
    )
    mask = cracks.tile_mask(tile).any(0)
    old, new = measure(mask, length=OLD), measure(mask, length=NEW)
    assert new.count == old.count and new.area == old.area
    assert new.length >= old.length - 1e-9
    assert new.length == pytest.approx(old.length, rel=0.25)


# ---------------------------------------------------------------- the data checks take the length


@pytest.mark.parametrize(
    ("length", "name"), [(OLD, "data-checks.json"), (NEW, "data-checks-length-2026-12-20.json")]
)
def test_the_report_of_the_data_checks_is_named_by_the_length_it_was_made_with(
    tmp_path, length, name
):
    """The same rule as `coarsen`, `coarsen-read` and `read-conditions`: the earlier name only for
    the earlier length. Called on a temporary folder; the command is not run."""
    folder = tmp_path / "somewhere"
    written = checks.write_report({"counts": {"initial": 1}}, length, folder)
    assert written == folder / name
    assert [p.name for p in folder.iterdir()] == [name]
    assert json.loads(written.read_text(encoding="utf-8")) == {"counts": {"initial": 1}}
    default = checks.write_report({}, folder=folder)
    assert default.name == "data-checks.json"  # the earlier length, and the earlier file name


@pytest.mark.parametrize("given", [None, OLD, NEW])
def test_the_data_checks_command_takes_the_length_and_run_reads_the_widths_with_it(
    monkeypatch, tmp_path, capsys, given
):
    """Every check is replaced by a stand-in, so that nothing is read and nothing is written but
    the report, in the temporary results folder."""
    seen = {}
    # `checks` may hold its own copy of the results folder: send that to the temporary one too
    monkeypatch.setattr(checks, "RESULTS", tmp_path / "results", raising=False)

    def stand_in(name):
        def check(length=None):
            seen[name] = length
            return {name: True}

        check.__name__, check.__doc__ = name, "A stand-in."
        return check

    names = [
        *("counts", "positions", "coverage", "seeds", "channels", "repeats"),
        *("double_labels", "depth", "shared_pixels", "evenness", "grey_levels"),
    ]
    for name in names:
        monkeypatch.setattr(checks, name, stand_in(name))
    option = [] if given is None else ["--length", given]
    assert cli.main(["check", *option]) == 0
    length = given or OLD
    assert seen["channels"] == length
    assert all(seen[n] is None for n in names if n != "channels")
    written = [p.name for p in (tmp_path / "results").iterdir()]
    assert written == ["data-checks.json" if length == OLD else f"data-checks-length-{length}.json"]


def test_no_path_of_check_writes_to_the_packages_results_folder_when_another_is_passed(
    monkeypatch, tmp_path
):
    """The package's results folder is pointed at one temporary folder and another is passed:
    the first stays empty (not even created). `checks` holds no copy of the folder taken when it
    was imported, which is how a report once reached the real one from a test."""
    assert not hasattr(checks, "RESULTS")
    package_folder, given = tmp_path / "package", tmp_path / "given"
    package_folder.mkdir()
    monkeypatch.setattr(paths, "RESULTS", package_folder)
    for name in (
        *("counts", "positions", "coverage", "seeds", "channels", "repeats"),
        *("double_labels", "depth", "shared_pixels", "evenness", "grey_levels"),
    ):
        monkeypatch.setattr(checks, name, lambda length=None, name=name: {name: True})
        getattr(checks, name).__name__ = name
    for length in LENGTHS:
        checks.run(length, folder=given)
    assert sorted(p.name for p in given.iterdir()) == [
        "data-checks-length-2026-12-20.json",
        "data-checks.json",
    ]
    assert list(package_folder.iterdir()) == []
    checks.write_report({}, folder=given)
    assert list(package_folder.iterdir()) == []
