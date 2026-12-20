"""Choosing crops guided against at random, the score of Prediction 3 and verdicts between sections.

Everything here is built: populations of numbers with a known truth for every crop, results written
in the form the commands write them, and the built section of `built_published.py`. Nothing reads
a real image, label, map or trained model, and nothing is scored.
"""

import math
from collections import Counter

import numpy as np
import pytest

from errorbudget import choose, correct, coverage, ranges
from errorbudget import crops as crops_module
from errorbudget.crops import Pick

INF = math.inf


# ---- built populations ---------------------------------------------------------------------------


def following_population(seed=3, n=400):
    """400 crops: 30% hold a crack of a heavy-tailed size, the score is the label with a little
    noise where there is a crack and exactly zero where there is none, the model is rough."""
    rng = np.random.default_rng(seed)
    cracked = rng.random(n) < 0.30
    label = np.where(cracked, rng.lognormal(6.0, 1.0, n), 0.0)
    score = np.where(cracked, label * rng.uniform(0.8, 1.2, n) / 1e4 + 1e-6, 0.0)
    model = label * rng.uniform(0.5, 1.2, n)
    return coverage.Population(label, model, score, "built")


def unrelated_population(seed=4, n=400):
    """The same labels, but the score is noise that has nothing to do with them."""
    base = following_population(seed, n)
    rng = np.random.default_rng([seed, 1])
    score = np.where(rng.random(n) < 0.5, 0.0, rng.random(n))
    return coverage.Population(base.truth, base.model, score, "built")


def rare_population(seed=5, n=400, cracked=4, follows=True):
    """Only `cracked` crops hold a crack, so a random draw of 10 mostly holds none."""
    rng = np.random.default_rng(seed)
    at = rng.choice(n, cracked, replace=False)
    label = np.zeros(n)
    label[at] = rng.lognormal(6.0, 0.5, cracked)
    score = label / 1e4 if follows else rng.random(n)
    return coverage.Population(label, label * 0.8, score, "built")


def flat_population(n=60, seed=6):
    """60 crops with values of a modest spread, for the hand-worked random range."""
    rng = np.random.default_rng(seed)
    label = rng.uniform(50, 150, n)
    return coverage.Population(label, label * 0.9, rng.random(n), "built")


class Recorder:
    """Stands in for `coverage.draw`: keeps what each call drew."""

    def __init__(self, real):
        self.real = real
        self.calls = []

    def __call__(self, group_of, take, seed):
        found = self.real(group_of, take, seed)
        self.calls.append((list(seed), found))
        return found


# ---- 3. guided is `coverage`'s repeat ------------------------------------------------------------


def test_3_guided_equals_coverage_simulate_repeat_for_repeat():
    population = following_population()
    rule = {"cuts_at": choose.CUTS_AT, "allocation": choose.ALLOCATION}
    assert rule == {"cuts_at": (0.7, 0.9), "allocation": "neyman"}
    group_of, take, cuts = choose.guided_design(population.score, 20)
    same = coverage.design(population.score, 20, (0.7, 0.9), "neyman")
    assert group_of.tolist() == same[0].tolist() and take == same[1] and cuts == same[2]
    found = choose.repeats_of(population, group_of, take, 0.0, "log-t", 12, 1, "guided")
    for i, got in enumerate(found):  # repeat i is drawn with the seed [1, i], as coverage does
        again, _ = coverage.one_repeat(population, group_of, take, 0.0, "log-t", [1, i])
        for key in ("estimate", "lower", "upper", "standard_error", "degrees_of_freedom"):
            assert got[key] == again[key], (i, key)
    # and the counts equal `coverage.simulate`'s, on the same table
    counted = choose.count_way(float(population.truth.sum()), found)
    simulated = coverage.simulate(population, group_of, take, 0.0, "log-t", 12, 1)["corrected"]
    for key in ("holds", "share_holding", "no_range", "unbounded"):
        assert counted[key] == simulated[key], key


def test_3_the_two_ways_use_different_streams(monkeypatch):
    assert choose.repeat_seed("guided", 1, 7) == [1, 7]
    assert choose.repeat_seed("random", 1, 7) != [1, 7]
    population = following_population()
    group_of, take, _ = choose.guided_design(population.score, 20)
    none = np.zeros(len(population.truth), dtype=int)
    guided = Recorder(crops_module.draw)
    monkeypatch.setattr(coverage, "draw", guided)
    choose.repeats_of(population, group_of, take, 0.0, "log-t", 3, 1, "guided")
    at_random = Recorder(crops_module.draw)
    monkeypatch.setattr(coverage, "draw", at_random)
    choose.repeats_of(population, none, [20], 0.0, "log-t", 3, 1, "random")
    assert [c[0] for c in guided.calls] == [[1, 0], [1, 1], [1, 2]]
    assert not {tuple(c[0]) for c in guided.calls} & {tuple(c[0]) for c in at_random.calls}


def test_3_a_run_with_the_same_seed_gives_the_same_repeats():
    population = following_population()
    group_of, take, _ = choose.guided_design(population.score, 20)
    a = choose.repeats_of(population, group_of, take, 0.0, "log-t", 5, 1, "guided")
    b = choose.repeats_of(population, group_of, take, 0.0, "log-t", 5, 1, "guided")
    c = choose.repeats_of(population, group_of, take, 0.0, "log-t", 5, 2, "guided")
    assert [r["estimate"] for r in a] == [r["estimate"] for r in b]
    assert [r["estimate"] for r in a] != [r["estimate"] for r in c]


# ---- 4. random is one group with equal odds -----------------------------------------------------


def test_4_random_is_one_group_holding_every_crop_and_the_same_number_of_crops():
    group_of, take = choose.random_design(400, 20)
    assert group_of.tolist() == [0] * 400 and take == [20]
    with pytest.raises(ValueError, match="more than"):
        choose.random_design(15, 20)
    with pytest.raises(ValueError, match="at least"):
        choose.random_design(15, 0)


def test_4_every_crop_is_drawn_equally_often_over_4000_repeats(monkeypatch):
    population = following_population(n=60)
    group_of, take = choose.random_design(60, 10)
    recorder = Recorder(crops_module.draw)
    monkeypatch.setattr(coverage, "draw", recorder)
    choose.repeats_of(population, group_of, take, 0.0, "log-t", 4000, 1, "random")
    assert len(recorder.calls) == 4000
    drawn = Counter(p.index for _, found in recorder.calls for p in found)
    expected = 4000 * 10 / 60  # 666.7 a crop; the count of a crop has sd sqrt(4000 p (1 - p)) = 24
    assert set(drawn) == set(range(60))
    assert max(abs(n - expected) for n in drawn.values()) < 4.5 * math.sqrt(4000 * (1 / 6) * 5 / 6)
    for _, found in recorder.calls[:50]:
        assert all(isinstance(p, Pick) and p.odds == pytest.approx(10 / 60) for p in found)
        assert len({p.index for p in found}) == 10  # without replacement


def test_4_the_random_estimate_is_unbiased_over_4000_repeats():
    population = following_population(n=120)
    group_of, take = choose.random_design(120, 30)
    found = choose.repeats_of(population, group_of, take, 0.0, "log-t", 4000, 1, "random")
    mean = float(np.mean([r["estimate"] for r in found]))
    assert mean == pytest.approx(population.truth.sum(), rel=0.01)


def test_4_the_random_range_is_the_hand_worked_one_for_one_fixed_draw(monkeypatch):
    from scipy import stats

    population = flat_population()
    group_of, take = choose.random_design(60, 12)
    recorder = Recorder(crops_module.draw)
    monkeypatch.setattr(coverage, "draw", recorder)
    (got,) = choose.repeats_of(population, group_of, take, 0.0, "log-t", 1, 1, "random")
    taken = [p.index for p in recorder.calls[0][1]]
    d = population.truth[taken]  # k = 0: the labels themselves
    n, big = 12, 60
    estimate = big * d.mean()
    variance = big**2 * (1 - n / big) * d.var(ddof=1) / n
    t = stats.t.ppf(0.975, n - 1)  # one group: its own n - 1 degrees of freedom
    low = estimate * math.exp(-t * math.sqrt(variance) / estimate)
    high = estimate * math.exp(t * math.sqrt(variance) / estimate)
    assert got["estimate"] == pytest.approx(estimate)
    assert got["degrees_of_freedom"] == pytest.approx(n - 1)
    assert got["lower"] == pytest.approx(low) and got["upper"] == pytest.approx(high)


# ---- 5. which is narrower -----------------------------------------------------------------------


def way(population, crops, repeats=300, seed=1):
    return choose.compare(population, crops, 0.0, "log-t", repeats, seed)


def test_5_where_the_score_follows_the_label_the_guided_choice_is_narrower():
    found = way(following_population(), 20)
    assert found["guided"]["median_width"] < found["random"]["median_width"]
    assert found["narrower"] is True
    assert found["guided"]["median_width"] < 0.5 * found["random"]["median_width"]


def test_5_where_the_score_is_noise_it_is_not_reliably_narrower():
    found = way(unrelated_population(), 20)
    g, r = found["guided"]["median_width"], found["random"]["median_width"]
    assert g > 0.8 * r  # nothing like the gain above; it may be a little narrower or wider


def test_5_labels_so_rare_that_most_random_draws_hold_none_make_the_random_median_infinite():
    population = rare_population()
    found = way(population, 10, repeats=200)
    assert found["random"]["share_no_range"] > 0.5
    assert found["random"]["median_width"] == "unbounded"
    # the score follows the label: the guided median is finite, so it is narrower
    assert found["guided"]["median_width"] != "unbounded"
    assert found["narrower"] is True
    # the score is noise: the guided median is infinite as well, and infinite is not narrower
    noisy = way(rare_population(follows=False), 10, repeats=200)
    assert noisy["random"]["median_width"] == "unbounded"
    assert noisy["guided"]["median_width"] == "unbounded"
    assert noisy["narrower"] is False


def test_5_a_repeat_with_no_range_or_an_unbounded_range_is_infinitely_wide():
    assert choose.width_of({"lower": None, "upper": None, "unbounded_above": False}) == INF
    assert choose.width_of({"lower": 0.0, "upper": None, "unbounded_above": True}) == INF
    assert choose.width_of({"lower": 2.0, "upper": 7.0, "unbounded_above": False}) == 5.0


def test_5_the_median_counts_every_repeat_and_is_infinite_when_the_middle_is():
    assert choose.median_of([3.0, 1.0, 2.0]) == 2.0
    assert choose.median_of([1.0, 2.0, 3.0, INF]) == 2.5
    assert choose.median_of([1.0, 2.0, INF, INF]) == INF  # the middle pair holds an infinite width
    assert choose.median_of([1.0, INF, INF]) == INF
    assert choose.median_of([INF, INF]) == INF


def test_5_the_count_reports_no_range_and_unbounded_apart_and_how_often_the_total_is_held():
    found = [
        {"lower": 90.0, "upper": 110.0, "unbounded_above": False},
        {"lower": 120.0, "upper": 130.0, "unbounded_above": False},
        {"lower": 0.0, "upper": None, "unbounded_above": True},
        {"lower": None, "upper": None, "unbounded_above": False},
    ]
    counted = choose.count_way(100.0, found)
    assert counted["holds"] == 2 and counted["share_holding"] == 0.5  # the unbounded one holds it
    assert counted["share_no_range"] == 0.25 and counted["share_unbounded"] == 0.25
    assert counted["median_width"] == "unbounded"  # widths 20, 10, inf, inf: the middle is infinite
    assert counted["median_width_over_total"] == "unbounded"
    done = choose.count_way(100.0, found[:2])
    assert done["median_width"] == 15.0 and done["median_width_over_total"] == pytest.approx(0.15)
    nothing = choose.count_way(0.0, found[:1])
    assert nothing["median_width_over_total"] is None  # no ratio to a total of zero


# ---- 6. narrower ---------------------------------------------------------------------------------


def test_6_narrower_is_true_only_when_the_guided_median_is_strictly_smaller():
    assert choose.narrower(1.0, 2.0) is True
    assert choose.narrower(2.0, 2.0) is False
    assert choose.narrower(3.0, 2.0) is False
    assert choose.narrower(1.0, INF) is True
    assert choose.narrower(INF, 1.0) is False
    assert choose.narrower(INF, INF) is False
    assert choose.narrower("unbounded", "unbounded") is False
    assert choose.narrower(5.0, "unbounded") is True
    assert choose.narrower("unbounded", 5.0) is False


def test_the_estimate_and_the_range_code_are_those_of_correct_combine():
    population = flat_population()
    group_of, take = choose.random_design(60, 12)
    (got,) = choose.repeats_of(population, group_of, take, 0.0, "log-t", 1, 1, "random")
    assert got["method"] == "log-t" and got["k"] == 0.0 and got["level"] == correct.LEVEL
    assert ranges.METHODS[1] == "log-t"


# ---- 7. the score of Prediction 3 ----------------------------------------------------------------

SECTIONS = ("initial", "cycled", "stored")
OWN = {"initial": 10, "cycled": 11, "stored": 10}


def one_class(guided, random, holds=(0.95, 0.95)):
    return {
        "guided": {"median_width": guided, "share_holding": holds[0]},
        "random": {"median_width": random, "share_holding": holds[1]},
    }


def result_of(section, runs, k=0.0, method="log-t", repeats=2000, seed=1):
    """A result of `label-draws` as far as the score reads it: `runs` is {crops: {class: cell}}."""
    return {
        "section": section,
        "k": k,
        "method": method,
        "repeats": repeats,
        "seed": seed,
        "guided_rule": {"cuts_at": [0.7, 0.9], "allocation": "neyman"},
        "runs": {str(n): {"crops": n, "classes": classes} for n, classes in runs.items()},
    }


def decoyed(section, own, opposite):
    """The scored cell `own` of the open class at the section's own crops, with everything that must
    not be read set to `opposite`: the other classes, another number of crops."""
    return [
        result_of(
            section,
            {
                OWN[section]: {
                    "open": own,
                    "any": opposite,
                    "in_grain": opposite,
                    "hairline": opposite,
                },
                20: {"open": opposite, "any": opposite},
                40: {"open": opposite},
            },
        ),
        result_of(section, {OWN[section]: {"open": opposite}}, k=1.0),
        result_of(section, {OWN[section]: {"open": opposite}}, method="t"),
        result_of(section, {OWN[section]: {"open": opposite}}, method="rescaled-bootstrap"),
    ]


def scenario(narrow):
    """`narrow` names the sections whose scored cell is narrower for the guided choice; every
    decoy says the opposite of the scored cell."""
    results = []
    for s in SECTIONS:
        win, lose = one_class(100.0, 300.0), one_class(400.0, 300.0)
        results += decoyed(s, win if s in narrow else lose, lose if s in narrow else win)
    return results


def test_7_two_of_three_sections_narrower_is_met():
    found = choose.prediction_3(scenario({"initial", "cycled"}))
    assert found["met"] is True
    assert found["sections_narrower"] == ["initial", "cycled"]
    assert found["needed"] == 2 and set(found["per_section"]) == set(SECTIONS)
    assert [found["per_section"][s]["crops"] for s in SECTIONS] == [10, 11, 10]
    assert found["per_section"]["stored"]["narrower"] is False
    assert found["per_section"]["initial"]["guided_median_width"] == 100.0
    assert found["per_section"]["initial"]["random_median_width"] == 300.0
    assert "met" in found["sentence"] and "initial" in found["sentence"]
    assert choose.WORDS in found["sentence"]


def test_7_all_three_is_met_and_one_of_three_is_not():
    assert choose.prediction_3(scenario(set(SECTIONS)))["met"] is True
    one = choose.prediction_3(scenario({"cycled"}))
    assert one["met"] is False and one["sections_narrower"] == ["cycled"]
    assert "not met" in one["sentence"]
    assert choose.prediction_3(scenario(set()))["met"] is False


def test_7_a_narrower_range_that_holds_the_total_less_often_is_said_so_in_the_same_sentence():
    results = scenario({"initial", "cycled"})
    results[0]["runs"]["10"]["classes"]["open"] = one_class(100.0, 300.0, holds=(0.90, 0.96))
    found = choose.prediction_3(results)
    said = found["per_section"]["initial"]["sentence"]
    assert "narrower" in said and "less often" in said and "90.0%" in said and "96.0%" in said
    assert "less often" not in found["per_section"]["cycled"]["sentence"]  # 95.0% against 95.0%
    assert found["per_section"]["initial"]["guided_share_holding"] == 0.90


def test_7_an_infinite_median_is_not_narrower_and_is_said_unbounded():
    results = scenario({"initial", "cycled"})
    results[0]["runs"]["10"]["classes"]["open"] = one_class("unbounded", "unbounded")
    found = choose.prediction_3(results)
    assert found["per_section"]["initial"]["narrower"] is False and found["met"] is False
    assert "unbounded" in found["per_section"]["initial"]["sentence"]


def test_7_a_missing_or_wrong_run_is_named_and_nothing_is_scored():
    results = scenario({"initial", "cycled"})
    without_stored = [r for r in results if r["section"] != "stored"]
    with pytest.raises(ValueError, match="stored"):
        choose.prediction_3(without_stored)
    problems = choose.scoring_problems(without_stored)
    assert len(problems) == 1 and "stored" in problems[0]
    short = scenario({"initial", "cycled"})
    short[0]["repeats"] = 50
    assert any("2,000 repeats" in p for p in choose.scoring_problems(short))
    other_seed = scenario({"initial", "cycled"})
    other_seed[0]["seed"] = 2
    assert any("seed 1" in p for p in choose.scoring_problems(other_seed))
    other_rule = scenario({"initial", "cycled"})
    other_rule[0]["guided_rule"]["allocation"] = "equal"
    assert any("cut" in p or "allocation" in p for p in choose.scoring_problems(other_rule))
    no_crops = scenario({"initial", "cycled"})
    del no_crops[0]["runs"]["10"]
    assert any("10 crops" in p for p in choose.scoring_problems(no_crops))
    twice = scenario({"initial", "cycled"}) + scenario({"initial", "cycled"})[:1]
    assert any("more than one" in p for p in choose.scoring_problems(twice))


def test_7_a_result_with_no_open_class_is_named_and_not_a_key_error():
    results = scenario({"initial", "cycled"})
    (scored,) = [
        r for r in results if (r["section"], r["k"], r["method"]) == ("cycled", 0.0, "log-t")
    ]
    del scored["runs"][str(OWN["cycled"])]["classes"]["open"]
    problems = choose.scoring_problems(results)
    assert len(problems) == 1 and "cycled" in problems[0] and "no open class" in problems[0]
    with pytest.raises(ValueError, match="no open class"):
        choose.prediction_3(results)
    assert choose.scoring_problems(scenario({"initial", "cycled"})) == []


def test_7_only_the_open_class_at_the_sections_own_numbers_of_crops_with_k0_and_log_t_enter():
    assert choose.SCORED_CROPS == OWN
    assert (choose.SCORED_CLASS, choose.SCORED_K, choose.SCORED_METHOD) == ("open", 0.0, "log-t")
    assert (choose.SCORED_REPEATS, choose.SCORED_SEED, choose.SECTIONS_NEEDED) == (2000, 1, 2)
    # the decoys of `scenario` say the opposite; had any entered, the outcome would change
    narrow = {"initial", "cycled"}
    for s in SECTIONS:
        assert (s in narrow) == choose.prediction_3(scenario(narrow))["per_section"][s]["narrower"]


# ---- 8. verdicts between sections ----------------------------------------------------------------

from errorbudget import verdict  # noqa: E402


def totals(estimate, se, df):
    return {"estimate": estimate, "standard_error": se, "degrees_of_freedom": df}


def test_8_the_first_repeat_is_the_ratio_per_unit_of_area_with_its_range():
    a, b = totals(100.0, 10.0, 9.0), totals(250.0, 40.0, 7.0)
    found = choose.pair_verdicts(a, b, None, None, 1000, 2000)
    first = found["first_repeat"]
    by_hand = verdict.ratio_range((100 / 1000, 10 / 1000, 9.0), (250 / 2000, 40 / 2000, 7.0))
    assert first["ratio"] == pytest.approx(1.25)  # (250 / 2000) / (100 / 1000)
    assert first["ratio"] == by_hand.ratio
    assert (first["lower"], first["upper"]) == (by_hand.lower, by_hand.upper)
    for tolerance, built in zip(
        choose.TOLERANCES,
        verdict.across(by_hand.lower, by_hand.upper, choose.TOLERANCES),
        strict=True,
    ):
        got = first["answers"][format(tolerance, "g")]
        assert (got["answer"], got["higher"], got["detail"]) == (
            built.answer,
            built.higher,
            built.detail,
        )
    flips = verdict.flips(by_hand.lower, by_hand.upper)
    assert (first["flips"]["first"], first["flips"]["second"]) == flips


def test_8_the_tolerances_are_ten_twenty_thirty_and_fifty_percent():
    assert choose.TOLERANCES == (1.1, 1.2, 1.3, 1.5)


def repeats_of_totals(rng, n, mean, se, df, area_scale=1.0):
    return {
        "estimate": [float(mean * rng.uniform(0.7, 1.3)) for _ in range(n)],
        "standard_error": [float(se * rng.uniform(0.8, 1.2)) for _ in range(n)],
        "degrees_of_freedom": [float(df)] * n,
    }


def test_8_swapping_the_two_sections_swaps_above_and_below_and_nothing_else():
    rng = np.random.default_rng(8)
    ra = repeats_of_totals(rng, 60, 100.0, 12.0, 9)
    rb = repeats_of_totals(rng, 60, 180.0, 30.0, 7)
    ab = choose.pair_verdicts(
        {k: v[0] for k, v in ra.items()}, {k: v[0] for k, v in rb.items()}, ra, rb, 1000, 2000
    )
    ba = choose.pair_verdicts(
        {k: v[0] for k, v in rb.items()}, {k: v[0] for k, v in ra.items()}, rb, ra, 2000, 1000
    )
    assert ab["first_repeat"]["ratio"] == pytest.approx(1 / ba["first_repeat"]["ratio"])
    for tol, one in ab["first_repeat"]["answers"].items():
        other = ba["first_repeat"]["answers"][tol]
        assert one["answer"] == other["answer"]
        swapped = {"A": "B", "B": "A", None: None}
        assert swapped[one["higher"]] == other["higher"]
        assert {verdict.ABOVE: verdict.BELOW, verdict.BELOW: verdict.ABOVE}.get(
            one["detail"], one["detail"]
        ) == other["detail"]
    for tol, shares in ab["over_repeats"]["shares"].items():
        other = ba["over_repeats"]["shares"][tol]
        for answer in verdict.ANSWERS:
            assert shares[answer] == other[answer]
        assert shares["real_higher_A"] == other["real_higher_B"]
        assert shares["real_higher_B"] == other["real_higher_A"]
    one, two = ab["first_repeat"]["flips"], ba["first_repeat"]["flips"]
    assert one["second"] == pytest.approx(two["second"])  # the band is the same either way up


def test_8_the_shares_of_the_three_answers_add_up_to_one_and_cannot_tell_is_a_result():
    rng = np.random.default_rng(9)
    ra = repeats_of_totals(rng, 80, 100.0, 40.0, 4)  # wide: many repeats cannot tell
    rb = repeats_of_totals(rng, 80, 120.0, 50.0, 4)
    ra["estimate"][3] = None  # a repeat with no estimate gives no range: cannot tell
    ra["standard_error"][5] = None
    found = choose.pair_verdicts(totals(100, 40, 4), totals(120, 50, 4), ra, rb, 1000, 1000)
    assert found["over_repeats"]["repeats"] == 80
    for shares in found["over_repeats"]["shares"].values():
        assert sum(shares[a] for a in verdict.ANSWERS) == pytest.approx(1.0)
        assert shares[verdict.CANNOT_TELL] > 0.2
        assert shares["real_higher_A"] + shares["real_higher_B"] == pytest.approx(
            shares[verdict.REAL]
        )
    assert found["over_repeats"]["no_range"] >= 2


def test_8_repeat_i_of_one_section_goes_with_repeat_i_of_the_other():
    ra = {
        "estimate": [100.0, 400.0],
        "standard_error": [5.0, 5.0],
        "degrees_of_freedom": [20.0] * 2,
    }
    rb = {  # two different repeats, so that pairing repeat 0 with repeat 1 would give other shares
        "estimate": [100.0, 200.0],
        "standard_error": [5.0, 5.0],
        "degrees_of_freedom": [20.0] * 2,
    }
    found = choose.pair_verdicts(totals(100, 5, 20), totals(100, 5, 20), ra, rb, 1000, 1000)
    shares = found["over_repeats"]["shares"]["1.2"]
    # paired as they are: ratios 100/100 = 1 and 400/200 = 2 (the second is real, A higher); paired
    # the other way round (100/200 = 0.5 and 400/100 = 4) both are real, one for each section
    assert shares[verdict.NO_MATTER] == 0.5 and shares["real_higher_A"] == 0.5
    assert shares[verdict.REAL] == 0.5 and shares["real_higher_B"] == 0


def test_8_the_cost_table_is_made_for_the_first_repeat_from_the_costs_given():
    costs = {"wrong_accept": 5.0, "wrong_reject": 2.0, "more_imaging": 0.5}
    found = choose.pair_verdicts(
        totals(100.0, 10.0, 9.0), totals(250.0, 40.0, 7.0), None, None, 1000, 2000, costs=costs
    )
    by_hand = verdict.ratio_range((0.1, 0.01, 9.0), (0.125, 0.02, 7.0))
    table = verdict.cost_table(
        by_hand.log_ratio,
        by_hand.log_standard_error,
        by_hand.degrees_of_freedom,
        1.2,
        5.0,
        2.0,
        0.5,
    )
    got = found["first_repeat"]["cost_table"]["1.2"]
    assert got["chance_beyond"] == table.chance_beyond and got["line"] == table.line
    assert found["costs"]["assumption"].startswith("example costs")
    assert found["costs"]["wrong_accept"] == 5.0
    none = choose.pair_verdicts(
        totals(100, 10, 9), totals(-5.0, 1, 7), None, None, 1000, 2000, costs=costs
    )
    assert none["first_repeat"]["cost_table"] is None  # no range, so no table


def test_8_a_cost_that_is_not_a_number_from_zero_up_is_refused_and_none_has_a_default():
    import inspect

    with pytest.raises(ValueError, match="cost_wrong_accept"):
        choose.pair_verdicts(
            totals(100, 10, 9),
            totals(250, 40, 7),
            None,
            None,
            1000,
            2000,
            costs={"wrong_accept": -1.0, "wrong_reject": 1.0, "more_imaging": 1.0},
        )
    assert inspect.signature(choose.between).parameters["costs"].default is inspect.Parameter.empty


# ---- 9. the layout of a built section, counts only ---------------------------------------------

from pathlib import Path  # noqa: E402

import built_published as world  # noqa: E402

from errorbudget import cli, cracks, paths, published, tables  # noqa: E402


def files_under(folder):
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())


def test_9_the_layout_holds_counts_and_a_yes_or_no_and_no_value(tmp_path, monkeypatch):
    world.build(tmp_path, monkeypatch)
    found = choose.layout("initial", counts=(6, 10, 20))
    assert set(found) == {"section", "crops_in_set", "groups", "takes", "values_ok"}
    assert found["crops_in_set"] == 18 and found["values_ok"] is True
    assert sum(found["groups"]) == 18
    assert found["takes"][20] is None  # 20 crops from a set of 18 cannot be taken
    for n in (6, 10):
        assert sum(found["takes"][n]) == n and len(found["takes"][n]) == len(found["groups"])
    # the section's own number of crops, then 20, 40 and 80
    assert choose.layout("initial")["takes"].keys() == {10, 20, 40, 80}
    assert choose.layout("cycled")["takes"].keys() == {11, 20, 40, 80}


def test_9_a_value_that_is_not_a_number_at_or_above_zero_is_said_in_the_layout(
    tmp_path, monkeypatch
):
    built = world.build(tmp_path, monkeypatch)
    built.shares[world.HAND]["open"] = float("nan")
    world.write_map(built.results, built.shares)
    found = choose.layout("initial", counts=(6,))
    assert found["values_ok"] is False and found["groups"] is None and found["takes"] == {}
    assert "NO" in "\n".join(choose.layout_lines(found))


def numbers_in(text):
    import re

    return {int(n) for n in re.findall(r"\d+", text)}


def test_9_layout_only_prints_counts_and_writes_and_changes_nothing(tmp_path, monkeypatch, capsys):
    world.build(tmp_path, monkeypatch)
    before = files_under(tmp_path)
    assert cli.main(["label-draws", "initial", "--layout-only"]) == 0
    shown = capsys.readouterr().out
    assert files_under(tmp_path) == before  # nothing written anywhere under the temporary folder
    found = choose.layout("initial")
    allowed = {found["crops_in_set"], *found["groups"], *found["takes"], 3, 0}
    allowed |= {t for take in found["takes"].values() if take for t in take}
    assert numbers_in(shown) <= allowed, shown  # every number printed is a count
    assert "." not in shown and "%" not in shown  # no decimal number and no percentage
    # no label value, area or total of the built section appears: not the hand worked crop's
    # label counts, the total over the set, the pixels of a crop or a model value
    total = int(published.population("initial", "any").truth.sum())
    pixels = {total, world.SIZE**2, *world.HAND_LABELS.values(), 100, 200, 556, 656}
    pixels |= {int(v * world.SIZE**2) for v in world.HAND_SHARES.values()}
    assert not numbers_in(shown) & pixels
    for word in ("area", "total", "range", "share", "median", "width", "sum"):
        assert word not in shown.lower()
    assert "crops in the set" in shown and "yes" in shown


def test_9_layout_only_needs_no_k_method_repeats_or_seed_and_gives_each_group_its_crops(
    tmp_path, monkeypatch, capsys
):
    world.build(tmp_path, monkeypatch)
    assert cli.main(["label-draws", "stored", "--layout-only", "--crops", "8"]) == 0
    shown = capsys.readouterr().out
    assert "stored: 18 crops in the set" in shown and "at 8 crops, each group takes" in shown
    assert "at 20 crops" not in shown


def test_9_a_run_without_its_k_method_repeats_and_seed_is_refused(tmp_path, monkeypatch, capsys):
    world.build(tmp_path, monkeypatch)
    with pytest.raises(SystemExit) as stopped:
        cli.main(["label-draws", "initial", "--crops", "8"])
    assert stopped.value.code == 2
    assert "--k, --method, --repeats, --seed" in capsys.readouterr().err
    assert not (tmp_path / "results" / "label-draws-initial-n8-k0-log-t.json").exists()


# ---- the commands, on the built section ---------------------------------------------------------


def refuse_constants(name):
    raise AssertionError(f"a results file holds {name}: JSON has no such number")


def read_file(path):
    import json

    return json.loads(path.read_text(encoding="utf-8"), parse_constant=refuse_constants)


VERDICTS = "section-verdicts-k0-log-t-initial-cycled-stored.json"


def scored_files(built):
    return [
        str(built.results / f"label-draws-{s}-n{n}-k0-log-t.json")
        for s, n in choose.SCORED_CROPS.items()
    ]


def draw_all(tmp_path, monkeypatch, k="0", method="log-t", repeats="30"):
    """`label-draws` on the three built sections, each at its own number of crops."""
    built = world.build(tmp_path, monkeypatch)
    for section, crops in choose.SCORED_CROPS.items():
        args = ["label-draws", section, "--crops", str(crops), "--k", k, "--method", method]
        assert cli.main([*args, "--repeats", repeats, "--seed", "1"]) == 0
    return built


def test_the_label_draws_command_writes_one_recorded_file_that_names_what_it_is(
    tmp_path, monkeypatch, capsys
):
    built = world.build(tmp_path, monkeypatch)
    args = ["label-draws", "initial", "--crops", "10", "--k", "0", "--method", "log-t"]
    assert cli.main([*args, "--repeats", "20", "--seed", "1"]) == 0
    shown = capsys.readouterr().out
    file = built.results / "label-draws-initial-n10-k0-log-t.json"
    record = read_file(file)
    assert record["exit_code"] == 0 and record["output_sha256"] and record["commit"]
    assert record["command"].startswith("errorbudget label-draws initial --crops 10 --k 0.0")
    found = record["result"]
    assert (found["section"], found["k"], found["method"]) == ("initial", 0.0, "log-t")
    assert (found["repeats"], found["seed"]) == (20, 1)
    assert found["words"] == choose.WORDS and choose.WORDS in shown
    assert found["population"]["crops_in_set"] == 18
    assert found["population"]["area_px"] == 18 * world.SIZE**2
    assert list(found["runs"]) == ["10"] and found["runs"]["10"]["scored"] is True
    classes = found["runs"]["10"]["classes"]
    assert list(classes) == ["in_grain", "hairline", "open", "any"]
    one = classes["open"]
    assert set(one) >= {"published_total", "model_total", "guided", "random", "narrower"}
    for way in ("guided", "random"):
        assert one[way]["repeats"] == 20 and one[way]["first_repeat"]["estimate"] is not None
        for key in ("median_width", "share_no_range", "share_unbounded", "share_holding"):
            assert key in one[way]
    assert len(one["guided"]["per_repeat"]["estimate"]) == 20
    assert "per_repeat" not in one["random"]
    assert classes["any"]["published_total"] == 656.0  # the hand worked crop's 556, and 100
    assert sum(g["drawn"] for g in found["runs"]["10"]["groups"]) == 10


def test_a_second_run_with_other_numbers_never_overwrites_the_first(tmp_path, monkeypatch):
    built = world.build(tmp_path, monkeypatch)
    base = ["label-draws", "initial", "--k", "0", "--method", "log-t", "--repeats", "10"]
    assert cli.main([*base, "--crops", "10", "--seed", "1"]) == 0
    assert cli.main([*base, "--crops", "8", "--seed", "1"]) == 0
    assert cli.main(["label-draws", "initial", "--crops", "10", "--k", "1", "--method", "log-t",
                     "--repeats", "10", "--seed", "1"]) == 0  # fmt: skip
    assert cli.main([*base[:2], "--crops", "10", "--k", "0", "--method", "t", "--repeats", "10",
                     "--seed", "1"]) == 0  # fmt: skip
    names = sorted(p.name for p in built.results.glob("label-draws-*.json"))
    assert names == [
        "label-draws-initial-n10-k0-log-t.json",
        "label-draws-initial-n10-k0-t.json",
        "label-draws-initial-n10-k1-log-t.json",
        "label-draws-initial-n8-k0-log-t.json",
    ]


def test_the_default_numbers_of_crops_are_the_sections_own_and_20_40_80():
    assert choose.crops_to_draw("initial") == (10, 20, 40, 80)
    assert choose.crops_to_draw("cycled") == (11, 20, 40, 80)
    assert choose.crops_to_draw("stored", 5) == (5,)
    assert choose.name_of("cycled", (11, 20, 40, 80), 1.0, "log-t") == (
        "label-draws-cycled-n11_20_40_80-k1-log-t"
    )
    with pytest.raises(ValueError, match="at least 1"):
        choose.crops_to_draw("initial", 0)


def test_a_set_that_cannot_hold_the_crops_asked_is_refused_with_a_sentence(tmp_path, monkeypatch):
    built = world.build(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="more than"):
        choose.run_section("initial", 0.0, "log-t", 5, 1, crops=20, results=built.results)


def test_the_section_verdicts_command_reads_the_files_and_scores_nothing_it_cannot(
    tmp_path, monkeypatch, capsys
):
    built = draw_all(tmp_path, monkeypatch)
    capsys.readouterr()
    files = scored_files(built)
    costs = ["--cost-wrong-accept", "5", "--cost-wrong-reject", "2", "--cost-more-imaging", "0.5"]
    assert cli.main(["section-verdicts", *files, *costs]) == 0
    shown = capsys.readouterr().out
    assert "Prediction 3 is not scored from these files" in shown  # 30 repeats, not 2,000
    assert "2,000 repeats" in shown
    found = read_file(built.results / VERDICTS)["result"]
    assert found["prediction_3"]["scored"] is False
    assert found["sections"] == ["initial", "cycled", "stored"]
    assert len(found["verdicts"]) == 3 * 4  # three pairs, four classes, the one level that exists
    assert {v["level"] for v in found["verdicts"]} == {"scored"}
    assert found["costs"]["assumption"].startswith("example costs")
    for v in found["verdicts"]:
        assert v["over_repeats"]["repeats"] == 30
        for shares in v["over_repeats"]["shares"].values():
            assert sum(shares[a] for a in verdict.ANSWERS) == pytest.approx(1.0)
        assert v["first_repeat"]["cost_table"] is None or set(v["first_repeat"]["cost_table"]) == {
            "1.1", "1.2", "1.3", "1.5"
        }  # fmt: skip
    assert [f["file"] for f in found["files"]] == [Path(f).name for f in files]


def test_section_verdicts_needs_its_costs_and_two_sections_that_were_made_alike(
    tmp_path, monkeypatch, capsys
):
    built = draw_all(tmp_path, monkeypatch)
    one = str(built.results / "label-draws-initial-n10-k0-log-t.json")
    two = str(built.results / "label-draws-cycled-n11-k0-log-t.json")
    with pytest.raises(SystemExit) as stopped:
        cli.main(["section-verdicts", one, two])
    assert stopped.value.code == 2 and "--cost-wrong-accept" in capsys.readouterr().err
    costs = ["--cost-wrong-accept", "5", "--cost-wrong-reject", "2", "--cost-more-imaging", "0.5"]
    assert cli.main(["section-verdicts", one, *costs]) == 1  # one section is not a pair
    assert "two or three different sections" in capsys.readouterr().err
    assert cli.main(["label-draws", "stored", "--crops", "10", "--k", "1", "--method", "log-t",
                     "--repeats", "30", "--seed", "1"]) == 0  # fmt: skip
    other = str(built.results / "label-draws-stored-n10-k1-log-t.json")
    with pytest.raises(ValueError, match="differ in 'k'"):
        choose.between([choose.read_result(one), choose.read_result(other)], {
            "wrong_accept": 1.0, "wrong_reject": 1.0, "more_imaging": 1.0})  # fmt: skip


def test_label_tables_writes_every_table_with_the_words_after_the_corrected_numbers(
    tmp_path, monkeypatch, capsys
):
    built = draw_all(tmp_path, monkeypatch)
    files = scored_files(built)
    costs = ["--cost-wrong-accept", "5", "--cost-wrong-reject", "2", "--cost-more-imaging", "0.5"]
    assert cli.main(["section-verdicts", *files, *costs]) == 0
    capsys.readouterr()
    source = built.results / VERDICTS
    before = files_under(built.results)
    out = tmp_path / "tables.md"
    assert cli.main(["label-tables", str(source), "--out", str(out)]) == 0
    assert files_under(built.results) == before  # nothing written into the results folder
    text = out.read_text(encoding="utf-8")
    for name in tables.TABLE_NAMES:
        assert f"<!-- table: {name} -->" in text
    assert text.count(choose.WORDS) >= 4  # every table that holds a corrected number ends with them
    assert "Assumptions, not measurements" in text
    assert "Not scored" in text  # Prediction 3 cannot be scored from these files
    # and a file inside the results folder is refused
    assert cli.main(["label-tables", str(source), "--out", str(built.results / "t.md")]) == 1
    assert "inside the results folder" in capsys.readouterr().err
    shown = cli.main(["label-tables", str(source)])
    assert shown == 0 and "<!-- table:" in capsys.readouterr().out


def test_a_file_that_is_not_a_finished_run_is_refused(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text('{"exit_code": 1, "result": null}', encoding="utf-8")
    with pytest.raises(ValueError, match="not the record of a finished run"):
        choose.read_result(bad)
    odd = tmp_path / "odd.json"
    odd.write_text('{"exit_code": 0, "result": {"x": 1}}', encoding="utf-8")
    with pytest.raises(ValueError, match="not a result of label-draws"):
        choose.read_result(odd)


# ---- 10. nothing here reads a real label, map or model ----------------------------------------


def test_10_the_built_section_cannot_reach_a_real_label_map_or_model(tmp_path, monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a real image, label or model was asked for")

    world.build(tmp_path, monkeypatch)
    monkeypatch.setattr(cracks, "root", refuse)
    monkeypatch.setattr(published.cracks, "root", refuse)
    assert tmp_path / "results" == paths.RESULTS
    result = choose.run_section("initial", 0.0, "log-t", 6, 1, crops=8)
    assert result["population"]["crops_in_set"] == 18


def test_10_the_new_modules_need_no_pytorch():
    import subprocess
    import sys

    code = (
        "import sys, errorbudget.published, errorbudget.choose, errorbudget.tables, "
        "errorbudget.cli; sys.exit('torch' in sys.modules)"
    )
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


# ---- the page as merged: the first draw, the area of the set, the four numbers of crops ----------


def test_the_one_draw_reported_is_the_first_of_the_repeats_of_the_seed():
    population = following_population()
    found = choose.compare(population, 20, 0.0, "log-t", 6, 1, keep=True)
    group_of, take, _ = choose.guided_design(population.score, 20)
    first, _ = coverage.one_repeat(population, group_of, take, 0.0, "log-t", [1, 0])
    assert found["guided"]["first_repeat"]["estimate"] == first["estimate"]
    assert found["guided"]["first_repeat"]["lower"] == first["lower"]
    assert found["guided"]["first_repeat"]["upper"] == first["upper"]
    assert found["guided"]["per_repeat"]["estimate"][0] == first["estimate"]
    other, _ = coverage.one_repeat(population, group_of, take, 0.0, "log-t", [1, 1])
    assert other["estimate"] != first["estimate"]  # the second repeat is not the one reported


def fake_cell(estimate, se, df, repeats=5):
    one = {"estimate": estimate, "standard_error": se, "degrees_of_freedom": df}
    many = {key: [value * (1 + 0.05 * i) for i in range(repeats)] for key, value in one.items()}
    return {
        "published_total": estimate,
        "model_total": estimate,
        "guided": {
            "first_repeat": {
                **one,
                "lower": None,
                "upper": None,
                "unbounded_above": False,
                "range_status": "ok",
            },  # fmt: skip
            "per_repeat": many,
            "share_holding": 0.9,
            "median_width": 1.0,
            "median_width_over_total": 0.1,
            "share_no_range": 0.0,
            "share_unbounded": 0.0,
        },
    }


def fake_file(section, area, estimate, counts):
    runs = {
        str(n): {"crops": n, "classes": {"open": fake_cell(estimate, estimate / 10, 9.0)}}
        for n in counts
    }
    return {
        "section": section, "k": 0.0, "method": "log-t", "repeats": 5, "seed": 1,
        "guided_rule": {"cuts_at": [0.7, 0.9], "allocation": "neyman"},
        "population": {"area_px": area}, "runs": runs,
    }  # fmt: skip


COSTS = {"wrong_accept": 5.0, "wrong_reject": 2.0, "more_imaging": 0.5}


def test_each_total_is_divided_by_the_area_of_its_sections_whole_set_of_crops():
    files = [fake_file("initial", 1000, 100.0, (10,)), fake_file("cycled", 4000, 100.0, (11,))]
    found = choose.between(files, COSTS)
    (one,) = found["verdicts"]
    by_hand = verdict.ratio_range((100 / 1000, 10 / 1000, 9.0), (100 / 4000, 10 / 4000, 9.0))
    assert one["first_repeat"]["ratio"] == pytest.approx(0.25) == pytest.approx(by_hand.ratio)
    assert one["first_repeat"]["lower"] == by_hand.lower  # the same totals, a quarter of the area


def test_the_verdicts_are_made_at_each_sections_own_number_of_crops_and_at_20_40_and_80():
    counts = {"initial": (10, 20, 40, 80), "cycled": (11, 20, 40, 80), "stored": (10, 20, 40, 80)}
    files = [fake_file(s, 1000, 100.0, n) for s, n in counts.items()]
    found = choose.between(files, COSTS)
    levels = {
        (v["sections"][0], v["sections"][1], v["level"]): v["crops"] for v in found["verdicts"]
    }
    assert len(levels) == 3 * 4  # three pairs, four numbers of crops
    assert levels[("initial", "cycled", "scored")] == [10, 11]
    assert levels[("initial", "stored", "scored")] == [10, 10]
    assert levels[("cycled", "stored", "scored")] == [11, 10]
    assert levels[("initial", "cycled", "40")] == [40, 40]
    for v in found["verdicts"]:
        assert v["over_repeats"]["repeats"] == 5  # every repeat of the run, not the first alone
        assert set(v["over_repeats"]["shares"]) == {"1.1", "1.2", "1.3", "1.5"}
        for shares in v["over_repeats"]["shares"].values():
            assert sum(shares[a] for a in verdict.ANSWERS) == pytest.approx(1.0)
        assert (v["first_repeat"]["cost_table"] is not None) == (v["level"] == "scored")
