"""Known answers for the second electrode image: its loader, its pore area and its command.

Every file and image here is built by `built_nmc811` (discs on a dark ground, a segmentation in
three colours); no real image is read, no crack model is loaded, and nothing is written outside
pytest's temporary folder. The data tests that read the real image are in `test_nmc811_real.py`.
"""

import ast
import dataclasses
import json
import re
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import built_accept
import built_nmc811 as built
import numpy as np
import pytest
import tifffile
from PIL import Image

from errorbudget import accept, checks, cli, coarse_reading, degrade, fetch, nmc811, paths
from errorbudget.degrade import Condition, Step

# ---------------------------------------------------------------- A. the loader


@pytest.fixture
def laid(tmp_path):
    folder = tmp_path / "raw" / "nmc811"
    return folder, built.lay(folder)


def test_the_image_is_the_file_as_an_8_bit_array(laid):
    folder, published = laid
    found = nmc811.image(folder, published)
    assert found.dtype == np.uint8
    assert np.array_equal(found, built.discs()[0])


def test_a_file_whose_md5_is_not_the_published_one_is_refused_with_a_sentence(laid):
    folder, published = laid
    path = folder / nmc811.IMAGE_FILE
    tifffile.imwrite(path, built.discs()[0] // 2)  # a different image of the same shape and type
    with pytest.raises(ValueError, match=r"kint_paper_crop\.tif: its MD5 is not the published one"):
        nmc811.image(folder, published)


def test_a_file_whose_shape_is_not_the_published_one_is_refused(laid):
    folder, published = laid
    wrong = {
        **published,
        nmc811.IMAGE_FILE: dataclasses.replace(published[nmc811.IMAGE_FILE], shape=(95, 96)),
    }
    with pytest.raises(ValueError, match=r"shape \(96, 96\), not the published \(95, 96\)"):
        nmc811.image(folder, wrong)


def test_a_file_whose_type_is_not_the_published_one_is_refused(laid):
    folder, published = laid
    path = folder / nmc811.IMAGE_FILE
    tifffile.imwrite(path, built.discs()[0].astype(np.uint16))
    wrong = {
        **published,
        nmc811.IMAGE_FILE: nmc811.Published(
            fetch.md5sum(path), published[nmc811.IMAGE_FILE].shape, "uint8"
        ),
    }
    with pytest.raises(ValueError, match="type uint16, not the published uint8"):
        nmc811.image(folder, wrong)


def test_a_file_that_is_not_there_is_named(laid):
    folder, published = laid
    (folder / nmc811.SEGMENTATION_FILE).unlink()
    with pytest.raises(FileNotFoundError, match="kint_paper_crop segmented.png"):
        nmc811.segmentation(folder, published)


def test_the_published_values_are_those_of_the_fetch_list_and_name_every_file():
    md5 = {s.name: s.md5 for s in fetch.SOURCES if s.dataset == "nmc811"}
    assert set(nmc811.PUBLISHED) == set(md5)
    assert {name: p.md5 for name, p in nmc811.PUBLISHED.items()} == md5


# ---------------------------------------------------------------- the classes of the segmentation


def test_the_darkest_colour_in_the_image_is_the_pore_whatever_the_colours_brightness(laid):
    """The colours of the stand-in are not in the order of its greys, so a rule that read their
    brightness would put the classes in the wrong place."""
    folder, published = laid
    _, drawn, _ = built.discs()
    classes = nmc811.segmentation(folder, published)
    assert classes.dtype == np.uint8 and classes.shape == drawn.shape
    assert np.array_equal(classes == nmc811.CLASSES.index("pore"), drawn == 0)
    assert np.array_equal(classes == nmc811.CLASSES.index("dim"), drawn == 1)
    assert np.array_equal(classes == nmc811.CLASSES.index("bright"), drawn == 2)
    assert nmc811.CLASSES == ("pore", "dim", "bright")


def test_a_fourth_colour_is_refused(laid):
    folder, published = laid
    _, drawn, _ = built.discs()
    palette = np.array(list(built.COLOURS.values()) + [(1, 2, 3)], np.uint8)
    painted = np.where(np.arange(drawn.size).reshape(drawn.shape) == 5, 3, drawn)
    Image.fromarray(palette[painted], "RGB").save(folder / nmc811.SEGMENTATION_FILE)
    wrong = {
        **published,
        nmc811.SEGMENTATION_FILE: nmc811.Published(
            fetch.md5sum(folder / nmc811.SEGMENTATION_FILE), drawn.shape, "RGB"
        ),
    }
    with pytest.raises(ValueError, match="4 colours, not 3"):
        nmc811.segmentation(folder, wrong)


def test_two_colours_are_refused_as_well(laid):
    folder, published = laid
    _, drawn, _ = built.discs()
    palette = np.array([built.COLOURS["pore"], built.COLOURS["bright"]], np.uint8)
    Image.fromarray(palette[np.minimum(drawn, 1)], "RGB").save(folder / nmc811.SEGMENTATION_FILE)
    wrong = {
        **published,
        nmc811.SEGMENTATION_FILE: nmc811.Published(
            fetch.md5sum(folder / nmc811.SEGMENTATION_FILE), drawn.shape, "RGB"
        ),
    }
    with pytest.raises(ValueError, match="2 colours, not 3"):
        nmc811.segmentation(folder, wrong)


def test_a_segmentation_of_another_shape_than_the_image_is_refused(laid):
    folder, published = laid
    small = np.zeros((50, 60, 3), np.uint8)
    small[0, 0], small[0, 1] = (255, 0, 0), (0, 255, 0)
    Image.fromarray(small, "RGB").save(folder / nmc811.SEGMENTATION_FILE)
    wrong = {
        **published,
        nmc811.SEGMENTATION_FILE: nmc811.Published(
            fetch.md5sum(folder / nmc811.SEGMENTATION_FILE), (50, 60), "RGB"
        ),
    }
    with pytest.raises(ValueError, match="not the shape of the image"):
        nmc811.segmentation(folder, wrong)


def test_two_colours_over_the_same_grey_cannot_be_ordered_and_are_refused(laid):
    folder, published = laid
    flat = np.full((96, 96), 100, np.uint8)
    tifffile.imwrite(folder / nmc811.IMAGE_FILE, flat)
    again = {
        **published,
        nmc811.IMAGE_FILE: nmc811.Published(
            fetch.md5sum(folder / nmc811.IMAGE_FILE), (96, 96), "uint8"
        ),
    }
    with pytest.raises(ValueError, match="same mean grey"):
        nmc811.segmentation(folder, again)


def test_the_decurtained_file_is_read_for_its_shape_only(laid):
    folder, published = laid
    shape = nmc811.decurtained(folder, published)
    assert shape == built.discs(96)[0][: 96 // 2 + 7, : 96 // 2 + 3].shape
    assert shape != nmc811.image(folder, published).shape


def test_the_class_shares_add_to_one_and_are_the_drawn_shares(laid):
    folder, published = laid
    _, drawn, _ = built.discs()
    shares = nmc811.class_shares(nmc811.segmentation(folder, published))
    assert list(shares) == list(nmc811.CLASSES)
    assert sum(shares.values()) == pytest.approx(1.0, abs=1e-12)
    assert (
        shares["pore"]
        == built.ground_share(drawn)
        == nmc811.reference_share(nmc811.segmentation(folder, published))
    )


# ---------------------------------------------------------------- the pixel size


def test_the_pixel_size_is_not_given_for_a_file_with_no_resolution_tag_and_no_record(laid):
    folder, _ = laid
    assert nmc811.RECORD_PIXEL_NM is None
    assert nmc811.pixel_size(folder) is None


def test_the_pixel_size_is_read_from_the_tags_when_the_file_has_them(laid):
    folder, _ = laid
    tifffile.imwrite(
        folder / nmc811.IMAGE_FILE,
        built.discs()[0],
        imagej=True,
        resolution=(1 / 0.0225, 1 / 0.0225),
        metadata={"unit": "um"},
    )
    assert nmc811.pixel_size(folder) == pytest.approx(22.5)


def test_the_pixel_size_of_the_record_is_used_when_the_file_has_no_tags(laid, monkeypatch):
    folder, _ = laid
    monkeypatch.setattr(nmc811, "RECORD_PIXEL_NM", 31.0)
    assert nmc811.pixel_size(folder) == 31.0


# ---------------------------------------------------------------- the layout


def test_the_layout_says_what_each_file_is_and_prints_nothing_about_the_pore(laid):
    folder, published = laid
    found = nmc811.layout(folder, published)
    lines = nmc811.layout_lines(found)
    text = "\n".join(lines)
    assert found["files"][nmc811.IMAGE_FILE] == {
        "shape": [96, 96],
        "type": "uint8",
        "md5_as_published": True,
    }
    assert found["files"][nmc811.SEGMENTATION_FILE]["md5_as_published"] is True
    assert sorted(found["colours"]) == sorted(
        "#{:02x}{:02x}{:02x}".format(*c) for c in built.COLOURS.values()
    )
    assert found["pixel_size_nm"] is None
    assert "pixel size: not given" in text
    assert "MD5 as published" in text
    assert not re.search(r"share|dice|ratio|pore", text, re.I)


def test_the_layout_says_which_md5_differs_and_which_file_is_missing(laid):
    folder, published = laid
    tifffile.imwrite(folder / nmc811.IMAGE_FILE, built.discs()[0] // 2)
    (folder / nmc811.DECURTAINED_FILE).unlink()
    found = nmc811.layout(folder, published)
    assert found["files"][nmc811.IMAGE_FILE]["md5_as_published"] is False
    assert found["files"][nmc811.DECURTAINED_FILE] is None
    text = "\n".join(nmc811.layout_lines(found))
    assert "MD5 DIFFERS" in text and "missing" in text


# ---------------------------------------------------------------- D. the pore area


def test_the_pore_share_of_discs_on_a_dark_ground_is_the_drawn_share_within_the_edges():
    """One pixel's share along every disc edge is all the threshold may be out by."""
    image, drawn, edge = built.discs(192, per_side=4, two_levels=True)
    wanted = built.ground_share(drawn)
    found = nmc811.pore_share(image)
    assert abs(found - wanted) <= edge / image.size


def test_the_pore_share_is_the_share_not_bright_solid_by_the_split_of_the_checks_and_no_more():
    image = built_accept.image(160, seed=3)
    assert nmc811.pore_share(image) == float((~checks.bright_solid(image)).mean())


def test_a_flat_image_has_no_threshold_and_so_no_pore_share():
    assert nmc811.pore_share(np.full((20, 20), 7, np.uint8)) is None


def test_the_pore_share_refuses_what_is_not_an_8_bit_plane():
    with pytest.raises(ValueError, match="8-bit"):
        nmc811.pore_share(np.zeros((8, 8), np.uint16))
    with pytest.raises(ValueError, match="two axes"):
        nmc811.pore_share(np.zeros((8, 8, 3), np.uint8))


def test_the_agreement_with_the_segmentation_is_two_shares_and_the_dice_score(laid):
    folder, published = laid
    image = nmc811.image(folder, published)
    classes = nmc811.segmentation(folder, published)
    found = nmc811.agreement(image, classes)
    assert set(found) == {"threshold_pore_share", "segmentation_pore_share", "dice"}
    assert found["dice"] == checks.dice(~checks.bright_solid(image), classes == 0)
    assert found["segmentation_pore_share"] == nmc811.reference_share(classes)
    assert found["dice"] > 0.9  # sharp discs: the threshold finds the ground


def test_a_segment_given_the_image_it_has_read_does_not_read_it_again(laid, monkeypatch):
    folder, published = laid
    grey = nmc811.image(folder, published)
    reads = []
    real = tifffile.imread
    monkeypatch.setattr(tifffile, "imread", lambda *a, **k: reads.append(a) or real(*a, **k))
    classes, colours = nmc811._segment(folder, published, grey)
    assert reads == []
    again = nmc811._segment(folder, published)  # without it, it reads the image once
    assert len(reads) == 1
    assert np.array_equal(again[0], classes) and again[1] == colours


def test_loading_everything_the_run_reads_decodes_the_image_once(laid, monkeypatch):
    folder, published = laid
    reads = []
    real = tifffile.imread
    monkeypatch.setattr(tifffile, "imread", lambda *a, **k: reads.append(a) or real(*a, **k))
    loaded = nmc811.load(folder, published, None)
    assert len(reads) == 1
    assert loaded["image"].shape == loaded["classes"].shape


# ---------------------------------------------------------------- the 18 conditions

IDENTITY = Condition("identity", (Step("blur", 0),))
BLANK = Condition("blank", (Step("low_contrast", 1),))


def test_the_identity_condition_gives_a_ratio_of_exactly_one():
    image = built_accept.image(128, seed=2)
    found = nmc811.under_conditions(image, 0, [IDENTITY])
    entry = found["conditions"]["identity"]
    assert entry["ratio"] == 1.0
    assert entry["holds"] is True
    assert entry["share_cut_off"] == [0.0]


def test_a_condition_that_blanks_the_image_gives_no_ratio_inside_the_band():
    image = built_accept.image(128, seed=2)
    entry = nmc811.under_conditions(image, 0, [BLANK])["conditions"]["blank"]
    assert entry["pore_share"] is None
    assert entry["ratio"] is None
    assert entry["holds"] is False


def test_a_ratio_on_either_edge_of_the_band_holds_and_just_outside_does_not():
    assert nmc811.BAND == coarse_reading.BAND == (0.75, 1.25)
    assert nmc811.holds(0.75) and nmc811.holds(1.25)
    assert not nmc811.holds(0.7499) and not nmc811.holds(1.2501) and not nmc811.holds(None)


def test_the_conditions_are_the_18_of_the_degrade_list_in_its_order():
    image = built_accept.image(96, seed=5)
    found = nmc811.under_conditions(image, 0)
    names = [c.name for c in degrade.conditions()]
    assert len(names) == 18
    assert list(found["conditions"]) == names
    assert found["seed"] == 0 and found["band"] == [0.75, 1.25]


def test_the_two_pairs_that_coarsen_use_a_factor_of_two_and_the_result_names_it():
    image = built_accept.image(128, seed=4)
    found = nmc811.under_conditions(image, 3)
    assert nmc811.COARSEN_FACTOR == 2
    assert found["coarsen_factor"] == 2
    coarsening = [c for c in degrade.conditions() if c.steps[0].function == degrade.COARSEN]
    assert [c.name for c in coarsening] == ["coarsen-45+noise-10", "coarsen-45+blur-1"]
    for condition in coarsening:
        by_hand = degrade.apply(image, condition, 3, 45 / 2, count=True)
        entry = found["conditions"][condition.name]
        assert entry["shape"] == [64, 64] == list(by_hand[0].shape)
        assert entry["pore_share"] == nmc811.pore_share(by_hand[0])
        assert entry["share_cut_off"] == list(by_hand[1])
    # the others keep the shape of the image
    assert found["conditions"]["blur-1"]["shape"] == [128, 128]


def test_every_condition_is_the_degrade_functions_own_image_and_its_own_count():
    image = built_accept.image(96, seed=6)
    found = nmc811.under_conditions(image, 7)
    full = nmc811.pore_share(image)
    assert found["pore_share_untouched"] == full
    for condition in degrade.conditions():
        made, cut = degrade.apply(image, condition, 7, 45 / 2, count=True)
        entry = found["conditions"][condition.name]
        assert entry["pore_share"] == nmc811.pore_share(made)
        assert entry["ratio"] == entry["pore_share"] / full
        assert entry["holds"] == (0.75 <= entry["ratio"] <= 1.25)
        assert entry["share_cut_off"] == list(cut)


def test_the_same_seed_gives_the_same_answer_and_another_seed_a_different_noise():
    image = built_accept.image(96, seed=6)
    first = nmc811.under_conditions(image, 1)
    assert nmc811.under_conditions(image, 1) == first
    other = nmc811.under_conditions(image, 2)
    assert (
        other["conditions"]["noise-20"]["share_cut_off"]
        != first["conditions"]["noise-20"]["share_cut_off"]
    )


# ---------------------------------------------------------------- C. accept or return


def test_the_verdict_runs_through_the_accept_code_against_the_limits_made_for_cracks(tmp_path):
    image = built_accept.image(128, seed=2)
    made = nmc811.accept_verdict(image, 22.28, limits_path=tmp_path / "limits.json")
    by_accept = accept.verdict(accept.measure(image, 22.28), {})
    assert made["verdict"] == by_accept["verdict"] == "returned"
    assert made["reasons"] == by_accept["reasons"]
    assert made["statement"] == nmc811.STATEMENT
    first = nmc811.accept_text(made).splitlines()[0]
    assert first == (
        "Image kint_paper_crop.tif: checked against limits made for crack measurement on another "
        "laboratory's images."
    )


def test_with_no_pixel_size_the_verdict_is_returned_pixel_size_not_given(tmp_path):
    image = built_accept.image(128, seed=2)
    made = nmc811.accept_verdict(image, None, limits_path=tmp_path / "limits.json")
    assert made["verdict"] == "returned"
    assert made["headline"] == "returned: pixel size not given"
    assert made["reasons"][0].startswith("Pixel size not given")
    lines = nmc811.accept_text(made).splitlines()
    assert "Verdict: returned: pixel size not given" in lines
    assert lines.index("Verdict: returned: pixel size not given") > 1


def test_the_limits_file_is_the_one_accept_reads_and_a_limit_can_return_the_image(tmp_path):
    """A limit made for cracks (here on pixel size) is read by `accept.read_limits`, not copied."""
    image = built_accept.image(128, seed=2)
    limits = tmp_path / "limits.json"
    kinds = {"pixel size": {"asked": {"status": "at", "index": 1, "strength": 30.0}}}
    limits.write_text(json.dumps({"exit_code": 0, "result": {"kinds": kinds}}), encoding="utf-8")
    (tmp_path / "accept-baseline.json").write_text(
        json.dumps({"exit_code": 0, "result": {"sections": {}}}), encoding="utf-8"
    )
    within = nmc811.accept_verdict(image, 25.0, limits_path=limits)
    above = nmc811.accept_verdict(image, 90.0, limits_path=limits)
    assert accept.read_limits(limits) == within["limits"] == above["limits"]
    assert within["limits"]["pixel_size_nm"]["limit"] == 30.0
    assert any("Pixel size is 90" in r for r in above["reasons"])
    assert not any("Pixel size is" in r for r in within["reasons"])


# ---------------------------------------------------------------- the table


def entry(ratio, holds, cut, share=0.5, shape=(4, 4)):
    return {
        "pore_share": share,
        "ratio": ratio,
        "holds": holds,
        "share_cut_off": cut,
        "shape": list(shape),
    }


HAND_RESULT = {
    "under_conditions": {
        "seed": 0,
        "band": [0.75, 1.25],
        "coarsen_factor": 2,
        "pore_share_untouched": 0.5,
        "conditions": {
            "blur-0.5": entry(1.0, True, [0.0]),
            "noise-20": entry(1.2551, False, [0.0123]),
            "coarsen-45+noise-10": entry(0.7451, False, [0.0, 0.0049]),
            "low-contrast-0.75": entry(None, False, [0.0], share=None),
        },
    }
}
HAND_TABLE = "\n".join(
    [
        "| Condition | Ratio of pore share to the untouched image | Within 0.75 to 1.25 "
        "| Cut off at black or white, per step |",
        "| --- | --- | --- | --- |",
        "| `blur-0.5` | 1.00 | yes | 0.0% |",
        "| `noise-20` | 1.26* | no | 1.2% |",
        "| `coarsen-45+noise-10` | 0.75* | no | 0.0% / 0.5% |",
        "| `low-contrast-0.75` | n/a | no | 0.0% |",
    ]
)


def test_the_table_equals_the_one_made_by_hand():
    assert nmc811.conditions_markdown(HAND_RESULT["under_conditions"]) == HAND_TABLE


def test_the_table_rounds_half_away_from_zero_from_the_number_as_stored():
    for ratio, shown in ((0.125, "0.13"), (0.375, "0.38"), (1.0049, "1.00"), (0.7451, "0.75")):
        text = nmc811.conditions_markdown({"conditions": {"x": entry(ratio, True, [0.0])}})
        assert f"| `x` | {shown} |" in text
        assert str(Decimal(ratio).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)) == shown


def test_the_tables_say_not_yet_read_until_the_file_exists_and_not_finished_if_it_did_not(tmp_path):
    assert nmc811.tables(tmp_path) == {nmc811.TABLE_NAME: nmc811.NOT_YET_READ}
    (tmp_path / "nmc811.json").write_text(json.dumps({"exit_code": 1, "result": None}), "utf-8")
    assert nmc811.tables(tmp_path) == {nmc811.TABLE_NAME: nmc811.NOT_FINISHED}


def test_the_table_is_made_from_the_file_and_is_among_the_tables_of_the_results_pages(tmp_path):
    from test_tables import lay_results

    lay_results(tmp_path)
    assert coarse_reading.result_tables(tmp_path)[nmc811.TABLE_NAME] == nmc811.NOT_YET_READ
    (tmp_path / "nmc811.json").write_text(
        json.dumps({"exit_code": 0, "result": HAND_RESULT}), encoding="utf-8"
    )
    made = coarse_reading.result_tables(tmp_path)
    assert made[nmc811.TABLE_NAME] == HAND_TABLE
    assert tuple(made) == coarse_reading.TABLE_NAMES == cli.TABLES
    names = coarse_reading.TABLE_NAMES
    assert names.index(nmc811.TABLE_NAME) == names.index("detection, limits for being found") + 1


# ---------------------------------------------------------------- the command on a stand-in


def stand_in(monkeypatch, tmp_path):
    """The three files under `<home>/data/raw/nmc811` and a results folder, as `ERRORBUDGET_HOME`
    would give them; the loader is told to expect the stand-in's own MD5s."""
    home = tmp_path / "home"
    published = built.lay(home / "data" / "raw" / "nmc811")
    monkeypatch.setattr(paths, "RAW", home / "data" / "raw")
    monkeypatch.setattr(paths, "RESULTS", home / "results")
    monkeypatch.setattr(nmc811, "PUBLISHED", published)
    return home


def test_the_layout_only_command_prints_the_layout_and_writes_nothing(
    monkeypatch, tmp_path, capsys
):
    home = stand_in(monkeypatch, tmp_path)
    assert cli.main(["nmc811", "--layout-only"]) == 0
    shown = capsys.readouterr().out
    assert "kint_paper_crop.tif: shape (96, 96), type uint8, MD5 as published" in shown
    assert "pixel size: not given" in shown
    assert not (home / "results").exists()


def test_the_command_writes_through_the_recorder_and_its_table_is_the_hand_made_one(
    monkeypatch, tmp_path, capsys
):
    home = stand_in(monkeypatch, tmp_path)
    assert cli.main(["nmc811", "--seed", "4"]) == 0
    shown = capsys.readouterr().out
    assert sorted(p.name for p in (home / "results").iterdir()) == ["nmc811.json"]
    record = json.loads((home / "results" / "nmc811.json").read_text(encoding="utf-8"))
    assert record["command"] == "errorbudget nmc811 --seed 4"
    assert record["exit_code"] == 0 and record["result"] is not None
    assert {"commit", "start", "end", "output_sha256"} <= set(record)
    result = record["result"]
    assert result["seed"] == 4 and result["pixel_size_nm"] is None
    assert all(f["md5_as_published"] for f in result["layout"]["files"].values())
    assert sorted(result["colour_of_class"]) == sorted(nmc811.CLASSES)
    assert result["class_shares"]["pore"] == built.ground_share(built.discs()[1])
    assert result["accept"]["headline"] == "returned: pixel size not given"
    assert shown.splitlines()[0].startswith("Image kint_paper_crop.tif: checked against limits")
    # the table, made by hand from the numbers the file holds
    under = result["under_conditions"]
    rows = []
    for name, found in under["conditions"].items():
        ratio = found["ratio"]
        cell = (
            "n/a"
            if ratio is None
            else str(Decimal(ratio).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        )
        star = "" if found["holds"] else "*"
        cuts = " / ".join(
            str(Decimal(c * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)) + "%"
            for c in found["share_cut_off"]
        )
        rows.append(f"| `{name}` | {cell}{star} | {'yes' if found['holds'] else 'no'} | {cuts} |")
    by_hand = "\n".join(
        [
            "| Condition | Ratio of pore share to the untouched image | Within 0.75 to 1.25 "
            "| Cut off at black or white, per step |",
            "| --- | --- | --- | --- |",
            *rows,
        ]
    )
    assert len(rows) == 18
    assert nmc811.tables(home / "results")[nmc811.TABLE_NAME] == by_hand
    assert by_hand in shown
    assert "<!-- table: second image, pore area under each condition -->" in shown


def test_the_command_keeps_the_earlier_file_and_never_overwrites_it(monkeypatch, tmp_path):
    home = stand_in(monkeypatch, tmp_path)
    assert cli.main(["nmc811", "--seed", "0"]) == 0
    assert cli.main(["nmc811", "--seed", "1"]) == 0
    assert len(list((home / "results").glob("nmc811*.json"))) == 2


def test_the_command_says_why_it_stops_when_a_file_is_not_the_published_one(
    monkeypatch, tmp_path, capsys
):
    home = stand_in(monkeypatch, tmp_path)
    tifffile.imwrite(home / "data" / "raw" / "nmc811" / nmc811.IMAGE_FILE, built.discs()[0] // 3)
    assert cli.main(["nmc811", "--seed", "0"]) == 1
    assert "MD5 is not the published one" in capsys.readouterr().err
    assert not (home / "results").exists()


FORBIDDEN_IMPORT = re.compile(r"torch|timm|errorbudget\.(train|detect|detection)$")


def imported_names(source: str) -> list[str]:
    """Every module a source file imports, with each name of a `from errorbudget import ...` line
    given as the module it is (`from errorbudget import accept, train` gives `errorbudget.accept`
    and `errorbudget.train`)."""
    names: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.append(node.module)
            names += [f"{node.module}.{alias.name}" for alias in node.names]
    return names


def test_the_module_imports_no_model_and_no_training_code():
    source = Path(nmc811.__file__).read_text(encoding="utf-8")
    imported = imported_names(source)
    assert "errorbudget.accept" in imported  # the reader sees the names of the line it reads
    for name in imported:
        assert not FORBIDDEN_IMPORT.match(name), name


@pytest.mark.parametrize(
    "line",
    [
        "from errorbudget import accept, train",
        "from errorbudget import (\n    accept,\n    detect,\n)",
        "from errorbudget import detection as d",
        "from errorbudget.train import standard",
        "import errorbudget.train",
        "import torch",
        "    from torch import nn",
    ],
)
def test_the_import_test_refuses_a_training_a_detection_or_a_model_import(line):
    assert any(FORBIDDEN_IMPORT.match(name) for name in imported_names(line.strip() + "\n"))


def test_the_import_test_lets_the_modules_it_may_use_through():
    source = "from errorbudget import accept, checks, degrade\nimport numpy as np\n"
    assert not any(FORBIDDEN_IMPORT.match(name) for name in imported_names(source))


def test_the_fixed_conditions_are_as_many_as_the_issue_says():
    assert len(degrade.conditions()) == 18
