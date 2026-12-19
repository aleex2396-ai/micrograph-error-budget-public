"""Known answers for the three ways of giving a range around a corrected crack total.

Everything here is built: small groups of numbers worked by hand, and populations of numbers drawn
with fixed seeds. Nothing reads a results file, a label folder or a map of the project.
"""

import numpy as np
import pytest
from scipy import stats

from errorbudget import correct, ranges
from errorbudget.crops import draw

METHODS = ("t", "log-t", "rescaled-bootstrap")
MESSAGE = "no spread among the labelled crops: the width is not known to be zero"


def combine(groups, model_total=0.0, k=0, method="t", seed=0, **more):
    return correct.combine(groups, model_total, k, method=method, seed=seed, **more)


def two_groups():
    """Two groups of a frame of 30: 2 labelled of 10 (1, 3) and 3 labelled of 20 (2, 4, 9)."""
    a = correct.Group("top/0", 10, 2, np.array([1.0, 3.0]), np.zeros(2))
    b = correct.Group("top/1", 20, 3, np.array([2.0, 4.0, 9.0]), np.zeros(3))
    return [a, b]


# the worked case: the group terms are 10^2 x (1 - 2/10) x 2/2 = 80 and 20^2 x (1 - 3/20) x 13/3
TERM_A, TERM_B = 80.0, 20**2 * (1 - 3 / 20) * 13 / 3
VARIANCE = TERM_A + TERM_B
DF = VARIANCE**2 / (TERM_A**2 / 1 + TERM_B**2 / 2)


def skewed_population(seed=3):
    """600 crops in three groups, most of them near nothing and a few large (a gamma of shape
    0.4), so a range from a few labels is lopsided."""
    rng = np.random.default_rng(seed)
    group_of = np.repeat([0, 1, 2], [300, 200, 100])
    label = rng.gamma(0.4, np.repeat([10.0, 30.0, 80.0], [300, 200, 100]) / 0.4)
    return group_of, label


def drawn(seed, take, group_of, label):
    picks = draw(group_of, take, seed)
    found = []
    for g, n in enumerate(take):
        index = [p.index for p in picks if p.group == g]
        found.append(
            correct.Group(f"top/{g}", int((group_of == g).sum()), n, label[index], np.zeros(n))
        )
    return found


# ---- the estimate does not depend on the method --------------------------------------------------


def test_the_estimate_the_variance_and_the_groups_are_the_same_under_every_method():
    group_of, label = skewed_population()
    for seed in range(20):
        there = drawn(seed, [3, 4, 2], group_of, label)
        found = {m: combine(there, 50.0, 0.5, m) for m in METHODS}
        for field in ("estimate", "variance", "standard_error", "model_total", "groups", "k"):
            assert found["log-t"][field] == found["t"][field]
            assert found["rescaled-bootstrap"][field] == found["t"][field]


def test_a_method_has_to_be_named_and_an_unknown_one_is_refused():
    with pytest.raises(TypeError):
        correct.combine(two_groups(), 0.0, 0)  # no default method
    with pytest.raises(ValueError, match="rescaled-bootstrap"):
        combine(two_groups(), method="percentile")  # it names the ones there are
    assert ranges.METHODS == METHODS
    for method in METHODS:
        assert combine(two_groups(), method=method)["method"] == method


# ---- t is the range of `main` --------------------------------------------------------------------


def test_t_gives_the_hand_worked_range_and_is_not_held_at_zero():
    one = combine(two_groups(), method="t")
    assert one["estimate"] == pytest.approx(120.0)
    assert one["variance"] == pytest.approx(VARIANCE)
    assert one["degrees_of_freedom"] == pytest.approx(DF)  # 2.210059...
    t = stats.t.ppf(0.975, DF)
    assert t == pytest.approx(3.933566, abs=1e-5)
    assert one["t_multiplier"] == pytest.approx(t)
    assert one["lower"] == pytest.approx(120 - t * VARIANCE**0.5)  # -35.031...
    assert one["upper"] == pytest.approx(120 + t * VARIANCE**0.5)  # 275.031...
    assert one["lower"] < 0
    assert one["range_status"] == "ok"


# ---- log-t ---------------------------------------------------------------------------------------


def test_log_t_equals_a_hand_calculation_on_the_worked_case():
    # estimate 120, standard error sqrt(1553.33) = 39.41235; on the logarithm that is
    # 39.41235 / 120 = 0.328436; t = 3.933566 (2.210059 degrees of freedom): the range is
    # 120 x exp(-/+ t x 0.328436)
    one = combine(two_groups(), method="log-t")
    assert one["estimate"] == pytest.approx(120.0)
    assert one["standard_error"] == pytest.approx(39.41235, abs=1e-5)
    assert one["log_standard_error"] == pytest.approx(39.41235 / 120, abs=1e-6)
    assert one["degrees_of_freedom"] == pytest.approx(2.210059, abs=1e-5)
    assert one["t_multiplier"] == pytest.approx(3.933566, abs=1e-5)
    assert one["lower"] == pytest.approx(32.96895, abs=1e-4)
    assert one["upper"] == pytest.approx(436.77465, abs=1e-4)
    assert one["range_status"] == "ok"
    # the geometric middle of the range is the estimate
    assert (one["lower"] * one["upper"]) ** 0.5 == pytest.approx(120.0)


def test_log_t_never_gives_a_lower_end_below_zero_where_t_does():
    group_of, label = skewed_population()
    below = 0
    for seed in range(400):
        there = drawn(seed, [3, 3, 2], group_of, label)
        plain = combine(there, method="t")
        logged = combine(there, method="log-t")
        assert logged["estimate"] == plain["estimate"]
        if logged["lower"] is not None:
            assert logged["lower"] > 0
            assert logged["lower"] <= logged["estimate"] <= logged["upper"]
        below += plain["lower"] is not None and plain["lower"] < 0
    assert below >= 20, "the check means nothing unless t does go below zero on these draws"


def test_log_t_gives_no_range_for_an_estimate_at_or_below_zero_and_says_why():
    for label in ([-5.0, -1.0, -3.0], [-2.0, 0.0, 2.0]):  # an estimate below zero, and exactly zero
        group = correct.Group("top/0", 9, 3, np.array(label), np.zeros(3))
        one = combine([group], method="log-t")
        assert one["estimate"] == pytest.approx(9 * np.mean(label))
        assert one["lower"] is None and one["upper"] is None
        assert "at or below zero" in one["range_status"]
        assert "logarithm" in one["range_status"]
        # t, on the same numbers, still gives its range
        assert combine([group], method="t")["lower"] is not None


# ---- rescaled bootstrap --------------------------------------------------------------------------


def parts_of(groups, k=0):
    return [
        (g.population, np.asarray(g.label, float) - k * np.asarray(g.model, float)) for g in groups
    ]


def test_the_rescaling_is_the_square_root_of_one_minus_the_share_labelled():
    assert ranges.rescale(10, 2) == pytest.approx((1 - 2 / 10) ** 0.5)
    assert ranges.rescale(20, 3) == pytest.approx((1 - 3 / 20) ** 0.5)
    assert ranges.rescale(5, 5) == 0.0  # a group labelled whole adds nothing


def test_bootstrap_variance_equals_the_group_by_group_formula_within_5_percent():
    groups = two_groups()
    draws = ranges.bootstrap_estimates(0.0, parts_of(groups), 40_000, seed=1)
    assert draws.mean() == pytest.approx(120.0, rel=0.01)  # centred on the estimate
    assert np.var(draws, ddof=1) == pytest.approx(VARIANCE, rel=0.05)
    # and each group alone: its own term of the formula
    for group, term in zip(groups, (TERM_A, TERM_B), strict=True):
        alone = ranges.bootstrap_estimates(0.0, parts_of([group]), 40_000, seed=2)
        assert np.var(alone, ddof=1) == pytest.approx(term, rel=0.05)


def test_the_bootstrap_variance_follows_a_group_that_is_nearly_the_whole_frame():
    near = correct.Group("top/0", 20, 18, np.arange(18, dtype=float) ** 1.5, np.zeros(18))
    s2 = np.var(np.arange(18, dtype=float) ** 1.5, ddof=1)
    term = 20**2 * (1 - 18 / 20) * s2 / 18
    draws = ranges.bootstrap_estimates(0.0, parts_of([near]), 40_000, seed=4)
    assert np.var(draws, ddof=1) == pytest.approx(term, rel=0.05)


def test_a_group_labelled_whole_adds_nothing_to_the_bootstrap():
    whole = correct.Group("top/2", 4, 4, np.array([1.0, 5.0, 2.0, 8.0]), np.zeros(4))
    with_whole = ranges.bootstrap_estimates(0.0, parts_of([*two_groups(), whole]), 5000, seed=7)
    without = ranges.bootstrap_estimates(0.0, parts_of(two_groups()), 5000, seed=7)
    assert np.allclose(with_whole - 16.0, without)  # 4 x mean 4 = 16, and the same draws


def test_the_bootstrap_range_is_the_percentile_range_of_its_draws():
    one = combine(two_groups(), method="rescaled-bootstrap", seed=5, draws=3000)
    draws = ranges.bootstrap_estimates(0.0, parts_of(two_groups()), 3000, seed=5)
    assert one["lower"] == pytest.approx(np.quantile(draws, 0.025))
    assert one["upper"] == pytest.approx(np.quantile(draws, 0.975))
    assert one["bootstrap"] == {"draws": 3000, "seed": 5}
    assert one["t_multiplier"] is None
    assert one["estimate"] == pytest.approx(120.0)


def test_the_same_seed_gives_the_same_range_and_another_seed_another():
    # with 2 or 3 labelled crops a group has only a handful of distinct replicates, so the ends of
    # the range can be the same whatever the seed; here there are 6 to 9 crops in a group
    group_of, label = skewed_population()
    there = drawn(4, [6, 9, 7], group_of, label)
    first = combine(there, method="rescaled-bootstrap", seed=11)
    again = combine(there, method="rescaled-bootstrap", seed=11)
    other = combine(there, method="rescaled-bootstrap", seed=12)
    assert (first["lower"], first["upper"]) == (again["lower"], again["upper"])
    assert (first["lower"], first["upper"]) != (other["lower"], other["upper"])


def test_the_bootstrap_needs_a_seed_and_a_sensible_number_of_draws():
    with pytest.raises(ValueError, match="seed"):
        correct.combine(two_groups(), 0.0, 0, method="rescaled-bootstrap")
    with pytest.raises(ValueError, match="draws"):
        combine(two_groups(), method="rescaled-bootstrap", draws=10)


def test_the_bootstrap_adds_the_model_total_times_k_to_every_draw():
    group = correct.Group("top/0", 10, 2, np.array([1.0, 3.0]), np.array([0.5, 2.5]))
    plain = combine([group], 100.0, 2, "rescaled-bootstrap", seed=3)
    assert plain["estimate"] == pytest.approx(200 + 10 * -1.0)
    draws = ranges.bootstrap_estimates(200.0, parts_of([group], k=2), 4000, seed=3)
    assert plain["lower"] <= plain["estimate"] <= plain["upper"]
    assert draws.mean() == pytest.approx(plain["estimate"], rel=0.02)


# ---- what every method says when it cannot give a range ------------------------------------------


@pytest.mark.parametrize("method", METHODS)
def test_a_group_with_one_labelled_crop_gives_the_total_and_no_range_under_every_method(method):
    thin = correct.Group("top/2", 8, 3, np.array([4.0]), np.zeros(1))
    one = combine([*two_groups(), thin], method=method)
    assert one["estimate"] == pytest.approx(120 + 8 * 4.0)
    assert one["range_status"] == "not enough labels: top/2 has 1 labelled crop"
    assert one["lower"] is None and one["upper"] is None and one["variance"] is None


@pytest.mark.parametrize("method", METHODS)
def test_no_spread_among_the_labelled_crops_is_not_a_width_of_zero(method):
    same = [
        correct.Group("top/0", 10, 3, np.array([2.0, 2.0, 2.0]), np.array([2.0, 2.0, 2.0])),
        correct.Group("top/1", 20, 2, np.array([5.0, 5.0]), np.array([5.0, 5.0])),
    ]
    one = combine(same, 100.0, 1, method)
    assert one["estimate"] == pytest.approx(100.0)
    assert one["variance"] == 0 and one["standard_error"] == 0
    assert one["lower"] is None and one["upper"] is None
    assert one["range_status"] == MESSAGE


@pytest.mark.parametrize("method", METHODS)
def test_a_total_that_is_labelled_whole_has_a_range_of_no_width_and_says_ok(method):
    whole = [
        correct.Group("top/0", 3, 3, np.array([2.0, 4.0, 9.0]), np.zeros(3)),
        correct.Group("top/1", 2, 2, np.array([5.0, 1.0]), np.zeros(2)),
    ]
    one = combine(whole, method=method)
    assert one["estimate"] == pytest.approx(21.0)
    assert one["variance"] == 0
    assert one["lower"] == one["upper"] == one["estimate"]
    assert one["range_status"] == "ok"


# ---- estimates so small that the range on the logarithm has no upper end ----


def tiny(estimate):
    """One group of 10 crops, 3 labelled (-50, 25 and 25 plus a little), whose estimate is about
    `estimate` while its standard error is about 200."""
    return correct.Group("a", 10, 3, np.array([-50.0, 25.0, 25.0 + 3 * estimate / 10]), np.zeros(3))


@pytest.mark.parametrize("small", [0.001, 1e-6, 1e-9])
def test_log_t_of_a_tiny_positive_estimate_is_unbounded_above_and_does_not_stop(small):
    one = combine([tiny(small)], method="log-t")
    assert one["estimate"] == pytest.approx(small, rel=0.05)
    assert one["lower"] == 0.0
    assert one["upper"] is None and one["unbounded_above"] is True
    assert one["range_status"].startswith("unbounded above")
    assert "too large against the estimate" in one["range_status"]
    # the same inputs under the other methods: numbers, no exception, no NaN
    for method in ("t", "rescaled-bootstrap"):
        other = combine([tiny(small)], method=method)
        assert other["unbounded_above"] is False and other["range_status"] == "ok"
        assert np.isfinite([other["lower"], other["upper"]]).all()
        assert other["lower"] < other["estimate"] < other["upper"]


def test_the_log_range_turns_unbounded_where_the_exponent_leaves_the_floats():
    near = ranges.log_t_range(1.0, 330.0, 1e9, 0.95)  # exponent about 647: a float, just
    assert near["upper"] > 1e280 and np.isfinite(near["upper"]) and near["lower"] > 0
    assert "unbounded_above" not in near or near["unbounded_above"] is False
    beyond = ranges.log_t_range(1.0, 400.0, 1e9, 0.95)  # exponent about 784: not a float
    assert beyond["lower"] == 0.0 and beyond["upper"] == float("inf")
    assert beyond["unbounded_above"] is True
    assert ranges.log_t_range(0.0, 1.0, 5.0, 0.95) is None  # still no range at zero


def test_t_and_the_bootstrap_give_numbers_for_a_zero_estimate_with_a_spread():
    zero = correct.Group("a", 10, 3, np.array([-1.0, 0.0, 1.0]), np.zeros(3))
    for method in ("t", "rescaled-bootstrap"):
        one = combine([zero], method=method)
        assert one["estimate"] == 0 and one["variance"] > 0
        assert np.isfinite([one["lower"], one["upper"]]).all()
        assert one["lower"] < 0 < one["upper"]
    one = combine([zero], method="log-t")
    assert one["lower"] is None and "at or below zero" in one["range_status"]


def test_an_unbounded_range_is_written_as_valid_json_and_read_back(tmp_path):
    import json

    from errorbudget.record import recorded

    done = recorded(
        "unbounded",
        ["test"],
        lambda: combine([tiny(1e-6)], method="log-t"),
        results=tmp_path,
    )
    text = (tmp_path / "unbounded.json").read_text(encoding="utf-8")
    assert "Infinity" not in text and "NaN" not in text

    def refuse(constant):
        raise AssertionError(f"not valid JSON: {constant}")

    back = json.loads(text, parse_constant=refuse)["result"]
    assert back["upper"] is None and back["unbounded_above"] is True and back["lower"] == 0.0
    assert done["result"]["unbounded_above"] is True


def test_the_printed_table_says_when_a_range_has_no_upper_end():
    one = combine([tiny(1e-6)], method="log-t")
    result = {
        "section": "initial",
        "k": 0.0,
        "method": "log-t",
        "unit": "nm^2",
        "coatings": {"top": {"any": one}},
        "section_total": {"any": one},
    }
    shown = correct.table(result)
    assert "no upper end" in shown and "nan" not in shown.lower() and "inf" not in shown.lower()
