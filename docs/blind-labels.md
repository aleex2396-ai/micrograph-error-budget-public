# Blind labels

Study 3 corrects a section's crack total with a few crops labelled by hand. The crops are picked at
random, more often where a model sees cracks, and labelled without knowing which section they come
from. This page says how the picking, the hiding and the weighting back work. **The numbers that
drive it (where the groups are cut, how many crops each section and group gets) are chosen by a
fixed rule, described under "How the plan is chosen"; that rule was run once on the real map files, on 19 December 2026 (`results/plan.json`).** The code is tested on built examples. The results of the final run on these pages are under "Result of Prediction 1" and "Result of Prediction 3 and the corrected totals" below, each table printed from its recorded file by a command.

## The frame

The frame of a section is every square crop of one size that lies wholly inside the chosen
coatings (top, bottom or both). A coating spans a range of rows and every column of the section's
whole image. Squares are laid from the coating's first row and the left edge, side by side without
overlap; a strip too narrow for a whole square is left out. Every crop in the frame can be picked.

The crop size should divide 1,024, the side of the window the model reads. A size that does not
divide it is refused when the section is mapped if some crop then fits whole in no window; it is
not refused otherwise, so choose a divisor.

## Groups, odds and weights

1. **Score.** A model reads the whole section. A crop's score is the share of its pixels the model
   marks as any crack class.
2. **Group.** Cut points, given as input, split the scores. A crop's group is the number of cut
   points its score is at or above, so a score exactly on a cut goes to the upper group and a score
   of zero goes to group 0.
3. **Draw.** Inside each group, a simple random sample without replacement, from a seed. The number
   taken from each group is also an input.
4. **Odds and weight.** A picked crop's odds are the number taken from its group over the number in
   it. Its weight is one over its odds: a crop picked at odds of one in twenty stands for twenty crops.

**Crops where the model marks nothing stay in the frame with odds above zero.** They sit in group 0,
and group 0 must be given at least one crop to take. If they were left out, cracks the model misses
would never be labelled, and the total could not be corrected for them. The draw refuses any plan that
gives a group that holds crops no odds at all.

**The estimate.** The sum of each picked crop's value times its weight is an unbiased estimate of
the total of that value over the whole frame: the average over many draws is the true total. The
test builds a population of 1,000 values in three groups, one of them all zeros, takes unequal numbers
from each, and checks that the average of 4,000 estimates is within four standard errors of the true
total, while the same picks with one common weight miss it by far more.

## What the export hides

The picked crops are written as 8-bit greyscale PNG files named `crop-0001.png`, `crop-0002.png`, and so
on. The numbering is shuffled from a seed, so a number says nothing about section, coating, place or
group. A file holds the picture and nothing else: no text, creation time, camera or other extra block.
All the crops are in one folder, with every section together. A test reads the written files and finds
no such block and no section name.

A separate **key** (`key.json`, written outside the folder of pictures, never inside it) maps each name
back to section, coating, row, column, size, group, odds and weight. Whoever labels does not see it.

What the export cannot hide is the picture itself. Sections differ in brightness and noise, and the
pixels are exactly the image's. If a person can tell sections apart by looking, the labelling is only
as blind as that.

## Labels

For `crop-0001.png`, the label is `crop-0001-label.png` in the same folder: **the crop itself, in
colour, with the cracks painted over in pure colour**, which is what ImageJ writes when the macro
`tools/label-crops.ijm` is used (steps in [`labelling-protocol.md`](labelling-protocol.md)). There is
one form only. A pixel is painted if one channel is at 200 or more and the other two at 60 or less:
red is an in-grain crack, green a hairline crack, blue an open crack, the order of the classes
elsewhere in this repository. Every other pixel must be grey (three equal channels) and within 2 of
the crop's own value, so the reader needs the crop picture beside its label. A pixel carries one
class; there is no way to give it two. A label identical to its crop, in grey or in colour, means no
crack in that crop.

Anything else is refused. A picture of the wrong size or type (a crop that is not 8-bit greyscale, a
label that is not RGB or greyscale) is refused with the file and the size or type it has. A wrong
pixel (a smoothed edge, another colour, or a label painted on a different crop) is refused with the
file, how many pixels are wrong and the first one (`x`, `y`, counted from 0 at the top left). A crop
with no label file is reported as missing, and `weighted_totals` computes no total until every crop has
one, because a total from some of the crops would be too small; the correction below works from the
labels there are and says how many.

Each label is measured as the model's marks are, converted with the section's pixel size, multiplied by
the crop's weight and added up. The result is the estimated total crack area (nm squared) and length
(nm) over the whole frame, per section and class, with the number of crops behind it.

## How the plan is chosen

`errorbudget plan --crops 60 --coatings top bottom --sections initial cycled stored` chooses the cut
points and the crops per group by a rule fixed before any hand label exists (issue 12), and writes
`results/plan.json`: a plan in the form `pick` reads, with the table behind the choice.

**What stands in for the hand label.** The share of each crop the model marks as any class, read from
the map files. It exists for every crop of every section and coating; the published labels do not,
so the design never uses them to choose.

**Candidates.** A cell is one coating of one section, a group is a score range and a stratum is one
group of one cell. Groups are made by the share marked: crops marked nowhere are one group, and the
marked ones are cut at one quantile (0.5, 0.7, 0.8 or 0.9) or at two (0.5 and 0.8, 0.5 and 0.9, 0.7
and 0.9) of the section's marked crops (both coatings together). Crops per group are given in
proportion to the group's size, equally, or in proportion to size times the spread (standard
deviation) of the stand-in in the group (Neyman). In every way each group that holds crops gets at
least 2 (all of them if it holds fewer) and at most as many as it holds, and a cell's numbers add up
to the cell's share. That makes 7 x 3 = 21 candidates; a candidate whose groups need more crops than
a cell has is set aside, with the reason in the table.

**How the total is divided.** The total number of crops is divided equally between the sections (the
sections named first get the odd crop), and each section's share between its coatings in proportion
to the crops each coating holds in the frame (largest remainder, ties to the top coating); this is
the same for every candidate.

**The rule.** For each candidate and section, the predicted relative standard error of the total
any-class area is the square root of the sum over strata of N (N - n) / n times the variance of the
values in the stratum (N crops, n taken; the formula for a sample without replacement), over the
stand-in's total. The candidate with the smallest value at its worst section is chosen. A tie (equal
to 9 digits) goes to the candidate with fewer groups, and then to the one that comes first in the
order above: cut choices as listed, within them proportional, equal, Neyman. The formula is checked
by 2,000 draws through `crops.draw` and `crops.estimate`, per section, for the chosen plan; if the
standard error of the draws differs from the formula's by more than 10%, the command fails and the
reason is recorded.

**Reported beside every candidate, never used to choose.** The same figure for the open-crack
stand-in (the share the model marks as open); plain random sampling of the same number of crops with
no groups, for the any-class and the open stand-in (so "groups against plain random, for open
cracks, per section" can be read from this one file); and, for the top coating of the initial and the
cycled sections only, the figure for the published labels over the crops those labels cover whole,
with each group keeping its odds, next to the model's figure for the same crops. The published labels
of the stored section are never read. This holds for the sampling plan; the final run reads them for the three
uses named in [`analysis-plan.md`](analysis-plan.md), section 2.

**Where the issue left a choice open, this is the reading taken.** A crop is covered by the published
labels if one labelled tile holds it whole. The cut points are numbers: the smallest score above
zero (which parts the unmarked crops) and the quantiles (linear interpolation) of the scores above
zero; cuts that coincide count once, and a group that is then empty takes no crops. The "groups" of a
tie are the groups that hold crops, summed over sections. Plan seeds: `--seed` (default 0) is the
plan's seed for `pick` and the seed of the simulated draws.

**The form `pick` reads.** `take` may be one list for the section (all coatings drawn together) or,
as `plan` writes it, one list for each coating, so a coating is drawn on its own with the section's
cut points. `pick` also accepts the results file `plan.json` itself as the plan.

## Correcting the total with the labels

`errorbudget correct initial --k 1 --method t --labels results/blind/crops --key results/blind/key.json`
reads the labels, the key and `results/map-initial.json`, and writes `correct-initial.json` into the results folder.
Nothing here says which `k` or which range method the final run uses (the analysis plan, [`analysis-plan.md`](analysis-plan.md), does): both have to be given
(`--method` is `t`, `log-t` or `rescaled-bootstrap`; `--seed` and `--draws` matter to the last only),
and both 0 and 1 work for `k`. The command has not been run on the real labels; it is tested on
built populations and built label folders only (`tests/test_correct.py`).

**The estimate.** For one coating of a section and one class (in-grain, hairline, open, or any of
them):

```
estimate = k x (the model's total over every crop of the coating)
           + sum over the labelled crops of  weight x (label - k x model)
```

The weight of a crop is one over its odds, as the key says. The model's mark of a crop is the share
the map file gives, times the crop's pixels. Totals are areas in nm squared (marked pixels times the
section's pixel size squared); the map holds no length, so no length is corrected. `k = 0` ignores the
model and is the weighted total of the labels that `weighted_totals` gives. `k = 1` takes the model's
total and adds the weighted difference between label and model, so a model that marks a steady share
of every label is brought back to the truth while the model alone stays off. A section's total is the
sum of its coatings'; so is its model total. A key that holds only some of the coatings the map
holds (one coating, say) gives the totals of those coatings and no section total: the section's
entries then carry no estimate, and their status begins "no section total" and names the coatings.

**The variance.** Worked group by group, as the crops were drawn (each coating on its own, without
replacement), and never pooled across groups. A group of N crops in the frame, of which n are
labelled, with s squared the sample variance of d = label - k x model over those n, adds
N squared x (1 - n / N) x s squared / n. A coating's variance is the sum over its groups, and a
section's is the sum over its coatings, so the variances are added. The size N of a group is its
picks in the key over their odds; the command refuses a key whose odds do not make whole groups that
add up to the number of crops of that coating in the map file. A draw made over both coatings
together is not supported, and such a key is normally refused by this test.

**The range.** It is made by one of three methods, named with `--method`, which has no default. This
page describes them and recommends none: which one the analysis uses is fixed in the analysis plan
before Prediction 1 (see [`analysis-plan.md`](analysis-plan.md), section 3, and [`checks.md`](checks.md)) is scored, and the count under "How often a range
holds the truth" is what it is scored with. The estimate, the variance and the groups are the same
under all three; only the range around the estimate differs.

- **`t`.** `estimate +/- t x standard error`, Student's t at 95%. The degrees of freedom are those of
  Satterthwaite's approximation over the groups: (the sum of the group terms) squared over the sum of
  (term squared over n - 1), and the output says so. It is not held at zero: with few labels the lower
  end can be below it.
- **`log-t`.** Student's t on the logarithm of the estimate, with the same degrees of freedom. The
  standard error of the logarithm is the standard error over the estimate (the delta method), so the
  range is `estimate x exp(-/+ t x standard error / estimate)`: the lower end is never below zero, the
  range is lopsided to the upper side, and the estimate sits at its geometric middle. An estimate at or
  below zero has no logarithm: it gives no range, and the status says why. When t x standard error /
  estimate is above 700 the upper end is not a number a computer holds: the range is then unbounded
  above, with a lower end of 0, and the status says "unbounded above". In the results file the upper end
  is `null` and `unbounded_above` is `true` (JSON has no infinity), and the printed table says "no
  upper end". It still holds any truth at or above its lower end.
- **`rescaled-bootstrap`** (Rao and Wu). In each group of N crops in the frame of which n are labelled,
  n - 1 of the labelled crops are drawn with replacement; the group's mean in that replicate is the
  labelled mean plus sqrt(1 - n/N) times the drawn mean's distance from it. Drawing n - 1 makes the
  variance of the drawn mean s squared over n, and the factor sqrt(1 - n/N) squares to the
  finite-population factor, so a group's replicate total has the variance N squared x (1 - n/N) x s
  squared / n, the term used above. A replicate of a total is `k` x the model's total plus its groups'
  replicate totals, and the range is the 2.5th and 97.5th percentiles of 2,000 replicates (`--draws`
  changes the number). It is seeded (`--seed`, default 0): the same seed gives the same range, and each
  total of a run (every coating and class, and the section) has a seed of its own made from it. With 2
  or 3 labelled crops in a group a replicate takes only a few distinct values, so the ends of the range
  are then the same for many seeds.

A group labelled whole adds no variance and no degrees of freedom, whatever its size. **When every
group is labelled whole the range has no width** and the status is "ok". **When the variance is zero
while some group is not labelled whole there is no range:** the labelled crops show no spread, and that
is not known to be a width of zero. The status reads
`no spread among the labelled crops: the width is not known to be zero`. It happens when:

- the model equals the labels on the labelled crops (for the `k` given); or
- `k` = 0 and no labelled crop shows that class (every label is 0);

and, more generally, whenever label - `k` x model is the same on every labelled crop of each group.
In the count below it is a repeat with no range.

**Missing labels.** The crops were shuffled before labelling, so the labelled part of a group is still
a random part of it. A group is worked from the crops that are labelled, as if they were the sample:
its mean difference stands for N crops, and the output gives, beside each group, the crops in the
frame, the number drawn, and the number used. With every label present this is the weight of the key.
A group with one labelled crop (and more in the frame) still gives a total, but no range, and neither
does any total that holds it: the range reads "not enough labels", never a width of zero. A group with
no labelled crop gives no total either, and neither does any total that holds it.

## How often a range holds the truth

`errorbudget coverage <population> --crops 60 --k 1 --method t --repeats 2000 --seed 0 --cuts 0.7 0.9 --allocation neyman` counts how
often each range holds the true total, on a population where the truth is known for every crop. It
scores nothing and chooses nothing: `--crops`, `--k`, `--method`, `--repeats`, `--cuts` and
`--allocation` have no default (the values above only show the form); `--seed` defaults to 0 and is always
written into the recorded command (`--draws`, for the bootstrap, defaults to 2,000; `--coating` names one
coating when the file holds both), and the result is written through the results file to `results/coverage-<file>-<method>-...json`.

**The population** is either a `draw-map` results file ([`drawn-cracks.md`](drawn-cracks.md)) or a
plain table: a JSON file `{"crops": [{"truth": ..., "model": ..., "score": ...}, ...]}`, one row for
each crop. From a `draw-map` file, for each crop: the truth is the area of the drawn cracks in it
(`truth_area_px`), the model's value is the area the model marks after the drawing minus before
(`marked_difference_px`), and the score the groups are cut on is the area the model marks after the
drawing (`marked_after_px`), all in pixels. The stored section is not read.

**One repeat.** The groups and the crops taken from each are made as `errorbudget plan` makes them
for one coating, by the same functions: the crops with a score above zero are cut at their smallest
score and at the quantiles given by `--cuts`, the crops with a score of zero are a group of their own,
and the crops asked are shared by the allocation given by `--allocation` (`proportional`, `equal` or
`neyman`, as in `plan`) with at least 2 in a group. The rule is written into the recorded command and
the result, and the plan's own function does the sharing. The plan's rule falls back to sharing by
group size when the crops asked exceed what the groups with a spread can hold, and the result reports
the crops per group actually used. The groups depend on the scores only, so they are made once. Then the crops are drawn from each group
without replacement, the truth of the drawn crops stands for their labels, and the corrected estimate
and range are worked out as `correct` does, for the `k` and the method given. Repeat `i` is drawn with
the seed made from `--seed` and `i`.

**Uncorrected** is the model's values standing in for the labels: the same weighted estimate and
range of the same drawn crops, with the model's value of each where the label would be, and `k` = 0.
It is what one reports when the model is trusted and only the sampling is counted. (With `k` = 1 the
model's values would leave nothing to estimate, since each difference between "label" and model would
be zero.)

**What is counted**, for corrected and for uncorrected:

- the share of repeats whose range holds the true total (lower end at or below it, upper end at or
  above it), with the Monte Carlo error sqrt(p (1 - p) / R) of that share over R repeats;
- the share of repeats that gave no range, and the reasons, counted apart: a repeat with no range
  counts as **not** holding the truth, so the share above is out of all R repeats;
- the share of repeats whose range is unbounded above (no upper end, see `log-t`), reported apart: such
  a range holds the truth when its lower end is at or below it, so it is counted among those that hold;
- the median and the 90th percentile of the width of the range (upper minus lower) as a ratio to the
  true total, over the repeats that gave a range. An unbounded width counts as larger than any number,
  and the percentile is found by linear interpolation between ranks: when the rank it needs falls on an
  unbounded width, or between an unbounded width and another width, the result file and the printed
  count give the word "unbounded" in its place, and when it falls on, or between, numbers they give a
  number. No figure is ever NaN.

The command was run on 20 December 2026 on six development populations (`draw-map --seed 0`, the initial and
cycled sections, three shares each); what they were used for is said in [`analysis-plan.md`](analysis-plan.md), sections 3
and 9, and their figures are not reported on this page. Whether a method holds the truth as often as it claims was
scored by the final run on twelve other populations; the result is under "Result of Prediction 1" below. The
command is tested on built populations (`tests/test_coverage.py`).

## How the counts of Prediction 1 are pooled and what passes

The count above is written once for each population. Prediction 1 is scored from twelve of them, and
`errorbudget prediction-1` does the pooling and the pass test the analysis plan fixes
([`analysis-plan.md`](analysis-plan.md), section 3, point 6). It reads the twelve count files by the names
`coverage` gives them (sections initial and cycled, shares 0.0005, 0.0025 and 0.01, population seeds 1 and
2, each with `--method log-t --k 0 --crops 10 --cuts 0.7 0.9 --allocation neyman --repeats 2000 --seed 1`),
writes `prediction-1.json` through the recorder and prints one line for each share and the verdict.

- **Pooling.** At each share the four files (2 sections by 2 seeds, 2,000 repeats each) are pooled: the
  repeats whose range held the true total are added up, the repeats are added up, and the pooled share is
  the first over the second, never a mean of the files' shares. A repeat with no range has already been
  counted as not holding the truth and a range with no upper end as holding it; both are added up
  and shown apart.
- **Pass.** A share passes when the corrected pooled share is from 0.92 to 0.98, both ends included, and
  the uncorrected one is below 0.80, compared as exact fractions of the repeats, never rounded first. The
  prediction is met when all three shares pass. The result names, for a share that fails, which half failed.
- **Refusals.** The command refuses, with a sentence that names the file and the field, a count made with any
  other method, `k`, number of crops, cuts, allocation, number of repeats or seed; a population of the
  development seed 0, of another seed or share, or of the stored section; a count of a run that did not
  finish or that was changed after it was written; two hashes for one population; counts whose populations record different coatings; a combination given
  twice or missing; and any number of files but twelve. It writes nothing then, so that a refusal does not use
  up the one scoring; and it refuses to write `prediction-1.json` when that file is there, because the
  prediction is scored once.
- **Beside, never scoring.** Counts of the other settings the plan shows beside the score (`--k 1`, the
  methods `t` and `rescaled-bootstrap`, 20 and 40 crops), when they are found by their names, and each
  section alone, are pooled the same way and shown in apart tables. They are never judged and cannot change
  the verdict. A median width over the true total cannot be pooled from the files (each holds only its own
  repeats' median), so each file's own is shown.
- **Tables.** `errorbudget prediction-1-tables` writes the tables of the result as Markdown from
  `prediction-1.json` and nothing else, as `result-tables` does for the image-quality pages; no figure is typed.

The command is tested on built count files (`tests/test_prediction1.py`). It was run once on the twelve
recorded counts on 20 December 2026; the result is in the next section.

## Result of Prediction 1

**Prediction 1 is not met: 2 of the 3 shares pass.** The corrected range held the true total in 92% to 98%
of repeats at all three shares. The uncorrected range held it in less than 80% at two of them, 0.0025 and
0.01, and in 88.8% at the share 0.0005: the share 0.0005 fails, on the uncorrected half.

**Where it comes from.** One run, `errorbudget prediction-1`, at commit `46f8be9`, exit code 0, working tree
clean at the start and at the end, started on 20 December 2026 at 14:40:07 and ended at 14:40:19 (laptop time).
Its output is `results/prediction-1.json`; its run record is `results/runs/p1-score.run.json`. It pools the
twelve recorded counts by the rule of [`analysis-plan.md`](analysis-plan.md), section 3, point 6: the pass marks
are 92% to 98% for the corrected range (both ends included) and below 80% for the uncorrected one, and the
prediction is met only if all three shares pass. Both files are outside Git, like all results. The scoring was
made once and has not been repeated.

### Scored: pooled at each share

Source: `result.scored.shares[].pooled` in `results/prediction-1.json`; each row pools four files (two sections
and two population seeds, 2,000 repeats each). **Scoring.**

<!-- table: prediction 1, scored, pooled at each share -->
| Share | Repeats | Corrected holds | Corrected share | Corrected no range | Corrected unbounded | Uncorrected holds | Uncorrected share | Uncorrected no range | Uncorrected unbounded | Passes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0.0005 | 8000 | 7604 | 95.1% | 179 | 0 | 7101 | 88.8% | 381 | 1 | no (uncorrected) |
| 0.0025 | 8000 | 7710 | 96.4% | 0 | 0 | 5512 | 68.9% | 1 | 0 | yes |
| 0.01 | 8000 | 7703 | 96.3% | 0 | 0 | 1845 | 23.1% | 0 | 0 | yes |
| Prediction 1 |  |  |  |  |  |  |  |  |  | not met |
<!-- end table -->

At the share 0.0005 the corrected range held the true total in 7604 of 8000 repeats (95.1%) and the uncorrected
range in 7101 (88.8%); at 0.0025 in 7710 (96.4%) and 5512 (68.9%); at 0.01 in 7703 (96.3%) and 1845 (23.1%).
The corrected share is inside 92% to 98% at all three shares. The uncorrected share is below 80% at 0.0025 and
at 0.01 and is not below 80% at 0.0005.

**Repeats with no range.** A repeat with no range counts as not holding the truth. The corrected range gave none
in 179 of the 8000 repeats at the share 0.0005 and in none at the other two shares. The uncorrected range gave
none in 381 repeats at 0.0005, in 1 at 0.0025 and in none at 0.01. No corrected range had no upper end; one
uncorrected range at 0.0005 had none.

### Scored: each file and the width of its range

Source: `result.scored.shares[].files` in the same file. **Scoring, with the width beside every share.** A file
holds only its own median width of the range over the true total, so the widths cannot be pooled and each is
shown; a width of 7.43 means a range 7.43 times as wide as the true total.

<!-- table: prediction 1, scored, each file -->
| Share | Section | Population seed | Corrected holds | Corrected share | Corrected median width over the truth | Uncorrected holds | Uncorrected share | Uncorrected median width over the truth |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0.0005 | initial | 1 | 1924 of 2000 | 96.2% | 7.43 | 1816 of 2000 | 90.8% | 19.69 |
| 0.0005 | initial | 2 | 1928 of 2000 | 96.4% | 8.59 | 1804 of 2000 | 90.2% | 25.66 |
| 0.0005 | cycled | 1 | 1877 of 2000 | 93.9% | 16.45 | 1760 of 2000 | 88.0% | 37.97 |
| 0.0005 | cycled | 2 | 1875 of 2000 | 93.8% | 15.00 | 1721 of 2000 | 86.1% | 34.01 |
| 0.0025 | initial | 1 | 1941 of 2000 | 97.1% | 1.67 | 1183 of 2000 | 59.2% | 3.76 |
| 0.0025 | initial | 2 | 1925 of 2000 | 96.3% | 1.66 | 1183 of 2000 | 59.2% | 3.96 |
| 0.0025 | cycled | 1 | 1926 of 2000 | 96.3% | 2.95 | 1580 of 2000 | 79.0% | 5.77 |
| 0.0025 | cycled | 2 | 1918 of 2000 | 95.9% | 2.93 | 1566 of 2000 | 78.3% | 6.03 |
| 0.01 | initial | 1 | 1928 of 2000 | 96.4% | 0.79 | 245 of 2000 | 12.3% | 1.86 |
| 0.01 | initial | 2 | 1918 of 2000 | 95.9% | 0.82 | 350 of 2000 | 17.5% | 1.88 |
| 0.01 | cycled | 1 | 1938 of 2000 | 96.9% | 0.76 | 644 of 2000 | 32.2% | 1.65 |
| 0.01 | cycled | 2 | 1919 of 2000 | 96.0% | 0.78 | 606 of 2000 | 30.3% | 1.59 |
<!-- end table -->

At the share 0.0005 the median width of the corrected range over the true total is 7.43 to 16.45 in the four
files and that of the uncorrected range 19.69 to 37.97; at 0.0025 they are 1.66 to 2.95 and 3.76 to 6.03; at
0.01 they are 0.76 to 0.82 and 1.59 to 1.88. In every file the uncorrected range is wider than the corrected
one.

### Beside the score, not scoring

Source: `result.beside` in the same file. These two tables judge nothing and cannot change the verdict: each
section alone, and the other settings the plan shows beside the score (`--k 1`, the methods `t` and
`rescaled-bootstrap`, 20 crops and 40 crops).

<!-- table: prediction 1, beside, each section alone -->
| Share | Section | Files | Repeats | Corrected holds | Corrected share | Uncorrected holds | Uncorrected share | Corrected median width of each file |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0.0005 | initial | 2 | 4000 | 3852 | 96.3% | 3620 | 90.5% | 7.43, 8.59 |
| 0.0005 | cycled | 2 | 4000 | 3752 | 93.8% | 3481 | 87.0% | 16.45, 15.00 |
| 0.0025 | initial | 2 | 4000 | 3866 | 96.7% | 2366 | 59.2% | 1.67, 1.66 |
| 0.0025 | cycled | 2 | 4000 | 3844 | 96.1% | 3146 | 78.7% | 2.95, 2.93 |
| 0.01 | initial | 2 | 4000 | 3846 | 96.2% | 595 | 14.9% | 0.79, 0.82 |
| 0.01 | cycled | 2 | 4000 | 3857 | 96.4% | 1250 | 31.3% | 0.76, 0.78 |
<!-- end table -->

<!-- table: prediction 1, beside, other settings -->
| Settings | Share | Files | Repeats | Corrected holds | Corrected share | Corrected no range | Corrected unbounded | Uncorrected holds | Uncorrected share | Corrected median width of each file |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| k 1 | 0.0005 | 4 of 4 | 8000 | 5823 | 72.8% | 1008 | 7 | 7101 | 88.8% | 11.55, 14.80, 12.48, 18.81 |
| k 1 | 0.0025 | 4 of 4 | 8000 | 7569 | 94.6% | 40 | 1 | 5512 | 68.9% | 2.65, 2.92, 3.12, 3.41 |
| k 1 | 0.01 | 4 of 4 | 8000 | 7765 | 97.1% | 0 | 0 | 1845 | 23.1% | 1.27, 1.26, 1.02, 0.98 |
| method t | 0.0005 | 4 of 4 | 8000 | 6911 | 86.4% | 179 | 0 | 7285 | 91.1% | 3.81, 3.97, 4.76, 5.58 |
| method t | 0.0025 | 4 of 4 | 8000 | 7579 | 94.7% | 0 | 0 | 6918 | 86.5% | 1.51, 1.48, 2.30, 2.26 |
| method t | 0.01 | 4 of 4 | 8000 | 7700 | 96.3% | 0 | 0 | 3219 | 40.2% | 0.77, 0.80, 0.75, 0.76 |
| method rescaled-bootstrap | 0.0005 | 4 of 4 | 8000 | 5688 | 71.1% | 179 | 0 | 6221 | 77.8% | 1.53, 1.71, 1.70, 1.96 |
| method rescaled-bootstrap | 0.0025 | 4 of 4 | 8000 | 6748 | 84.4% | 0 | 0 | 4625 | 57.8% | 0.93, 0.91, 1.12, 1.13 |
| method rescaled-bootstrap | 0.01 | 4 of 4 | 8000 | 7069 | 88.4% | 0 | 0 | 1148 | 14.4% | 0.50, 0.50, 0.52, 0.52 |
| 20 crops | 0.0005 | 4 of 4 | 8000 | 7458 | 93.2% | 4 | 0 | 6187 | 77.3% | 1.89, 1.94, 3.48, 3.24 |
| 20 crops | 0.0025 | 4 of 4 | 8000 | 7554 | 94.4% | 0 | 0 | 3127 | 39.1% | 0.85, 0.88, 1.20, 1.17 |
| 20 crops | 0.01 | 4 of 4 | 8000 | 7631 | 95.4% | 0 | 0 | 725 | 9.1% | 0.39, 0.40, 0.42, 0.43 |
| 40 crops | 0.0005 | 4 of 4 | 8000 | 7501 | 93.8% | 0 | 0 | 4690 | 58.6% | 1.13, 1.22, 2.01, 1.62 |
| 40 crops | 0.0025 | 4 of 4 | 8000 | 7619 | 95.2% | 0 | 0 | 646 | 8.1% | 0.54, 0.53, 0.78, 0.70 |
| 40 crops | 0.01 | 4 of 4 | 8000 | 7647 | 95.6% | 0 | 0 | 81 | 1.0% | 0.25, 0.26, 0.29, 0.28 |
<!-- end table -->

### What had been seen, and a population made twice

**What had been seen when the rule was fixed.** The rule was written before any population of drawn cracks
existed; the development figures, read afterwards, had forecast "not met" under either form of the estimate,
and the form `--k 0` was chosen after those figures were known
([`analysis-plan.md`](analysis-plan.md#9-what-had-been-seen-when-these-rules-were-fixed), section 9).

**One population and its counts were made twice (20 December 2026).** The first run that drew the population
`draw-map-cycled-0.0005-seed2.json` (`p1-draw-cycled-0.0005-seed2`) could not have its record written: its run
record stays at "started", with no end and no exit code. The first run of the eighteen counts of that
population (`p1-cover-cycled-0.0005-seed2`) stopped at once with exit code 1 because the draw's record had not
finished. The population and its eighteen counts were then made again (`p1-draw-cycled-0.0005-seed2-again` and
`p1-cover-cycled-0.0005-seed2-again`, both exit code 0). The two populations have the same recorded content hash,
the `output_sha256` field of both files, `a18e9ec2eca6c4a4b0f5b76b6a21e8f0eaff350efeb9fb482f6fa49665ffbd06`; the
first is kept under its time-stamped name, `draw-map-cycled-0.0005-seed2.20261220T125935+0800.json`.

## Choosing guided against at random, on the published labels

`errorbudget label-draws <section> --crops N --k K --method M --repeats R --seed S` repeats the draw of
crops many times on one section's published labels, once by the guided choice and once at random, and works out the corrected
total and its 95% range every time. It is written (`src/errorbudget/published.py`, `choose.py`) and tested on built
sections; it was run on the published labels of the three sections on 20 December 2026, with `--k 0` and with `--k 1`
(six files), and the results are under "Result of Prediction 3 and the corrected totals" below. The analysis plan ([`analysis-plan.md`](analysis-plan.md), sections 5 and 7)
fixes how it is scored.

**What is drawn from what.** The population of a section is the set of its crops that `crops.frame(section, 256)` gives in the top
coating, that lie wholly within rows 320 to 1,536, and that a labelled tile holds whole (the first tile in the order of the tile
numbers that holds the crop is the one read). For each crop of the set and each class (`in_grain`, `hairline`, `open`, and `any`, all
classes together) there are three numbers: the label (the pixels the published labels mark as that class in the crop), the model value
(the share the section's seed-0 model marks as that class, from `results/map-<section>.json`, times the pixels of a crop), and the score
(the share the same model marks as any crack, whatever the class). A map file that lacks a crop of the set, is for another crop size, or
was made by another model than the section's seed-0 model is refused. The published labels of all three sections are read here, the stored
one's too, because its error budget, Prediction 3 and the corrected totals are what the analysis plan lets them be read for; the sampling
plan's rule that it never read them (`plan.PUBLISHED_SECTIONS`) is about that plan and is unchanged.

**What the truth is here.** The published total of a class is the sum of the labels over the crops of the set: the dataset's published
labels, hand-drawn for some tiles and model drafts corrected by a person for the rest, not the cracks themselves. Every corrected number
in a result or a table is followed by the words "corrected towards the dataset's published labels, not towards the truth".

**The two ways.** Guided is `errorbudget coverage`'s repeat with `--cuts 0.7 0.9 --allocation neyman`, on the crops of the set: the cut
points and the Neyman shares are made from the scores of the crops of the set themselves, with at least 2 crops in a group. Random takes the same number
of crops from the same crops with equal odds and without replacement: one group holding every crop, the same estimate and the same range code.
Both take `--k` and `--method` as given and repeat `--repeats` times; repeat `i` of the guided way is drawn with the seed `[seed, i]`
as `coverage` draws it, and the random way uses a stream of its own, `[seed, i, 3]`. With no `--crops` a run covers the section's own
number of crops (10 in the initial section, 11 in the cycled, 10 in the stored) and 20, 40 and 80, for each class; the file's name carries the
numbers of crops, `k` and the method, and a file is never overwritten.

**What is counted**, for each way: the median width of the 95% range, where a repeat with no range and a repeat whose range has no upper
end both count as infinitely wide, so that the median can be infinite (written "unbounded"; a median whose middle pair holds an infinite
width is infinite); the share of repeats with no range and the share with no upper end, each apart; how often the range holds the published total over
the same crops; and the median width over that total. The guided way is **narrower** than the random one only when its median width is
strictly smaller: two infinite medians, or two equal ones, are not narrower. A narrower range that holds the published total less
often is not an unqualified gain, and the score says so in the same sentence.

**The score of Prediction 3** (`choose.prediction_3`, and `errorbudget section-verdicts` when its three files are among those given) reads only
the open class, at 10 crops in the initial section, 11 in the cycled and 10 in the stored, with `--k 0`, the `log-t` range, 2,000 repeats and
seed 1, one run for each section, made with the cut quantiles and the allocation above. It is met when the guided way is narrower in at least 2 of the 3
sections, and it says which sections, both medians in each, and how often each range held the published total. Other classes, other numbers of crops, `--k 1`
and the other methods are computed and shown beside; they never enter the score. Any other run is refused with the reason. Prediction 3 was scored once,
on 20 December 2026, from the three `--k 0` files; the result is under "Result of Prediction 3 and the corrected totals" below.

**Corrected totals and verdicts between sections.** From the first repeat (repeat 0 of seed 1) a run gives the corrected total and its range as
a user with that many labelled crops would have got it, and over all repeats how often the range holds the published total and the median width over that total.
`errorbudget section-verdicts <file> <file> ...` (`--cost-wrong-accept`, `--cost-wrong-reject` and `--cost-more-imaging` have no default) takes the files of two or three sections made alike and, for each pair, each class and
each number of crops (each section's own, then 20, 40 and 80), gives the ratio of the two corrected totals per unit of area of their sets with its range
(`verdict.ratio_range`), the answer at tolerances of 10%, 20%, 30% and 50% (`verdict.across`) with the two tolerances at which the answer flips
(`verdict.flips`), all from the first repeat; and, over the repeats (repeat `i` of one section with repeat `i` of the other), the share of repeats giving each of the three answers
at each tolerance. "Cannot tell" is a result like the other two. The cost table (`verdict.cost_table`) is made for each pair at the
sections' own numbers of crops, with example costs that are marked as assumptions. `errorbudget label-tables <section-verdicts file> --out tables.md` writes the tables of
the result as Markdown, from the results file, so that no figure is typed onto a page.

**The listing.** `errorbudget label-draws <section> --layout-only` reads the real crops, tiles and map and prints counts only: the number of crops in the set, the number in each
group, the crops each group would take at the section's own number of crops and at 20, 40 and 80, and whether every label and model value is a finite number
at or above zero. It computes and writes no area, total, share or range.

## Result of Prediction 3 and the corrected totals

**Prediction 3 is not met: the guided choice gave the narrower range for open cracks in 1 of the 3 sections
(cycled); 2 were needed** (corrected towards the dataset's published labels, not towards the truth).

**Where it comes from.** One run, `errorbudget section-verdicts` on the three `label-draws` files of the three
sections (`--k 0`, the `log-t` range, 2,000 repeats, seed 1; the files are named in the `files` field), at commit
`4dbf3b2`, exit code 0, working tree clean at the start and at the end, started on 20 December 2026 at 12:57:52
and ended at 12:58:01 (laptop time). Its output is `results/section-verdicts-k0-log-t-initial-cycled-stored.json`;
its run record is `results/runs/p3-verdicts-k0.run.json`. The example costs given to it, 20 for a wrong accept,
5 for a wrong reject and 1 for more imaging, are assumptions, and they enter no score. The same command on the
three `--k 1` files (run records `results/runs/p3-verdicts-k1.run.json`, 12:58:22 to 12:58:32, the same commit)
wrote `results/section-verdicts-k1-log-t-initial-cycled-stored.json`, shown beside and not scoring: its
Prediction 3 table says "Not scored". Both files are outside Git, like all results.

### Scored: guided against random choice, open cracks

Source: `result.prediction_3` in the `--k 0` file. The widths are the median widths of the 95% range in pixels,
as the file gives them. **Scoring.**

<!-- table: prediction 3, open cracks -->
| Section | Crops | Guided median width (pixels) | Random median width (pixels) | Guided narrower | Guided range holds the published total | Random range holds the published total |
| --- | --- | --- | --- | --- | --- | --- |
| initial | 10 | 640,672,127 | 259,679 | no | 75.3% | 54.6% |
| cycled | 11 | 366,497 | 406,392 | yes | 93.7% | 83.0% |
| stored | 10 | 812,228 | 598,151 | no | 83.2% | 47.3% |

Prediction 3 is not met: the guided choice has the narrower range for open cracks in 1 of 3 sections (cycled); 2 are needed (corrected towards the dataset's published labels, not towards the truth).
<!-- end table -->

In the initial section (10 crops) the guided range had a median width of 640,672,127 pixels and the random
range 259,679: the guided range is not narrower. It held the published total in 75.3% of the 2,000 repeats and
the random range in 54.6%. In the cycled section (11 crops) the widths were 366,497 and 406,392 pixels: the guided
range is narrower, and it held the published total in 93.7% of repeats and the random range in 83.0%. In the
stored section (10 crops) the widths were 812,228 and 598,151 pixels: the guided range is not narrower, and it
held the published total in 83.2% of repeats and the random range in 47.3%.

**How often the guided choice gave no range.** In the field `share_no_range` of the guided run for open cracks at
each section's own number of crops: 0.232 of the repeats in the initial section, 0 in the cycled section and
0.1635 in the stored section. In the first draw of the initial section the open class gave an estimate of 0
and no range (corrected towards the dataset's published labels, not towards the truth).

**What had been seen when the rule was fixed.** The sampling plan's table of 19 December (`results/plan.json`)
held the predicted spread under guided and under random choice, with the model's own marks standing in for
labels, and the design was chosen by it, so on those marks the guided choice wins by construction; what the score
reads (open cracks, the published labels, guided against random) had not been computed
([`analysis-plan.md`](analysis-plan.md#9-what-had-been-seen-when-these-rules-were-fixed), section 9).

### The corrected totals

Source: `result.corrected_totals` in the `--k 0` file. A row is one section, one crack class and one number of
crops (the section's own, then 20, 40 and 80). The corrected total and its range are from the first draw (repeat
0 of seed 1), as a user with that many labelled crops would have got them; the last two columns are over the 2,000
repeats. **Every corrected number below is corrected towards the dataset's published labels, not towards the
truth.**

<!-- table: corrected totals, as one draw and over the repeats -->
| Section | Crack class | Crops | Published total (pixels) | Corrected total, first draw (pixels) | 95% range, first draw | Range holds the published total | Median width over the published total |
| --- | --- | --- | --- | --- | --- | --- | --- |
| initial | in-grain | 10 | 29,976 | 14,763 | 4,087 to 53,333 | 97.2% | 5.01 |
| initial | hairline | 10 | 109,564 | 78,477 | 63,368 to 97,188 | 97.5% | 1.77 |
| initial | open | 10 | 19,800 | 0 | no range | 75.3% | 32357.18 |
| initial | all classes | 10 | 158,812 | 92,799 | 76,571 to 112,466 | 97.0% | 1.37 |
| initial | in-grain | 20 | 29,976 | 18,948 | 8,844 to 40,596 | 94.5% | 1.75 |
| initial | hairline | 20 | 109,564 | 102,495 | 79,046 to 132,900 | 94.6% | 0.75 |
| initial | open | 20 | 19,800 | 29,070 | 8,771 to 96,352 | 88.9% | 3.97 |
| initial | all classes | 20 | 158,812 | 150,513 | 109,589 to 206,720 | 94.4% | 0.65 |
| initial | in-grain | 40 | 29,976 | 26,459 | 15,849 to 44,171 | 93.5% | 1.06 |
| initial | hairline | 40 | 109,564 | 113,533 | 92,634 to 139,146 | 94.3% | 0.45 |
| initial | open | 40 | 19,800 | 26,710 | 12,699 to 56,182 | 94.2% | 1.96 |
| initial | all classes | 40 | 158,812 | 166,517 | 138,097 to 200,786 | 94.6% | 0.39 |
| initial | in-grain | 80 | 29,976 | 26,793 | 19,621 to 36,587 | 92.8% | 0.65 |
| initial | hairline | 80 | 109,564 | 103,560 | 92,570 to 115,856 | 93.2% | 0.25 |
| initial | open | 80 | 19,800 | 17,213 | 13,695 to 21,635 | 85.4% | 0.62 |
| initial | all classes | 80 | 158,812 | 146,510 | 133,280 to 161,053 | 92.8% | 0.22 |
| cycled | in-grain | 11 | 60,352 | 70,611 | 36,906 to 135,096 | 97.0% | 3.31 |
| cycled | hairline | 11 | 94,534 | 76,874 | 46,245 to 127,788 | 96.3% | 2.13 |
| cycled | open | 11 | 88,889 | 57,859 | 19,822 to 168,886 | 93.7% | 4.12 |
| cycled | all classes | 11 | 243,263 | 204,545 | 146,703 to 285,191 | 91.9% | 1.63 |
| cycled | in-grain | 20 | 60,352 | 52,866 | 33,851 to 82,561 | 94.8% | 1.44 |
| cycled | hairline | 20 | 94,534 | 79,282 | 45,221 to 138,998 | 95.2% | 1.12 |
| cycled | open | 20 | 88,889 | 117,292 | 65,568 to 209,820 | 85.3% | 2.34 |
| cycled | all classes | 20 | 243,263 | 249,167 | 184,794 to 335,963 | 93.0% | 0.97 |
| cycled | in-grain | 40 | 60,352 | 42,965 | 30,864 to 59,811 | 92.0% | 0.91 |
| cycled | hairline | 40 | 94,534 | 75,957 | 55,377 to 104,186 | 94.7% | 0.68 |
| cycled | open | 40 | 88,889 | 109,108 | 47,681 to 249,672 | 86.7% | 1.33 |
| cycled | all classes | 40 | 243,263 | 227,567 | 158,468 to 326,797 | 92.7% | 0.57 |
| cycled | in-grain | 80 | 60,352 | 58,336 | 43,438 to 78,345 | 92.1% | 0.54 |
| cycled | hairline | 80 | 94,534 | 82,827 | 62,374 to 109,985 | 92.1% | 0.34 |
| cycled | open | 80 | 88,889 | 88,641 | 65,318 to 120,291 | 93.2% | 0.60 |
| cycled | all classes | 80 | 243,263 | 229,141 | 192,336 to 272,989 | 93.8% | 0.28 |
| stored | in-grain | 10 | 52,076 | 51,655 | 5,562 to 479,730 | 96.4% | 3.66 |
| stored | hairline | 10 | 77,224 | 89,009 | 21,032 to 376,690 | 97.5% | 2.49 |
| stored | open | 10 | 23,864 | 23,488 | 420 to 1,314,554 | 83.2% | 34.04 |
| stored | all classes | 10 | 152,904 | 164,088 | 94,925 to 283,644 | 96.4% | 1.38 |
| stored | in-grain | 20 | 52,076 | 62,398 | 31,330 to 124,272 | 95.3% | 1.60 |
| stored | hairline | 20 | 77,224 | 60,527 | 32,190 to 113,809 | 95.2% | 1.15 |
| stored | open | 20 | 23,864 | 14,283 | 6,137 to 33,241 | 92.3% | 1.79 |
| stored | all classes | 20 | 152,904 | 137,165 | 101,496 to 185,368 | 94.6% | 0.71 |
| stored | in-grain | 40 | 52,076 | 43,016 | 28,543 to 64,829 | 96.0% | 0.86 |
| stored | hairline | 40 | 77,224 | 87,504 | 64,202 to 119,264 | 94.4% | 0.65 |
| stored | open | 40 | 23,864 | 54,571 | 17,668 to 168,549 | 74.4% | 1.31 |
| stored | all classes | 40 | 152,904 | 184,926 | 127,811 to 267,564 | 94.0% | 0.43 |
| stored | in-grain | 80 | 52,076 | 62,723 | 51,240 to 76,779 | 95.3% | 0.44 |
| stored | hairline | 80 | 77,224 | 85,030 | 70,962 to 101,887 | 94.8% | 0.33 |
| stored | open | 80 | 23,864 | 16,838 | 13,628 to 20,803 | 81.0% | 0.87 |
| stored | all classes | 80 | 152,904 | 164,173 | 149,413 to 180,392 | 94.2% | 0.22 |

Every corrected number is corrected towards the dataset's published labels, not towards the truth. k = 0, range log-t.
<!-- end table -->

At each section's own number of crops, the range for all classes together held the published total in 97.0% of
the 2,000 repeats in the initial section, 91.9% in the cycled section and 96.4% in the stored section (corrected
towards the dataset's published labels, not towards the truth).

**A rule that decides many labels (20 December 2026, as in the note after the tag of the analysis plan).** Where
two labelled tiles hold the same crop, the first tile in the dataset's order is read. A check on counts, not
recorded in a results file, found crops held by two tiles for which the second tile reads the same pixels
differently, so this rule decides labels; no figure of that check is given here because none is recorded. It is
the same kind of disagreement as the 123 places where the dataset's own tiles were drawn twice
([`data.md`](data.md)), which the analysis plan (section 8, point 4) names "the dataset's own repeat".

### Beside the score: the same with `--k 1`

Source: the `--k 1` file, by the same command, `errorbudget label-tables`. These tables do not score. The marker of
each ends with ", k 1".

<!-- table: prediction 3, open cracks, k 1 -->
Not scored: no run of the initial section with k 0 and the log-t range; no run of the cycled section with k 0 and the log-t range; no run of the stored section with k 0 and the log-t range.
<!-- end table -->

<!-- table: corrected totals, as one draw and over the repeats, k 1 -->
| Section | Crack class | Crops | Published total (pixels) | Corrected total, first draw (pixels) | 95% range, first draw | Range holds the published total | Median width over the published total |
| --- | --- | --- | --- | --- | --- | --- | --- |
| initial | in-grain | 10 | 29,976 | 21,100 | 14,317 to 31,095 | 95.0% | 2.68 |
| initial | hairline | 10 | 109,564 | 98,366 | 84,394 to 114,651 | 97.8% | 1.49 |
| initial | open | 10 | 19,800 | 14,127 | no range | 78.5% | 28.56 |
| initial | all classes | 10 | 158,812 | 132,891 | 110,322 to 160,078 | 97.3% | 1.16 |
| initial | in-grain | 20 | 29,976 | 27,220 | 14,978 to 49,468 | 92.3% | 1.24 |
| initial | hairline | 20 | 109,564 | 110,941 | 91,857 to 133,989 | 94.8% | 0.68 |
| initial | open | 20 | 19,800 | 31,958 | 13,591 to 75,148 | 89.3% | 3.00 |
| initial | all classes | 20 | 158,812 | 169,926 | 139,652 to 206,763 | 94.0% | 0.60 |
| initial | in-grain | 40 | 29,976 | 32,888 | 22,213 to 48,694 | 90.6% | 0.87 |
| initial | hairline | 40 | 109,564 | 115,474 | 93,637 to 142,403 | 94.2% | 0.41 |
| initial | open | 40 | 19,800 | 26,365 | 14,989 to 46,375 | 91.2% | 1.34 |
| initial | all classes | 40 | 158,812 | 174,379 | 148,138 to 205,269 | 94.7% | 0.35 |
| initial | in-grain | 80 | 29,976 | 29,938 | 23,997 to 37,350 | 90.8% | 0.59 |
| initial | hairline | 80 | 109,564 | 102,985 | 91,758 to 115,587 | 93.1% | 0.23 |
| initial | open | 80 | 19,800 | 17,341 | 14,175 to 21,214 | 87.8% | 0.57 |
| initial | all classes | 80 | 158,812 | 149,120 | 135,758 to 163,796 | 92.0% | 0.19 |
| cycled | in-grain | 11 | 60,352 | 67,618 | 51,461 to 88,849 | 93.5% | 2.34 |
| cycled | hairline | 11 | 94,534 | 85,432 | 55,873 to 130,629 | 96.0% | 1.71 |
| cycled | open | 11 | 88,889 | 62,568 | 39,101 to 100,119 | 90.2% | 3.30 |
| cycled | all classes | 11 | 243,263 | 215,384 | 172,186 to 269,419 | 92.1% | 1.44 |
| cycled | in-grain | 20 | 60,352 | 55,362 | 40,435 to 75,801 | 94.4% | 1.05 |
| cycled | hairline | 20 | 94,534 | 91,430 | 62,466 to 133,826 | 94.2% | 0.97 |
| cycled | open | 20 | 88,889 | 105,260 | 60,110 to 184,322 | 87.8% | 1.95 |
| cycled | all classes | 20 | 243,263 | 251,511 | 189,282 to 334,198 | 92.5% | 0.84 |
| cycled | in-grain | 40 | 60,352 | 49,070 | 39,289 to 61,288 | 92.5% | 0.83 |
| cycled | hairline | 40 | 94,534 | 77,330 | 56,966 to 104,974 | 94.1% | 0.60 |
| cycled | open | 40 | 88,889 | 113,431 | 53,375 to 241,056 | 85.9% | 1.27 |
| cycled | all classes | 40 | 243,263 | 239,351 | 170,292 to 336,414 | 91.7% | 0.54 |
| cycled | in-grain | 80 | 60,352 | 59,940 | 45,889 to 78,294 | 90.8% | 0.49 |
| cycled | hairline | 80 | 94,534 | 86,568 | 64,925 to 115,426 | 90.8% | 0.30 |
| cycled | open | 80 | 88,889 | 87,865 | 65,452 to 117,955 | 93.0% | 0.57 |
| cycled | all classes | 80 | 243,263 | 233,749 | 198,276 to 275,569 | 92.8% | 0.27 |
| stored | in-grain | 10 | 52,076 | 31,475 | 9,807 to 101,017 | 98.0% | 1.95 |
| stored | hairline | 10 | 77,224 | 91,974 | 26,955 to 313,828 | 98.0% | 1.50 |
| stored | open | 10 | 23,864 | 6,316 | 8 to 4,919,172 | 85.4% | 5.61 |
| stored | all classes | 10 | 152,904 | 129,935 | 59,480 to 283,847 | 97.2% | 1.05 |
| stored | in-grain | 20 | 52,076 | 39,948 | 26,274 to 60,739 | 97.2% | 1.04 |
| stored | hairline | 20 | 77,224 | 77,367 | 47,079 to 127,139 | 95.7% | 0.84 |
| stored | open | 20 | 23,864 | 21,204 | 13,921 to 32,298 | 88.5% | 0.85 |
| stored | all classes | 20 | 152,904 | 137,790 | 104,442 to 181,786 | 94.9% | 0.60 |
| stored | in-grain | 40 | 52,076 | 47,236 | 37,777 to 59,065 | 95.3% | 0.60 |
| stored | hairline | 40 | 77,224 | 84,566 | 69,540 to 102,840 | 95.2% | 0.49 |
| stored | open | 40 | 23,864 | 54,500 | 17,742 to 167,409 | 56.0% | 0.62 |
| stored | all classes | 40 | 152,904 | 186,174 | 130,298 to 266,013 | 93.9% | 0.36 |
| stored | in-grain | 80 | 52,076 | 56,176 | 47,701 to 66,157 | 95.3% | 0.31 |
| stored | hairline | 80 | 77,224 | 84,752 | 73,869 to 97,238 | 94.7% | 0.26 |
| stored | open | 80 | 23,864 | 16,972 | 16,415 to 17,549 | 80.7% | 0.72 |
| stored | all classes | 80 | 152,904 | 157,399 | 145,374 to 170,420 | 93.8% | 0.19 |

Every corrected number is corrected towards the dataset's published labels, not towards the truth. k = 1, range log-t.
<!-- end table -->

The verdicts between sections, how many crops would settle each and the cost table, from the same two files, are on
[`verdict.md`](verdict.md#result-the-verdicts-between-the-sections).

## Commands

```bash
uv run errorbudget map initial                          # needs a trained model and the graphics card
uv run errorbudget plan --crops 60 --coatings top bottom --sections initial cycled stored
uv run errorbudget pick --plan results/plan.json --out results/blind    # draw, export, record
uv run errorbudget correct initial --k 1 --method t --labels results/blind/crops --key results/blind/key.json
uv run errorbudget coverage <population file> --crops 60 --k 1 --method t --repeats 2000 --seed 0 --cuts 0.7 0.9 --allocation neyman
uv run errorbudget prediction-1    # pool the twelve recorded counts of Prediction 1 and apply its pass test; written once
uv run errorbudget prediction-1-tables    # its tables, as Markdown, from prediction-1.json
uv run errorbudget label-draws initial --layout-only    # counts only; the one form that is run on a real section before the final run
uv run errorbudget label-draws initial --crops 10 --k 0 --method log-t --repeats 2000 --seed 1
uv run errorbudget section-verdicts results/label-draws-initial-... results/label-draws-cycled-... --cost-wrong-accept 5 --cost-wrong-reject 2 --cost-more-imaging 0.5
uv run errorbudget label-tables results/section-verdicts-... --out tables.md
```

`map` reads the model saved for that section, writes `results/map-<section>.json` (the crop size, the
model file's name and hash, and for each crop its coating, row, column and marked shares) and records
it like every run. `pick` reads those files and a plan:

```json
{
  "size": 256,
  "coatings": ["top", "bottom"],
  "seed": 0,
  "sections": {
    "initial": {"cuts": [0.01, 0.1], "take": [10, 10, 10]}
  }
}
```

The values above only show the shape of the file; none is chosen. `take` has one more entry than
`cuts`. It writes the pictures to `results/blind/crops/` and the key to `results/blind/key.json`
(`results/` is ignored by Git), and records the plan, the hashes of the map files and the number of
crops in and taken from each group in `results/pick.json`, but not the key. The folder given to
`--out` must be new or empty.

## What is tested, and what is not

The plan's formula (against the exact variance from listing every possible sample), counts, rule, tie
rule and written plan are tested on built populations (`tests/test_plan.py`); `plan` was run once on the real map
files, on 19 December 2026 (`results/plan.json`; what its table holds is said in
[`analysis-plan.md`](analysis-plan.md), section 9). The picking, the odds and weights, the estimate, the scoring of crops from windows, the export, the
reading of labels and the weighted totals are tested on built images and built populations with answers
worked by hand (`tests/test_crops.py`). With the images present, the frame of a real section has the
predicted number of crops and an exported real crop equals the same cut of the section. The `map`
command, which needs the model and the graphics card, was run on the three sections on 19 December 2026
(`results/map-*.json`). The correction (`tests/test_correct.py`) is tested on
built populations and built label folders, and has not been run on any real label. The three
range methods and the count (`tests/test_ranges.py`, `tests/test_coverage.py`) are tested on built
populations only: that each gives the same estimate, the hand-worked ranges, the bootstrap's variance
against the formula, the counter against ranges with a known share that hold the truth, and, for a
population of normal values, that `t` holds the truth in 93% to 97% of 4,000 repeats. That any method
holds the truth as often as it claims on a real section is not known; `coverage` was run on the six development populations of 20 December 2026 (see its section above),
whose figures are not reported here, and on the twelve populations of the score of Prediction 1, whose result is under "Result of Prediction 1".
The crops of the published labels, the two ways of choosing, the score of Prediction 3, the verdicts between sections and their tables (`tests/test_published.py`, `tests/test_choose.py`) are tested on built sections, built maps and built results only; they were run on the published labels on 20 December 2026, and the results are under "Result of Prediction 3 and the corrected totals".
