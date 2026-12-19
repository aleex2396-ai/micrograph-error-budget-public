"""The verdict for two sections: a real difference, no difference that matters, or cannot tell.

The question is whether section B has more crack than section A. Everything is on the ratio
b / a of the two totals and on its logarithm, so that the two sections are treated alike: swapping
them turns the ratio into its reciprocal and never changes the verdict.

`ratio_range` gives a range for the ratio from two totals, each as `correct.combine` returns it
(estimate, standard error, degrees of freedom). The two totals are taken as independent. The range
is made on the logarithm: log(b / a) = log b - log a has variance (se_a / a)^2 + (se_b / b)^2, the
delta method for each total; its degrees of freedom are Satterthwaite's approximation over the two;
the range is exp(log ratio -/+ t x standard error), Student's t at the level asked. A total at or
below zero has no logarithm, and a total without a standard error or degrees of freedom has no
range to carry over: all give no range, and the reason.

`verdict` reads a range against a tolerance. The tolerance is a ratio above 1: 1.2 means that a
difference of less than 20% either way does not matter, so the band that does not matter runs from
1 / 1.2 to 1.2. The answer is one of three:

- `REAL`: the whole range lies above the tolerance (B is higher) or below one over it (A is higher);
- `NO_MATTER`: the whole range lies inside the band. This holds when the range leaves out 1 too: a
  difference can be real and smaller than the tolerance, and the sentence says so;
- `CANNOT_TELL`: anything else, a missing range included. The sentence says what cannot be told:
  whether there is a difference (the range holds 1 and reaches beyond the band), or whether it is
  larger than the tolerance (the range leaves out 1 and crosses an edge of the band).

A range that touches the edge of the band is inside it: "real difference" needs the range to lie
strictly beyond the tolerance. The comparison is made with a relative slack of `EDGE_SLACK` in
favour of "inside", so that an edge worked out by division (1 / 1.2, the flip values of `flips`)
touches despite the last bit of rounding.

`flips` gives the two tolerances at which the verdict changes, `across` the verdict at each
tolerance of a list, and `cost_table` the expected cost of acting on the verdict now, with costs
the reader gives. Nothing here says which tolerance or which costs are right, and none has a
default. The functions are pure: the same numbers give the same answer and no file is read.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from scipy import stats

from errorbudget import ranges

REAL = "real difference"
NO_MATTER = "no difference that matters"
CANNOT_TELL = "cannot tell"
ANSWERS = (REAL, NO_MATTER, CANNOT_TELL)

# why an answer was given, in a form a table or a test can read
ABOVE = "above"
BELOW = "below"
INSIDE_HOLDS_ONE = "inside the tolerance, range holds 1"
INSIDE_REAL_SMALL = "inside the tolerance, range leaves out 1"
CANNOT_TELL_IF_ANY = "cannot tell whether there is a difference"
CANNOT_TELL_IF_LARGE = "cannot tell whether it is larger than the tolerance"
NO_RANGE = "no range"

EDGE_SLACK = 1e-12
"""Relative slack on the edges of the band, in favour of "inside"."""


@dataclass(frozen=True)
class RatioRange:
    """The range of b / a. With no range, `lower` and `upper` are None and `reason` says why."""

    ratio: float | None
    lower: float | None
    upper: float | None
    log_ratio: float | None
    log_standard_error: float | None
    degrees_of_freedom: float | None
    level: float
    t_multiplier: float | None
    reason: str | None


@dataclass(frozen=True)
class Verdict:
    """One answer at one tolerance. `higher` is "A" or "B" for a real difference, else None."""

    tolerance: float
    answer: str
    higher: str | None
    detail: str
    sentence: str


@dataclass(frozen=True)
class CostTable:
    """What acting now is expected to cost, and whether more imaging could be worth its price."""

    chance_beyond: float
    cost_accept: float
    cost_reject: float
    smaller: float
    worth_considering: bool
    line: str


def check_tolerance(tolerance) -> float:
    """The tolerance as a float; a ratio above 1 and finite, or ValueError."""
    try:
        value = float(tolerance)
    except (TypeError, ValueError):
        raise ValueError(f"the tolerance must be a ratio above 1, not {tolerance!r}") from None
    if not (math.isfinite(value) and value > 1):
        raise ValueError(f"the tolerance must be a finite ratio above 1, not {tolerance!r}")
    return value


def _as_range(lower, upper) -> tuple[float, float] | None:
    """(lower, upper) as floats, or None when there is no range (an end is missing or not a
    number). A range that cannot be one (below zero, or lower above upper) is refused."""
    if lower is None or upper is None:
        return None
    lower, upper = float(lower), float(upper)
    if math.isnan(lower) or math.isnan(upper):
        return None
    if lower < 0:
        raise ValueError(f"a range of a ratio cannot start below zero: {lower}")
    if lower > upper:
        raise ValueError(f"the range starts above where it ends: {lower} to {upper}")
    return lower, upper


def _show(x: float) -> str:
    return "no upper end" if math.isinf(x) else f"{x:.3g}"


def verdict(lower, upper, tolerance) -> Verdict:
    """The answer for the range `lower` to `upper` of b / a at `tolerance`. A missing range
    (`None` for an end) is "cannot tell"."""
    tol = check_tolerance(tolerance)
    t = f"{tol:g}"
    found = _as_range(lower, upper)
    if found is None:
        return Verdict(
            tol,
            CANNOT_TELL,
            None,
            NO_RANGE,
            "Cannot tell: there is no range for the ratio, so whether there is a difference, "
            "and whether it is larger than the tolerance, are both unknown.",
        )
    lower, upper = found
    edge_low = (1 / tol) * (1 - EDGE_SLACK)
    edge_high = tol * (1 + EDGE_SLACK)
    holds_one = lower <= 1 <= upper
    shown = f"{_show(lower)} to {_show(upper)}"
    if lower > edge_high:
        return Verdict(
            tol,
            REAL,
            "B",
            ABOVE,
            f"Real difference: section B is higher. The whole range ({shown}) lies above the "
            f"tolerance of {t}.",
        )
    if upper < edge_low:
        return Verdict(
            tol,
            REAL,
            "A",
            BELOW,
            f"Real difference: section A is higher. The whole range ({shown}) lies below one "
            f"over the tolerance of {t}.",
        )
    if lower >= edge_low and upper <= edge_high:
        if holds_one:
            return Verdict(
                tol,
                NO_MATTER,
                None,
                INSIDE_HOLDS_ONE,
                f"No difference that matters: the whole range ({shown}) lies inside the band "
                f"from 1 over {t} to {t}, and it holds 1.",
            )
        return Verdict(
            tol,
            NO_MATTER,
            None,
            INSIDE_REAL_SMALL,
            f"No difference that matters: the whole range ({shown}) lies inside the band from "
            f"1 over {t} to {t}. The range leaves out 1, so the difference is real but small.",
        )
    if holds_one:
        return Verdict(
            tol,
            CANNOT_TELL,
            None,
            CANNOT_TELL_IF_ANY,
            f"Cannot tell whether there is a difference at all: the range ({shown}) holds 1 and "
            f"reaches beyond the tolerance of {t}.",
        )
    side = "B" if lower > 1 else "A"
    return Verdict(
        tol,
        CANNOT_TELL,
        None,
        CANNOT_TELL_IF_LARGE,
        f"Cannot tell whether it is larger than the tolerance: the range ({shown}) leaves out 1, "
        f"so there is a difference (section {side} is higher), but the range crosses the "
        f"tolerance of {t}.",
    )


def flips(lower, upper) -> tuple[float | None, float | None]:
    """The two tolerances at which the verdict for the range changes, as (first, second).

    Below `first` the verdict is "real difference"; `first` is None when the range holds 1 (there
    is no such tolerance). From `second` on it is "no difference that matters"; between the two it
    is "cannot tell". At `first` itself the verdict is not yet "real difference", and at `second`
    itself it is already "no difference that matters" (a range that touches the edge is inside).
    `second` is infinity when the range reaches zero or has no upper end: no tolerance is wide
    enough. With no range there is no flip: (None, None).
    """
    found = _as_range(lower, upper)
    if found is None:
        return None, None
    lower, upper = found
    first = None if lower <= 1 <= upper else (lower if lower > 1 else 1 / upper)
    second = max(upper, 1 / lower) if lower > 0 else math.inf
    return first, second


def across(lower, upper, tolerances: Sequence[float]) -> list[Verdict]:
    """The verdict at each tolerance of the list, in the order given, as rows for a table."""
    return [verdict(lower, upper, tolerance) for tolerance in tolerances]


def _fields(total) -> tuple:
    if isinstance(total, Mapping):
        return (
            total.get("estimate"),
            total.get("standard_error"),
            total.get("degrees_of_freedom"),
        )
    estimate, standard_error, degrees_of_freedom = total
    return estimate, standard_error, degrees_of_freedom


def _why_not(name: str, total) -> str | None:
    """The reason a total cannot go into a range of a ratio, or None."""
    estimate, standard_error, degrees = _fields(total)
    if estimate is None or not math.isfinite(estimate):
        return f"total {name} has no estimate"
    if not estimate > 0:
        return (
            f"total {name} is at or below zero: the logarithm of a total at or below zero is not "
            "defined, so a range on the logarithm of the ratio is not either"
        )
    if standard_error is None or math.isnan(standard_error):
        return f"total {name} has no standard error"
    if not 0 <= standard_error < math.inf:
        return f"the standard error of total {name} is not a number from 0 up: {standard_error}"
    if degrees is None or math.isnan(degrees):
        return f"total {name} has no degrees of freedom"
    if not degrees > 0:
        return f"the degrees of freedom of total {name} are not above zero: {degrees}"
    return None


def ratio_range(a, b, level: float = 0.95) -> RatioRange:
    """The ratio b / a with a range on its logarithm.

    `a` and `b` are the two totals, each as (estimate, standard error, degrees of freedom) or a
    mapping with the keys `estimate`, `standard_error` and `degrees_of_freedom` (what
    `correct.combine` returns, extra keys ignored). They are taken as independent. A total at or
    below zero, or without a standard error or degrees of freedom, gives no range and the reason;
    so do two standard errors of zero (a width of zero is not known).
    """
    if not 0 < level < 1:
        raise ValueError(f"the level must be between 0 and 1, not {level}")

    def none(reason: str) -> RatioRange:
        return RatioRange(None, None, None, None, None, None, level, None, reason)

    for name, total in (("A", a), ("B", b)):
        reason = _why_not(name, total)
        if reason is not None:
            return none(reason)
    (est_a, se_a, df_a), (est_b, se_b, df_b) = _fields(a), _fields(b)
    var_a, var_b = (float(se_a) / float(est_a)) ** 2, (float(se_b) / float(est_b)) ** 2
    variance = var_a + var_b
    if variance == 0:
        return none(
            "both standard errors are zero: a range of no width is not known to be the right one"
        )
    log_se = math.sqrt(variance)
    denominator = var_a**2 / float(df_a) + var_b**2 / float(df_b)
    df = variance**2 / denominator if denominator > 0 else math.inf
    t = float(stats.t.ppf(0.5 + level / 2, df))
    log_ratio = math.log(float(est_b)) - math.log(float(est_a))
    exponent = t * log_se
    if exponent > ranges.LARGEST_EXPONENT:
        lower, upper = 0.0, math.inf
    else:
        lower, upper = math.exp(log_ratio - exponent), math.exp(log_ratio + exponent)
    return RatioRange(
        float(est_b) / float(est_a), lower, upper, log_ratio, log_se, float(df), level, t, None
    )


def _cost(name: str, value) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number, not {value!r}") from None
    if not (math.isfinite(number) and number >= 0):
        raise ValueError(f"{name} must be a number from 0 up, not {value!r}")
    return number


def cost_table(
    estimate_log_ratio,
    se_log_ratio,
    df,
    tolerance,
    cost_wrong_accept,
    cost_wrong_reject,
    cost_more_imaging,
) -> CostTable:
    """What acting on the verdict now is expected to cost, given costs the reader supplies.

    The true log ratio is taken as `estimate_log_ratio + se_log_ratio x T`, T Student's t with
    `df` degrees of freedom (a stated assumption). `chance_beyond` is the chance that the true ratio
    lies strictly beyond the tolerance: P(|true log ratio| > log tolerance). Accepting "no
    difference that matters" now costs that chance times `cost_wrong_accept`; rejecting it costs one
    minus the chance times `cost_wrong_reject`. More imaging is worth considering when its cost is
    below the smaller of the two. None of the three costs, nor the tolerance, has a default; they
    are the reader's, in any one unit.
    """
    tol = check_tolerance(tolerance)
    wrong_accept = _cost("cost_wrong_accept", cost_wrong_accept)
    wrong_reject = _cost("cost_wrong_reject", cost_wrong_reject)
    imaging = _cost("cost_more_imaging", cost_more_imaging)
    estimate, se, degrees = float(estimate_log_ratio), float(se_log_ratio), float(df)
    if not math.isfinite(estimate):
        raise ValueError(f"the estimate of the log ratio must be a number, not {estimate}")
    if not 0 <= se < math.inf:
        raise ValueError(f"the standard error must be a number from 0 up, not {se}")
    if not degrees > 0:
        raise ValueError(f"the degrees of freedom must be above zero, not {degrees}")
    edge = math.log(tol)
    if se == 0:
        chance = 1.0 if abs(estimate) > edge else 0.0
    else:
        chance = float(stats.t.sf((edge - estimate) / se, degrees)) + float(
            stats.t.cdf((-edge - estimate) / se, degrees)
        )
        chance = min(1.0, max(0.0, chance))
    accept = chance * wrong_accept
    reject = (1 - chance) * wrong_reject
    smaller = min(accept, reject)
    worth = imaging < smaller
    line = (
        "More imaging is worth considering when its cost is below the smaller of the two "
        f"expected costs, {smaller:g} (accepting now {accept:g}, rejecting now {reject:g}). Its "
        f"cost here is {imaging:g}, which is " + ("below" if worth else "not below") + " that."
    )
    return CostTable(chance, accept, reject, smaller, worth, line)
