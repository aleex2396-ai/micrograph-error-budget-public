# The verdict for two sections

Does section B crack more than section A? The project's answer is one of three: the difference is real,
any difference is smaller than you care about, or the images cannot tell you. This page says how the
code (`src/errorbudget/verdict.py`) reaches each, and what it assumes.

**The code is written and tested on built numbers only. No real total has been read and no pair of
sections has been given a verdict.** Every figure below is invented, to show how the pieces work; none
is a result. Nothing here says which tolerance or which costs are right.

## The three answers

Everything is on the ratio **b / a** of the two totals, B over A. A ratio of 1 is no difference; 1.5 is
B cracking half as much again as A.

| Answer | What it means |
| --- | --- |
| `real difference` | The whole range of the ratio lies above the tolerance (B is higher) or below one over the tolerance (A is higher). The result says which section is higher. |
| `no difference that matters` | The whole range lies between one over the tolerance and the tolerance. A range that leaves out 1 can be here too: the difference is real and smaller than the tolerance, and the sentence says "real but small". |
| `cannot tell` | Anything else, including no range at all. The sentence says what it cannot tell: **whether there is a difference at all** (the range holds 1 and reaches beyond the band), or **whether the difference is larger than the tolerance** (the range leaves out 1 but crosses an edge of the band). |

## The tolerance

The tolerance is how large a difference has to be to matter, written as a ratio above 1. A tolerance of
1.2 means: a difference of less than 20% either way does not matter. The band that does not matter runs
from 1 over the tolerance (0.83) to the tolerance (1.2), so that A over B and B over A are treated
alike. The reader chooses it; the code has no default, and a tolerance of 1 or below (or not a finite
number) is refused.

**A range that touches the edge of the band counts as inside it.** A range of 0.83 to 1.2 at a
tolerance of 1.2 is "no difference that matters". "Real difference" needs the whole range strictly
beyond the tolerance: a range of 1.2 to 1.5 at a tolerance of 1.2 is "cannot tell whether it is larger
than the tolerance". (The comparison carries a relative slack of 1e-12 in favour of "inside", so that
an edge worked out by division, such as 1 / 1.2, still touches.)

## The ratio's range

`ratio_range(a, b, level=0.95)` takes the two totals as `correct` gives them, each with an estimate, a
standard error and its degrees of freedom, and gives a range for b / a.

1. The two totals are taken as **independent**. The range does not allow for anything the two share,
   such as crops labelled in common, so it is only as good as that assumption.
2. The range is made **on the logarithm**. log(b / a) is the difference of the two logarithms. The
   standard error of a logarithm is the standard error over the estimate (the delta method), so the
   standard error of log(b / a) is the root of the sum of the squares of the two relative standard
   errors. Not their sum: 10% and 20% give 22%, not 30%.
3. The degrees of freedom are Satterthwaite's approximation over the two, as in `correct`.
4. The range is exp(log ratio -/+ t x that standard error), Student's t at the level asked. It is
   never below zero, and it is lopsided: longer above the ratio than below.

A total at or below zero has no logarithm; a total without a standard error or without degrees of
freedom has nothing to carry over (this includes a total with every crop labelled, which `correct`
gives with a standard error of zero and no degrees of freedom); two standard errors of zero would give
a range of no width, which is not known. Each gives **no range** and the reason, and the verdict of no
range is "cannot tell".

How often the range holds the true ratio is checked on built numbers (`tests/test_verdict.py`): two
totals that are each the mean of normal values, with the standard error and degrees of freedom
estimated from them, 4,000 repeats each. With relative standard errors of 10% or less it holds the true
ratio in 93% to 97% of repeats (about 95% in the cases built). At larger errors the approximation of the
logarithm gets worse and the test says nothing; this page claims nothing for relative standard errors
above 10%. On built numbers at 20% to 30% it held the truth in 97% to 99% of repeats for normal totals and in as few as 92% for skewed ones.

## Where the verdict flips, and across tolerances

`flips(lower, upper)` gives the two tolerances at which the verdict for a range changes. Below the
first the verdict is "real difference"; the first does not exist when the range holds 1. From the second
on it is "no difference that matters"; between them it is "cannot tell". At the first flip itself the
verdict is not yet "real difference", and at the second it is already "no difference that matters"
(touching counts as inside). The second is infinite when the range reaches zero or has no upper end.

`across(lower, upper, tolerances)` gives the verdict at each tolerance of a list, as the rows of a table.
An invented range of 1.3 to 2.0:

| Tolerance | Answer |
| --- | --- |
| 1.1 | real difference, B higher |
| 1.3 (first flip) | cannot tell whether it is larger than the tolerance |
| 1.5 | cannot tell whether it is larger than the tolerance |
| 2.0 (second flip) | no difference that matters |
| 2.5 | no difference that matters |

## The cost table

`cost_table` puts a price on acting now. The costs are the reader's, in any one unit; **none has a
default**. The code never supplies them.

- The true log ratio is taken to be the estimate plus the standard error times a Student's t variable
  with the given degrees of freedom. This is an **assumption**, the same one that makes the range.
- The chance beyond the tolerance is the chance that the true ratio lies strictly beyond the tolerance
  (above it or below one over it).
- Accepting "no difference that matters" now is wrong with that chance, and a wrong accept costs
  `cost_wrong_accept`. Rejecting it (acting as if there were a difference that matters) is wrong with
  one minus that chance, and a wrong reject costs `cost_wrong_reject`. The expected costs are the
  products.
- More imaging is worth considering when its cost is below the smaller of the two expected costs.

An invented example, **all figures assumptions for illustration**: an estimated ratio of 1.3 with a
standard error of 0.1 on the logarithm and 10 degrees of freedom, a tolerance of 1.2, a wrong accept
costing 100, a wrong reject 40 and more imaging 15. The chance beyond the tolerance is 0.78, accepting
now costs 78 on average, rejecting now 8.8, and more imaging at 15 is not below 8.8.
