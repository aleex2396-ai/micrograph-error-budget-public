"""The verdicts between the initial and the cycled section with every label edge moved.

Everything here is built: pictures of known shape, the built section of `built_published.py` and
results files written by the commands on it. Nothing reads a real image, label, map or trained
model, and nothing uses the graphics card.
"""

import json
import math
import re
from pathlib import Path

import built_published as world
import numpy as np
import pytest
from test_edges import crack, disc

from errorbudget import choose, cli, coverage, cracks, edges, paths, published, shifted, verdict
from errorbudget.record import output_hash

SHIFTS = tuple(edges.SHIFTS)
CLASSES = ("in_grain", "hairline", "open", "any")


def files_under(folder):
    return sorted(p.relative_to(folder).as_posix() for p in Path(folder).rglob("*") if p.is_file())


def read_file(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


# ---- 1. edges.shifted_shares ---------------------------------------------------------------------


def shapes():
    out = {}
    for width in (2, 4, 8):
        for degrees in (0, 20, 45):
            out[f"strip {width} px at {degrees} degrees"] = crack(width, 120.0, degrees)
    out["disc"] = disc(10)
    return out


@pytest.mark.parametrize("name", list(shapes()))
def test_1_at_zero_shifted_shares_is_the_redrawn_label_and_at_each_shift_it_is_shift_edges(name):
    mask = shapes()[name]
    got = edges.shifted_shares(mask, (0, *SHIFTS))
    assert list(got) == [0, *SHIFTS]
    stack = np.zeros((3, *mask.shape), bool)
    stack[0] = mask
    redrawn = edges.edge_line(stack, shifts=SHIFTS)["classes"]["in_grain"]["redrawn"]["area"]
    assert float(got[0].sum(dtype=np.float64)) == redrawn  # the re-drawn label, not the label
    for by in SHIFTS:
        assert np.array_equal(got[by], edges.shift_edges(mask, by)), by
        assert got[by].dtype == np.float32 and got[by].shape == mask.shape


def test_1_zero_is_the_redrawn_label_which_differs_from_the_label_as_it_is():
    mask = crack(4, 120.0, 20)
    got = edges.shifted_shares(mask, (0,))[0]
    assert not np.array_equal(got, mask.astype(np.float32))  # shift_edges(mask, 0) is the label
    assert np.array_equal(edges.shift_edges(mask, 0), mask.astype(np.float32))


def test_1_one_fields_call_serves_every_shift_and_the_label_picture_is_checked(monkeypatch):
    calls = []
    real = edges._fields
    monkeypatch.setattr(edges, "_fields", lambda *a: calls.append(a) or real(*a))
    edges.shifted_shares(crack(4, 120.0, 20), (0, *SHIFTS))
    assert len(calls) == 1
    with pytest.raises(ValueError, match="two-dimensional"):
        edges.shifted_shares(np.zeros((3, 8, 8), bool), (0.5,))
    with pytest.raises(ValueError, match="finite"):
        edges.shifted_shares(np.zeros((8, 8), bool), (float("nan"),))


# ---- 2. published.shifted_labels -----------------------------------------------------------------


def put_bent_strip(mask_class):
    """One crack four pixels wide that crosses the border of the crop at rows 320 to 575: it runs
    down at 45 degrees from inside the crop, and turns to run along just beyond the border."""
    rows, cols = np.mgrid[:1024, :1024]
    # tile 0 starts at the section's (0, 0), so the crop's lower border is between rows 575 and 576
    down = (np.abs((rows - 480) - (cols - 40)) <= 2) & (rows >= 480) & (rows <= 579)
    along = (rows >= 577) & (rows <= 580) & (cols >= 117) & (cols <= 230)
    mask_class[:] = down | along


def test_2_each_whole_tile_is_shifted_and_then_cut_into_crops(tmp_path, monkeypatch):
    built = world.build(tmp_path, monkeypatch)
    put_bent_strip(built.masks[0][0])
    built.masks[0][1] = False
    found = published.crop_set("initial")
    got = published.shifted_labels("initial", found, SHIFTS)
    crossed = [(c.row, c.col) for c in found].index((320, 0))
    window = (slice(320, 576), slice(0, 256))
    strip = built.masks[0][0]
    assert strip[window].any() and strip[576:, :256].any()  # the strip crosses the crop's border
    for by in SHIFTS:
        whole = edges.shift_edges(strip, by)  # the tile shifted whole...
        assert got[float(by)]["in_grain"][crossed] == pytest.approx(
            float(whole[window].sum(dtype=np.float64)), rel=1e-12
        )  # ...then cut
        alone = edges.shift_edges(strip[window], by)  # the crop shifted on its own
        assert abs(got[float(by)]["in_grain"][crossed] - float(alone.sum())) > 0.1
    redrawn = edges.shifted_shares(strip, (0,))[0]
    assert got[0.0]["in_grain"][crossed] == pytest.approx(float(redrawn[window].sum()), rel=1e-12)


def test_2_a_crop_held_by_two_tiles_is_read_from_the_first_and_each_tile_is_read_once(
    tmp_path, monkeypatch
):
    built = world.build(tmp_path, monkeypatch)
    found = published.crop_set("initial")
    got = published.shifted_labels("initial", found, SHIFTS)
    at = [(c.row, c.col) for c in found].index(world.OVERLAPPED)
    # tiles 0, 1 and 32 all hold the crop whole; tile 0's 100 in-grain pixels are the one read
    assert got[published.AS_PUBLISHED]["in_grain"][at] == 100
    for key in (0.0, *map(float, SHIFTS)):
        assert got[key]["in_grain"][at] > 0
        assert got[key]["open"][at] == 0 and got[key]["hairline"][at] == 0  # not tiles 1 and 32
        assert got[key]["any"][at] > 0
    assert built.asked == [0, 1, 32]  # each tile that is some crop's first holder, read once


def test_2_as_published_is_what_labels_gives_on_the_same_built_tiles(tmp_path, monkeypatch):
    world.build(tmp_path, monkeypatch)
    found = published.crop_set("initial")
    got = published.shifted_labels("initial", found, SHIFTS)[published.AS_PUBLISHED]
    again = published._labels("initial", found)
    assert set(got) == set(again) == set(CLASSES)
    for name in CLASSES:
        assert np.array_equal(got[name], again[name]), name


def test_2_any_is_the_union_shifted_as_one_label_not_the_sum_of_the_shifted_classes(
    tmp_path, monkeypatch
):
    built = world.build(tmp_path, monkeypatch)
    found = published.crop_set("initial")
    got = published.shifted_labels("initial", found, (0.5,))
    at = [(c.row, c.col) for c in found].index(world.HAND)  # in-grain and open overlap here
    window = (slice(320, 576), slice(0, 256))
    tile = built.masks[0]
    union = edges.shift_edges(tile.any(0), 0.5)[window].sum(dtype=np.float64)
    assert got[0.5]["any"][at] == pytest.approx(float(union), rel=1e-12)
    parts = sum(got[0.5][n][at] for n in ("in_grain", "hairline", "open"))
    assert parts > got[0.5]["any"][at] + 50  # the overlap would be counted twice in the sum


def test_2_a_shift_of_zero_or_a_repeated_shift_is_refused(tmp_path, monkeypatch):
    world.build(tmp_path, monkeypatch)
    found = published.crop_set("initial")
    with pytest.raises(ValueError, match="always included"):
        published.shifted_labels("initial", found, (0, 0.5))
    with pytest.raises(ValueError, match="named once"):
        published.shifted_labels("initial", found, (0.5, 0.5))


# ---- 3. only the labels change -------------------------------------------------------------------


def walk(x):
    """Every number in a result is finite (a results file holds no Infinity or NaN)."""
    if isinstance(x, dict):
        for v in x.values():
            walk(v)
    elif isinstance(x, list):
        for v in x:
            walk(v)
    elif isinstance(x, float):
        assert math.isfinite(x)


def test_3_the_crops_drawn_in_every_repeat_are_the_same_under_every_version_of_the_labels(
    tmp_path, monkeypatch
):
    def refuse(*args, **kwargs):
        raise AssertionError("a real image, label or model was asked for")

    world.build(tmp_path, monkeypatch)
    monkeypatch.setattr(cracks, "root", refuse)  # nothing here can reach a real section
    monkeypatch.setattr(published.cracks, "root", refuse)
    real = coverage.draw
    drawn = []

    def watching(group_of, take, seed):
        picks = real(group_of, take, seed)
        drawn.append((tuple(int(g) for g in group_of), tuple(take), [p.index for p in picks]))
        return picks

    monkeypatch.setattr(coverage, "draw", watching)
    repeats = 4
    found = shifted.shifted_verdicts(("initial", "cycled"), SHIFTS, 0.0, "log-t", repeats, 1)
    versions = len(found["versions"])
    assert versions == 2 + len(SHIFTS)
    per_section = versions * len(CLASSES) * repeats
    assert len(drawn) == 2 * per_section
    for s in range(2):
        mine = drawn[s * per_section : (s + 1) * per_section]
        # draws are made version by version, class by class, repeat by repeat
        grid = [
            [mine[(v * len(CLASSES) + c) * repeats : (v * len(CLASSES) + c + 1) * repeats]
             for c in range(len(CLASSES))]
            for v in range(versions)
        ]  # fmt: skip
        for repeat in range(repeats):
            first = grid[0][0][repeat]
            assert all(grid[v][c][repeat] == first for v in range(versions) for c in range(4))
        assert len({tuple(grid[0][0][r][2]) for r in range(repeats)}) > 1  # repeats do differ
    # the design (groups and crops to take) is the guided choice on the score, the same throughout
    assert len({d[0] for d in drawn[:per_section]}) == 1
    # and the run is the whole of what the issue names: built section, 10 rows a class, area only
    assert found["population"]["initial"]["crops_in_set"] == 18
    assert found["population"]["cycled"]["crops_drawn"] == 11
    assert set(found["verdicts"]) == set(CLASSES)
    assert all(len(rows) == 10 for rows in found["verdicts"].values())
    assert (
        found["measured"].startswith("area only") and "length is not computed" in found["measured"]
    )
    assert found["reproduces"] is None  # only a run with a recorded file to compare with fills it
    walk(found)


def test_3_the_population_of_a_version_is_the_published_set_with_only_the_labels_replaced(
    tmp_path, monkeypatch
):
    world.build(tmp_path, monkeypatch)
    set_ = published.read_set("initial")
    moved = published.shifted_labels("initial", set_.crops, SHIFTS)
    other = __import__("dataclasses").replace(set_, label=moved[0.5])
    assert other.crops is set_.crops and other.map == set_.map
    for name in CLASSES:
        a, b = set_.population(name), other.population(name)
        assert np.array_equal(a.model, b.model) and np.array_equal(a.score, b.score)
        assert a.area_px == b.area_px and not np.array_equal(a.truth, b.truth)


# ---- 4. the rows as published reproduce the recorded verdicts ------------------------------------

COSTS = ["--cost-wrong-accept", "5", "--cost-wrong-reject", "2", "--cost-more-imaging", "0.5"]
RECORDED = "section-verdicts-k0-log-t-initial-cycled-stored.json"
MINE = "shifted-verdicts-initial-cycled.json"
RUN = ["shifted-verdicts", "initial", "cycled", "--k", "0", "--method", "log-t"]


def draw_all(tmp_path, monkeypatch, repeats="6"):
    """`label-draws` and `section-verdicts` on the three built sections, as the plan runs them."""
    built = world.build(tmp_path, monkeypatch)
    for section, crops in choose.SCORED_CROPS.items():
        args = ["label-draws", section, "--crops", str(crops), "--k", "0", "--method", "log-t"]
        assert cli.main([*args, "--repeats", repeats, "--seed", "1"]) == 0
    files = [
        str(built.results / f"label-draws-{s}-n{n}-k0-log-t.json")
        for s, n in choose.SCORED_CROPS.items()
    ]
    assert cli.main(["section-verdicts", *files, *COSTS]) == 0
    return built, files


def test_4_the_rows_as_published_equal_choose_between_field_for_field_and_every_class_has_a_table(
    tmp_path, monkeypatch, capsys
):
    built, files = draw_all(tmp_path, monkeypatch)
    capsys.readouterr()
    assert cli.main([*RUN, "--repeats", "6", "--seed", "1"]) == 0
    result = read_file(built.results / MINE)["result"]
    between = choose.between(
        [choose.read_result(f) for f in files],
        {"wrong_accept": 5.0, "wrong_reject": 2.0, "more_imaging": 0.5},
    )
    assert result["reproduces"]["same"] is True and result["reproduces"]["differences"] == []
    assert result["reproduces"]["sentence"] == "reproduces the recorded verdicts"
    assert (
        result["reproduces"]["recorded_output_sha256"]
        == read_file(built.results / RECORDED)["output_sha256"]
    )
    for name in CLASSES:
        row = next(r for r in result["verdicts"][name] if r["name"] == "both as published")
        old = next(
            v
            for v in between["verdicts"]
            if v["sections"] == ["initial", "cycled"]
            and v["class"] == name
            and v["level"] == "scored"
        )
        for field in ("ratio", "lower", "upper", "answers", "flips"):
            assert row["first_repeat"][field] == json.loads(json.dumps(old["first_repeat"][field]))
        assert row["over_repeats"]["shares"] == old["over_repeats"]["shares"]
        assert row["over_repeats"]["repeats"] == 6
    text = shifted.markdown(read_file(built.results / MINE))  # test 7: a table for every class
    for name in ("in-grain", "hairline", "open", "all classes"):
        assert f"<!-- table: shifted verdicts, {name} -->" in text
    assert text.count(choose.WORDS) == 4 and text.count("<!-- end table -->") == 4
    for name in ("both as published", "both re-drawn, zero shift", "both -1", "both +1",
                 "initial +0.5, cycled re-drawn", "cycled -0.5, initial re-drawn"):  # fmt: skip
        assert text.count(f"| {name} |") == 4


def test_4_a_recorded_file_that_differs_in_one_figure_is_reported_and_the_command_ends_with_2(
    tmp_path, monkeypatch, capsys
):
    built, _ = draw_all(tmp_path, monkeypatch)
    capsys.readouterr()
    record = read_file(built.results / RECORDED)
    victim = next(v for v in record["result"]["verdicts"] if v["sections"] == ["initial", "cycled"])
    victim["first_repeat"]["ratio"] *= 1.0000001
    record["output_sha256"] = output_hash(record["result"])  # a file that is whole but not equal
    other = tmp_path / "changed.json"
    other.write_text(json.dumps(record), encoding="utf-8")
    assert cli.main([*RUN, "--repeats", "6", "--seed", "1", "--recorded", str(other)]) == 2
    out, err = capsys.readouterr()
    result = read_file(built.results / MINE)["result"]
    assert result["reproduces"]["same"] is False
    assert len(result["reproduces"]["differences"]) == 1
    assert ".first_repeat.ratio: recorded" in result["reproduces"]["differences"][0]
    assert "first_repeat.ratio" in err and "nothing of the shifted reading goes on a page" in out
    assert read_file(built.results / RECORDED) != record  # the recorded file itself is not touched
    # a recorded file that is not whole (its hash does not fit) is refused before anything is drawn
    record["result"]["verdicts"][0]["first_repeat"]["ratio"] += 1
    tampered = tmp_path / "tampered.json"
    tampered.write_text(json.dumps(record), encoding="utf-8")
    before = files_under(built.results)
    assert cli.main([*RUN, "--repeats", "6", "--seed", "1", "--recorded", str(tampered)]) == 1
    assert "output_sha256 is not the hash" in capsys.readouterr().err
    assert files_under(built.results) == before


def test_4_a_run_needs_its_k_method_repeats_and_seed(tmp_path, monkeypatch, capsys):
    world.build(tmp_path, monkeypatch)
    with pytest.raises(SystemExit) as stopped:
        cli.main(["shifted-verdicts", "initial", "cycled"])
    assert stopped.value.code == 2
    assert "--k, --method, --repeats, --seed" in capsys.readouterr().err


# ---- 5. the answers at each tolerance, and the pairing of the repeats ----------------------------


def entry(estimate, repeats):
    """One version of one class of one section: the first repeat and every repeat. The standard
    error is half a percent of the estimate, so that a range is a few percent wide."""
    one = {
        "estimate": estimate,
        "standard_error": estimate * 0.005,
        "degrees_of_freedom": 9.0,
        "lower": None,
        "upper": None,
        "unbounded_above": False,
        "range_status": "ok",
    }
    many = {
        "estimate": [float(e) for e in repeats],
        "standard_error": [e * 0.005 for e in repeats],
        "degrees_of_freedom": [9.0] * len(repeats),
    }
    return {"first": one, "per": many}


def built_draws(plus_one=1250.0):
    """The initial section is 1,000 everywhere; the cycled is 1,150 (a ratio of 1.15) everywhere
    but at +1, where it is `plus_one`. At +0.5 and -0.5 the third repeat is twice as large in both
    sections (2,000 and 2,300), so that only repeat i paired with repeat i keeps the ratio."""
    versions = shifted._versions(SHIFTS)
    draws = {"initial": {}, "cycled": {}}
    for name in CLASSES:
        draws["initial"][name] = {v: entry(1000.0, [1000.0, 1000.0, 1000.0]) for v in versions}
        draws["cycled"][name] = {v: entry(1150.0, [1150.0, 1150.0, 1150.0]) for v in versions}
        draws["cycled"][name]["+1"] = entry(plus_one, [plus_one] * 3)
        draws["initial"][name]["+0.5"] = entry(1000.0, [1000.0, 1000.0, 2000.0])
        draws["cycled"][name]["+0.5"] = entry(1150.0, [1150.0, 1150.0, 2300.0])
        draws["initial"][name]["-0.5"] = entry(1000.0, [1000.0, 1000.0, 2000.0])
        draws["cycled"][name]["-0.5"] = entry(1150.0, [1150.0, 1150.0, 2300.0])
    return draws


AREAS = {"initial": 1000, "cycled": 1000}


def rows_of(draws):
    return {r["name"]: r for r in shifted.verdict_rows(draws, AREAS, SHIFTS)["open"]}


def test_5_a_ratio_that_crosses_the_20_percent_band_only_at_plus_one_differs_there_only():
    rows = rows_of(built_draws())
    answers = {
        t: a["answer"]
        for t, a in rows["both re-drawn, zero shift"]["first_repeat"]["answers"].items()
    }
    assert answers == {
        "1.1": verdict.REAL,
        "1.2": verdict.NO_MATTER,
        "1.3": verdict.NO_MATTER,
        "1.5": verdict.NO_MATTER,
    }
    plus = rows["both +1"]
    assert plus["first_repeat"]["answers"]["1.2"]["answer"] == verdict.REAL
    assert plus[shifted.DIFFERS_AT] == {"differs": True, "tolerances": ["1.2"]}
    assert plus[shifted.DIFFERS_FROM_PUBLISHED] == {"differs": True, "tolerances": ["1.2"]}
    for name, row in rows.items():
        if name != "both +1":
            assert row[shifted.DIFFERS_AT] == {"differs": False, "tolerances": []}, name
            assert row[shifted.DIFFERS_FROM_PUBLISHED] == {"differs": False, "tolerances": []}, name


def test_5_a_row_that_changes_no_answer_says_so_and_the_one_that_changes_two_names_both():
    rows = rows_of(built_draws(plus_one=1320.0))  # 1.32: real at 10% and 20%, cannot tell at 30%
    plus = rows["both +1"]
    assert plus[shifted.DIFFERS_AT]["tolerances"] == ["1.2", "1.3"]
    assert plus[shifted.DIFFERS_AT]["differs"] is True
    assert rows["both +0.5"][shifted.DIFFERS_AT]["differs"] is False


def test_5_the_one_section_rows_pair_repeat_i_with_repeat_i():
    rows = rows_of(built_draws())
    for name in (
        "initial +0.5, cycled re-drawn",
        "cycled +0.5, initial re-drawn",
        "initial -0.5, cycled re-drawn",
        "cycled -0.5, initial re-drawn",
    ):
        assert name in rows
    # the initial section at +0.5 with the cycled one re-drawn: repeats are 1000, 1000, 2000 against
    # 1150, 1150, 1150; the cycled one at +0.5 would have been 2300 in the third.
    third = rows["initial +0.5, cycled re-drawn"]["over_repeats"]
    assert third["repeats"] == 3
    shares = third["shares"]["1.2"]
    # repeat 3 pairs 2000 with 1150: a ratio of 0.575, a real difference with A higher; repeats 1
    # and 2 give 1.15, no difference that matters at 20%
    assert shares[verdict.NO_MATTER] == pytest.approx(2 / 3)
    assert shares[verdict.REAL] == pytest.approx(1 / 3) and shares[
        "real_higher_A"
    ] == pytest.approx(1 / 3)
    both = rows["both +0.5"]["over_repeats"]["shares"]["1.2"]
    assert both[verdict.NO_MATTER] == pytest.approx(1.0)  # 2000 with 2300: the ratio 1.15 again
    assert rows["both +0.5"]["first_repeat"]["ratio"] == pytest.approx(1.15)


def test_5_the_rows_are_the_published_the_redrawn_the_shifted_and_four_of_one_section():
    names = [r["name"] for r in shifted.row_plan(SHIFTS)]
    assert names == [
        "both as published",
        "both re-drawn, zero shift",
        "both -1",
        "both -0.5",
        "both +0.5",
        "both +1",
        "initial -0.5, cycled re-drawn",
        "cycled -0.5, initial re-drawn",
        "initial +0.5, cycled re-drawn",
        "cycled +0.5, initial re-drawn",
    ]
    with pytest.raises(ValueError, match="not among"):
        shifted._check_shifts((-1, 1), (0.5,))
    with pytest.raises(ValueError, match="not 0"):
        shifted._check_shifts((0, 1), ())


# ---- 6. the stored section is refused ------------------------------------------------------------


def test_6_the_stored_section_is_refused_by_the_functions(tmp_path, monkeypatch):
    world.build(tmp_path, monkeypatch)
    found = published.crop_set("stored")
    with pytest.raises(ValueError, match="stored section is not read for moved labels"):
        published.shifted_labels("stored", found, SHIFTS)
    for sections in (("initial", "stored"), ("initial", "cycled", "stored"), ("stored",)):
        with pytest.raises(ValueError, match="stored section is not read for moved labels"):
            shifted.shifted_verdicts(sections, SHIFTS, 0.0, "log-t", 3, 1)
    for sections in (("initial",), ("initial", "initial"), ()):
        with pytest.raises(ValueError, match="once each"):
            shifted.shifted_verdicts(sections, SHIFTS, 0.0, "log-t", 3, 1)
    assert built_asked_nothing(tmp_path)


def built_asked_nothing(tmp_path):
    return not (tmp_path / "results" / MINE).exists()


def test_6_the_stored_section_is_refused_by_the_command_and_by_its_layout(
    tmp_path, monkeypatch, capsys
):
    built = world.build(tmp_path, monkeypatch)
    before = files_under(tmp_path)
    for extra in ([], ["--layout-only"]):
        args = ["shifted-verdicts", "initial", "stored", *extra]
        if not extra:
            args += ["--k", "0", "--method", "log-t", "--repeats", "3", "--seed", "1"]
        assert cli.main(args) == 1
        assert "stored section is not read for moved labels" in capsys.readouterr().err
    assert files_under(tmp_path) == before and built.asked == []


def test_6_layout_only_reads_no_label_and_no_map_and_writes_nothing(tmp_path, monkeypatch, capsys):
    built = world.build(tmp_path, monkeypatch)

    def refuse(*args, **kwargs):
        raise AssertionError("a label or map value was read")

    for module, name in ((cracks, "tile_mask"), (published, "read_set"), (published, "_labels")):
        monkeypatch.setattr(module, name, refuse)
    monkeypatch.setattr(published, "_read_map_for", refuse)
    monkeypatch.setattr(published, "read_map", refuse)
    monkeypatch.setattr(published, "shifted_labels", refuse)
    monkeypatch.setattr(shifted, "time_one_tile", lambda: (0.5, 30))
    before = files_under(tmp_path)
    assert cli.main(["shifted-verdicts", "initial", "cycled", "--layout-only"]) == 0
    shown = capsys.readouterr().out
    assert files_under(tmp_path) == before and built.asked == []
    assert "initial: 3 tiles to move" in shown and "18 crops in the set" in shown
    assert "10 crops drawn" in shown and "11 crops drawn" in shown
    assert "cycled: 3 tiles to move" in shown
    assert "estimated length of the recorded run: about" in shown and "not a measurement" in shown
    for total in (656, 556, 100, 200):  # the built labels' counts do not appear
        assert f" {total} " not in shown


# ---- 7. shifted-tables ---------------------------------------------------------------------------


def hand_made():
    """A results file, small enough to work the table out by hand: one class, three rows."""

    def first(ratio, lower, upper, real):
        answers = {
            t: {"answer": a, "higher": h, "detail": ""}
            for t, (a, h) in zip(
                ("1.1", "1.2", "1.3", "1.5"),
                (
                    (verdict.REAL, "B") if real else (verdict.NO_MATTER, None),
                    (verdict.NO_MATTER, None),
                    (verdict.CANNOT_TELL, None),
                    (verdict.NO_MATTER, None),
                ),
                strict=True,
            )
        }
        return {"ratio": ratio, "lower": lower, "upper": upper, "answers": answers, "flips": {}}

    def total(estimate, lower, upper, unbounded=False):
        return {"estimate": estimate, "lower": lower, "upper": upper, "unbounded_above": unbounded}

    def row(name, kind, a, b, ratio, lower, upper, real, share, differs):
        return {
            "name": name,
            "kind": kind,
            "initial": a,
            "cycled": b,
            "first_repeat": first(ratio, lower, upper, real),
            "over_repeats": {"shares": {"1.2": {verdict.NO_MATTER: share}}},
            shifted.DIFFERS_AT: {"differs": bool(differs), "tolerances": differs},
        }

    rows = [
        row(
            "both as published",
            "published",
            "as_published",
            "as_published",
            1.5,
            1.25,
            1.75,
            True,
            0.9,
            [],
        ),
        row(
            "both re-drawn, zero shift",
            "base",
            "redrawn",
            "redrawn",
            1.0,
            0.875,
            1.125,
            False,
            0.8,
            [],
        ),
        row("both +1", "both", "+1", "+1", 1.25, 1.0, None, True, 0.125, ["1.1", "1.3"]),
    ]
    return {
        "command": "errorbudget shifted-verdicts initial cycled --k 0.0 --method log-t",
        "exit_code": 0,
        "result": {
            "k": 0.0,
            "method": "log-t",
            "repeats": 2000,
            "seed": 1,
            "tolerances": [1.1, 1.2, 1.3, 1.5],
            "sections": ["initial", "cycled"],
            "population": {"initial": {"area_px": 1000}, "cycled": {"area_px": 2000}},
            "corrected_totals": {
                "initial": {
                    "open": {
                        "as_published": total(10.0, 5.0, 20.0),
                        "redrawn": total(10.0, 5.0, None, True),
                        "+1": total(None, None, None),
                    }
                },
                "cycled": {
                    "open": {
                        "as_published": total(30.0, 15.0, 60.0),
                        "redrawn": total(20.0, None, None),
                        "+1": total(25.0, 10.0, 50.0),
                    }
                },
            },
            "verdicts": {"open": rows},
            "reproduces": {
                "recorded_file": "section-verdicts-k0-log-t-initial-cycled-stored.json",
                "recorded_output_sha256": "0" * 64,
                "same": True,
                "sentence": "reproduces the recorded verdicts",
                "differences": [],
            },
        },
    }


EXPECTED = """<!-- table: shifted verdicts, open -->
| Labels | Initial: corrected total, share of the set's area (95% range) | Cycled: corrected total, share of the set's area (95% range) | Ratio cycled over initial (95% range) | Answer at 10% | Answer at 20% | Answer at 30% | Answer at 50% | Repeats giving the base's answer at 20% | Differs from zero shift |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| both as published | 1.000% (0.500% to 2.000%) | 1.500% (0.750% to 3.000%) | 1.50 (1.25 to 1.75) | real (B higher) | no matter | cannot tell | no matter | 90.0% | no |
| both re-drawn, zero shift | 1.000% (0.500% to no upper end) | 1.000% (no range) | 1.00 (0.88 to 1.13) | no matter | no matter | cannot tell | no matter | 80.0% | no |
| both +1 | no total | 1.250% (0.500% to 2.500%) | 1.25 (1.00 to no upper end) | real (B higher) | no matter | cannot tell | no matter | 12.5% | yes, at 10%, 30% |

Every corrected total is corrected towards the dataset's published labels, not towards the truth. k = 0, range log-t, 2000 repeats, seed 1; area only. The base is both sections' label re-drawn at zero shift; the re-drawing's own effect is the row of the re-drawn labels against the published labels as they are.
<!-- end table -->
"""  # noqa: E501


def test_7_the_tables_of_a_built_file_equal_the_hand_made_table(tmp_path, monkeypatch, capsys):
    world.build(tmp_path, monkeypatch)
    record = hand_made()
    assert shifted.markdown(record) == EXPECTED
    source = tmp_path / "shifted.json"
    source.write_text(json.dumps(record), encoding="utf-8")
    out = tmp_path / "tables.md"
    before = files_under(paths.RESULTS) if Path(paths.RESULTS).exists() else []
    assert cli.main(["shifted-tables", str(source), "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == EXPECTED
    assert (files_under(paths.RESULTS) if Path(paths.RESULTS).exists() else []) == before
    assert cli.main(["shifted-tables", str(source)]) == 0
    assert capsys.readouterr().out == EXPECTED
    inside = paths.RESULTS / "t.md"
    assert cli.main(["shifted-tables", str(source), "--out", str(inside)]) == 1
    assert "inside the results folder" in capsys.readouterr().err
    assert not inside.exists()


def test_7_a_file_of_another_command_or_an_unfinished_run_is_refused(tmp_path, monkeypatch, capsys):
    world.build(tmp_path, monkeypatch)
    other = hand_made()
    other["command"] = "errorbudget section-verdicts a.json b.json"
    with pytest.raises(ValueError, match="not the result of shifted-verdicts"):
        shifted.markdown(other)
    other["result"] = {"verdicts": [], "sections": ["initial", "cycled"]}
    with pytest.raises(ValueError, match="not the result of shifted-verdicts"):
        shifted.markdown(other)
    unfinished = hand_made()
    unfinished["exit_code"] = 1
    with pytest.raises(ValueError, match="not the record of a finished run"):
        shifted.markdown(unfinished)
    bad = tmp_path / "other.json"
    bad.write_text(json.dumps(other), encoding="utf-8")
    assert cli.main(["shifted-tables", str(bad)]) == 1
    assert "not the result of shifted-verdicts" in capsys.readouterr().err


def test_7_a_file_that_did_not_reproduce_the_recorded_verdicts_is_refused(
    tmp_path, monkeypatch, capsys
):
    world.build(tmp_path, monkeypatch)
    good = hand_made()
    assert good["result"]["reproduces"]["same"] is True
    assert shifted.markdown(good) == EXPECTED
    bad = hand_made()
    bad["result"]["reproduces"] = {
        "recorded_file": "section-verdicts-k0-log-t-initial-cycled-stored.json",
        "recorded_output_sha256": "0" * 64,
        "same": False,
        "sentence": "does not reproduce the recorded verdicts",
        "differences": ["row 2: the ratio is 1.25 but was recorded as 1.5"],
    }
    with pytest.raises(ValueError, match="did not reproduce the recorded verdicts") as refusal:
        shifted.markdown(bad)
    assert "row 2: the ratio is 1.25 but was recorded as 1.5" in str(refusal.value)
    source = tmp_path / "unreproduced.json"
    source.write_text(json.dumps(bad), encoding="utf-8")
    out = tmp_path / "tables.md"
    assert cli.main(["shifted-tables", str(source), "--out", str(out)]) == 1
    err = capsys.readouterr().err
    assert "did not reproduce the recorded verdicts" in err
    assert "row 2: the ratio is 1.25 but was recorded as 1.5" in err
    assert not out.exists()
    assert cli.main(["shifted-tables", str(source)]) == 1
    assert capsys.readouterr().out == ""
    unsaid = hand_made()
    del unsaid["result"]["reproduces"]
    with pytest.raises(ValueError, match="did not reproduce the recorded verdicts"):
        shifted.markdown(unsaid)


# ---- 8. nothing here reads a real label, map or model --------------------------------------------


def test_8_the_new_code_needs_no_pytorch_and_no_graphics_card():
    source = Path(shifted.__file__).read_text(encoding="utf-8")
    assert "torch" not in source and "cuda" not in source.lower()
    assert "torch" not in Path(edges.__file__).read_text(encoding="utf-8")


def test_8_the_timing_of_a_made_up_tile_reads_no_label():
    seconds, cracks = shifted.time_one_tile(cracks=2)
    assert seconds > 0 and cracks == 2
    mask = shifted._made_up_tile(2)
    assert mask.shape == (1024, 1024) and mask.any()


# ---- the page: not yet read ----------------------------------------------------------------------

PAGE = (Path(__file__).resolve().parents[1] / "docs" / "error-budget.md").read_text(
    encoding="utf-8"
)
HEADING = "Does the verdict change when label edges move?"
TABLE_NAME = re.compile(r"<!-- table: (.+?) -->")


def section(heading=HEADING):
    start = PAGE.index(f"\n## {heading}\n") + 1
    end = PAGE.find("\n## ", start + 1)
    return PAGE[start : end if end != -1 else len(PAGE)]


def test_the_page_section_says_not_yet_read_until_the_recorded_run_exists():
    text = " ".join(section().split())
    results = Path(paths.RESULTS) / MINE
    if "**Not yet read.**" in text:  # before the run: no table on the page
        assert "<!-- table:" not in section()
        return
    if not results.is_file():  # a copy without the results files (the page names the run)
        pytest.skip("the recorded run is not here")
    expected = shifted.markdown(
        read_file(results)
    )  # once the run exists, the tables are held equal
    # the same tables, in the same order, none extra and none twice, anywhere on the page
    on_page = [n for n in TABLE_NAME.findall(PAGE) if n.startswith("shifted verdicts")]
    assert on_page == TABLE_NAME.findall(expected) and on_page
    for block in expected.split("<!-- end table -->")[:-1]:
        assert (block.strip("\n") + "\n<!-- end table -->") in section()


def test_the_page_section_says_what_is_read_and_what_is_not():
    text = " ".join(section().split())
    assert "uv run errorbudget shifted-verdicts initial cycled --k 0 --method log-t" in text
    assert "--repeats 2000 --seed 1" in text
    assert "--layout-only" in text and "shifted-tables" in text
    assert "stored section" in text and "docs/analysis-plan.md, section 2" in text
    assert "area only" in text.lower() and "issue 77" in text
    assert "proposed, the project's own choice" in text
    assert text.count("The alternative is") == 3
    assert "reproduces the recorded verdicts" in text and "exit code 2" in text
    assert "corrected towards the dataset's published labels, not towards the truth" in text
    assert "shifted-verdicts-initial-cycled.json" in text
    for name in ("section-verdicts-k0-log-t-initial-cycled-stored.json", "p3-verdicts-k0"):
        assert name in text
    if "**Not yet read.**" in text:
        assert "no figure of a real section" in text


def test_the_page_shifts_are_the_budgets_shifts_and_the_tolerances_the_verdicts():
    text = " ".join(section().split())
    assert tuple(edges.SHIFTS) == (-1, -0.5, 0.5, 1)
    assert "-1, -0.5, +0.5 and +1 pixel" in text or "−1, −0.5, +0.5 and +1 pixel" in text
    assert choose.TOLERANCES == (1.1, 1.2, 1.3, 1.5) and "10%, 20%, 30% and 50%" in text
    assert shifted.ONE_SECTION == (-0.5, 0.5)


def test_the_page_names_the_one_recorded_run_and_it_reproduced_the_recorded_verdicts():
    """Once the run exists, the section says where it comes from, and the file reproduces the
    recorded verdicts (a file that did not is not put on the page)."""
    results = Path(paths.RESULTS) / MINE
    run = Path(paths.RESULTS) / "runs" / "shifted-verdicts-20261221.run.json"
    if not (results.is_file() and run.is_file()):
        pytest.skip("the recorded run is not here")
    record = json.loads(run.read_text(encoding="utf-8"))
    assert record["status"] == "finished" and record["exit_code"] == 0
    assert record["commit"].startswith("9a54423")
    assert read_file(results)["result"]["reproduces"]["same"] is True
    text = " ".join(section().split())
    assert "**Not yet read.**" not in text
    assert "commit `9a54423`, step `shifted-verdicts-20261221`" in text
    start, end = record["start"][11:19], record["end"][11:19]
    assert f"from {start} to {end} (laptop time), exit code 0" in text
    assert "its rows with the published labels as they are reproduce the recorded verdicts" in text
