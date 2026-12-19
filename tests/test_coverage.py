"""Known answers for the count of how often a range holds the true total.

Everything here is built: populations of numbers with a known truth for every crop, and a built
results file in pytest's temporary folder. Nothing reads a real section, a real label folder or a
real map, and nothing is written outside the temporary folder.
"""

import json
import math
import subprocess
import sys

import numpy as np
import pytest

from errorbudget import correct, coverage, paths, plan, ranges
from errorbudget.crops import Crop, draw, estimate
from errorbudget.record import recorded

METHODS = ("t", "log-t", "rescaled-bootstrap")
RULE = ((0.7, 0.9), "neyman")  # the cut quantiles and the allocation, given to every call
NO_SPREAD = "no spread among the labelled crops"


# ---- the counter -----------------------------------------------------------------------------


def test_1_the_counter_gives_19_of_20_as_0_95_with_the_binomial_error():
    found = coverage.count_holds(10.0, [(9.0, 11.0)] * 19 + [(11.0, 12.0)])
    assert found["repeats"] == 20 and found["holds"] == 19
    assert found["share_holding"] == pytest.approx(0.95)
    assert found["monte_carlo_error"] == pytest.approx(math.sqrt(0.95 * 0.05 / 20))
    assert found["no_range"] == 0 and found["share_no_range"] == 0


def test_a_range_that_ends_on_the_truth_holds_it_and_one_just_short_does_not():
    found = coverage.count_holds(10.0, [(10.0, 12.0), (8.0, 10.0), (10.0001, 12.0), (8.0, 9.9999)])
    assert found["holds"] == 2


def test_no_range_counts_as_not_holding_and_is_reported_apart():
    found = coverage.count_holds(10.0, [(9.0, 11.0)] * 17 + [(11.0, 12.0)] + [None, None])
    assert found["repeats"] == 20
    assert found["holds"] == 17
    assert found["share_holding"] == pytest.approx(0.85)  # out of all 20, not out of the 18
    assert found["no_range"] == 2 and found["share_no_range"] == pytest.approx(0.1)
    assert found["monte_carlo_error"] == pytest.approx(math.sqrt(0.85 * 0.15 / 20))


def test_the_width_is_given_as_a_ratio_to_the_true_total_over_the_repeats_that_gave_a_range():
    found = coverage.count_holds(100.0, [(0.0, float(w)) for w in range(1, 11)] + [None])
    widths = np.arange(1, 11) / 100
    assert found["width_ratio"]["repeats"] == 10
    assert found["width_ratio"]["median"] == pytest.approx(np.median(widths))  # 0.055
    assert found["width_ratio"]["p90"] == pytest.approx(np.quantile(widths, 0.9))
    nothing = coverage.count_holds(0.0, [(0.0, 1.0)])  # no ratio to a total that is zero
    assert nothing["width_ratio"]["median"] is None and nothing["width_ratio"]["p90"] is None


def test_a_count_of_no_repeats_is_refused():
    with pytest.raises(ValueError, match="repeats"):
        coverage.count_holds(1.0, [])


# ---- built populations with a known truth ------------------------------------------------------

SIZES = (200, 300, 400)
TAKE = [30, 30, 30]


def normal_population(seed=21):
    """900 crops in three groups, normal values (means 100, 300 and 50, spreads 20, 60 and 10),
    and a model that marks 70% of every crop's truth."""
    rng = np.random.default_rng(seed)
    group_of = np.repeat([0, 1, 2], SIZES)
    truth = rng.normal(np.repeat([100.0, 300.0, 50.0], SIZES), np.repeat([20.0, 60.0, 10.0], SIZES))
    population = coverage.Population(truth, 0.7 * truth, truth.copy(), "built")
    return population, group_of


def test_2_t_holds_the_truth_in_93_to_97_percent_of_4000_repeats_of_normal_values():
    population, group_of = normal_population()
    found = coverage.simulate(population, group_of, TAKE, k=0, method="t", repeats=4000, seed=1)
    assert found["true_total"] == pytest.approx(population.truth.sum())
    share = found["corrected"]["share_holding"]
    assert 0.93 <= share <= 0.97, share
    assert found["corrected"]["no_range"] == 0
    assert found["repeats"] == 4000


def test_3_a_range_of_half_the_width_of_t_scores_below_80_percent_so_the_counter_can_fail(
    monkeypatch,
):
    real = ranges.t_range

    def half(estimate, standard_error, df, level):
        return real(estimate, standard_error / 2, df, level)

    monkeypatch.setattr(ranges, "t_range", half)
    population, group_of = normal_population()
    found = coverage.simulate(population, group_of, TAKE, k=0, method="t", repeats=4000, seed=1)
    assert found["corrected"]["share_holding"] < 0.80


def test_4_a_model_that_marks_70_percent_of_every_crop_is_missed_uncorrected_and_met_corrected():
    population, group_of = normal_population()  # 900 crops, 30 labelled in each of 3 groups
    assert population.model.sum() == pytest.approx(0.7 * population.truth.sum())
    found = coverage.simulate(population, group_of, TAKE, k=1, method="t", repeats=4000, seed=2)
    assert found["uncorrected"]["share_holding"] < 0.05
    assert 0.93 <= found["corrected"]["share_holding"] <= 0.97
    assert found["corrected"]["share_holding"] == pytest.approx(found["corrected"]["holds"] / 4000)


def test_a_population_with_nothing_in_it_gives_no_range_every_time_and_holds_nothing():
    n = 60
    population = coverage.Population(np.zeros(n), np.zeros(n), np.arange(n, dtype=float), "built")
    group_of = np.repeat([0, 1, 2], [20, 20, 20])
    found = coverage.simulate(population, group_of, [3, 3, 3], k=1, method="t", repeats=50, seed=3)
    for part in ("corrected", "uncorrected"):
        one = found[part]
        assert one["holds"] == 0 and one["share_holding"] == 0  # the truth, 0, is not "held"
        assert one["no_range"] == 50 and one["share_no_range"] == 1
        assert one["no_range_reasons"] == {NO_SPREAD: 50}
        assert one["width_ratio"]["repeats"] == 0


def test_uncorrected_is_the_models_values_standing_in_for_the_labels():
    population, group_of = normal_population()
    take = [4, 5, 6]
    corrected, uncorrected = coverage.one_repeat(
        population, group_of, take, k=1, method="t", seed=[7, 0]
    )
    picks = draw(group_of, take, [7, 0])
    index = [p.index for p in picks]
    assert uncorrected["estimate"] == pytest.approx(estimate(population.model[index], picks))
    # the same estimate and range as `correct.combine` gives when the labels are the model's values
    by_hand = []
    for g, n in enumerate(take):
        here = [p.index for p in picks if p.group == g]
        by_hand.append(
            correct.Group(f"group/{g}", SIZES[g], n, population.model[here], population.model[here])
        )
    same = correct.combine(by_hand, population.model.sum(), 0, method="t")
    for field in ("estimate", "variance", "lower", "upper"):
        assert uncorrected[field] == pytest.approx(same[field])
    assert uncorrected["k"] == 0
    # and the corrected one is the labels (the truth of the drawn crops) with the model's values
    labelled = [
        correct.Group(f"group/{g}", SIZES[g], n, population.truth[h], population.model[h])
        for g, n in enumerate(take)
        for h in [[p.index for p in picks if p.group == g]]
    ]
    right = correct.combine(labelled, population.model.sum(), 1, method="t")
    for field in ("estimate", "variance", "lower", "upper"):
        assert corrected[field] == pytest.approx(right[field])
    assert corrected["k"] == 1


def test_the_same_seed_gives_the_same_count_and_another_seed_another():
    population, group_of = normal_population()
    runs = [
        coverage.simulate(population, group_of, TAKE, k=1, method="log-t", repeats=300, seed=s)
        for s in (5, 5, 6)
    ]
    assert runs[0] == runs[1]
    assert runs[0] != runs[2]


# ---- the groups and the shares come from the rule `plan` uses ----------------------------------


def scored_population():
    """100 crops: 40 with a score of 0 and 60 with scores 1 to 60."""
    score = np.concatenate([np.zeros(40), np.arange(1, 61, dtype=float)])
    truth = score * 2.0
    return coverage.Population(truth, score * 1.5, score, "built")


def test_the_groups_and_the_crops_in_each_are_worked_out_by_hand():
    population = scored_population()
    group_of, take, cuts = coverage.design(population.score, 20, RULE[0], RULE[1])
    # cuts: the smallest score above zero, then the 0.7 and 0.9 quantiles of the scores above zero
    assert cuts == pytest.approx([1.0, 1 + 0.7 * 59, 1 + 0.9 * 59])
    assert np.bincount(group_of).tolist() == [40, 42, 12, 6]
    # Neyman: group 0 has no spread (2 crops, the least), and the weights N x spread are about 508,
    # 43 and 11, so the other three would get 2 each but the first, which takes what is left
    assert take == [2, 14, 2, 2]
    assert sum(take) == 20


def test_coverage_uses_the_functions_errorbudget_plan_uses(monkeypatch):
    population = scored_population()
    stand = plan.StandIn(
        "built",
        [Crop("built", "top", i, 0, 1) for i in range(100)],
        population.score,
        population.score,
    )
    row = plan.evaluate({"built": stand}, (0.7, 0.9), "neyman", {"built": {"top": 20}})
    group_of, take, cuts = coverage.design(population.score, 20, RULE[0], RULE[1])
    assert row["take"]["built"]["top"] == take
    assert row["cuts"]["built"] == cuts
    assert plan.groups(population.score, cuts).tolist() == group_of.tolist()
    # one rule, not two: the same function of `plan` is called by both
    called = []
    real = plan.share_out

    def spy(*args, **more):
        called.append(1)
        return real(*args, **more)

    monkeypatch.setattr(plan, "share_out", spy)
    coverage.design(population.score, 20, RULE[0], RULE[1])
    assert len(called) == 1
    plan.evaluate({"built": stand}, (0.7, 0.9), "neyman", {"built": {"top": 20}})
    assert len(called) == 2


def test_a_population_the_model_marks_nowhere_cannot_be_planned_on():
    population = coverage.Population(np.ones(10), np.zeros(10), np.zeros(10), "built")
    with pytest.raises(ValueError, match="nothing to plan on"):
        coverage.coverage(population, 6, 1, "t", 10, 0, cuts_at=RULE[0], allocation=RULE[1])


# ---- 6: a population of mostly empty crops with a few large values -----------------------------


def sparse_population(seed=8):
    """600 crops, 540 of them empty and 60 with a large crack (exponential, mean 200); the model
    reads two thirds of the crops with a crack and misses the rest, and marks 5 empty crops."""
    rng = np.random.default_rng(seed)
    truth = np.zeros(600)
    truth[rng.choice(600, 60, replace=False)] = rng.exponential(200.0, 60) + 5
    seen = (truth > 0) & (rng.random(600) < 0.67)
    model = np.where(seen, truth * rng.uniform(0.6, 1.1, 600), 0.0)
    model[rng.choice(np.flatnonzero(truth == 0), 5, replace=False)] = 20.0
    return coverage.Population(truth, model, model.copy(), "built")


@pytest.mark.parametrize("method", METHODS)
def test_6_the_command_runs_for_all_three_methods_on_few_skewed_labels_and_the_totals_add_up(
    method,
):
    population = sparse_population()
    found = coverage.coverage(
        population,
        8,
        1,
        method,
        repeats=200,
        seed=4,
        cuts_at=RULE[0],
        allocation=RULE[1],
        draws=200,
    )
    assert [g["drawn"] for g in found["rule"]["groups"]] != []
    assert all(2 <= g["drawn"] <= 4 for g in found["rule"]["groups"])
    assert found["method"] == method and found["repeats"] == 200
    for part in ("corrected", "uncorrected"):
        one = found[part]
        misses = one["repeats"] - one["holds"] - one["no_range"]
        assert misses >= 0  # holds, misses and no range add up to the repeats
        assert sum(one["no_range_reasons"].values()) == one["no_range"]
        assert one["share_no_range"] == pytest.approx(one["no_range"] / 200)
        assert one["share_holding"] == pytest.approx(one["holds"] / 200)
        assert one["width_ratio"]["repeats"] == 200 - one["no_range"]
        for reason in one["no_range_reasons"]:
            assert reason  # each one has a reason in words
    assert found["bootstrap_draws"] == (200 if method == "rescaled-bootstrap" else None)


# ---- reading a population ----------------------------------------------------------------------


def write_plain(tmp_path, rows, name="plain.json"):
    path = tmp_path / name
    path.write_text(json.dumps({"crops": rows}), encoding="utf-8")
    return path


def test_a_plain_table_is_read_as_truth_model_and_score(tmp_path):
    rows = [{"truth": float(i), "model": 0.5 * i, "score": 2.0 * i} for i in range(5)]
    population = coverage.read_population(write_plain(tmp_path, rows))
    assert population.truth.tolist() == [0.0, 1.0, 2.0, 3.0, 4.0]
    assert population.model.tolist() == [0.0, 0.5, 1.0, 1.5, 2.0]
    assert population.score.tolist() == [0.0, 2.0, 4.0, 6.0, 8.0]


def draw_map_file(tmp_path, section="initial", coatings=("top",)):
    rows = [
        {
            "section": section,
            "coating": coatings[i % len(coatings)],
            "row": i,
            "col": 0,
            "size": 256,
            "truth_area_px": 10.0 * i,
            "marked_before_px": 5.0,
            "marked_after_px": 5.0 + 7.0 * i,
            "marked_difference_px": 7.0 * i,
        }
        for i in range(6)
    ]
    results = tmp_path / "results"
    recorded(
        f"draw-map-{section}-0.01-seed1",
        ["errorbudget", "draw-map", section],
        lambda: {"section": section, "crops": rows},
        results=results,
    )
    return results / f"draw-map-{section}-0.01-seed1.json"


def test_a_draw_map_file_gives_the_drawn_area_the_difference_and_the_marked_area_after(tmp_path):
    population = coverage.read_population(draw_map_file(tmp_path))
    assert population.truth.tolist() == [0, 10, 20, 30, 40, 50]  # the drawn area
    assert population.model.tolist() == [0, 7, 14, 21, 28, 35]  # after minus before
    assert population.score.tolist() == [5, 12, 19, 26, 33, 40]  # marked after the drawing
    assert "pixel" in population.units


def test_a_draw_map_file_of_two_coatings_is_refused_until_one_is_named(tmp_path):
    path = draw_map_file(tmp_path, coatings=("top", "bottom"))
    with pytest.raises(ValueError, match="top.*bottom|bottom.*top"):
        coverage.read_population(path)
    population = coverage.read_population(path, coating="bottom")
    assert population.truth.tolist() == [10, 30, 50]


def test_a_missing_column_or_a_value_that_is_not_a_number_is_refused(tmp_path):
    with pytest.raises(ValueError, match="score"):
        coverage.read_population(write_plain(tmp_path, [{"truth": 1.0, "model": 1.0}]))
    bad = [{"truth": 1.0, "model": float("nan"), "score": 1.0}]
    with pytest.raises(ValueError, match="model"):
        coverage.read_population(write_plain(tmp_path, bad, "nan.json"))


def test_the_stored_section_is_not_read(tmp_path):
    with pytest.raises(ValueError, match="stored"):
        coverage.read_population(draw_map_file(tmp_path, section="stored"))


# ---- the command ---------------------------------------------------------------------------


def test_the_command_needs_method_k_cuts_and_allocation_and_writes_a_recorded_results_file(
    tmp_path, monkeypatch, capsys
):
    from errorbudget.cli import main

    monkeypatch.setattr(paths, "RESULTS", tmp_path / "results")
    population = sparse_population()
    rows = [
        {"truth": float(t), "model": float(m), "score": float(s)}
        for t, m, s in zip(population.truth, population.model, population.score, strict=True)
    ]
    table = write_plain(tmp_path, rows)
    arguments = ["coverage", str(table), "--crops", "8", "--repeats", "50", "--seed", "3"]
    needed = {
        "--k": ["1"],
        "--method": ["rescaled-bootstrap"],
        "--cuts": ["0.7", "0.9"],
        "--allocation": ["neyman"],
    }

    def given(*left_out):
        return [x for name, v in needed.items() if name not in left_out for x in (name, *v)]

    for name in needed:  # each is required, and none has a default
        with pytest.raises(SystemExit) as stopped:
            main([*arguments, *given(name)])
        assert stopped.value.code == 2
    assert not (tmp_path / "results").exists()
    assert main([*arguments, *given(), "--draws", "300"]) == 0
    files = list((tmp_path / "results").glob("coverage-*.json"))
    assert len(files) == 1
    written = json.loads(files[0].read_text(encoding="utf-8"))
    assert written["exit_code"] == 0 and written["commit"] and written["start"] and written["end"]
    assert "--method rescaled-bootstrap" in written["command"] and "--k 1" in written["command"]
    assert written["output_sha256"] and written["result"]["method"] == "rescaled-bootstrap"
    assert written["result"]["source"]["file"] == "plain.json"
    shown = capsys.readouterr().out
    assert "corrected" in shown and "uncorrected" in shown and "no range" in shown
    assert "recommend" not in shown.lower()


def test_the_modules_need_no_pytorch():
    code = (
        "import sys, errorbudget.ranges, errorbudget.coverage, errorbudget.cli; "
        "sys.exit('torch' in sys.modules)"
    )
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


def test_the_rule_is_what_the_caller_gives_and_the_result_records_it():
    population = scored_population()
    one = coverage.coverage(population, 20, 1, "t", 20, 1, cuts_at=(0.5,), allocation="equal")
    assert one["rule"]["cuts_at"] == [0.5] and one["rule"]["allocation"] == "equal"
    assert len(one["rule"]["groups"]) == 3  # zero scores, then the marked crops cut at their median
    other = coverage.coverage(
        population, 20, 1, "t", 20, 1, cuts_at=(0.7, 0.9), allocation="neyman"
    )
    assert [g["drawn"] for g in other["rule"]["groups"]] == [2, 14, 2, 2]
    assert [g["drawn"] for g in one["rule"]["groups"]] != [2, 14, 2, 2]
    assert sum(g["drawn"] for g in one["rule"]["groups"]) == 20


def test_a_rule_that_is_not_one_of_the_plans_is_refused():
    score = scored_population().score
    with pytest.raises(ValueError, match="allocation"):
        coverage.design(score, 20, (0.7, 0.9), "random")
    for bad in ((), (0.7, 1.2), (0,)):
        with pytest.raises(ValueError, match="quantiles"):
            coverage.design(score, 20, bad, "neyman")


def test_the_command_lists_the_plans_allocations():
    from errorbudget import cli

    assert tuple(cli.ALLOCATIONS) == plan.ALLOCATIONS
    assert tuple(cli.METHODS) == ranges.METHODS
    assert cli.BOOTSTRAP_DRAWS == ranges.DRAWS


# ---- unbounded ranges ------------------------------------------------------------------------


def test_an_unbounded_range_holds_the_truth_and_is_counted_apart_without_a_nan():
    inf = float("inf")
    found = coverage.count_holds(100.0, [(0.0, inf), (50.0, 150.0), (200.0, 300.0), None])
    assert found["holds"] == 2 and found["no_range"] == 1
    assert found["unbounded"] == 1 and found["share_unbounded"] == pytest.approx(0.25)
    assert found["width_ratio"]["repeats"] == 3
    assert not np.isnan([found["share_holding"], found["monte_carlo_error"]]).any()


def test_widths_with_unbounded_ones_are_numbers_where_the_ranks_fall_on_numbers():
    inf = float("inf")
    five = [(0.0, w) for w in (1.0, 2.0, 3.0, inf, inf)]
    found = coverage.count_holds(100.0, five)  # ratios .01 .02 .03 and two unbounded
    assert found["width_ratio"]["median"] == pytest.approx(0.03)  # rank 3 of 5 is a number
    assert found["width_ratio"]["p90"] == "unbounded"  # rank 4.6 lies between two unbounded
    four = coverage.count_holds(100.0, five[:3] + [(0.0, inf)])
    assert four["width_ratio"]["median"] == pytest.approx(0.025)  # between .02 and .03
    assert four["width_ratio"]["p90"] == "unbounded"  # between .03 and an unbounded width
    eleven = coverage.count_holds(100.0, [(0.0, float(w)) for w in range(1, 11)] + [(0.0, inf)])
    assert eleven["width_ratio"]["p90"] == pytest.approx(0.10)  # rank 10 of 0 to 10: the 10th
    assert eleven["width_ratio"]["median"] == pytest.approx(0.06)


def skewed_empty_population(seed):
    """400 crops, 5% cracked (heavy-tailed), and a model that marks each cracked crop roughly and
    also a quarter of the empty crops, with values as large as the cracks' (so the corrected
    estimate often lies close to zero against its standard error)."""
    rng = np.random.default_rng(seed)
    truth = np.zeros(400)
    cracked = rng.choice(400, 20, replace=False)
    truth[cracked] = rng.lognormal(3.0, 1.2, 20)
    model = np.where(truth > 0, truth * rng.uniform(0.5, 1.2, 400), 0.0)
    empty = np.flatnonzero(truth == 0)
    marked = rng.choice(empty, len(empty) // 4, replace=False)
    model[marked] = rng.lognormal(5.0, 1.5, len(marked))
    return coverage.Population(truth, model, model.copy(), "built")


@pytest.mark.parametrize("method", METHODS)
def test_coverage_runs_for_every_method_on_ten_seeds_of_a_skewed_empty_population(method):
    for seed in range(10):
        population = skewed_empty_population(seed)
        found = coverage.coverage(
            population,
            12,
            1,
            method,
            repeats=150,
            seed=seed,
            cuts_at=(0.7, 0.9),
            allocation="equal",
            draws=200,
        )
        assert [g["drawn"] for g in found["rule"]["groups"]] == [3, 3, 3, 3]
        text = json.dumps(found, allow_nan=False)  # no NaN, no bare Infinity
        for part in ("corrected", "uncorrected"):
            one = found[part]
            assert one["unbounded"] <= one["holds"]  # an unbounded range holds the truth
            assert one["unbounded"] == 0 or method == "log-t"
            assert one["repeats"] == 150
            assert sum(one["no_range_reasons"].values()) == one["no_range"]
            for width in ("median", "p90"):
                assert one["width_ratio"][width] is None or (
                    one["width_ratio"][width] == "unbounded"
                    or np.isfinite(one["width_ratio"][width])
                )
        assert "unbounded" in coverage.summary(found)
        assert json.loads(text)["method"] == method


def test_log_t_gives_unbounded_ranges_on_that_population_and_the_count_reports_them():
    found = [
        coverage.coverage(
            skewed_empty_population(s),
            12,
            1,
            "log-t",
            repeats=400,
            seed=s,
            cuts_at=(0.7, 0.9),
            allocation="equal",
        )
        for s in range(10)
    ]
    assert sum(f["corrected"]["unbounded"] + f["uncorrected"]["unbounded"] for f in found) > 0
