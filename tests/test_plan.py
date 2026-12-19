"""The plan that chooses cut points and crops per group: formula, counts, rule and the written plan.

Every population here is built; nothing reads the results folder of the project or any published
label (the loader of published labels is a stand-in that records how it was called).
"""

import itertools
import json
import math
import os
import subprocess
import sys

import numpy as np
import pytest

from errorbudget import cracks, crops, plan
from errorbudget.crops import Crop, frame
from errorbudget.record import recorded

SHAPE = (1024, 2048)
ROWS = ((0, 512), (512, 1024))  # two coatings of 8 x 32 crops of 64 px each
SIZE = 64


# ------------------------------------------------------------------------------------ helpers


def exact_variance(values, group_of, take):
    """The variance of the estimated total found by listing every possible sample."""
    values, group_of = np.asarray(values, float), np.asarray(group_of)
    members = [np.flatnonzero(group_of == g) for g in range(len(take))]
    estimates = []
    for choice in itertools.product(
        *[itertools.combinations(m, n) for m, n in zip(members, take, strict=True) if len(m)]
    ):
        held = [m for m in members if len(m)]
        estimates.append(
            sum(len(m) / len(c) * values[list(c)].sum() for m, c in zip(held, choice, strict=True))
        )
    estimates = np.asarray(estimates)
    return float(((estimates - estimates.mean()) ** 2).mean())


def small_stand(name, scores, coating="top"):
    found = [Crop(name, coating, 0, SIZE * i, SIZE) for i in range(len(scores))]
    scores = np.array(scores, float)
    return plan.StandIn(name, found, scores, scores * 0.5)


def built_stands(sections=("initial", "cycled", "stored"), seed=0, open_seed=None):
    """Stand-ins for built sections: 256 crops in each coating, a third of them marked nowhere."""
    stands = {}
    for k, section in enumerate(sections):
        rng = np.random.default_rng([seed, k])
        found = frame(section, SIZE, shape=SHAPE, rows=ROWS)
        marked = np.where(rng.random(len(found)) < 0.35, 0.0, rng.beta(0.6, 4, len(found)))
        marked[[c.coating == "bottom" for c in found]] *= 0.6
        again = np.random.default_rng([open_seed if open_seed is not None else seed, k, 9])
        opened = np.where(marked > 0, marked * again.random(len(found)) * 0.4, 0.0)
        stands[section] = plan.StandIn(section, found, marked, opened)
    return stands


def write_maps(results, stands):
    for section, stand in stands.items():
        rows = [
            {
                "coating": c.coating,
                "row": c.row,
                "col": c.col,
                "in_grain": 0.0,
                "hairline": 0.0,
                "open": float(o),
                "any": float(a),
            }
            for c, a, o in zip(stand.crops, stand.marked, stand.open, strict=True)
        ]
        recorded(
            f"map-{section}",
            ["errorbudget", "map", section],
            lambda section=section, rows=rows: {
                "section": section,
                "size": SIZE,
                "model": {"file": "x.pt", "sha256": "0" * 64},
                "crops": rows,
            },
            results=results,
        )


class Published:
    """A stand-in for the published labels: records each call, gives values for covered crops."""

    def __init__(self, seed=0, covered_cols=1024):
        self.calls = []
        self.seed = seed
        self.covered_cols = covered_cols

    def __call__(self, section, found):
        self.calls.append((section, {c.coating for c in found}, len(found)))
        rng = np.random.default_rng([self.seed, len(found)])
        value = rng.random(len(found))
        return np.where([c.col + c.size <= self.covered_cols for c in found], value, np.nan)


# -------------------------------------------------------------------------- the formula


def test_the_variance_formula_equals_the_exact_variance_of_every_possible_sample():
    values = [1.0, 4.0, 9.0, 2.0, 7.0, 11.0, 3.0, 0.0, 0.0]
    group_of = [0, 0, 0, 1, 1, 1, 1, 2, 2]
    for take in ([2, 2, 1], [1, 3, 2], [3, 4, 2], [2, 1, 1]):
        assert plan.strata_variance(values, group_of, take) == pytest.approx(
            exact_variance(values, group_of, take)
        )
    # a group taken whole adds nothing; one group is a plain random sample
    assert plan.strata_variance(values, group_of, [3, 4, 2]) == 0.0
    assert plan.plain_variance(values, 4) == pytest.approx(
        exact_variance(values, [0] * 9, [4]), rel=1e-12
    )
    # by hand: one group of 4 values 1,2,3,6 (variance 14/3), 2 taken: 4 * 2 / 2 * 14/3
    assert plan.strata_variance([1, 2, 3, 6], [0] * 4, [2]) == pytest.approx(4 * 14 / 3)


def test_the_formula_refuses_taking_more_than_a_group_holds_or_nothing_from_it():
    with pytest.raises(ValueError, match="holds 3 crops and 4 are taken"):
        plan.strata_variance([1, 2, 3], [0, 0, 0], [4])
    with pytest.raises(ValueError, match="and 0 are taken"):
        plan.strata_variance([1, 2, 3], [0, 0, 0], [0])


def test_a_relative_standard_error_is_the_standard_error_over_the_total():
    assert plan.relative_se(4.0, 10.0) == pytest.approx(0.2)
    assert plan.relative_se(4.0, 0.0) is None


# ----------------------------------------------------------------------------- the counts


def test_neyman_counts_match_a_hand_calculation():
    # groups of 10, 20 and 10 crops with spreads 1, 2 and 4: size times spread is 10, 40, 40,
    # so 18 crops go 2, 8 and 8
    assert plan.allocate([10, 20, 10], [10 * 1, 20 * 2, 10 * 4], 18) == [2, 8, 8]
    # a share below the minimum is raised to 2 and the rest shared again: shares 4.17, 4.17, 1.67
    assert plan.allocate([50, 50, 4], [50, 50, 20], 10) == [4, 4, 2]
    # a share above the size is cut to it: shares 4.6 and 15.4, but the first group holds 3
    assert plan.allocate([3, 100], [30, 100], 20) == [3, 17]


def test_counts_respect_the_minimum_the_group_sizes_and_add_up_to_the_number_asked():
    rng = np.random.default_rng(5)
    for _ in range(300):
        sizes = rng.integers(0, 40, rng.integers(1, 6)).tolist()
        low = sum(min(2, n) for n in sizes)
        if not sum(sizes) or low > sum(sizes):
            continue
        total = int(rng.integers(low, sum(sizes) + 1))
        weights = (rng.random(len(sizes)) * rng.integers(0, 2, len(sizes))).tolist()
        for weight in (weights, [1.0] * len(sizes), [float(n) for n in sizes]):
            got = plan.allocate(sizes, weight, total)
            assert sum(got) == total
            assert all(min(2, n) <= g <= n for g, n in zip(got, sizes, strict=True))
            assert all(g == 0 for g, n in zip(got, sizes, strict=True) if n == 0)


def test_counts_are_never_more_than_a_group_holds_even_when_the_weights_ask_for_it():
    got = plan.allocate([2, 3, 100], [1000.0, 1000.0, 1.0], 30)
    assert got == [2, 3, 25]
    with pytest.raises(ValueError, match="more than the 105"):
        plan.allocate([2, 3, 100], [1, 1, 1], 106)
    with pytest.raises(ValueError, match="fewer than the 6"):
        plan.allocate([2, 3, 100], [1, 1, 1], 4)


def test_a_weight_of_zero_still_gets_the_minimum_and_all_zero_weights_go_by_size():
    assert plan.allocate([10, 10, 10], [0.0, 5.0, 5.0], 12) == [2, 5, 5]
    assert plan.allocate([30, 10], [0.0, 0.0], 20) == [15, 5]


def test_the_total_is_divided_equally_between_sections_then_by_size_between_coatings():
    sizes = {
        "initial": {"top": 30, "bottom": 10},
        "cycled": {"top": 20, "bottom": 20},
        "stored": {"top": 5, "bottom": 35},
    }
    # 20 to each section; initial 15 + 5; cycled 10 + 10; stored 2.5 + 17.5, the odd crop to the
    # earlier coating
    assert plan.divide_total(sizes, 60) == {
        "initial": {"top": 15, "bottom": 5},
        "cycled": {"top": 10, "bottom": 10},
        "stored": {"top": 3, "bottom": 17},
    }
    # 62 over three sections: the first two sections get the extra crop
    cells = plan.divide_total(sizes, 62)
    assert [sum(v.values()) for v in cells.values()] == [21, 21, 20]
    # one coating only, and one section only
    assert plan.divide_total({"initial": {"bottom": 40}}, 7) == {"initial": {"bottom": 7}}


def test_cut_points_part_the_unmarked_crops_then_follow_the_quantiles_of_the_marked_ones():
    scores = np.array([0, 0, 0.1, 0.2, 0.3, 0.4, 0.5])
    assert plan.cuts_of(scores, (0.5,)) == pytest.approx([0.1, 0.3])
    assert plan.cuts_of(scores, (0.5, 0.9)) == pytest.approx([0.1, 0.3, 0.46])
    assert plan.cuts_of(np.array([0, 0.2, 0.2]), (0.5, 0.8)) == [0.2]  # cuts that meet count once
    with pytest.raises(ValueError, match="marks no crop"):
        plan.cuts_of(np.zeros(5), (0.5,))


def test_the_candidates_are_the_seven_cut_choices_by_the_three_ways_to_split():
    found = plan.candidates()
    assert len(found) == 21 and len(set(found)) == 21
    assert {spec for spec, _ in found} == {
        (0.5,),
        (0.7,),
        (0.8,),
        (0.9,),
        (0.5, 0.8),
        (0.5, 0.9),
        (0.7, 0.9),
    }
    assert {method for _, method in found} == {"proportional", "equal", "neyman"}


# --------------------------------------------------------------------------------- the rule

A = [0, 0, 0, 0, 0.3, 0.4, 0.1, 0.3, 0.7, 0.9, 0.3, 0.1, 0.3, 0.2]
B = [0, 0, 0, 0, 0.3, 0.8, 0.8, 0.3, 0.1, 0.1, 0.7, 0.8, 0.6, 0.7]


def two_small_sections():
    return {"initial": small_stand("initial", A), "cycled": small_stand("cycled", B)}


def test_the_rule_names_the_hand_worked_answer_by_the_worst_section(monkeypatch):
    """Two candidates, 6 crops for each of two sections of 14. Cutting at the median is best for
    one section, cutting at the 0.9 quantile for the other; the worst section decides."""
    monkeypatch.setattr(plan, "CUT_SPECS", ((0.5,), (0.9,)))
    monkeypatch.setattr(plan, "ALLOCATIONS", ("proportional",))
    stands = two_small_sections()
    # the exact variance of every possible sample, by listing them: no formula is used here
    expected = []
    for q in (0.5, 0.9):
        errors = {}
        for section, stand in stands.items():
            marked = stand.marked[stand.marked > 0]
            cuts = sorted({marked.min(), np.quantile(marked, q)})
            group_of = crops.groups(stand.marked, cuts)
            sizes = np.bincount(group_of, minlength=len(cuts) + 1)
            take = [min(2, n) for n in sizes]  # 6 crops over 3 groups: two each, one for a single
            if sum(take) < 6:
                take[int(np.argmax(sizes))] += 6 - sum(take)
            errors[section] = math.sqrt(exact_variance(stand.marked, group_of, take)) / sum(
                A if section == "initial" else B
            )
        expected.append(errors)
    worst = [max(e.values()) for e in expected]
    best = [min(e.values()) for e in expected]
    assert np.argmin(worst) != np.argmin(best)  # the data tell "worst" and "best" apart
    out = plan.make_plan(stands, 12, ["top"], 0, SIZE, draws=600)
    assert out["chosen"]["cuts_at"] == [(0.5, 0.9)[int(np.argmin(worst))]]
    assert out["worst_rse_any"] == pytest.approx(min(worst))
    for row, errors in zip(out["table"], expected, strict=True):
        assert row["rse_any"] == pytest.approx(errors)


def test_a_tie_goes_to_fewer_groups_then_to_the_first_in_order():
    def row(name, worst, groups, feasible=True):
        return {"name": name, "worst_rse_any": worst, "groups": groups, "feasible": feasible}

    rows = [row("a", 0.1, 4), row("b", 0.1 + 1e-12, 3), row("c", 0.1, 3), row("d", 0.2, 2)]
    assert plan.choose(rows)["name"] == "b"
    assert plan.choose([row("x", 0.05, 2, False), *rows])["name"] == "b"
    assert plan.choose([row("a", 0.1, 3), row("b", 0.1, 3)])["name"] == "a"
    assert plan.choose([row("a", 0.3, 3), row("b", 0.2, 4)])["name"] == "b"
    with pytest.raises(ValueError, match="no candidate"):
        plan.choose([{"feasible": False, "reason": "too few"}])


def test_the_tie_rule_works_through_the_whole_plan(monkeypatch):
    """Two cut choices that make the same groups give the same error: the first one stays."""
    monkeypatch.setattr(plan, "CUT_SPECS", ((0.5,), (0.51,)))
    monkeypatch.setattr(plan, "ALLOCATIONS", ("proportional",))
    # six crops at 0.4 and six at 0.5: the quantiles 0.5 and 0.51 both cut between them
    stands = {"initial": small_stand("initial", [0] * 6 + [0.4] * 6 + [0.5] * 6)}
    out = plan.make_plan(stands, 12, ["top"], 0, SIZE, draws=600)
    assert [r["worst_rse_any"] for r in out["table"]][0] == out["table"][1]["worst_rse_any"]
    assert out["chosen"]["cuts_at"] == [0.5]


def test_a_candidate_that_cannot_give_each_group_two_crops_is_set_aside_and_said_why():
    stands = {"initial": small_stand("initial", [0] * 5 + [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.9])}
    cells = {"initial": {"top": 6}}  # three groups need 6 crops, four need 8
    rows = [
        plan.evaluate(stands, (0.5, 0.9), "equal", cells),
        plan.evaluate(stands, (0.5,), "equal", cells),
    ]
    assert not rows[0]["feasible"] and "fewer than" in rows[0]["reason"]
    assert rows[1]["feasible"]


def test_every_candidate_of_a_built_plan_respects_the_counts_for_every_section_and_coating():
    stands = built_stands()
    out = plan.make_plan(stands, 60, ["top", "bottom"], 0, SIZE, draws=600)
    assert out["crops_per_cell"] == {s: {"top": 10, "bottom": 10} for s in stands}
    feasible = [r for r in out["table"] if r["feasible"]]
    assert len(out["table"]) == 21 and len(feasible) == 21
    for row in out["table"]:
        for section, stand in stands.items():
            group_of = crops.groups(stand.marked, row["cuts"][section])
            for coating, take in row["take"][section].items():
                held = np.bincount(
                    group_of[stand.coating == coating], minlength=len(row["cuts"][section]) + 1
                )
                assert sum(take) == 10
                assert all(min(2, n) <= t <= n for t, n in zip(take, held, strict=True))
    # the chosen row is the smallest at its worst section
    chosen = next(
        r
        for r in out["table"]
        if (r["cuts_at"], r["allocation"])
        == (out["chosen"]["cuts_at"], out["chosen"]["allocation"])
    )
    assert out["worst_rse_any"] == chosen["worst_rse_any"] == max(chosen["rse_any"].values())
    assert out["worst_rse_any"] == min(r["worst_rse_any"] for r in feasible)
    assert out["plan"]["sections"]["initial"]["take"] == chosen["take"]["initial"]


def test_the_same_inputs_give_the_same_plan_and_another_seed_gives_another_draw():
    stands = built_stands()
    one = plan.make_plan(stands, 60, ["top", "bottom"], 4, SIZE, draws=600)
    two = plan.make_plan(built_stands(), 60, ["top", "bottom"], 4, SIZE, draws=600)
    assert json.dumps(one, sort_keys=True) == json.dumps(two, sort_keys=True)
    other = plan.make_plan(stands, 60, ["top", "bottom"], 5, SIZE, draws=600)
    assert other["plan"]["seed"] == 5 and other["chosen"] == one["chosen"]
    assert other["simulation"] != one["simulation"]


def test_plain_random_and_open_crack_errors_are_reported_and_never_choose():
    stands = built_stands()
    one = plan.make_plan(stands, 60, ["top", "bottom"], 0, SIZE, draws=600)
    other = plan.make_plan(built_stands(open_seed=77), 60, ["top", "bottom"], 0, SIZE, draws=600)
    row = one["table"][0]
    assert set(row["rse_open"]) == set(row["plain_rse_open"]) == set(stands)
    assert set(row["plain_rse_any"]) == set(stands)
    assert one["table"][0]["rse_open"] != other["table"][0]["rse_open"]  # the open stand-in differs
    assert one["plan"] == other["plan"] and one["chosen"] == other["chosen"]
    # plain random sampling of the 20 crops of a section, by the formula of one group
    for section, stand in stands.items():
        total = stand.marked.sum()
        n, held = 20, len(stand.marked)
        by_hand = held * math.sqrt((1 - n / held) * stand.marked.var(ddof=1) / n) / total
        assert row["plain_rse_any"][section] == pytest.approx(by_hand)


# ------------------------------------------------------------------------------ simulation


def test_the_simulation_goes_through_the_real_draw_and_estimate_and_agrees_with_the_formula(
    monkeypatch,
):
    calls = {"draw": 0, "estimate": 0}

    def counted(name, real):
        def wrapper(*args, **kwargs):
            calls[name] += 1
            return real(*args, **kwargs)

        return wrapper

    monkeypatch.setattr(plan, "draw", counted("draw", crops.draw))
    monkeypatch.setattr(plan, "estimate", counted("estimate", crops.estimate))
    stands = built_stands(("initial", "cycled"))
    out = plan.make_plan(stands, 40, ["top", "bottom"], 3, SIZE)
    assert calls == {"draw": 2 * 2000, "estimate": 2 * 2000}
    for done in out["simulation"].values():
        assert done["draws"] == 2000
        assert done["difference"] < 0.10
        assert done["simulated_se"] == pytest.approx(done["formula_se"], rel=0.10)
        # the estimate is unbiased: its mean over the draws is the true total
        assert done["simulated_mean"] == pytest.approx(
            done["true_total"], abs=4 * done["formula_se"] / math.sqrt(2000)
        )


def test_the_command_fails_when_the_formula_and_the_simulation_differ_by_more_than_ten_percent(
    monkeypatch,
):
    real = plan.strata_variance
    monkeypatch.setattr(plan, "strata_variance", lambda *a: 1.5 * real(*a))  # a formula 22% off
    with pytest.raises(ValueError, match=r"differ by more than 10% .*initial"):
        plan.make_plan(built_stands(("initial",)), 20, ["top", "bottom"], 0, SIZE, draws=600)


# ------------------------------------------------------------------- the published labels


def test_the_published_labels_of_the_stored_section_are_never_read():
    spy = Published()
    plan.make_plan(built_stands(), 60, ["top", "bottom"], 0, SIZE, published=spy, draws=600)
    assert [call[0] for call in spy.calls] == ["initial", "cycled"]
    assert all(call[1] == {"top"} for call in spy.calls)
    with pytest.raises(ValueError, match="stored are not read"):
        plan.published_areas("stored", [])


def test_the_default_loader_reads_only_the_labels_of_the_two_sections_and_the_top_coating(
    monkeypatch,
):
    asked = []

    def tiles(section):
        asked.append(("tiles", section))
        return [cracks.Tile(section, 0)]

    def tile_mask(tile):
        asked.append(("mask", tile.section))
        mask = np.zeros((3, 1024, 1024), bool)
        mask[1, :, :512] = True  # the left half of the tile is marked
        return mask

    monkeypatch.setattr(cracks, "tiles", tiles)
    monkeypatch.setattr(cracks, "tile_mask", tile_mask)
    out = plan.make_plan(
        built_stands(), 60, ["top", "bottom"], 0, SIZE, published=plan.published_areas, draws=600
    )
    assert {section for _, section in asked} == {"initial", "cycled"}
    check = out["check_on_published_labels"]
    assert set(check) == {"initial", "cycled"}
    for done in check.values():
        assert done["covered_crops"] == 8 * 16  # the 16 columns the tile holds, in 8 rows
        assert done["published_rse"] is not None and done["model_rse_on_same_crops"] > 0
        assert "predicted_rse_any" in done


def test_published_labels_cover_only_crops_inside_a_labelled_tile(monkeypatch):
    mask = np.zeros((3, 1024, 1024), bool)
    mask[0, 100:164, 200:264] = True  # one 64 px crop marked in full
    monkeypatch.setattr(cracks, "tiles", lambda section: [cracks.Tile(section, 0)])
    monkeypatch.setattr(cracks, "tile_mask", lambda tile: mask)
    found = [
        Crop("initial", "top", 100, 200, 64),  # the marked block
        Crop("initial", "top", 0, 0, 64),  # inside the tile, nothing marked
        Crop("initial", "top", 0, 1000, 64),  # runs past the tile: not covered
        Crop("initial", "top", 2000, 0, 64),  # outside it
    ]
    got = plan.published_areas("initial", found)
    assert got[:2].tolist() == [1.0, 0.0] and np.isnan(got[2:]).all()


def test_the_published_labels_are_reported_and_never_used_to_choose():
    stands = built_stands()
    one = plan.make_plan(stands, 60, ["top", "bottom"], 0, SIZE, published=Published(1), draws=600)
    two = plan.make_plan(stands, 60, ["top", "bottom"], 0, SIZE, published=Published(2), draws=600)
    none = plan.make_plan(stands, 60, ["top", "bottom"], 0, SIZE, published=None, draws=600)
    assert one["plan"] == two["plan"] == none["plan"]
    assert one["chosen"] == two["chosen"] == none["chosen"]
    assert one["check_on_published_labels"] != two["check_on_published_labels"]
    assert none["check_on_published_labels"] == {}
    # the figure reported for the published labels is the formula on those values, by hand
    published = Published(1)
    top = [c for c in stands["initial"].crops if c.coating == "top"]
    value = published("initial", top)
    row = next(
        r
        for r in one["table"]
        if r["cuts_at"] == one["chosen"]["cuts_at"]
        and r["allocation"] == one["chosen"]["allocation"]
    )
    covered = ~np.isnan(value)
    group_of = crops.groups(stands["initial"].marked, row["cuts"]["initial"])[
        stands["initial"].coating == "top"
    ]
    held = np.bincount(group_of, minlength=len(row["take"]["initial"]["top"]))
    here = np.bincount(group_of[covered], minlength=len(held))
    scaled = [t * h / n for t, h, n in zip(row["take"]["initial"]["top"], here, held, strict=True)]
    by_hand = (
        math.sqrt(plan.strata_variance(value[covered], group_of[covered], scaled))
        / value[covered].sum()
    )
    assert one["check_on_published_labels"]["initial"]["published_rse"] == pytest.approx(by_hand)


# ----------------------------------------------------------------- the plan pick accepts


def test_a_plan_written_here_is_accepted_by_pick_and_the_counts_come_out_as_planned(tmp_path):
    results, out = tmp_path / "results", tmp_path / "blind"
    stands = built_stands(("initial", "cycled"))
    write_maps(results, stands)
    done = recorded(
        "plan",
        ["errorbudget", "plan"],
        lambda: plan.plan(40, ["top", "bottom"], ["initial", "cycled"], 7, results, None),
        results=results,
    )["result"]
    assert done["maps"]["initial"]["sha256"] and done["plan"]["size"] == SIZE
    image = np.random.default_rng(1).integers(0, 256, SHAPE, dtype=np.uint8)
    cut = lambda c: image[c.row : c.row + c.size, c.col : c.col + c.size]  # noqa: E731
    # the plan alone, and the results file it was written in, are both accepted
    alone = tmp_path / "plan-alone.json"
    alone.write_text(json.dumps(done["plan"]), encoding="utf-8")
    first = crops.pick(alone, out, results=results, image_of=cut)
    second = crops.pick(results / "plan.json", tmp_path / "again", results=results, image_of=cut)
    assert first["exported"] == second["exported"] == 40
    key = json.loads((out / "key.json").read_text(encoding="utf-8"))
    for section in ("initial", "cycled"):
        for coating in ("top", "bottom"):
            planned = done["plan"]["sections"][section]["take"][coating]
            found = [a for a in key.values() if a["section"] == section and a["coating"] == coating]
            assert [sum(a["group"] == g for a in found) for g in range(len(planned))] == planned
    counted = first["counts"]["initial"]["top"]
    assert [c["taken"] for c in counted] == done["plan"]["sections"]["initial"]["take"]["top"]
    # the same plan, the same draw
    again = crops.pick(alone, tmp_path / "third", results=results, image_of=cut)
    assert json.loads((tmp_path / "third" / "key.json").read_text(encoding="utf-8")) == key
    assert again["counts"] == first["counts"]


def test_pick_still_reads_a_plan_with_one_list_of_counts_for_the_section(tmp_path):
    results = tmp_path / "results"
    write_maps(results, built_stands(("initial",)))
    made = {
        "size": SIZE,
        "coatings": ["top", "bottom"],
        "seed": 1,
        "sections": {"initial": {"cuts": [0.05], "take": [4, 6]}},
    }
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(made), encoding="utf-8")
    image = np.zeros(SHAPE, np.uint8)
    cut = lambda c: image[c.row : c.row + c.size, c.col : c.col + c.size]  # noqa: E731
    done = crops.pick(path, tmp_path / "out", results=results, image_of=cut)
    assert [c["taken"] for c in done["counts"]["initial"]] == [4, 6]


def test_pick_refuses_a_plan_whose_counts_do_not_fit_the_cuts_or_the_coatings(tmp_path):
    base = {"size": SIZE, "coatings": ["top", "bottom"], "seed": 1}
    for take, message in (
        ({"top": [1, 2, 3], "bottom": [1, 2]}, "1 cuts make 2 groups"),
        ({"top": [1, 2]}, "one list for each"),
    ):
        path = tmp_path / "plan.json"
        path.write_text(
            json.dumps({**base, "sections": {"initial": {"cuts": [0.1], "take": take}}})
        )
        with pytest.raises(ValueError, match=message):
            crops.pick(path, tmp_path / "out", results=tmp_path)
    failed = tmp_path / "failed.json"
    failed.write_text(json.dumps({"exit_code": 1, "result": {"plan": base}}), encoding="utf-8")
    with pytest.raises(ValueError, match="not the record of a finished run"):
        crops.pick(failed, tmp_path / "out", results=tmp_path)


def test_the_plan_command_is_there_and_the_module_needs_no_pytorch():
    done = subprocess.run(
        [sys.executable, "-m", "errorbudget.cli", "plan", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0 and "--crops" in done.stdout and "--coatings" in done.stdout
    code = "import sys, errorbudget.plan; sys.exit('torch' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


def test_the_command_runs_end_to_end_on_built_files_and_writes_a_record(tmp_path):
    """Run as a program with ERRORBUDGET_HOME on a built folder: the project's own results folder
    is not touched. The stored section has no label files at all, and none are looked for."""
    import tifffile

    home = tmp_path / "home"
    write_maps(home / "results", built_stands(("initial", "stored")))
    folder = home / "data" / "cracks" / "data" / "annotated_tiles" / "assisted" / "initial"
    (folder / "images").mkdir(parents=True)
    (folder / "masks").mkdir()
    (folder / "images" / "init_0000_00000.png").write_bytes(b"")
    mask = np.zeros((3, 1024, 1024), np.uint8)
    mask[1, 100:400, 100:900] = 1
    tifffile.imwrite(folder / "masks" / "init_0000_00000_mask.tif", mask, photometric="minisblack")
    done = subprocess.run(
        [sys.executable, "-m", "errorbudget.cli", "plan", "--crops", "40", "--coatings", "top"]
        + ["bottom", "--sections", "initial", "stored", "--seed", "2"],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "ERRORBUDGET_HOME": str(home)},
    )
    assert done.returncode == 0, done.stderr[-2000:]
    assert done.stdout.startswith("chosen: cut at")
    record = json.loads((home / "results" / "plan.json").read_text(encoding="utf-8"))
    assert record["exit_code"] == 0 and "plan --crops 40" in record["command"]
    result = record["result"]
    assert set(result["plan"]["sections"]) == {"initial", "stored"}
    assert set(result["check_on_published_labels"]) == {"initial"}
    assert len(result["table"]) == 21 and result["maps"]["initial"]["sha256"]
    for how in result["plan"]["sections"].values():
        assert sum(sum(take) for take in how["take"].values()) == 20


# ------------------------------------------------- rules that the tests above did not hold


def two_coating_stand():
    """One section of 16 crops, 8 in each coating, scores on a grid that makes every number easy."""
    top = [0, 0, 0.2, 0.2, 0.4, 0.4, 0.6, 0.6]
    bottom = [0, 0, 0.2, 0.2, 0.4, 0.4, 0.4, 0.8]
    found = [Crop("initial", "top", 0, SIZE * i, SIZE) for i in range(8)]
    found += [Crop("initial", "bottom", 512, SIZE * i, SIZE) for i in range(8)]
    scores = np.array(top + bottom, float)
    return {"initial": plan.StandIn("initial", found, scores, scores * 0.5)}


def test_a_sections_predicted_error_adds_the_variances_of_its_coatings():
    """Marked crops of both coatings: 0.2 x 4, 0.4 x 5, 0.6 x 2, 0.8: the median is 0.4 (between
    the sixth and the seventh of twelve), so the cuts are 0.2 and 0.4. Each coating holds 2, 2 and
    4 (top) and 2, 2 and 4 (bottom) crops in the three groups; 6 crops each, equally: 2, 2 and 2.
    Only the third group has anything left over: N = 4 crops, n = 2 taken, N (N - n) / n = 4.
      top    0.4, 0.4, 0.6, 0.6: variance 0.04 / 3,  adds 4 * 0.04 / 3 = 4 / 75
      bottom 0.4, 0.4, 0.4, 0.8: variance 0.12 / 3,  adds 4 * 0.04 = 0.16 = 12 / 75
    the section's variance is 16 / 75, and the total marked is 2.4 + 2.4 = 4.8.
    """
    stands = two_coating_stand()
    row = plan.evaluate(stands, (0.5,), "equal", {"initial": {"top": 6, "bottom": 6}})
    assert row["feasible"]
    assert row["cuts"]["initial"] == [0.2, 0.4]
    assert row["take"]["initial"] == {"top": [2, 2, 2], "bottom": [2, 2, 2]}
    expected = math.sqrt(16 / 75) / 4.8  # 0.0962; one coating alone would give 0.0481 or 0.0833
    assert row["rse_any"]["initial"] == pytest.approx(expected, rel=1e-12)
    # the open-crack stand-in is half the any-class one everywhere: the same relative error
    assert row["rse_open"]["initial"] == pytest.approx(expected, rel=1e-12)


def test_neyman_weight_is_the_group_size_times_the_spread():
    # sizes 10, 20, 10 and spreads 1, 2, 4: the weights are 10, 40, 40. Size alone would be
    # 10, 20, 10; the spread alone 1, 2, 4; size times variance 10, 80, 160.
    sizes, spread = [10, 20, 10], [1.0, 2.0, 4.0]
    assert plan._weights("neyman", sizes, spread) == [10.0, 40.0, 40.0]
    assert plan._weights("proportional", sizes, spread) == [10.0, 20.0, 10.0]
    assert plan._weights("equal", sizes, spread) == [1.0, 1.0, 1.0]
    # 18 crops by those weights: 2, 8 and 8 (size alone would give 4.5, 9, 4.5 -> 4, 9, 5)
    assert plan.allocate(sizes, plan._weights("neyman", sizes, spread), 18) == [2, 8, 8]


def test_the_tie_rule_counts_only_the_groups_that_hold_crops():
    # No crop is marked nowhere, so the cuts 0.1 (the smallest mark) and 0.3 (the median) leave the
    # group below 0.1 empty: three groups on paper, two that hold crops.
    stands = {"initial": small_stand("initial", [0.1, 0.1, 0.3, 0.3, 0.5, 0.5])}
    row = plan.evaluate(stands, (0.5,), "proportional", {"initial": {"top": 6}})
    assert row["cuts"]["initial"] == [0.1, 0.3]
    assert row["take"]["initial"]["top"] == [0, 2, 4]
    assert row["groups"] == 2


def picked_scores(done, stands, tmp_path):
    """Run `pick` on the plan `done` and return each pick's entry in the key with its score."""
    results = tmp_path / "results"
    write_maps(results, stands)
    alone = tmp_path / "plan-alone.json"
    alone.write_text(json.dumps(done["plan"]), encoding="utf-8")
    image = np.zeros(SHAPE, np.uint8)
    cut = lambda c: image[c.row : c.row + c.size, c.col : c.col + c.size]  # noqa: E731
    crops.pick(alone, tmp_path / "blind", results=results, image_of=cut)
    key = json.loads((tmp_path / "blind" / "key.json").read_text(encoding="utf-8"))
    where = {
        (c.section, c.coating, c.row, c.col): s
        for st in stands.values()
        for c, s in zip(st.crops, st.marked, strict=True)
    }
    return [
        {**a, "score": where[(a["section"], a["coating"], a["row"], a["col"])]}
        for a in key.values()
    ]


def test_pick_puts_every_crop_in_the_group_of_the_cuts_and_gives_it_the_odds_of_that_group(
    tmp_path,
):
    """Scores 0, 0.2, 0.5 and 0.9 repeat, so many crops sit exactly on a cut point (the plan always
    cuts at the smallest mark, 0.2) and many hold 0. A crop on a cut belongs to the group above it:
    its group is the number of cuts it is at or above."""
    rng = np.random.default_rng(3)
    found = frame("initial", SIZE, shape=SHAPE, rows=ROWS)
    scores = rng.choice([0.0, 0.2, 0.5, 0.9], size=len(found), p=[0.3, 0.3, 0.2, 0.2])
    stands = {"initial": plan.StandIn("initial", found, scores, scores * 0.5)}
    done = plan.make_plan(stands, 40, ["top", "bottom"], 7, SIZE, draws=600)
    cuts = done["plan"]["sections"]["initial"]["cuts"]
    take = done["plan"]["sections"]["initial"]["take"]
    assert 0.2 in cuts
    found_picks = picked_scores(json.loads(json.dumps(done)), stands, tmp_path)
    assert len(found_picks) == 40
    assert any(p["score"] in cuts for p in found_picks)  # a pick lies exactly on a cut ...
    assert any(p["score"] == 0 for p in found_picks)  # ... and one is marked nowhere
    for pick in found_picks:
        group = sum(pick["score"] >= cut for cut in cuts)
        assert pick["group"] == group, pick
        held = sum(
            1
            for c, s in zip(found, scores, strict=True)
            if c.coating == pick["coating"] and sum(s >= cut for cut in cuts) == group
        )
        assert pick["odds"] == pytest.approx(take[pick["coating"]][group] / held)
        assert pick["weight"] == pytest.approx(held / take[pick["coating"]][group])


def test_pick_draws_the_two_coatings_of_a_section_with_different_seeds(tmp_path):
    """The bottom coating has exactly the scores of the top one, crop for crop, with the same
    counts: with one seed for both, the same positions would be drawn in each."""
    rng = np.random.default_rng(5)
    found = frame("initial", SIZE, shape=SHAPE, rows=ROWS)
    assert [c.coating for c in found] == ["top"] * 256 + ["bottom"] * 256
    top = np.where(rng.random(256) < 0.3, 0.0, rng.random(256))
    scores = np.concatenate([top, top])
    stands = {"initial": plan.StandIn("initial", found, scores, scores * 0.5)}
    made = {
        "size": SIZE,
        "coatings": ["top", "bottom"],
        "seed": 4,
        "sections": {
            "initial": {"cuts": [0.001, 0.5], "take": {"top": [4, 6, 6], "bottom": [4, 6, 6]}}
        },
    }
    got = picked_scores({"plan": made}, stands, tmp_path)
    place = {
        c: {(a["row"] % 512, a["col"]) for a in got if a["coating"] == c} for c in ("top", "bottom")
    }
    assert len(place["top"]) == len(place["bottom"]) == 16
    assert place["top"] != place["bottom"]
