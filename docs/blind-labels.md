# Blind labels

Study 3 corrects a section's crack total with a few crops labelled by hand. The crops are picked at
random, more often where a model sees cracks, and labelled without knowing which section they come
from. This page says how the picking, the hiding and the weighting back work. **The numbers that
drive it (where the groups are cut, how many crops each section and group gets) are chosen by a
fixed rule, described under "How the plan is chosen"; that rule was run once on the real map files, on 19 December 2026 (`results/plan.json`), and no result is reported here.** The code is tested on built examples.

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
reads the labels, the key and `results/map-initial.json`, and writes `results/correct-initial.json`.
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
and 9, and their figures are not reported on this page. Whether a method holds the truth as often as it claims is
scored by the final run. The command is tested on built populations (`tests/test_coverage.py`).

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

The command is tested on built count files (`tests/test_prediction1.py`); it has not been run on the
recorded counts, and this page gives no result.
## Choosing guided against at random, on the published labels

`errorbudget label-draws <section> --crops N --k K --method M --repeats R --seed S` repeats the draw of
crops many times on one section's published labels, once by the guided choice and once at random, and works out the corrected
total and its 95% range every time. It is written (`src/errorbudget/published.py`, `choose.py`) and tested on built
sections only; it has been run on no real label except the counts-only listing described below. The analysis plan ([`analysis-plan.md`](analysis-plan.md), sections 5 and 7)
fixes how it is scored; the scoring belongs to the final run.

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
and the other methods are computed and shown beside; they never enter the score. Any other run is refused with the reason. Nothing is scored by writing this code:
the score is made once, by the final run, from a clean commit.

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
holds the truth as often as it claims on a real section is not known; `coverage` was run only on the six development populations of 20 December 2026 (see its section above),
whose figures are not reported here; the final run scores it.
The crops of the published labels, the two ways of choosing, the score of Prediction 3, the verdicts between sections and their tables (`tests/test_published.py`, `tests/test_choose.py`) are tested on built sections, built maps and built results only; none has been run on a real label except the listing of `--layout-only`, which prints counts.
