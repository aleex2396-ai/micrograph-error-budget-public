# The verdict for two sections

Does section B crack more than section A? The project's answer is one of three: the difference is real,
any difference is smaller than you care about, or the images cannot tell you. This page says how the
code (`src/errorbudget/verdict.py`) reaches each, and what it assumes.

**The code is written and tested on built numbers. Every figure in the sections down to "An invented
example" is invented, to show how the pieces work; none is a result.** The verdicts between the real sections
are in the last section, "Result: the verdicts between the sections", each table printed from its recorded file
by a command. Nothing here says which tolerance or which costs are right.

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

## Result: the verdicts between the sections

Source: `result.verdicts` in `results/section-verdicts-k0-log-t-initial-cycled-stored.json`, one run of
`errorbudget section-verdicts` on 20 December 2026 (run record `results/runs/p3-verdicts-k0.run.json`; commit,
times and the files it read are given under "Result of Prediction 3 and the corrected totals" in
[`blind-labels.md`](blind-labels.md#result-of-prediction-3-and-the-corrected-totals)). The corrected totals are
the labelled crops alone, weighted back by their odds (`--k 0`), with the `log-t` range, 2,000 repeats, seed 1.
**Every corrected number below is corrected towards the dataset's published labels, not towards the truth.** A
pair of sections is compared as two sections, never as two kinds of cell. "Cannot tell" is a result.

Whether these verdicts change when the label edges move is answered in
[`error-budget.md`](error-budget.md#does-the-verdict-change-when-label-edges-move), under
"Does the verdict change when label edges move?".

### The verdicts, from the first draw

A row is one pair of sections (A, B), one crack class and one number of crops for each section (the section's
own, then 20, 40 and 80 each). The ratio is B over A, each section's corrected total divided by the area of
its crops of the set drawn from (not the crops labelled). The four tolerances are 10%, 20%, 30% and 50%; the
last column gives the two tolerances at which the answer flips (`verdict.flips`).

<!-- table: verdicts between sections, from the first draw -->
| Sections (A, B) | Crack class | Crops (A, B) | Ratio B / A per unit of area | 95% range | At 10% | At 20% | At 30% | At 50% | Flips at (first, second) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| initial, cycled | in-grain | 10, 11 | 4.78 | 1.35 to 16.96 | real (B higher) | real (B higher) | real (B higher) | cannot tell | 1.35, 16.96 |
| initial, cycled | hairline | 10, 11 | 0.98 | 0.59 to 1.64 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 1.71 |
| initial, cycled | open | 10, 11 | n/a | no range | cannot tell | cannot tell | cannot tell | cannot tell | no range |
| initial, cycled | all classes | 10, 11 | 2.20 | 1.58 to 3.08 | real (B higher) | real (B higher) | real (B higher) | real (B higher) | 1.58, 3.08 |
| initial, cycled | in-grain | 20, 20 | 2.79 | 1.21 to 6.41 | real (B higher) | real (B higher) | cannot tell | cannot tell | 1.21, 6.41 |
| initial, cycled | hairline | 20, 20 | 0.77 | 0.42 to 1.41 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 2.36 |
| initial, cycled | open | 20, 20 | 4.03 | 1.13 to 14.36 | real (B higher) | cannot tell | cannot tell | cannot tell | 1.13, 14.36 |
| initial, cycled | all classes | 20, 20 | 1.66 | 1.09 to 2.51 | cannot tell | cannot tell | cannot tell | cannot tell | 1.09, 2.51 |
| initial, cycled | in-grain | 40, 40 | 1.62 | 0.90 to 2.94 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 2.94 |
| initial, cycled | hairline | 40, 40 | 0.67 | 0.47 to 0.95 | cannot tell | cannot tell | cannot tell | cannot tell | 1.05, 2.12 |
| initial, cycled | open | 40, 40 | 4.08 | 1.48 to 11.29 | real (B higher) | real (B higher) | real (B higher) | cannot tell | 1.48, 11.29 |
| initial, cycled | all classes | 40, 40 | 1.37 | 0.93 to 2.01 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 2.01 |
| initial, cycled | in-grain | 80, 80 | 2.18 | 1.43 to 3.32 | real (B higher) | real (B higher) | real (B higher) | cannot tell | 1.43, 3.32 |
| initial, cycled | hairline | 80, 80 | 0.80 | 0.61 to 1.05 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 1.65 |
| initial, cycled | open | 80, 80 | 5.15 | 3.54 to 7.50 | real (B higher) | real (B higher) | real (B higher) | real (B higher) | 3.54, 7.50 |
| initial, cycled | all classes | 80, 80 | 1.56 | 1.29 to 1.90 | real (B higher) | real (B higher) | cannot tell | cannot tell | 1.29, 1.90 |
| initial, stored | in-grain | 10, 10 | 3.50 | 0.58 to 21.06 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 21.06 |
| initial, stored | hairline | 10, 10 | 1.13 | 0.28 to 4.67 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 4.67 |
| initial, stored | open | 10, 10 | n/a | no range | cannot tell | cannot tell | cannot tell | cannot tell | no range |
| initial, stored | all classes | 10, 10 | 1.77 | 1.04 to 3.01 | cannot tell | cannot tell | cannot tell | cannot tell | 1.04, 3.01 |
| initial, stored | in-grain | 20, 20 | 3.29 | 1.34 to 8.09 | real (B higher) | real (B higher) | real (B higher) | cannot tell | 1.34, 8.09 |
| initial, stored | hairline | 20, 20 | 0.59 | 0.30 to 1.14 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 3.28 |
| initial, stored | open | 20, 20 | 0.49 | 0.12 to 1.96 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 8.12 |
| initial, stored | all classes | 20, 20 | 0.91 | 0.60 to 1.38 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 1.66 |
| initial, stored | in-grain | 40, 40 | 1.63 | 0.87 to 3.05 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 3.05 |
| initial, stored | hairline | 40, 40 | 0.77 | 0.54 to 1.10 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 1.86 |
| initial, stored | open | 40, 40 | 2.04 | 0.55 to 7.58 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 7.58 |
| initial, stored | all classes | 40, 40 | 1.11 | 0.74 to 1.67 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 1.67 |
| initial, stored | in-grain | 80, 80 | 2.34 | 1.62 to 3.38 | real (B higher) | real (B higher) | real (B higher) | real (B higher) | 1.62, 3.38 |
| initial, stored | hairline | 80, 80 | 0.82 | 0.67 to 1.01 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 1.50 |
| initial, stored | open | 80, 80 | 0.98 | 0.72 to 1.32 | cannot tell | cannot tell | cannot tell | no matter | n/a, 1.38 |
| initial, stored | all classes | 80, 80 | 1.12 | 0.98 to 1.28 | cannot tell | cannot tell | no matter | no matter | n/a, 1.28 |
| cycled, stored | in-grain | 11, 10 | 0.73 | 0.10 to 5.12 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 9.57 |
| cycled, stored | hairline | 11, 10 | 1.16 | 0.31 to 4.34 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 4.34 |
| cycled, stored | open | 11, 10 | 0.41 | 0.01 to 12.47 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 75.64 |
| cycled, stored | all classes | 11, 10 | 0.80 | 0.47 to 1.38 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 2.14 |
| cycled, stored | in-grain | 20, 20 | 1.18 | 0.58 to 2.42 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 2.42 |
| cycled, stored | hairline | 20, 20 | 0.76 | 0.35 to 1.69 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 2.90 |
| cycled, stored | open | 20, 20 | 0.12 | 0.05 to 0.31 | real (A higher) | real (A higher) | real (A higher) | real (A higher) | 3.21, 21.00 |
| cycled, stored | all classes | 20, 20 | 0.55 | 0.37 to 0.82 | real (A higher) | real (A higher) | cannot tell | cannot tell | 1.21, 2.72 |
| cycled, stored | in-grain | 40, 40 | 1.00 | 0.61 to 1.66 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 1.66 |
| cycled, stored | hairline | 40, 40 | 1.15 | 0.77 to 1.73 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 1.73 |
| cycled, stored | open | 40, 40 | 0.50 | 0.14 to 1.83 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 7.32 |
| cycled, stored | all classes | 40, 40 | 0.81 | 0.50 to 1.31 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 1.99 |
| cycled, stored | in-grain | 80, 80 | 1.08 | 0.75 to 1.53 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 1.53 |
| cycled, stored | hairline | 80, 80 | 1.03 | 0.77 to 1.38 | cannot tell | cannot tell | cannot tell | no matter | n/a, 1.38 |
| cycled, stored | open | 80, 80 | 0.19 | 0.13 to 0.27 | real (A higher) | real (A higher) | real (A higher) | real (A higher) | 3.66, 7.57 |
| cycled, stored | all classes | 80, 80 | 0.72 | 0.59 to 0.87 | real (A higher) | cannot tell | cannot tell | cannot tell | 1.15, 1.69 |

Every corrected number is corrected towards the dataset's published labels, not towards the truth.
<!-- end table -->

At the sections' own numbers of crops, the ratio of the initial and the cycled section for all classes together
is 2.20 with a range of 1.58 to 3.08, a real difference with the cycled section higher at all four tolerances
(corrected towards the dataset's published labels, not towards the truth). For in-grain cracks it is 4.78 with a
range of 1.35 to 16.96: a real difference at 10%, 20% and 30% and "cannot tell" at 50%. For hairline cracks it is
0.98 with a range of 0.59 to 1.64: "cannot tell" at all four. For open cracks the first draw of the initial section
gave no range, so the row has none. For the initial and the stored section, and for the cycled and the stored
section, all classes together, the answer at the sections' own numbers of crops is "cannot tell" at all four
tolerances (ratios 1.77 and 0.80, ranges 1.04 to 3.01 and 0.47 to 1.38); every one of these figures is corrected
towards the dataset's published labels, not towards the truth.

The figures in the paragraph above come from a single draw: the first of the 2,000 repeats of seed 1, as the analysis
plan (section 7, point 1) fixes it. For the initial and the cycled section, all classes together, that draw's range is
narrower than almost every other repeat's, so its answer is not what a reader should expect from a draw of that
size; the shares over the repeats, in the next table, are the expected answer. The score of Prediction 3 does not
change: the plan scores it on the median width of the range over the
2,000 repeats (section 5, point 5), not on this draw.

### How many crops would settle it

Over the 2,000 repeats, repeat `i` of one section with repeat `i` of the other, the share of repeats that gave each
of the three answers at each tolerance, at the sections' own numbers of crops and at 20, 40 and 80.

<!-- table: verdicts between sections, over the repeats -->
| Sections (A, B) | Crack class | Crops (A, B) | At 10%: real, no matter, cannot tell | At 20%: real, no matter, cannot tell | At 30%: real, no matter, cannot tell | At 50%: real, no matter, cannot tell |
| --- | --- | --- | --- | --- | --- | --- |
| initial, cycled | in-grain | 10, 11 | 7.0% / 0.0% / 93.0% | 5.6% / 0.0% / 94.4% | 4.9% / 0.0% / 95.1% | 3.4% / 0.0% / 96.6% |
| initial, cycled | hairline | 10, 11 | 3.2% / 0.0% / 96.8% | 2.3% / 0.0% / 97.7% | 1.6% / 0.0% / 98.4% | 1.4% / 0.0% / 98.7% |
| initial, cycled | open | 10, 11 | 5.5% / 0.0% / 94.5% | 4.9% / 0.0% / 95.1% | 4.7% / 0.0% / 95.3% | 4.1% / 0.0% / 95.9% |
| initial, cycled | all classes | 10, 11 | 7.0% / 0.0% / 93.0% | 4.3% / 0.0% / 95.7% | 2.8% / 0.0% / 97.3% | 1.1% / 0.1% / 98.8% |
| initial, cycled | in-grain | 20, 20 | 21.4% / 0.0% / 78.5% | 16.9% / 0.0% / 83.2% | 13.1% / 0.0% / 86.9% | 7.9% / 0.0% / 92.1% |
| initial, cycled | hairline | 20, 20 | 4.3% / 0.0% / 95.7% | 2.4% / 0.0% / 97.6% | 1.4% / 0.0% / 98.6% | 0.4% / 0.0% / 99.7% |
| initial, cycled | open | 20, 20 | 35.4% / 0.0% / 64.6% | 32.3% / 0.0% / 67.8% | 29.2% / 0.0% / 70.8% | 24.5% / 0.0% / 75.5% |
| initial, cycled | all classes | 20, 20 | 22.8% / 0.0% / 77.2% | 13.4% / 0.0% / 86.6% | 8.1% / 0.0% / 92.0% | 2.4% / 0.4% / 97.2% |
| initial, cycled | in-grain | 40, 40 | 38.4% / 0.0% / 61.6% | 29.3% / 0.0% / 70.7% | 22.9% / 0.0% / 77.1% | 12.0% / 0.0% / 88.0% |
| initial, cycled | hairline | 40, 40 | 4.8% / 0.0% / 95.2% | 1.8% / 0.0% / 98.3% | 0.6% / 0.0% / 99.4% | 0.1% / 6.6% / 93.4% |
| initial, cycled | open | 40, 40 | 82.0% / 0.0% / 18.0% | 77.0% / 0.0% / 22.9% | 70.4% / 0.0% / 29.6% | 59.6% / 0.0% / 40.4% |
| initial, cycled | all classes | 40, 40 | 48.3% / 0.0% / 51.7% | 29.1% / 0.0% / 70.9% | 16.0% / 0.2% / 83.9% | 2.6% / 2.8% / 94.6% |
| initial, cycled | in-grain | 80, 80 | 71.8% / 0.0% / 28.2% | 59.3% / 0.0% / 40.8% | 47.0% / 0.0% / 53.0% | 24.9% / 0.1% / 75.0% |
| initial, cycled | hairline | 80, 80 | 6.6% / 0.0% / 93.5% | 1.6% / 0.1% / 98.4% | 0.4% / 8.7% / 90.8% | 0.1% / 43.0% / 56.9% |
| initial, cycled | open | 80, 80 | 95.0% / 0.0% / 5.0% | 95.0% / 0.0% / 5.1% | 94.8% / 0.0% / 5.3% | 94.3% / 0.0% / 5.7% |
| initial, cycled | all classes | 80, 80 | 77.8% / 0.0% / 22.2% | 62.9% / 0.0% / 37.0% | 35.9% / 0.1% / 64.0% | 3.4% / 1.5% / 95.2% |
| initial, stored | in-grain | 10, 10 | 7.1% / 0.0% / 92.9% | 6.2% / 0.0% / 93.8% | 4.9% / 0.0% / 95.1% | 3.3% / 0.0% / 96.8% |
| initial, stored | hairline | 10, 10 | 4.1% / 0.0% / 95.9% | 3.1% / 0.0% / 96.9% | 2.5% / 0.0% / 97.5% | 1.4% / 0.0% / 98.6% |
| initial, stored | open | 10, 10 | 1.4% / 0.0% / 98.7% | 1.3% / 0.0% / 98.7% | 1.3% / 0.0% / 98.8% | 1.2% / 0.0% / 98.8% |
| initial, stored | all classes | 10, 10 | 1.7% / 0.0% / 98.4% | 1.1% / 0.0% / 98.9% | 0.5% / 0.0% / 99.5% | 0.3% / 0.1% / 99.6% |
| initial, stored | in-grain | 20, 20 | 14.8% / 0.0% / 85.3% | 11.8% / 0.0% / 88.2% | 9.6% / 0.0% / 90.5% | 5.9% / 0.0% / 94.1% |
| initial, stored | hairline | 20, 20 | 11.9% / 0.0% / 88.1% | 7.9% / 0.0% / 92.1% | 5.1% / 0.0% / 95.0% | 1.8% / 0.0% / 98.3% |
| initial, stored | open | 20, 20 | 8.9% / 0.0% / 91.0% | 8.0% / 0.0% / 92.0% | 7.0% / 0.0% / 93.0% | 5.8% / 0.0% / 94.3% |
| initial, stored | all classes | 20, 20 | 1.7% / 0.0% / 98.3% | 0.5% / 0.0% / 99.5% | 0.1% / 0.0% / 99.9% | 0.0% / 2.9% / 97.0% |
| initial, stored | in-grain | 40, 40 | 26.9% / 0.0% / 73.2% | 19.8% / 0.0% / 80.3% | 14.1% / 0.0% / 85.9% | 7.3% / 0.0% / 92.7% |
| initial, stored | hairline | 40, 40 | 21.6% / 0.0% / 78.4% | 11.5% / 0.0% / 88.5% | 4.9% / 0.0% / 95.1% | 1.3% / 2.5% / 96.2% |
| initial, stored | open | 40, 40 | 7.5% / 0.0% / 92.5% | 5.7% / 0.0% / 94.3% | 4.3% / 0.0% / 95.7% | 2.5% / 0.0% / 97.5% |
| initial, stored | all classes | 40, 40 | 1.4% / 0.0% / 98.7% | 0.3% / 0.0% / 99.8% | 0.1% / 2.4% / 97.5% | 0.0% / 47.7% / 52.3% |
| initial, stored | in-grain | 80, 80 | 59.1% / 0.0% / 40.9% | 44.1% / 0.0% / 55.9% | 30.6% / 0.0% / 69.5% | 12.3% / 0.1% / 87.6% |
| initial, stored | hairline | 80, 80 | 54.2% / 0.0% / 45.8% | 25.1% / 0.0% / 75.0% | 8.4% / 0.4% / 91.2% | 0.6% / 10.0% / 89.4% |
| initial, stored | open | 80, 80 | 4.5% / 0.0% / 95.5% | 1.5% / 0.0% / 98.6% | 0.5% / 0.5% / 99.0% | 0.2% / 5.5% / 94.3% |
| initial, stored | all classes | 80, 80 | 0.5% / 0.0% / 99.5% | 0.3% / 17.2% / 82.6% | 0.1% / 61.1% / 38.9% | 0.0% / 85.7% / 14.3% |
| cycled, stored | in-grain | 11, 10 | 3.5% / 0.0% / 96.5% | 3.0% / 0.0% / 97.0% | 2.6% / 0.0% / 97.4% | 1.8% / 0.0% / 98.2% |
| cycled, stored | hairline | 11, 10 | 2.2% / 0.0% / 97.8% | 1.7% / 0.0% / 98.3% | 1.2% / 0.0% / 98.8% | 0.5% / 0.0% / 99.5% |
| cycled, stored | open | 11, 10 | 7.0% / 0.0% / 93.0% | 6.0% / 0.0% / 94.0% | 5.5% / 0.0% / 94.5% | 4.5% / 0.0% / 95.5% |
| cycled, stored | all classes | 11, 10 | 10.8% / 0.0% / 89.1% | 7.3% / 0.0% / 92.7% | 5.3% / 0.0% / 94.8% | 2.6% / 0.1% / 97.3% |
| cycled, stored | in-grain | 20, 20 | 4.0% / 0.0% / 96.0% | 2.8% / 0.0% / 97.2% | 2.0% / 0.0% / 98.0% | 1.1% / 0.0% / 99.0% |
| cycled, stored | hairline | 20, 20 | 6.3% / 0.0% / 93.8% | 3.8% / 0.0% / 96.2% | 2.3% / 0.0% / 97.7% | 1.1% / 0.1% / 98.9% |
| cycled, stored | open | 20, 20 | 52.3% / 0.0% / 47.8% | 47.9% / 0.0% / 52.0% | 44.4% / 0.0% / 55.6% | 37.0% / 0.0% / 63.0% |
| cycled, stored | all classes | 20, 20 | 25.9% / 0.0% / 74.2% | 17.0% / 0.0% / 83.0% | 11.7% / 0.0% / 88.3% | 4.3% / 0.4% / 95.4% |
| cycled, stored | in-grain | 40, 40 | 4.7% / 0.0% / 95.3% | 2.5% / 0.0% / 97.5% | 1.4% / 0.0% / 98.6% | 0.4% / 0.0% / 99.6% |
| cycled, stored | hairline | 40, 40 | 6.3% / 0.0% / 93.7% | 2.5% / 0.0% / 97.5% | 1.3% / 0.0% / 98.7% | 0.2% / 1.4% / 98.4% |
| cycled, stored | open | 40, 40 | 67.3% / 0.0% / 32.8% | 63.6% / 0.0% / 36.4% | 60.6% / 0.0% / 39.5% | 55.4% / 0.0% / 44.6% |
| cycled, stored | all classes | 40, 40 | 53.8% / 0.0% / 46.2% | 36.2% / 0.0% / 63.8% | 20.8% / 0.0% / 79.2% | 5.3% / 1.9% / 92.8% |
| cycled, stored | in-grain | 80, 80 | 3.4% / 0.0% / 96.6% | 1.0% / 0.0% / 99.0% | 0.4% / 0.1% / 99.6% | 0.1% / 22.5% / 77.4% |
| cycled, stored | hairline | 80, 80 | 8.7% / 0.0% / 91.3% | 2.8% / 0.0% / 97.3% | 0.6% / 5.9% / 93.5% | 0.0% / 39.3% / 60.8% |
| cycled, stored | open | 80, 80 | 95.0% / 0.0% / 5.0% | 91.8% / 0.0% / 8.3% | 87.8% / 0.0% / 12.2% | 78.9% / 0.0% / 21.1% |
| cycled, stored | all classes | 80, 80 | 91.3% / 0.0% / 8.7% | 75.2% / 0.0% / 24.8% | 48.9% / 0.0% / 51.1% | 7.4% / 1.1% / 91.4% |

Shares of 2000 repeats, repeat i of one section with repeat i of the other.
Every corrected number is corrected towards the dataset's published labels, not towards the truth.
<!-- end table -->

At the sections' own numbers of crops "cannot tell" was the answer in at least 89.1% of the repeats in every row at
every tolerance. At 80 crops for each section, open cracks of the initial and the cycled section gave "real
difference" in 95.0% of the repeats at the tolerance of 10% and in 94.3% at 50%; all classes together of the initial
and the stored section gave "no difference that matters" in 0.0%, 17.2%, 61.1% and 85.7% of the repeats at 10%,
20%, 30% and 50%.

### The cost of acting on the verdict now

The costs are assumptions, not measurements: 20 for a wrong accept, 5 for a wrong reject and 1 for more imaging,
in one unit, given on the command line of the run and entering no score. The table is made from the first
draw at each section's own number of crops.

<!-- table: cost of acting on the verdict now (example costs) -->
| Sections (A, B) | Crack class | Tolerance | Chance the ratio is beyond the tolerance | Expected cost of accepting now | Expected cost of rejecting now | More imaging worth considering |
| --- | --- | --- | --- | --- | --- | --- |
| initial, cycled | in-grain | 10% | 99.5% | 19.89 | 0.03 | no |
| initial, cycled | in-grain | 20% | 98.9% | 19.79 | 0.05 | no |
| initial, cycled | in-grain | 30% | 98.4% | 19.68 | 0.08 | no |
| initial, cycled | in-grain | 50% | 97.2% | 19.45 | 0.14 | no |
| initial, cycled | hairline | 10% | 67.6% | 13.52 | 1.62 | yes |
| initial, cycled | hairline | 20% | 43.1% | 8.63 | 2.84 | yes |
| initial, cycled | hairline | 30% | 26.8% | 5.37 | 3.66 | yes |
| initial, cycled | hairline | 50% | 10.5% | 2.11 | 4.47 | yes |
| initial, cycled | all classes | 10% | 99.9% | 19.98 | 0.00 | no |
| initial, cycled | all classes | 20% | 99.8% | 19.96 | 0.01 | no |
| initial, cycled | all classes | 30% | 99.6% | 19.92 | 0.02 | no |
| initial, cycled | all classes | 50% | 98.5% | 19.70 | 0.07 | no |
| initial, stored | in-grain | 10% | 97.7% | 19.54 | 0.12 | no |
| initial, stored | in-grain | 20% | 95.5% | 19.10 | 0.22 | no |
| initial, stored | in-grain | 30% | 93.4% | 18.68 | 0.33 | no |
| initial, stored | in-grain | 50% | 89.3% | 17.86 | 0.53 | no |
| initial, stored | hairline | 10% | 85.0% | 17.01 | 0.75 | no |
| initial, stored | hairline | 20% | 72.0% | 14.40 | 1.40 | yes |
| initial, stored | hairline | 30% | 61.0% | 12.19 | 1.95 | yes |
| initial, stored | hairline | 50% | 44.2% | 8.85 | 2.79 | yes |
| initial, stored | all classes | 10% | 97.8% | 19.56 | 0.11 | no |
| initial, stored | all classes | 20% | 95.1% | 19.01 | 0.25 | no |
| initial, stored | all classes | 30% | 91.2% | 18.23 | 0.44 | no |
| initial, stored | all classes | 50% | 78.0% | 15.59 | 1.10 | yes |
| cycled, stored | in-grain | 10% | 89.9% | 17.98 | 0.51 | no |
| cycled, stored | in-grain | 20% | 80.8% | 16.15 | 0.96 | no |
| cycled, stored | in-grain | 30% | 72.6% | 14.52 | 1.37 | yes |
| cycled, stored | in-grain | 50% | 58.9% | 11.77 | 2.06 | yes |
| cycled, stored | hairline | 10% | 86.0% | 17.20 | 0.70 | no |
| cycled, stored | hairline | 20% | 73.7% | 14.74 | 1.32 | yes |
| cycled, stored | hairline | 30% | 63.1% | 12.61 | 1.85 | yes |
| cycled, stored | hairline | 50% | 46.5% | 9.30 | 2.68 | yes |
| cycled, stored | open | 10% | 95.7% | 19.15 | 0.21 | no |
| cycled, stored | open | 20% | 91.8% | 18.37 | 0.41 | no |
| cycled, stored | open | 30% | 88.2% | 17.65 | 0.59 | no |
| cycled, stored | open | 50% | 81.7% | 16.35 | 0.91 | no |
| cycled, stored | all classes | 10% | 80.5% | 16.10 | 0.97 | no |
| cycled, stored | all classes | 20% | 62.5% | 12.49 | 1.88 | yes |
| cycled, stored | all classes | 30% | 46.4% | 9.28 | 2.68 | yes |
| cycled, stored | all classes | 50% | 23.3% | 4.67 | 3.83 | yes |

Assumptions, not measurements: cost of a wrong accept 20, of a wrong reject 5, of more imaging 1, in one unit. From the first draw, at each section's own number of crops.

Every corrected number is corrected towards the dataset's published labels, not towards the truth.
<!-- end table -->

### Beside the score: the same with `--k 1`

Source: `results/section-verdicts-k1-log-t-initial-cycled-stored.json`, by the same command,
`errorbudget label-tables`, run record `results/runs/p3-verdicts-k1.run.json`. These tables do not score; the
marker of each ends with ", k 1". Its Prediction 3 table is in [`blind-labels.md`](blind-labels.md).

<!-- table: verdicts between sections, from the first draw, k 1 -->
| Sections (A, B) | Crack class | Crops (A, B) | Ratio B / A per unit of area | 95% range | At 10% | At 20% | At 30% | At 50% | Flips at (first, second) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| initial, cycled | in-grain | 10, 11 | 3.20 | 2.15 to 4.78 | real (B higher) | real (B higher) | real (B higher) | real (B higher) | 2.15, 4.78 |
| initial, cycled | hairline | 10, 11 | 0.87 | 0.58 to 1.30 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 1.73 |
| initial, cycled | open | 10, 11 | n/a | no range | cannot tell | cannot tell | cannot tell | cannot tell | no range |
| initial, cycled | all classes | 10, 11 | 1.62 | 1.28 to 2.05 | real (B higher) | real (B higher) | cannot tell | cannot tell | 1.28, 2.05 |
| initial, cycled | in-grain | 20, 20 | 2.03 | 1.08 to 3.84 | cannot tell | cannot tell | cannot tell | cannot tell | 1.08, 3.84 |
| initial, cycled | hairline | 20, 20 | 0.82 | 0.55 to 1.24 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 1.83 |
| initial, cycled | open | 20, 20 | 3.29 | 1.27 to 8.52 | real (B higher) | real (B higher) | cannot tell | cannot tell | 1.27, 8.52 |
| initial, cycled | all classes | 20, 20 | 1.48 | 1.06 to 2.06 | cannot tell | cannot tell | cannot tell | cannot tell | 1.06, 2.06 |
| initial, cycled | in-grain | 40, 40 | 1.49 | 0.96 to 2.32 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 2.32 |
| initial, cycled | hairline | 40, 40 | 0.67 | 0.48 to 0.93 | cannot tell | cannot tell | cannot tell | cannot tell | 1.07, 2.08 |
| initial, cycled | open | 40, 40 | 4.30 | 1.82 to 10.19 | real (B higher) | real (B higher) | real (B higher) | real (B higher) | 1.82, 10.19 |
| initial, cycled | all classes | 40, 40 | 1.37 | 0.96 to 1.96 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 1.96 |
| initial, cycled | in-grain | 80, 80 | 2.00 | 1.42 to 2.82 | real (B higher) | real (B higher) | real (B higher) | cannot tell | 1.42, 2.82 |
| initial, cycled | hairline | 80, 80 | 0.84 | 0.65 to 1.09 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 1.55 |
| initial, cycled | open | 80, 80 | 5.07 | 3.56 to 7.21 | real (B higher) | real (B higher) | real (B higher) | real (B higher) | 3.56, 7.21 |
| initial, cycled | all classes | 80, 80 | 1.57 | 1.31 to 1.88 | real (B higher) | real (B higher) | real (B higher) | cannot tell | 1.31, 1.88 |
| initial, stored | in-grain | 10, 10 | 1.49 | 0.78 to 2.86 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 2.86 |
| initial, stored | hairline | 10, 10 | 0.94 | 0.28 to 3.08 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 3.52 |
| initial, stored | open | 10, 10 | n/a | no range | cannot tell | cannot tell | cannot tell | cannot tell | no range |
| initial, stored | all classes | 10, 10 | 0.98 | 0.45 to 2.10 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 2.20 |
| initial, stored | in-grain | 20, 20 | 1.47 | 0.74 to 2.89 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 2.89 |
| initial, stored | hairline | 20, 20 | 0.70 | 0.42 to 1.16 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 2.38 |
| initial, stored | open | 20, 20 | 0.66 | 0.27 to 1.65 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 3.75 |
| initial, stored | all classes | 20, 20 | 0.81 | 0.59 to 1.11 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 1.68 |
| initial, stored | in-grain | 40, 40 | 1.44 | 0.92 to 2.23 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 2.23 |
| initial, stored | hairline | 40, 40 | 0.73 | 0.55 to 0.97 | cannot tell | cannot tell | cannot tell | cannot tell | 1.03, 1.80 |
| initial, stored | open | 40, 40 | 2.07 | 0.61 to 7.06 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 7.06 |
| initial, stored | all classes | 40, 40 | 1.07 | 0.73 to 1.57 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 1.57 |
| initial, stored | in-grain | 80, 80 | 1.88 | 1.43 to 2.46 | real (B higher) | real (B higher) | real (B higher) | cannot tell | 1.43, 2.46 |
| initial, stored | hairline | 80, 80 | 0.82 | 0.69 to 0.98 | cannot tell | cannot tell | cannot tell | no matter | 1.02, 1.45 |
| initial, stored | open | 80, 80 | 0.98 | 0.80 to 1.20 | cannot tell | cannot tell | no matter | no matter | n/a, 1.25 |
| initial, stored | all classes | 80, 80 | 1.06 | 0.93 to 1.19 | cannot tell | no matter | no matter | no matter | n/a, 1.19 |
| cycled, stored | in-grain | 11, 10 | 0.47 | 0.23 to 0.96 | cannot tell | cannot tell | cannot tell | cannot tell | 1.05, 4.41 |
| cycled, stored | hairline | 11, 10 | 1.08 | 0.37 to 3.13 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 3.13 |
| cycled, stored | open | 11, 10 | 0.10 | 0.00 to 70.91 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 6958.97 |
| cycled, stored | all classes | 11, 10 | 0.60 | 0.29 to 1.27 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 3.50 |
| cycled, stored | in-grain | 20, 20 | 0.72 | 0.45 to 1.17 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 2.24 |
| cycled, stored | hairline | 20, 20 | 0.85 | 0.48 to 1.50 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 2.10 |
| cycled, stored | open | 20, 20 | 0.20 | 0.11 to 0.38 | real (A higher) | real (A higher) | real (A higher) | real (A higher) | 2.63, 9.37 |
| cycled, stored | all classes | 20, 20 | 0.55 | 0.38 to 0.79 | real (A higher) | real (A higher) | cannot tell | cannot tell | 1.27, 2.62 |
| cycled, stored | in-grain | 40, 40 | 0.96 | 0.71 to 1.31 | cannot tell | cannot tell | cannot tell | no matter | n/a, 1.41 |
| cycled, stored | hairline | 40, 40 | 1.09 | 0.79 to 1.52 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 1.52 |
| cycled, stored | open | 40, 40 | 0.48 | 0.14 to 1.70 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 7.36 |
| cycled, stored | all classes | 40, 40 | 0.78 | 0.49 to 1.23 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 2.03 |
| cycled, stored | in-grain | 80, 80 | 0.94 | 0.69 to 1.28 | cannot tell | cannot tell | cannot tell | no matter | n/a, 1.45 |
| cycled, stored | hairline | 80, 80 | 0.98 | 0.75 to 1.28 | cannot tell | cannot tell | cannot tell | no matter | n/a, 1.33 |
| cycled, stored | open | 80, 80 | 0.19 | 0.14 to 0.26 | real (A higher) | real (A higher) | real (A higher) | real (A higher) | 3.85, 6.96 |
| cycled, stored | all classes | 80, 80 | 0.67 | 0.56 to 0.80 | real (A higher) | real (A higher) | cannot tell | cannot tell | 1.25, 1.77 |

Every corrected number is corrected towards the dataset's published labels, not towards the truth.
<!-- end table -->

<!-- table: verdicts between sections, over the repeats, k 1 -->
| Sections (A, B) | Crack class | Crops (A, B) | At 10%: real, no matter, cannot tell | At 20%: real, no matter, cannot tell | At 30%: real, no matter, cannot tell | At 50%: real, no matter, cannot tell |
| --- | --- | --- | --- | --- | --- | --- |
| initial, cycled | in-grain | 10, 11 | 14.8% / 0.0% / 85.3% | 12.0% / 0.0% / 88.0% | 9.6% / 0.0% / 90.4% | 5.8% / 0.0% / 94.2% |
| initial, cycled | hairline | 10, 11 | 3.5% / 0.0% / 96.5% | 1.8% / 0.0% / 98.2% | 1.1% / 0.0% / 99.0% | 0.4% / 0.1% / 99.6% |
| initial, cycled | open | 10, 11 | 18.9% / 0.0% / 81.1% | 17.1% / 0.0% / 83.0% | 15.6% / 0.0% / 84.4% | 12.8% / 0.0% / 87.2% |
| initial, cycled | all classes | 10, 11 | 8.9% / 0.0% / 91.1% | 4.8% / 0.0% / 95.3% | 2.6% / 0.0% / 97.4% | 1.2% / 0.4% / 98.4% |
| initial, cycled | in-grain | 20, 20 | 32.9% / 0.0% / 67.2% | 26.7% / 0.0% / 73.3% | 21.4% / 0.0% / 78.6% | 12.8% / 0.0% / 87.2% |
| initial, cycled | hairline | 20, 20 | 5.0% / 0.0% / 95.0% | 2.5% / 0.0% / 97.5% | 1.1% / 0.0% / 99.0% | 0.4% / 0.9% / 98.7% |
| initial, cycled | open | 20, 20 | 46.1% / 0.0% / 53.9% | 42.0% / 0.0% / 58.0% | 38.3% / 0.0% / 61.8% | 31.4% / 0.0% / 68.5% |
| initial, cycled | all classes | 20, 20 | 25.0% / 0.0% / 75.0% | 15.5% / 0.0% / 84.5% | 8.5% / 0.0% / 91.5% | 2.1% / 1.4% / 96.5% |
| initial, cycled | in-grain | 40, 40 | 48.6% / 0.0% / 51.4% | 39.4% / 0.0% / 60.6% | 31.6% / 0.0% / 68.3% | 18.1% / 0.0% / 81.8% |
| initial, cycled | hairline | 40, 40 | 5.1% / 0.0% / 94.8% | 1.9% / 0.0% / 98.1% | 0.4% / 0.4% / 99.2% | 0.0% / 16.7% / 83.3% |
| initial, cycled | open | 40, 40 | 90.3% / 0.0% / 9.7% | 87.3% / 0.0% / 12.8% | 83.3% / 0.0% / 16.7% | 73.7% / 0.0% / 26.4% |
| initial, cycled | all classes | 40, 40 | 52.4% / 0.0% / 47.5% | 31.7% / 0.0% / 68.3% | 16.6% / 0.4% / 83.0% | 3.1% / 2.5% / 94.4% |
| initial, cycled | in-grain | 80, 80 | 76.7% / 0.0% / 23.3% | 66.5% / 0.0% / 33.5% | 54.4% / 0.0% / 45.6% | 31.4% / 0.1% / 68.6% |
| initial, cycled | hairline | 80, 80 | 6.9% / 0.0% / 93.2% | 1.1% / 0.9% / 98.0% | 0.4% / 10.5% / 89.0% | 0.0% / 48.5% / 51.4% |
| initial, cycled | open | 80, 80 | 95.0% / 0.0% / 5.1% | 94.8% / 0.0% / 5.2% | 94.6% / 0.0% / 5.4% | 94.3% / 0.0% / 5.7% |
| initial, cycled | all classes | 80, 80 | 79.0% / 0.0% / 21.0% | 66.2% / 0.0% / 33.8% | 39.3% / 0.1% / 60.7% | 3.9% / 1.5% / 94.7% |
| initial, stored | in-grain | 10, 10 | 13.2% / 0.0% / 86.8% | 10.3% / 0.0% / 89.7% | 8.2% / 0.0% / 91.8% | 5.3% / 0.0% / 94.7% |
| initial, stored | hairline | 10, 10 | 5.5% / 0.0% / 94.5% | 3.1% / 0.0% / 96.9% | 1.6% / 0.0% / 98.4% | 0.4% / 0.3% / 99.3% |
| initial, stored | open | 10, 10 | 0.3% / 0.0% / 99.8% | 0.1% / 0.0% / 99.9% | 0.1% / 0.1% / 99.8% | 0.0% / 0.4% / 99.7% |
| initial, stored | all classes | 10, 10 | 1.1% / 0.0% / 98.9% | 0.4% / 0.0% / 99.6% | 0.1% / 0.0% / 99.9% | 0.1% / 1.3% / 98.7% |
| initial, stored | in-grain | 20, 20 | 26.4% / 0.0% / 73.6% | 20.1% / 0.0% / 79.9% | 15.4% / 0.0% / 84.5% | 9.0% / 0.0% / 91.0% |
| initial, stored | hairline | 20, 20 | 16.8% / 0.0% / 83.2% | 9.2% / 0.0% / 90.8% | 4.7% / 0.0% / 95.3% | 1.1% / 0.7% / 98.2% |
| initial, stored | open | 20, 20 | 1.8% / 0.0% / 98.2% | 0.9% / 0.0% / 99.1% | 0.5% / 0.0% / 99.5% | 0.2% / 0.1% / 99.8% |
| initial, stored | all classes | 20, 20 | 1.4% / 0.0% / 98.6% | 0.3% / 0.0% / 99.7% | 0.1% / 0.1% / 99.8% | 0.0% / 14.1% / 85.9% |
| initial, stored | in-grain | 40, 40 | 41.1% / 0.0% / 58.9% | 31.4% / 0.0% / 68.7% | 22.8% / 0.0% / 77.3% | 12.6% / 0.0% / 87.4% |
| initial, stored | hairline | 40, 40 | 29.1% / 0.0% / 70.9% | 13.8% / 0.0% / 86.3% | 5.0% / 0.1% / 94.9% | 0.5% / 6.3% / 93.1% |
| initial, stored | open | 40, 40 | 4.3% / 0.0% / 95.7% | 2.5% / 0.0% / 97.5% | 1.2% / 0.0% / 98.8% | 0.4% / 0.8% / 98.8% |
| initial, stored | all classes | 40, 40 | 0.7% / 0.0% / 99.3% | 0.2% / 0.0% / 99.8% | 0.1% / 12.1% / 87.8% | 0.0% / 62.9% / 37.1% |
| initial, stored | in-grain | 80, 80 | 69.0% / 0.0% / 31.0% | 54.1% / 0.0% / 45.9% | 40.6% / 0.0% / 59.5% | 17.6% / 0.1% / 82.3% |
| initial, stored | hairline | 80, 80 | 65.9% / 0.0% / 34.1% | 33.1% / 0.1% / 66.9% | 10.0% / 0.4% / 89.6% | 0.4% / 11.9% / 87.6% |
| initial, stored | open | 80, 80 | 4.7% / 0.1% / 95.3% | 2.0% / 0.5% / 97.5% | 0.9% / 2.9% / 96.2% | 0.1% / 11.2% / 88.7% |
| initial, stored | all classes | 80, 80 | 0.6% / 0.0% / 99.4% | 0.3% / 30.0% / 69.7% | 0.1% / 69.5% / 30.5% | 0.0% / 86.0% / 14.1% |
| cycled, stored | in-grain | 11, 10 | 1.3% / 0.0% / 98.7% | 0.7% / 0.0% / 99.3% | 0.4% / 0.0% / 99.6% | 0.2% / 0.3% / 99.5% |
| cycled, stored | hairline | 11, 10 | 1.9% / 0.0% / 98.1% | 1.0% / 0.0% / 99.0% | 0.4% / 0.1% / 99.5% | 0.2% / 0.4% / 99.4% |
| cycled, stored | open | 11, 10 | 17.2% / 0.0% / 82.8% | 15.3% / 0.0% / 84.7% | 13.3% / 0.0% / 86.8% | 10.2% / 0.0% / 89.8% |
| cycled, stored | all classes | 11, 10 | 12.8% / 0.0% / 87.2% | 8.0% / 0.0% / 92.0% | 5.0% / 0.0% / 95.0% | 1.9% / 0.8% / 97.3% |
| cycled, stored | in-grain | 20, 20 | 2.1% / 0.0% / 98.0% | 1.0% / 0.0% / 99.0% | 0.4% / 0.0% / 99.7% | 0.1% / 0.9% / 99.1% |
| cycled, stored | hairline | 20, 20 | 5.8% / 0.0% / 94.3% | 2.9% / 0.0% / 97.0% | 1.3% / 0.0% / 98.7% | 0.4% / 1.4% / 98.2% |
| cycled, stored | open | 20, 20 | 62.8% / 0.0% / 37.2% | 58.5% / 0.0% / 41.5% | 54.3% / 0.0% / 45.8% | 47.3% / 0.0% / 52.8% |
| cycled, stored | all classes | 20, 20 | 31.8% / 0.0% / 68.3% | 20.8% / 0.0% / 79.3% | 12.2% / 0.1% / 87.8% | 3.3% / 1.6% / 95.1% |
| cycled, stored | in-grain | 40, 40 | 3.6% / 0.0% / 96.4% | 1.7% / 0.0% / 98.3% | 0.7% / 0.1% / 99.3% | 0.1% / 4.6% / 95.3% |
| cycled, stored | hairline | 40, 40 | 6.7% / 0.0% / 93.3% | 2.5% / 0.0% / 97.5% | 0.8% / 0.1% / 99.2% | 0.0% / 13.1% / 87.0% |
| cycled, stored | open | 40, 40 | 72.2% / 0.0% / 27.8% | 69.6% / 0.0% / 30.4% | 66.8% / 0.0% / 33.1% | 62.6% / 0.0% / 37.4% |
| cycled, stored | all classes | 40, 40 | 61.7% / 0.0% / 38.4% | 41.5% / 0.0% / 58.5% | 23.9% / 0.1% / 76.0% | 5.8% / 1.8% / 92.5% |
| cycled, stored | in-grain | 80, 80 | 3.7% / 0.0% / 96.3% | 0.9% / 0.1% / 99.1% | 0.1% / 5.1% / 94.8% | 0.0% / 39.0% / 61.1% |
| cycled, stored | hairline | 80, 80 | 10.1% / 0.0% / 90.0% | 2.3% / 0.5% / 97.2% | 0.5% / 12.6% / 87.0% | 0.1% / 49.5% / 50.4% |
| cycled, stored | open | 80, 80 | 96.7% / 0.0% / 3.4% | 94.1% / 0.0% / 5.9% | 89.9% / 0.0% / 10.1% | 81.5% / 0.0% / 18.5% |
| cycled, stored | all classes | 80, 80 | 92.7% / 0.0% / 7.3% | 79.0% / 0.0% / 20.9% | 53.9% / 0.0% / 46.1% | 8.0% / 1.0% / 91.0% |

Shares of 2000 repeats, repeat i of one section with repeat i of the other.
Every corrected number is corrected towards the dataset's published labels, not towards the truth.
<!-- end table -->

<!-- table: cost of acting on the verdict now (example costs), k 1 -->
| Sections (A, B) | Crack class | Tolerance | Chance the ratio is beyond the tolerance | Expected cost of accepting now | Expected cost of rejecting now | More imaging worth considering |
| --- | --- | --- | --- | --- | --- | --- |
| initial, cycled | in-grain | 10% | 100.0% | 20.00 | 0.00 | no |
| initial, cycled | in-grain | 20% | 100.0% | 19.99 | 0.00 | no |
| initial, cycled | in-grain | 30% | 99.9% | 19.99 | 0.00 | no |
| initial, cycled | in-grain | 50% | 99.9% | 19.97 | 0.01 | no |
| initial, cycled | hairline | 10% | 70.6% | 14.11 | 1.47 | yes |
| initial, cycled | hairline | 20% | 44.2% | 8.84 | 2.79 | yes |
| initial, cycled | hairline | 30% | 25.3% | 5.06 | 3.73 | yes |
| initial, cycled | hairline | 50% | 8.3% | 1.66 | 4.59 | yes |
| initial, cycled | all classes | 10% | 99.7% | 19.95 | 0.01 | no |
| initial, cycled | all classes | 20% | 99.0% | 19.81 | 0.05 | no |
| initial, cycled | all classes | 30% | 96.8% | 19.37 | 0.16 | no |
| initial, cycled | all classes | 50% | 76.7% | 15.34 | 1.16 | yes |
| initial, stored | in-grain | 10% | 92.6% | 18.53 | 0.37 | no |
| initial, stored | in-grain | 20% | 84.3% | 16.86 | 0.79 | no |
| initial, stored | in-grain | 30% | 74.2% | 14.83 | 1.29 | yes |
| initial, stored | in-grain | 50% | 50.5% | 10.09 | 2.48 | yes |
| initial, stored | hairline | 10% | 79.3% | 15.87 | 1.03 | yes |
| initial, stored | hairline | 20% | 62.3% | 12.46 | 1.89 | yes |
| initial, stored | hairline | 30% | 49.1% | 9.82 | 2.54 | yes |
| initial, stored | hairline | 50% | 31.8% | 6.37 | 3.41 | yes |
| initial, stored | all classes | 10% | 73.3% | 14.66 | 1.34 | yes |
| initial, stored | all classes | 20% | 52.4% | 10.48 | 2.38 | yes |
| initial, stored | all classes | 30% | 37.4% | 7.49 | 3.13 | yes |
| initial, stored | all classes | 50% | 20.2% | 4.04 | 3.99 | yes |
| cycled, stored | in-grain | 10% | 98.8% | 19.76 | 0.06 | no |
| cycled, stored | in-grain | 20% | 97.5% | 19.51 | 0.12 | no |
| cycled, stored | in-grain | 30% | 96.0% | 19.21 | 0.20 | no |
| cycled, stored | in-grain | 50% | 91.7% | 18.34 | 0.42 | no |
| cycled, stored | hairline | 10% | 80.3% | 16.06 | 0.99 | no |
| cycled, stored | hairline | 20% | 63.7% | 12.75 | 1.81 | yes |
| cycled, stored | hairline | 30% | 50.5% | 10.11 | 2.47 | yes |
| cycled, stored | hairline | 50% | 32.5% | 6.51 | 3.37 | yes |
| cycled, stored | open | 10% | 98.6% | 19.71 | 0.07 | no |
| cycled, stored | open | 20% | 97.2% | 19.45 | 0.14 | no |
| cycled, stored | open | 30% | 96.0% | 19.20 | 0.20 | no |
| cycled, stored | open | 50% | 93.8% | 18.76 | 0.31 | no |
| cycled, stored | all classes | 10% | 94.5% | 18.89 | 0.28 | no |
| cycled, stored | all classes | 20% | 88.5% | 17.70 | 0.57 | no |
| cycled, stored | all classes | 30% | 81.6% | 16.33 | 0.92 | no |
| cycled, stored | all classes | 50% | 65.1% | 13.02 | 1.75 | yes |

Assumptions, not measurements: cost of a wrong accept 20, of a wrong reject 5, of more imaging 1, in one unit. From the first draw, at each section's own number of crops.

Every corrected number is corrected towards the dataset's published labels, not towards the truth.
<!-- end table -->
