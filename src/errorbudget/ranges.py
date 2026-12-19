"""Three ways to give a range around a corrected crack total.

`correct.combine` works out the estimate and the variance of a total from its groups, and hands
them here. Nothing here changes the estimate: a method only says how wide the range is around it.
No method is chosen or recommended by this module; the choice is the analysis plan's, fixed before
Prediction 1 is scored.

`t` (the first range): estimate +/- t x standard error, Student's t at the level asked, with the
degrees of freedom of Satterthwaite's approximation over the groups. It is not held at zero.

`log-t`: Student's t on the logarithm of the estimate, with the same degrees of freedom. The
standard error of the logarithm is carried over from the standard error of the estimate by the
delta method: (standard error) / estimate. The range is exp(log estimate -/+ t x that), so it never
reaches below zero. For an estimate at or below zero the logarithm is not defined: no range, and
the reason is given. When t x (standard error) / estimate is too large for the exponent to be a
float (above `LARGEST_EXPONENT`), the range has no upper end: the upper end is infinity, the lower
end is 0.0, and `correct` says so in the status and writes the upper end as null with
`unbounded_above` true (JSON has no infinity).

`rescaled-bootstrap` (Rao and Wu): within each group of N crops of which n are labelled and have
the differences d = label - k x model, draw n - 1 of the labelled crops with replacement and take
their mean y*. The group's mean in the replicate is the group's labelled mean ybar plus
sqrt(1 - n / N) x (y* - ybar). Drawing n - 1 crops (m = n - 1) makes the variance of y* about
(n - 1)/n x s^2 / m = s^2 / n, with s^2 the sample variance of d; the factor sqrt(1 - n / N)
squares to the finite-population factor, so the group's replicate total N x (mean) has a variance
N^2 x (1 - n/N) x s^2 / n, the term `correct` uses. (The general form of the rescaling is
sqrt(m (1 - n/N) / (n - 1)); it is that with m = n - 1.) A replicate of the total is k x the model's
total plus the sum of the groups' replicate totals; the range is the 2.5th and 97.5th percentiles
(for a level of 95%) of the replicates. A group labelled whole has nothing to draw and adds
nothing. A group with fewer than two labelled crops (and not whole) gives no range; `correct` sees
to that before this module is asked.
"""

import math
from collections.abc import Sequence

import numpy as np
from scipy import stats

METHODS = ("t", "log-t", "rescaled-bootstrap")
DRAWS = 2000
"""Bootstrap replicates, unless the caller says otherwise."""
LARGEST_EXPONENT = 700.0
"""exp of more than this is not a float (about 709.78 is the limit), nor is its product with most
estimates; a log-t range whose exponent passes it has no upper end."""
MIN_DRAWS = 200
"""Fewer replicates than this cannot place a percentile at 2.5% in any useful way."""


def check_method(method: str) -> str:
    if method not in METHODS:
        raise ValueError(f"unknown method {method!r}: use one of {', '.join(METHODS)}")
    return method


def rescale(population: int, labelled: int) -> float:
    """The factor sqrt(1 - n/N) that shrinks a group's bootstrap deviation, so that the variance of
    its replicate total is the finite-population variance. Zero for a group labelled whole."""
    if not 0 < labelled <= population:
        raise ValueError(f"{labelled} labelled crops in a group of {population}")
    return math.sqrt(1 - labelled / population)


def t_range(estimate: float, standard_error: float, df: float, level: float) -> dict:
    """estimate +/- t x standard error."""
    t = float(stats.t.ppf(0.5 + level / 2, df))
    return {
        "lower": float(estimate - t * standard_error),
        "upper": float(estimate + t * standard_error),
        "t_multiplier": t,
    }


def log_t_range(estimate: float, standard_error: float, df: float, level: float) -> dict | None:
    """exp(log estimate -/+ t x standard error / estimate); None if the estimate is not above 0.
    When the exponent is too large for a float the upper end is infinity and the lower end 0.0,
    and `unbounded_above` is true."""
    if not estimate > 0:
        return None
    t = float(stats.t.ppf(0.5 + level / 2, df))
    log_se = standard_error / estimate
    exponent = t * log_se
    found = {"t_multiplier": t, "log_standard_error": float(log_se), "unbounded_above": False}
    if exponent > LARGEST_EXPONENT:
        return {**found, "lower": 0.0, "upper": math.inf, "unbounded_above": True}
    upper = float(estimate * math.exp(exponent))
    if not math.isfinite(upper):  # a huge estimate times a large exponent
        return {**found, "lower": 0.0, "upper": math.inf, "unbounded_above": True}
    return {**found, "lower": float(estimate * math.exp(-exponent)), "upper": upper}


def bootstrap_estimates(
    centre: float, parts: Sequence[tuple[int, np.ndarray]], draws: int, seed
) -> np.ndarray:
    """`draws` replicates of a total: `centre` (k x the model's total) plus, for each group
    `(N, d)` of N crops in the frame and the differences d of its labelled crops, the replicate
    total described in the module's docstring. The same seed gives the same replicates."""
    if draws < MIN_DRAWS:
        raise ValueError(f"at least {MIN_DRAWS} bootstrap draws are needed, not {draws}")
    rng = np.random.default_rng(seed)
    total = np.full(draws, float(centre))
    for population, d in parts:
        d = np.asarray(d, float)
        n = len(d)
        mean = float(d.mean())
        if n == population:  # labelled whole: nothing is left to guess
            total += population * mean
            continue
        if n < 2:
            raise ValueError(f"a group of {population} with {n} labelled crop has no bootstrap")
        drawn = d[rng.integers(0, n, size=(draws, n - 1))].mean(axis=1)
        total += population * (mean + rescale(population, n) * (drawn - mean))
    return total


def percentile_range(values: np.ndarray, level: float) -> tuple[float, float]:
    low, high = np.quantile(values, [0.5 - level / 2, 0.5 + level / 2])
    return float(low), float(high)
