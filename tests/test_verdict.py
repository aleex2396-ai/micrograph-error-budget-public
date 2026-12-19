"""Known answers for the verdict on two sections: real difference, no difference that matters, or
cannot tell.

Everything here is built: ranges and totals written by hand, and numbers drawn with fixed seeds.
Nothing reads a results file, a label folder or a map of the project, and the figures are invented.
"""

import builtins
import inspect
import math

import numpy as np
import pytest
from scipy import stats

from errorbudget import verdict as v

TOL = 1.2


# --- 1 and 2: the six cases, and a range that touches the tolerance -------------------------------


def test_the_six_cases_of_the_issue():
    one = v.verdict(1.3, 2.0, TOL)
    assert (one.answer, one.higher) == (v.REAL, "B")
    two = v.verdict(0.5, 0.77, TOL)
    assert (two.answer, two.higher) == (v.REAL, "A")
    three = v.verdict(0.95, 1.08, TOL)
    assert three.answer == v.NO_MATTER and three.detail == v.INSIDE_HOLDS_ONE
    four = v.verdict(1.05, 1.15, TOL)
    assert four.answer == v.NO_MATTER and four.detail == v.INSIDE_REAL_SMALL
    five = v.verdict(0.8, 1.6, TOL)
    assert five.answer == v.CANNOT_TELL and five.detail == v.CANNOT_TELL_IF_ANY
    six = v.verdict(1.1, 1.6, TOL)
    assert six.answer == v.CANNOT_TELL and six.detail == v.CANNOT_TELL_IF_LARGE
    for one_verdict in (one, two, three, four, five, six):
        assert one_verdict.tolerance == TOL


def test_the_sentences_say_what_cannot_be_told_and_that_a_small_difference_is_real():
    said = {name: v.verdict(*args, TOL).sentence.lower() for name, args in CASES.items()}
    assert "real but small" in said["small"]
    assert "leaves out 1" in said["small"]
    assert "whether there is a difference" in said["holds_one"]
    assert "whether it is larger than the tolerance" in said["straddles"]
    assert "whether there is a difference" not in said["straddles"]
    assert "whether it is larger than the tolerance" not in said["holds_one"]
    assert "b is higher" in said["above"] and "a is higher" in said["below"]
    assert all(str(TOL) in s for s in said.values())  # the tolerance is named in every sentence


CASES = {
    "above": (1.3, 2.0),
    "below": (0.5, 0.77),
    "inside": (0.95, 1.08),
    "small": (1.05, 1.15),
    "holds_one": (0.8, 1.6),
    "straddles": (1.1, 1.6),
}


def test_the_answers_are_three_fixed_strings_used_everywhere():
    assert v.ANSWERS == ("real difference", "no difference that matters", "cannot tell")
    answers = {v.verdict(*args, TOL).answer for args in CASES.values()}
    answers.add(v.verdict(None, None, TOL).answer)
    assert answers == set(v.ANSWERS)


def test_a_range_on_the_tolerance_counts_as_inside():
    # tolerance 2 and 1/2 are exact in binary, so these ranges touch the edge exactly
    # the upper end on the tolerance: no difference that matters
    assert v.verdict(1.25, 2.0, 2.0).answer == v.NO_MATTER
    # the lower end on 1/tolerance: no difference that matters
    assert v.verdict(0.5, 0.7, 2.0).answer == v.NO_MATTER
    assert v.verdict(0.5, 2.0, 2.0).answer == v.NO_MATTER
    # the lower end on the tolerance is not strictly above it: not a real difference
    assert v.verdict(2.0, 3.0, 2.0).answer == v.CANNOT_TELL
    assert v.verdict(2.0, 3.0, 2.0).detail == v.CANNOT_TELL_IF_LARGE
    # the upper end on 1/tolerance is not strictly below it
    assert v.verdict(0.3, 0.5, 2.0).answer == v.CANNOT_TELL
    # and just beyond the edge is a real difference
    assert v.verdict(2.0 * (1 + 1e-9), 3.0, 2.0).answer == v.REAL
    assert v.verdict(0.3, 0.5 * (1 - 1e-9), 2.0).answer == v.REAL
    # an edge reached by division, not written out: 1 / 1.2 on 1.2
    assert v.verdict(1 / 1.2, 1.2, 1.2).answer == v.NO_MATTER
    assert v.verdict(1.2, 1.5, 1.2).answer == v.CANNOT_TELL
    assert v.verdict(0.6, 1 / 1.2, 1.2).answer == v.CANNOT_TELL


# --- 3: where the verdict flips, and the table across tolerances ----------------------------------


def test_the_flips_of_the_issue():
    assert v.flips(1.3, 2.0) == (1.3, 2.0)
    assert v.flips(0.8, 1.6) == (None, 1.6)
    first, second = v.flips(0.5, 0.77)
    assert first == pytest.approx(1 / 0.77) and second == pytest.approx(2.0)


def test_flips_when_the_range_is_odd():
    assert v.flips(None, None) == (None, None)
    assert v.flips(1.0, 1.0) == (None, 1.0)  # a point on 1: no difference at any tolerance
    assert v.flips(0.0, 1.5)[1] == math.inf  # a range down to zero never lies inside a band
    assert v.flips(1.5, math.inf) == (1.5, math.inf)
    with pytest.raises(ValueError):
        v.flips(2.0, 1.0)
    with pytest.raises(ValueError):
        v.flips(-0.5, 1.0)


def expected_at(tolerance, first, second):
    if tolerance >= second:
        return v.NO_MATTER
    if first is not None and tolerance < first:
        return v.REAL
    return v.CANNOT_TELL


@pytest.mark.parametrize("lower, upper", [(1.3, 2.0), (0.8, 1.6), (0.5, 0.77), (1.05, 1.15)])
def test_across_agrees_with_the_verdict_just_below_at_and_above_each_flip(lower, upper):
    first, second = v.flips(lower, upper)
    flips = [f for f in (first, second) if f is not None]
    tolerances = []
    for f in flips:
        tolerances += [f * (1 - 1e-6), f, f * (1 + 1e-6)]
    tolerances = [t for t in tolerances if t > 1]
    rows = v.across(lower, upper, tolerances)
    assert [r.tolerance for r in rows] == tolerances
    for tol, row in zip(tolerances, rows, strict=True):
        assert row == v.verdict(lower, upper, tol)
        assert row.answer == expected_at(tol, first, second), (lower, upper, tol)


def test_what_happens_at_a_flip_is_fixed_and_the_same_for_every_range():
    # at the first flip the verdict is not yet "real difference"; at the second it is already
    # "no difference that matters"
    assert v.verdict(1.3, 2.0, 1.3).answer == v.CANNOT_TELL
    assert v.verdict(1.3, 2.0, 1.3 * (1 - 1e-9)).answer == v.REAL
    assert v.verdict(1.3, 2.0, 2.0).answer == v.NO_MATTER
    assert v.verdict(1.3, 2.0, 2.0 * (1 - 1e-9)).answer == v.CANNOT_TELL
    first, second = v.flips(0.5, 0.77)
    assert v.verdict(0.5, 0.77, first).answer == v.CANNOT_TELL
    assert v.verdict(0.5, 0.77, second).answer == v.NO_MATTER


def test_the_flips_computed_by_division_agree_for_random_ranges():
    rng = np.random.default_rng(11)
    for _ in range(400):
        low = math.exp(rng.uniform(-2, 2))
        high = low * math.exp(rng.uniform(0.0, 1.5))
        first, second = v.flips(low, high)
        for f in (first, second):
            if f is None or f < 1.0001:
                continue
            assert v.verdict(low, high, f).answer == expected_at(f, first, second), (low, high, f)
            below, above = (
                v.verdict(low, high, f * (1 - 1e-7)),
                v.verdict(low, high, f * (1 + 1e-7)),
            )
            assert below.answer == expected_at(f * (1 - 1e-7), first, second)
            assert above.answer == expected_at(f * (1 + 1e-7), first, second)


def test_a_range_that_holds_one_never_says_real_difference():
    for tolerance in (1.01, 1.2, 2.0, 50.0):
        assert v.verdict(0.99, 1.01, tolerance).answer != v.REAL
        assert v.verdict(0.2, 6.0, tolerance).answer != v.REAL


# --- 4: swapping the sections ---------------------------------------------------------------------


def test_swapping_the_sections_never_changes_the_verdict_on_500_random_ranges():
    rng = np.random.default_rng(4)
    seen = set()
    for _ in range(500):
        low = math.exp(rng.uniform(-1.5, 1.2))
        high = low * math.exp(rng.uniform(0.0, 1.5))
        tolerance = 1 + math.exp(rng.uniform(-4, 0.5))
        one = v.verdict(low, high, tolerance)
        swapped = v.verdict(1 / high, 1 / low, tolerance)
        assert one.answer == swapped.answer, (low, high, tolerance)
        if one.answer != v.REAL:  # a real difference is above for one order and below for the other
            assert one.detail == swapped.detail
        if one.answer == v.REAL:
            assert {one.higher, swapped.higher} == {"A", "B"}
        else:
            assert one.higher is None and swapped.higher is None
        seen.add(one.answer)
    assert seen == set(v.ANSWERS)  # the draw reached every answer


def test_swapping_the_two_totals_gives_the_reciprocal_range_and_the_same_verdict():
    rng = np.random.default_rng(5)
    for _ in range(500):
        a = (rng.uniform(20, 200), 0, rng.uniform(3, 40))
        b = (rng.uniform(20, 200), 0, rng.uniform(3, 40))
        a = (a[0], a[0] * rng.uniform(0.01, 0.2), a[2])
        b = (b[0], b[0] * rng.uniform(0.01, 0.2), b[2])
        tolerance = 1 + math.exp(rng.uniform(-4, 0.5))
        r, s = v.ratio_range(a, b), v.ratio_range(b, a)
        assert s.lower == pytest.approx(1 / r.upper, rel=1e-12)
        assert s.upper == pytest.approx(1 / r.lower, rel=1e-12)
        assert s.ratio == pytest.approx(1 / r.ratio, rel=1e-12)
        assert s.log_ratio == pytest.approx(-r.log_ratio, abs=1e-12)
        assert s.log_standard_error == pytest.approx(r.log_standard_error, rel=1e-12)
        assert s.degrees_of_freedom == pytest.approx(r.degrees_of_freedom, rel=1e-12)
        one, two = v.verdict(r.lower, r.upper, tolerance), v.verdict(s.lower, s.upper, tolerance)
        assert one.answer == two.answer


# --- 5: the range of the ratio --------------------------------------------------------------------


def test_ratio_range_equals_a_hand_calculation():
    # A: 80, relative error 8/80 = 0.1, 12 degrees of freedom; B: 120, 24/120 = 0.2, 20 d.f.
    # variance of the log of the ratio: 0.1^2 + 0.2^2 = 0.05
    # (the sum of the two errors, 0.3, would be wrong)
    got = v.ratio_range((80.0, 8.0, 12.0), (120.0, 24.0, 20.0))
    assert got.ratio == pytest.approx(1.5)
    assert got.log_ratio == pytest.approx(math.log(1.5))
    assert got.log_standard_error == pytest.approx(math.sqrt(0.05), rel=1e-12)
    assert got.log_standard_error != pytest.approx(0.3)
    df = 0.05**2 / (0.1**4 / 12 + 0.2**4 / 20)  # Satterthwaite over the two
    assert got.degrees_of_freedom == pytest.approx(df, rel=1e-12)
    assert df == pytest.approx(28.3019, abs=1e-3)  # written out, so the line above is not circular
    t = float(stats.t.ppf(0.975, df))
    assert t == pytest.approx(2.0489, abs=2e-3)
    assert got.t_multiplier == pytest.approx(t, rel=1e-12)
    assert got.lower == pytest.approx(1.5 * math.exp(-t * math.sqrt(0.05)), rel=1e-12)
    assert got.upper == pytest.approx(1.5 * math.exp(t * math.sqrt(0.05)), rel=1e-12)
    assert got.lower == pytest.approx(0.9483, abs=2e-3) and got.upper == pytest.approx(
        2.37, abs=1e-2
    )
    assert got.level == 0.95 and got.reason is None
    # another level
    wide = v.ratio_range((80.0, 8.0, 12.0), (120.0, 24.0, 20.0), level=0.99)
    assert wide.lower < got.lower and wide.upper > got.upper
    assert wide.t_multiplier == pytest.approx(float(stats.t.ppf(0.995, df)), rel=1e-12)


def test_ratio_range_takes_the_fields_correct_combine_returns():
    a = {"estimate": 80.0, "standard_error": 8.0, "degrees_of_freedom": 12.0, "lower": 1, "k": 0}
    b = {"estimate": 120.0, "standard_error": 24.0, "degrees_of_freedom": 20.0, "method": "t"}
    assert v.ratio_range(a, b) == v.ratio_range((80.0, 8.0, 12.0), (120.0, 24.0, 20.0))


def coverage(rel_a, rel_b, n_a, n_b, seed, draws=4000, mean_a=100.0, mean_b=150.0):
    """The share of `draws` repeats whose range holds the true ratio. A total is the mean of
    n normal values, its standard error and degrees of freedom estimated from them (n - 1)."""
    rng = np.random.default_rng(seed)

    def one_total(mean, rel, n):
        sd = rel * mean * math.sqrt(n)
        x = rng.normal(mean, sd, size=(draws, n))
        return x.mean(axis=1), x.std(axis=1, ddof=1) / math.sqrt(n), n - 1.0

    est_a, se_a, df_a = one_total(mean_a, rel_a, n_a)
    est_b, se_b, df_b = one_total(mean_b, rel_b, n_b)
    held = 0
    for i in range(draws):
        got = v.ratio_range((est_a[i], se_a[i], df_a), (est_b[i], se_b[i], df_b))
        held += got.lower is not None and got.lower <= mean_b / mean_a <= got.upper
    return held / draws


@pytest.mark.parametrize(
    "rel_a, rel_b, n_a, n_b",
    [(0.10, 0.10, 25, 25), (0.05, 0.10, 10, 40), (0.02, 0.08, 15, 30), (0.10, 0.03, 8, 20)],
)
def test_the_range_holds_the_true_ratio_in_93_to_97_percent_of_4000_draws(rel_a, rel_b, n_a, n_b):
    share = coverage(rel_a, rel_b, n_a, n_b, seed=20)
    assert 0.93 <= share <= 0.97, share


def test_the_coverage_count_can_fail():
    # a range made too narrow (a level of 60%) does not hold the truth in 93%
    rng = np.random.default_rng(1)
    x = rng.normal(100.0, 50.0, size=(500, 25))
    y = rng.normal(150.0, 75.0, size=(500, 25))
    held = 0
    for i in range(500):
        a = (x[i].mean(), x[i].std(ddof=1) / 5, 24.0)
        b = (y[i].mean(), y[i].std(ddof=1) / 5, 24.0)
        got = v.ratio_range(a, b, level=0.6)
        held += got.lower <= 1.5 <= got.upper
    assert held / 500 < 0.8


def test_with_infinite_degrees_of_freedom_the_range_is_normal():
    got = v.ratio_range((100.0, 5.0, math.inf), (100.0, 5.0, math.inf))
    assert got.degrees_of_freedom == math.inf
    assert got.upper == pytest.approx(math.exp(1.959964 * math.sqrt(2) * 0.05), rel=1e-5)


# --- 6: no range ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "a, b, said",
    [
        ((0.0, 1.0, 10.0), (50.0, 5.0, 10.0), "total a"),
        ((-3.0, 1.0, 10.0), (50.0, 5.0, 10.0), "total a"),
        ((50.0, 5.0, 10.0), (0.0, 1.0, 10.0), "total b"),
        ((50.0, 5.0, 10.0), (-1e-9, 1.0, 10.0), "total b"),
        ((None, 1.0, 10.0), (50.0, 5.0, 10.0), "total a"),
        ((50.0, None, 10.0), (50.0, 5.0, 10.0), "total a"),
        ((50.0, 5.0, None), (50.0, 5.0, 10.0), "total a"),
        ((50.0, 5.0, 10.0), (50.0, None, 10.0), "total b"),
        ((50.0, 5.0, 10.0), (50.0, 5.0, None), "total b"),
        ((50.0, -5.0, 10.0), (50.0, 5.0, 10.0), "total a"),
        ((50.0, 5.0, 0.0), (50.0, 5.0, 10.0), "total a"),
        ((math.nan, 5.0, 10.0), (50.0, 5.0, 10.0), "total a"),
        ((50.0, math.inf, 10.0), (50.0, 5.0, 10.0), "total a"),
    ],
)
def test_a_total_that_cannot_be_divided_by_gives_no_range_and_the_reason(a, b, said):
    got = v.ratio_range(a, b)
    assert got.lower is None and got.upper is None and got.log_standard_error is None
    assert got.reason and said in got.reason.lower()
    assert v.verdict(got.lower, got.upper, TOL).answer == v.CANNOT_TELL
    assert v.verdict(got.lower, got.upper, TOL).detail == v.NO_RANGE


def test_two_standard_errors_of_zero_give_no_range():
    got = v.ratio_range((50.0, 0.0, 10.0), (60.0, 0.0, 10.0))
    assert got.lower is None and got.reason


def test_the_reasons_for_no_range_are_said_in_the_sentence_of_the_verdict():
    none = v.verdict(None, None, TOL)
    assert none.answer == v.CANNOT_TELL and none.higher is None
    assert "no range" in none.sentence.lower()
    assert v.verdict(1.2, None, TOL).answer == v.CANNOT_TELL
    assert v.verdict(None, 1.2, TOL).answer == v.CANNOT_TELL
    assert v.verdict(math.nan, 1.2, TOL).answer == v.CANNOT_TELL
    assert [r.answer for r in v.across(None, None, [1.1, 2.0])] == [v.CANNOT_TELL] * 2


def test_a_range_that_is_not_a_range_is_refused():
    with pytest.raises(ValueError):
        v.verdict(2.0, 1.0, TOL)
    with pytest.raises(ValueError):
        v.verdict(-0.1, 1.0, TOL)
    with pytest.raises(ValueError):
        v.ratio_range((10.0, 1.0, 5.0), (10.0, 1.0, 5.0), level=1.0)
    with pytest.raises(ValueError):
        v.ratio_range((10.0, 1.0, 5.0), (10.0, 1.0, 5.0), level=0.0)


# --- 7: the cost table ----------------------------------------------------------------------------


def test_cost_table_equals_a_hand_calculation():
    # Student's t with 1 degree of freedom is the Cauchy: cdf(x) = 1/2 + atan(x)/pi.
    # An estimate of 0 with a standard error of 1 and a tolerance of e (log = 1):
    # chance beyond = P(|T| > 1) = 1 - 2 atan(1)/pi = 1/2
    got = v.cost_table(0.0, 1.0, 1.0, math.e, 100.0, 40.0, 7.0)
    assert got.chance_beyond == pytest.approx(0.5, abs=1e-12)
    assert got.cost_accept == pytest.approx(50.0)  # 1/2 x 100
    assert got.cost_reject == pytest.approx(20.0)  # (1 - 1/2) x 40
    assert got.smaller == pytest.approx(20.0)
    assert got.worth_considering is True  # 7 is below 20
    assert "7" in got.line and "20" in got.line and "worth considering" in got.line
    # an estimate of 1, the same error: P(1 + T > 1) + P(1 + T < -1) = 1/2 + (1/2 - atan(2)/pi)
    off = v.cost_table(1.0, 1.0, 1.0, math.e, 100.0, 40.0, 25.0)
    chance = 1 - math.atan(2) / math.pi
    assert off.chance_beyond == pytest.approx(chance, abs=1e-12)
    assert off.cost_accept == pytest.approx(chance * 100.0)
    assert off.cost_reject == pytest.approx((1 - chance) * 40.0)
    assert off.smaller == pytest.approx((1 - chance) * 40.0)
    assert off.smaller == min(off.cost_accept, off.cost_reject)
    assert off.worth_considering is False  # 25 is above 14.1
    # more imaging at exactly the smaller cost is not "below" it
    assert v.cost_table(0.0, 1.0, 1.0, math.e, 100.0, 40.0, 20.0).worth_considering is False


def test_cost_table_with_a_normal_curve_matches_the_normal():
    got = v.cost_table(math.log(1.5), 0.1, math.inf, 1.2, 10.0, 10.0, 1.0)
    z = (math.log(1.2) - math.log(1.5)) / 0.1
    chance = float(stats.norm.sf(z) + stats.norm.cdf(-(math.log(1.2) + math.log(1.5)) / 0.1))
    assert got.chance_beyond == pytest.approx(chance, rel=1e-9)
    assert got.chance_beyond == pytest.approx(0.98715, abs=1e-4)  # written out


def test_a_range_far_beyond_the_tolerance_makes_accepting_cost_nearly_the_whole_wrong_accept():
    got = v.cost_table(math.log(3.0), 0.05, 20.0, 1.2, 1000.0, 10.0, 5.0)
    assert got.chance_beyond > 0.999999
    assert got.cost_accept == pytest.approx(1000.0, rel=1e-5)
    assert got.cost_reject < 1e-3
    assert got.smaller == got.cost_reject
    # far inside the tolerance: rejecting costs nearly the whole wrong reject
    inside = v.cost_table(0.0, 0.01, 20.0, 1.2, 1000.0, 10.0, 5.0)
    assert inside.chance_beyond < 1e-6
    assert inside.cost_reject == pytest.approx(10.0, rel=1e-5)


def test_cost_table_with_no_spread_is_all_or_nothing():
    beyond = v.cost_table(math.log(2.0), 0.0, 5.0, 1.2, 100.0, 40.0, 1.0)
    assert beyond.chance_beyond == 1.0 and beyond.cost_accept == 100.0 and beyond.cost_reject == 0.0
    within = v.cost_table(0.0, 0.0, 5.0, 1.2, 100.0, 40.0, 1.0)
    assert within.chance_beyond == 0.0 and within.cost_accept == 0.0 and within.cost_reject == 40.0
    on_edge = v.cost_table(math.log(1.2), 0.0, 5.0, 1.2, 100.0, 40.0, 1.0)
    assert on_edge.chance_beyond == 0.0  # touching is not beyond


def test_the_chance_beyond_is_the_same_for_a_ratio_and_its_reciprocal():
    one = v.cost_table(0.3, 0.2, 7.0, 1.25, 1.0, 1.0, 0.1)
    two = v.cost_table(-0.3, 0.2, 7.0, 1.25, 1.0, 1.0, 0.1)
    assert one.chance_beyond == pytest.approx(two.chance_beyond, rel=1e-12)


def test_the_costs_and_the_tolerance_are_never_given_defaults():
    for function in (v.cost_table, v.verdict, v.across):
        for name, parameter in inspect.signature(function).parameters.items():
            assert parameter.default is inspect.Parameter.empty, (function.__name__, name)
    assert inspect.signature(v.flips).parameters.keys() == {"lower", "upper"}
    assert [
        n
        for n, p in inspect.signature(v.ratio_range).parameters.items()
        if p.default is not p.empty
    ] == ["level"]
    args = (0.2, 0.1, 10.0, 1.2)
    with pytest.raises(TypeError):
        v.cost_table(*args)
    with pytest.raises(TypeError):
        v.cost_table(*args, 1.0, 1.0)  # a cost missing
    with pytest.raises(TypeError):
        v.cost_table(*args, 1.0, cost_more_imaging=1.0)
    with pytest.raises(TypeError):
        v.verdict(0.9, 1.1)
    with pytest.raises(TypeError):
        v.cost_table(*args, cost_wrong_accept=1.0, cost_wrong_reject=1.0)


@pytest.mark.parametrize(
    "bad", [-1.0, math.nan, math.inf, None], ids=["negative", "nan", "infinite", "missing"]
)
def test_a_cost_that_is_not_a_cost_is_refused(bad):
    good = (0.2, 0.1, 10.0, 1.2)
    for position in range(3):
        costs = [1.0, 1.0, 1.0]
        costs[position] = bad
        with pytest.raises((ValueError, TypeError)):
            v.cost_table(*good, *costs)


def test_cost_table_refuses_a_bad_standard_error_or_degrees_of_freedom():
    with pytest.raises(ValueError):
        v.cost_table(0.2, -0.1, 10.0, 1.2, 1.0, 1.0, 1.0)
    with pytest.raises(ValueError):
        v.cost_table(0.2, 0.1, 0.0, 1.2, 1.0, 1.0, 1.0)
    with pytest.raises(ValueError):
        v.cost_table(math.nan, 0.1, 10.0, 1.2, 1.0, 1.0, 1.0)


# --- 8: the tolerance -----------------------------------------------------------------------------


@pytest.mark.parametrize("bad", [1.0, 0.99, 0.0, -1.2, math.nan, math.inf])
def test_a_tolerance_of_one_or_below_is_refused(bad):
    with pytest.raises(ValueError, match="tolerance"):
        v.verdict(0.9, 1.1, bad)
    with pytest.raises(ValueError, match="tolerance"):
        v.verdict(None, None, bad)
    with pytest.raises(ValueError, match="tolerance"):
        v.across(0.9, 1.1, [1.2, bad])
    with pytest.raises(ValueError, match="tolerance"):
        v.cost_table(0.2, 0.1, 10.0, bad, 1.0, 1.0, 1.0)


def test_a_tolerance_just_above_one_is_accepted():
    assert v.verdict(0.9, 1.1, 1.0000001).answer == v.CANNOT_TELL


# --- the functions are pure -----------------------------------------------------------------------


def test_the_functions_read_no_file_and_give_the_same_answer_twice(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a file was opened")

    first = (
        v.ratio_range((80.0, 8.0, 12.0), (120.0, 24.0, 20.0)),
        v.verdict(1.3, 2.0, TOL),
        v.flips(0.8, 1.6),
        v.across(0.8, 1.6, [1.1, 1.6, 2.0]),
        v.cost_table(0.2, 0.1, 10.0, 1.2, 5.0, 3.0, 0.5),
    )
    monkeypatch.setattr(builtins, "open", refuse)
    second = (
        v.ratio_range((80.0, 8.0, 12.0), (120.0, 24.0, 20.0)),
        v.verdict(1.3, 2.0, TOL),
        v.flips(0.8, 1.6),
        v.across(0.8, 1.6, [1.1, 1.6, 2.0]),
        v.cost_table(0.2, 0.1, 10.0, 1.2, 5.0, 3.0, 0.5),
    )
    assert first == second
