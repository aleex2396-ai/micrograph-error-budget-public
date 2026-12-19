"""Known answers for correcting a section's crack total with the labelled crops.

Everything here is built: populations of numbers, a built map file, built pictures and painted
labels in pytest's temporary folder. No real label folder, no model and no results file of the
project is read or written.
"""

import json
import re
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from scipy import stats

from errorbudget import correct, cracks, crops, paths
from errorbudget.crops import draw, frame
from errorbudget.plan import strata_variance
from errorbudget.record import recorded

# ---- a built population, drawn in groups ------------------------------------------------------

NO_SPREAD = "no spread among the labelled crops: the width is not known to be zero"
TAKE = [40, 80, 60]  # of 300, 200 and 100: a large share, so the finite-population factor matters
DRAWS = 4000


def population():
    """600 crops in three groups; a label area for each, and a model that is near but not equal:
    it misses 15% of the crops and reads the others between 0.5 and 1.3 of the label."""
    rng = np.random.default_rng(12)
    group_of = np.repeat([0, 1, 2], [300, 200, 100])
    scale = np.repeat([10.0, 30.0, 80.0], [300, 200, 100])
    label = rng.gamma(2.0, scale / 2)
    model = np.where(rng.random(600) < 0.15, 0.0, label * rng.uniform(0.5, 1.3, 600))
    return group_of, label, model


def groups_of_picks(picks, group_of, label, model, take):
    found = []
    for g, n in enumerate(take):
        index = [p.index for p in picks if p.group == g]
        found.append(
            correct.Group(f"top/{g}", int((group_of == g).sum()), n, label[index], model[index])
        )
    return found


def drawn_groups(seed, take=TAKE, built=None):
    group_of, label, model = population() if built is None else built
    picks = draw(group_of, take, seed)
    return groups_of_picks(picks, group_of, label, model, take), picks


def test_1_over_4000_draws_the_estimate_and_its_variance_are_right_for_k0_and_k1():
    group_of, label, model = population()
    truth = label.sum()
    found = {0: [], 1: []}
    variances = {0: [], 1: []}
    for seed in range(DRAWS):
        there, _ = drawn_groups(seed, built=(group_of, label, model))
        for k in (0, 1):
            one = correct.combine(there, model.sum(), k, method="t")
            found[k].append(one["estimate"])
            variances[k].append(one["variance"])
    for k in (0, 1):
        assert np.mean(found[k]) == pytest.approx(truth, rel=0.01)
        # the true variance of the design, for the difference label - k x model
        design = strata_variance(label - k * model, group_of, TAKE)
        assert design > 0
        assert np.mean(variances[k]) == pytest.approx(design, rel=0.05)
        # and the spread of the estimates themselves is that variance
        assert np.var(found[k], ddof=1) == pytest.approx(design, rel=0.1)
    # the model total is worth something: k = 1 spreads less than k = 0 here
    assert np.var(found[1], ddof=1) < np.var(found[0], ddof=1)


def test_2_model_equal_to_the_labels_gives_the_model_total_and_no_range_with_the_reason():
    group_of, label, _ = population()
    there, _ = drawn_groups(3, built=(group_of, label, label))
    one = correct.combine(there, label.sum(), 1, method="t")
    assert one["estimate"] == pytest.approx(label.sum())
    assert one["variance"] == 0
    # the groups are not labelled whole, so a spread of zero is not a width of zero
    assert one["lower"] is None and one["upper"] is None
    assert one["range_status"] == NO_SPREAD


@pytest.mark.parametrize("k", [0, 0.5, 1, 2])
def test_3_model_zero_everywhere_gives_the_plain_weighted_estimate_for_any_k(k):
    group_of, label, _ = population()
    zero = np.zeros_like(label)
    there, picks = drawn_groups(4, built=(group_of, label, zero))
    one = correct.combine(there, 0.0, k, method="t")
    assert one["estimate"] == pytest.approx(crops.estimate(label[[p.index for p in picks]], picks))


# ---- a built folder of painted labels, from files to a recorded result ------------------------

SHAPE = (1100, 800)
ROWS = ((0, 512), (600, 1100))
SIZE = 128
NM = cracks.SECTIONS["initial"].nm_per_px
CUT = 0.0025  # the share marked that parts group 0 from group 1
MARKED = 0.005
TAKES = {"top": [4, 6], "bottom": [3, 5]}


def crack_box(row, col):
    """The painted box of a crop at this place: its height and width, so its area is known."""
    return 4 + row // SIZE, 6 + 2 * (col // SIZE)


def built_run(tmp_path, seed=5, take=None):
    """Map file, drawn crops, key and one painted label for every crop. Returns the paths and the
    frame; the label of every crop of the frame is the box `crack_box` says."""
    results, out = tmp_path / "results", tmp_path / "out"
    every = frame("initial", SIZE, shape=SHAPE, rows=ROWS)
    shares = np.where(np.arange(len(every)) % 3 == 0, 0.0, MARKED)
    rows = [
        {
            "coating": c.coating,
            "row": c.row,
            "col": c.col,
            "in_grain": s,
            "hairline": 0.0,
            "open": 0.0,
            "any": s,
        }
        for c, s in zip(every, shares, strict=True)
    ]
    recorded(
        "map-initial",
        ["errorbudget", "map", "initial"],
        lambda: {
            "section": "initial",
            "size": SIZE,
            "model": {"file": "x.pt", "sha256": "0" * 64},
            "crops": rows,
        },
        results=results,
    )
    plan = {
        "size": SIZE,
        "coatings": ["top", "bottom"],
        "seed": seed,
        "sections": {"initial": {"cuts": [CUT], "take": TAKES if take is None else take}},
    }
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    image = np.random.default_rng(1).integers(0, 256, SHAPE, dtype=np.uint8)

    def cut(c):
        return image[c.row : c.row + c.size, c.col : c.col + c.size]

    crops.pick(plan_path, out, results=results, image_of=cut)
    key = json.loads((out / "key.json").read_text(encoding="utf-8"))
    for name, about in key.items():
        picture = np.asarray(Image.open(out / "crops" / name))
        painted = np.repeat(picture[..., None], 3, axis=2)
        height, width = crack_box(about["row"], about["col"])
        painted[10 : 10 + height, 10 : 10 + width] = (255, 0, 0)
        Image.fromarray(painted).save(out / "crops" / name.replace(".png", "-label.png"))
    return results, out, every, shares, key


def truth(every, shares, coatings=("top", "bottom")):
    """Total crack area and model area of the whole frame (nm squared, any class)."""
    label = sum(np.prod(crack_box(c.row, c.col)) for c in every if c.coating in coatings)
    model = sum(s * SIZE**2 for c, s in zip(every, shares, strict=True) if c.coating in coatings)
    return label * NM**2, model * NM**2


def by_hand(key, k, model_of, label_of, level=0.95, skip=()):
    """The estimate, variance, degrees of freedom and range of one coating or both, worked out
    plainly from the key: `label_of(about)` and `model_of(about)` are areas in pixels."""
    cells = {}
    for name, about in key.items():
        cells.setdefault((about["coating"], about["group"]), []).append((name, about))
    total = 0.0
    variance = 0.0
    terms = []
    for _, members in cells.items():
        used = [a for n, a in members if n not in skip]
        size = round(len(members) / members[0][1]["odds"])
        d = np.array([label_of(a) - k * model_of(a) for a in used]) * NM**2
        total += size * d.mean()
        term = size**2 * (1 - len(d) / size) * d.var(ddof=1) / len(d)
        variance += term
        terms.append((term, len(d)))
    return total, variance, terms


def test_6_a_folder_of_painted_labels_runs_from_files_to_a_recorded_results_file(tmp_path):
    results, out, every, shares, key = built_run(tmp_path)
    model_area = {
        (c.coating, c.row, c.col): s * SIZE**2 for c, s in zip(every, shares, strict=True)
    }
    label_area = lambda a: float(np.prod(crack_box(a["row"], a["col"])))  # noqa: E731
    model_of = lambda a: model_area[(a["coating"], a["row"], a["col"])]  # noqa: E731
    all_label, all_model = truth(every, shares)

    for k in (0, 1):
        done = recorded(
            "correct-initial",
            ["errorbudget", "correct", "initial", "--k", str(k)],
            lambda k=k: correct.correct_section(
                "initial", k, out / "crops", out / "key.json", results=results, method="t"
            ),
            results=results,
        )
        written = json.loads((results / "correct-initial.json").read_text(encoding="utf-8"))
        assert written["exit_code"] == 0 and written["output_sha256"] == done["output_sha256"]
        assert written["commit"] and written["start"] and written["end"] and written["command"]
        result = written["result"]
        for field in (
            "section",
            "k",
            "level",
            "unit",
            "estimate_how",
            "variance_how",
            "degrees_of_freedom_how",
            "range_note",
            "key_sha256",
            "map",
            "coatings",
            "section_total",
        ):
            assert field in result, field
        assert result["k"] == k and result["section"] == "initial"
        assert "nm" in result["unit"]
        assert "Satterthwaite" in result["degrees_of_freedom_how"]
        assert result["map"]["file"] == "map-initial.json" and result["map"]["sha256"]
        assert set(result["coatings"]) == {"top", "bottom"}
        assert set(result["section_total"]) == set(crops.SCORE_NAMES)

        one = result["section_total"]["any"]
        for field in (
            "estimate",
            "model_total",
            "groups",
            "variance",
            "standard_error",
            "degrees_of_freedom",
            "t_multiplier",
            "lower",
            "upper",
            "range_status",
        ):
            assert field in one, field
        total, variance, terms = by_hand(key, k, model_of, label_area)
        estimate = k * all_model + total
        assert one["estimate"] == pytest.approx(estimate)
        assert one["model_total"] == pytest.approx(all_model)
        assert one["variance"] == pytest.approx(variance)
        df = sum(t for t, _ in terms) ** 2 / sum(t**2 / (n - 1) for t, n in terms)
        assert one["degrees_of_freedom"] == pytest.approx(df)
        half = stats.t.ppf(0.975, df) * variance**0.5
        assert one["lower"] == pytest.approx(estimate - half)
        assert one["upper"] == pytest.approx(estimate + half)
        assert [g["labelled_used"] for g in one["groups"]] == [4, 6, 3, 5]
        # the section is the sum of its coatings, with the variances added
        top, bottom = (result["coatings"][c]["any"] for c in ("top", "bottom"))
        assert one["estimate"] == pytest.approx(top["estimate"] + bottom["estimate"])
        assert one["variance"] == pytest.approx(top["variance"] + bottom["variance"])
        assert one["model_total"] == pytest.approx(top["model_total"] + bottom["model_total"])
        # a class nobody painted: estimate k x model total (zero here); the labelled crops show
        # no spread, which is not a width of zero
        quiet = result["section_total"]["hairline"]
        assert quiet["estimate"] == 0 and quiet["lower"] is None and quiet["upper"] is None
        assert quiet["range_status"] == NO_SPREAD
        # the label sits in the in-grain class and in "any" alike
        assert result["section_total"]["in_grain"]["estimate"] == pytest.approx(estimate)
        # the truth is far from the model's total, and the estimate is nearer it than the model
        assert abs(one["estimate"] - all_label) < abs(all_model - all_label)


def test_4_k_zero_equals_the_weighted_totals_of_the_same_labels(tmp_path):
    results, out, _, _, key = built_run(tmp_path, seed=9)
    done = correct.correct_section(
        "initial", 0, out / "crops", out / "key.json", results=results, method="t"
    )
    plain = crops.weighted_totals(crops.read_labels(out / "crops", key), key)["initial"]
    for name in crops.SCORE_NAMES:
        assert done["section_total"][name]["estimate"] == pytest.approx(plain[name]["area_nm2"])
    top = {n: a for n, a in key.items() if a["coating"] == "top"}  # and one coating on its own
    only_top = crops.weighted_totals(crops.read_labels(out / "crops", top), top)["initial"]
    assert done["coatings"]["top"]["any"]["estimate"] == pytest.approx(only_top["any"]["area_nm2"])


def test_5_a_group_with_one_labelled_crop_still_gives_a_total_but_no_range(tmp_path):
    results, out, every, shares, key = built_run(tmp_path)
    in_group = [n for n, a in key.items() if a["coating"] == "top" and a["group"] == 0]
    assert len(in_group) == 4
    for name in in_group[1:]:  # three of the four labels are not there
        (out / "crops" / name.replace(".png", "-label.png")).unlink()
    done = correct.correct_section(
        "initial", 1, out / "crops", out / "key.json", results=results, method="t"
    )
    top, bottom = done["coatings"]["top"]["any"], done["coatings"]["bottom"]["any"]
    section = done["section_total"]["any"]
    assert top["estimate"] is not None and section["estimate"] is not None
    for lost in (top, section):
        assert lost["range_status"].startswith("not enough labels")
        assert "top/0" in lost["range_status"]
        assert lost["lower"] is None and lost["upper"] is None
        assert lost["variance"] is None and lost["degrees_of_freedom"] is None
    assert bottom["range_status"] == "ok" and bottom["lower"] < bottom["estimate"]
    first = next(g for g in top["groups"] if g["group"] == "top/0")
    assert (first["crops_in_frame"], first["drawn"], first["labelled_used"]) == (8, 4, 1)
    # the number used is the one labelled crop: its difference stands for the whole group
    kept = in_group[0]
    about = key[kept]
    label = float(np.prod(crack_box(about["row"], about["col"]))) * NM**2
    model = next(
        s
        for c, s in zip(every, shares, strict=True)
        if (c.coating, c.row, c.col) == ("top", about["row"], about["col"])
    )
    assert first["mean_difference"] == pytest.approx(label - model * SIZE**2 * NM**2)


def test_missing_labels_are_computed_from_those_that_exist_and_say_how_many(tmp_path):
    results, out, every, shares, key = built_run(tmp_path)
    in_group = [n for n, a in key.items() if a["coating"] == "bottom" and a["group"] == 1]
    assert len(in_group) == 5
    (out / "crops" / in_group[0].replace(".png", "-label.png")).unlink()
    done = correct.correct_section(
        "initial", 0, out / "crops", out / "key.json", results=results, method="t"
    )
    one = done["coatings"]["bottom"]["any"]
    here = next(g for g in one["groups"] if g["group"] == "bottom/1")
    assert (here["drawn"], here["labelled_used"]) == (5, 4)
    kept = [key[n] for n in in_group[1:]]
    mean = np.mean([np.prod(crack_box(a["row"], a["col"])) for a in kept]) * NM**2
    assert here["mean_difference"] == pytest.approx(mean)
    assert here["crops_in_frame"] == 12  # 5 over their odds of 5 in 12
    assert one["range_status"] == "ok"


def test_a_group_with_no_labelled_crop_gives_no_total_at_all(tmp_path):
    results, out, _, _, key = built_run(tmp_path)
    for name, about in key.items():
        if about["coating"] == "bottom" and about["group"] == 0:
            (out / "crops" / name.replace(".png", "-label.png")).unlink()
    done = correct.correct_section(
        "initial", 1, out / "crops", out / "key.json", results=results, method="t"
    )
    bottom = done["coatings"]["bottom"]["any"]
    assert bottom["estimate"] is None and bottom["lower"] is None
    assert bottom["range_status"].startswith("not enough labels")
    assert done["section_total"]["any"]["estimate"] is None
    assert done["coatings"]["top"]["any"]["estimate"] is not None


def test_a_key_that_does_not_fit_the_map_is_refused(tmp_path):
    results, out, _, _, key = built_run(tmp_path)
    name = next(iter(key))
    key[name]["odds"] = key[name]["odds"] / 2  # a size of the group that no frame has
    (out / "key.json").write_text(json.dumps(key), encoding="utf-8")
    with pytest.raises(ValueError, match="odds"):
        correct.correct_section(
            "initial", 1, out / "crops", out / "key.json", results=results, method="t"
        )


def test_a_map_of_another_size_is_refused(tmp_path):
    results, out, _, _, key = built_run(tmp_path)
    for about in key.values():
        about["size"] = 64
    (out / "key.json").write_text(json.dumps(key), encoding="utf-8")
    with pytest.raises(ValueError, match="size"):
        correct.correct_section(
            "initial", 1, out / "crops", out / "key.json", results=results, method="t"
        )


def test_crops_drawn_over_both_coatings_together_are_refused_not_misread(tmp_path):
    results, out, _, _, _ = built_run(tmp_path, take=[6, 9])  # one draw for both coatings
    with pytest.raises(ValueError, match="coating"):
        correct.correct_section(
            "initial", 1, out / "crops", out / "key.json", results=results, method="t"
        )


def test_the_labels_of_another_section_are_not_read(tmp_path):
    results, out, _, _, key = built_run(tmp_path)
    key["crop-9999.png"] = {**next(iter(key.values())), "section": "stored"}  # no files for it
    (out / "key.json").write_text(json.dumps(key), encoding="utf-8")
    done = correct.correct_section(
        "initial", 1, out / "crops", out / "key.json", results=results, method="t"
    )
    assert done["section"] == "initial"


# ---- the arithmetic, worked by hand ---------------------------------------------------------


def two_groups():
    a = correct.Group("top/0", 10, 2, np.array([1.0, 3.0]), np.zeros(2))
    b = correct.Group("top/1", 20, 3, np.array([2.0, 4.0, 9.0]), np.zeros(3))
    return [a, b]


def test_estimate_variance_degrees_of_freedom_and_range_by_hand():
    one = correct.combine(two_groups(), 0.0, 0, method="t")
    assert one["estimate"] == pytest.approx(10 * 2 + 20 * 5)
    term_a = 10**2 * (1 - 2 / 10) * 2 / 2  # s squared of [1, 3] is 2
    term_b = 20**2 * (1 - 3 / 20) * 13 / 3  # s squared of [2, 4, 9] is 13
    assert one["variance"] == pytest.approx(term_a + term_b)
    df = (term_a + term_b) ** 2 / (term_a**2 / 1 + term_b**2 / 2)
    assert one["degrees_of_freedom"] == pytest.approx(df)
    t = stats.t.ppf(0.975, df)
    assert one["t_multiplier"] == pytest.approx(t)
    assert one["standard_error"] == pytest.approx((term_a + term_b) ** 0.5)
    assert one["lower"] == pytest.approx(120 - t * (term_a + term_b) ** 0.5)
    assert one["upper"] == pytest.approx(120 + t * (term_a + term_b) ** 0.5)
    # this first range is not held at zero: here the lower end is below it
    assert one["lower"] < 0


def test_with_k_the_model_total_is_added_and_its_value_taken_from_each_labelled_crop():
    a = correct.Group("top/0", 10, 2, np.array([1.0, 3.0]), np.array([0.5, 2.5]))
    one = correct.combine([a], 100.0, 2, method="t")
    # k x model total + N x mean of (label - k x model) = 200 + 10 x mean(0, -2)
    assert one["estimate"] == pytest.approx(200 + 10 * -1.0)
    assert one["variance"] == pytest.approx(10**2 * (1 - 2 / 10) * 2 / 2)


def test_a_group_labelled_whole_adds_no_variance_even_when_it_holds_one_crop():
    alone = correct.Group("top/0", 1, 1, np.array([5.0]), np.array([4.0]))
    one = correct.combine([alone, *two_groups()], 0.0, 0, method="t")
    plain = correct.combine(two_groups(), 0.0, 0, method="t")
    assert one["estimate"] == pytest.approx(plain["estimate"] + 5.0)
    assert one["variance"] == pytest.approx(plain["variance"])
    assert one["range_status"] == "ok"


def test_one_labelled_crop_of_a_larger_group_gives_the_total_but_no_range_and_never_zero_width():
    thin = correct.Group("top/2", 8, 3, np.array([4.0]), np.zeros(1))
    one = correct.combine([*two_groups(), thin], 0.0, 0, method="t")
    assert one["estimate"] == pytest.approx(120 + 8 * 4.0)
    assert one["range_status"] == "not enough labels: top/2 has 1 labelled crop"
    assert one["lower"] is None and one["upper"] is None and one["variance"] is None


def test_a_range_is_never_given_from_a_sample_variance_of_nothing():
    empty = correct.Group("top/2", 8, 3, np.array([]), np.array([]))
    one = correct.combine([*two_groups(), empty], 0.0, 0, method="t")
    assert one["estimate"] is None
    assert one["range_status"].startswith("not enough labels")


def test_a_group_with_more_labels_than_the_frame_holds_is_refused():
    too_many = correct.Group("top/0", 2, 2, np.array([1.0, 2.0, 3.0]), np.zeros(3))
    with pytest.raises(ValueError, match="top/0"):
        correct.combine([too_many], 0.0, 0, method="t")


def test_labels_and_marks_of_different_lengths_are_refused():
    broken = correct.Group("top/0", 5, 3, np.array([1.0, 2.0]), np.zeros(3))
    with pytest.raises(ValueError, match="top/0"):
        correct.combine([broken], 0.0, 0, method="t")


# ---- the model carries part of the answer ---------------------------------------------------


def test_7_a_model_that_marks_70_percent_of_every_label_is_corrected_to_the_truth():
    rng = np.random.default_rng(7)
    group_of = np.repeat([0, 1, 2], [300, 200, 100])
    label = np.repeat([10.0, 30.0, 80.0], [300, 200, 100]) * rng.uniform(0.8, 1.2, 600)
    model = 0.7 * label
    truth = label.sum()
    assert model.sum() == pytest.approx(0.7 * truth)  # the model alone is 30% low
    corrected, ignoring = [], []
    for seed in range(300):
        there, _ = drawn_groups(seed, built=(group_of, label, model))
        corrected.append(correct.combine(there, model.sum(), 1, method="t")["estimate"])
        ignoring.append(correct.combine(there, model.sum(), 0, method="t")["estimate"])
    assert np.abs(np.array(corrected) / truth - 1).max() < 0.01  # every draw is within 1%
    # the labels alone, with the same picks, are further off: the model's total adds to the answer
    assert (
        np.abs(np.array(ignoring) / truth - 1).max()
        > 2 * np.abs(np.array(corrected) / truth - 1).max()
    )


# ---- the command ---------------------------------------------------------------------------


def test_the_command_writes_its_results_file_and_needs_k_stated(tmp_path, monkeypatch, capsys):
    from errorbudget.cli import main

    results, out, _, _, _ = built_run(tmp_path)
    monkeypatch.setattr(paths, "RESULTS", results)
    arguments = [
        "correct",
        "initial",
        "--labels",
        str(out / "crops"),
        "--key",
        str(out / "key.json"),
    ]
    for missing in (["--method", "t"], ["--k", "1"]):  # each of the two is required
        with pytest.raises(SystemExit) as stopped:
            main([*arguments, *missing])
        assert stopped.value.code == 2
    assert not (results / "correct-initial.json").exists()
    assert main([*arguments, "--k", "1", "--method", "log-t"]) == 0
    written = json.loads((results / "correct-initial.json").read_text(encoding="utf-8"))
    assert written["exit_code"] == 0
    assert written["result"]["k"] == 1
    assert written["result"]["method"] == "log-t"
    assert "--k 1" in written["command"] and "--method log-t" in written["command"]
    shown = capsys.readouterr().out
    assert "nm" in shown and "any" in shown
    assert re.search(r"top|bottom|section", shown)


def test_the_command_is_there_and_the_module_needs_no_pytorch():
    import subprocess
    import sys

    from errorbudget.cli import main

    with pytest.raises(SystemExit) as stopped:
        main(["correct", "--help"])
    assert stopped.value.code == 0
    code = "import sys, errorbudget.correct, errorbudget.cli; sys.exit('torch' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


# ---- a spread of zero is not a width of zero -------------------------------------------------


def test_a_class_no_labelled_crop_shows_gives_no_range_with_k_zero_and_says_why(tmp_path):
    results, out, _, _, _ = built_run(tmp_path)
    done = correct.correct_section(
        "initial", 0, out / "crops", out / "key.json", results=results, method="t"
    )
    for one in (done["section_total"]["open"], done["coatings"]["top"]["open"]):
        assert one["estimate"] == 0  # nobody painted it, and k is 0
        assert one["variance"] == 0
        assert one["lower"] is None and one["upper"] is None
        assert one["range_status"] == NO_SPREAD


def test_the_page_says_when_a_spread_of_zero_happens():
    page = (Path(__file__).resolve().parents[1] / "docs" / "blind-labels.md").read_text(
        encoding="utf-8"
    )
    assert NO_SPREAD in page
    assert "model equals the labels" in page and "no labelled crop shows that class" in page


# ---- a key that holds only some of the map's coatings --------------------------------------------


def test_a_key_of_one_coating_gives_that_coating_and_no_section_total_and_says_so(tmp_path):
    results, out, _, _, key = built_run(tmp_path)
    top = {n: a for n, a in key.items() if a["coating"] == "top"}
    (tmp_path / "top-key.json").write_text(json.dumps(top), encoding="utf-8")
    done = correct.correct_section(
        "initial", 1, out / "crops", tmp_path / "top-key.json", results=results, method="t"
    )
    assert set(done["coatings"]) == {"top"}
    assert done["coatings"]["top"]["any"]["estimate"] is not None
    assert done["coatings"]["top"]["any"]["range_status"] == "ok"
    for name in crops.SCORE_NAMES:
        total = done["section_total"][name]
        assert total["estimate"] is None and total["lower"] is None and total["upper"] is None
        assert total["range_status"].startswith("no section total")
        assert "top" in total["range_status"] and "bottom" in total["range_status"]
    assert "no section total" in correct.table(done)
    # the whole key still gives one
    whole = correct.correct_section(
        "initial", 1, out / "crops", out / "key.json", results=results, method="t"
    )
    assert whole["section_total"]["any"]["estimate"] is not None


# ---- the method is carried through --------------------------------------------------------------


@pytest.mark.parametrize("method", ["t", "log-t", "rescaled-bootstrap"])
def test_every_method_gives_the_same_estimate_on_a_folder_of_labels(tmp_path, method):
    results, out, _, _, _ = built_run(tmp_path, seed=9)
    args = ("initial", 1, out / "crops", out / "key.json")
    base = correct.correct_section(*args, results=results, method="t")
    done = correct.correct_section(*args, results=results, method=method, seed=2, draws=400)
    assert done["method"] == method
    assert done["range_note"] != base["range_note"] or method == "t"
    for name in crops.SCORE_NAMES:
        assert done["section_total"][name]["estimate"] == base["section_total"][name]["estimate"]
        assert done["section_total"][name]["variance"] == base["section_total"][name]["variance"]
    one = done["section_total"]["any"]
    assert one["lower"] < one["estimate"] < one["upper"]
    assert one["method"] == method


def test_two_totals_of_one_run_do_not_share_one_bootstrap_stream(tmp_path):
    results, out, _, _, _ = built_run(tmp_path, seed=9)
    done = correct.correct_section(
        "initial",
        1,
        out / "crops",
        out / "key.json",
        results=results,
        method="rescaled-bootstrap",
        seed=2,
        draws=400,
    )
    again = correct.correct_section(
        "initial",
        1,
        out / "crops",
        out / "key.json",
        results=results,
        method="rescaled-bootstrap",
        seed=2,
        draws=400,
    )
    assert done == again  # the same seed gives the same ranges, total by total
    top, bottom = done["coatings"]["top"]["any"], done["coatings"]["bottom"]["any"]
    assert top["bootstrap"]["seed"] != bottom["bootstrap"]["seed"]
