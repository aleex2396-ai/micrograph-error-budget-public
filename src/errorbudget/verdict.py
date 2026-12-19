"""The verdict for two sections: a real difference, no difference that matters, or cannot tell.

Stubs only: the functions are written after the tests.
"""

from dataclasses import dataclass

REAL = "real difference"
NO_MATTER = "no difference that matters"
CANNOT_TELL = "cannot tell"
ANSWERS = (REAL, NO_MATTER, CANNOT_TELL)

ABOVE = "above"
BELOW = "below"
INSIDE_HOLDS_ONE = "inside the tolerance, range holds 1"
INSIDE_REAL_SMALL = "inside the tolerance, range leaves out 1"
CANNOT_TELL_IF_ANY = "cannot tell whether there is a difference"
CANNOT_TELL_IF_LARGE = "cannot tell whether it is larger than the tolerance"
NO_RANGE = "no range"

EDGE_SLACK = 1e-12


@dataclass(frozen=True)
class RatioRange:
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
    tolerance: float
    answer: str
    higher: str | None
    detail: str
    sentence: str


@dataclass(frozen=True)
class CostTable:
    chance_beyond: float
    cost_accept: float
    cost_reject: float
    smaller: float
    worth_considering: bool
    line: str


def ratio_range(a, b, level=0.95) -> RatioRange:
    raise NotImplementedError


def verdict(lower, upper, tolerance) -> Verdict:
    raise NotImplementedError


def flips(lower, upper):
    raise NotImplementedError


def across(lower, upper, tolerances) -> list[Verdict]:
    raise NotImplementedError


def cost_table(
    estimate_log_ratio,
    se_log_ratio,
    df,
    tolerance,
    cost_wrong_accept,
    cost_wrong_reject,
    cost_more_imaging,
) -> CostTable:
    raise NotImplementedError
