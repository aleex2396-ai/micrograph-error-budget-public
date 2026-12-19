# Blind labels

Study 3 corrects a section's crack total with a few crops labelled by hand. The crops are picked at
random, more often where a model sees cracks, and labelled without knowing which section they come
from. This page says how the picking, the hiding and the weighting back work. **The numbers that
drive it (where the groups are cut, how many crops each section and group gets) are chosen by a
fixed rule, described under "How the plan is chosen"; that rule has not yet been run on the real
map files, and no result is reported here.** Only the code is written, and it is tested on built
examples.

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
of the stored section are never read.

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

`errorbudget correct initial --k 1 --labels results/blind/crops --key results/blind/key.json` reads
the labels, the key and `results/map-initial.json`, and writes `results/correct-initial.json`.
Nothing here says which `k` the final run uses: it has to be given, and both 0 and 1 work. The
command has not been run on the real labels; it is tested on built populations and built label
folders only (`tests/test_correct.py`).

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
sum of its coatings'; so is its model total.

**The variance.** Worked group by group, as the crops were drawn (each coating on its own, without
replacement), and never pooled across groups. A group of N crops in the frame, of which n are
labelled, with s squared the sample variance of d = label - k x model over those n, adds
N squared x (1 - n / N) x s squared / n. A coating's variance is the sum over its groups, and a
section's is the sum over its coatings, so the variances are added. The size N of a group is its
picks in the key over their odds; the command refuses a key whose odds do not make whole groups that
add up to the number of crops of that coating in the map file. A draw made over both coatings
together is not supported, and such a key is normally refused by this test.

**The range.** `estimate +/- t x standard error`, Student's t at 95%. The degrees of freedom are those
of Satterthwaite's approximation over the groups: (the sum of the group terms) squared over the sum of
(term squared over n - 1), and the output says so. A group labelled whole adds no variance and no
degrees of freedom, whatever its size; when the variance is zero (the model equals the labels) the
range has no width and there is no degrees-of-freedom figure. **This first range is not held at
zero:** with few labels it can reach below it. A later piece replaces the range, for small skewed
samples, without touching the estimate; the check of how often a range holds the truth is also
later and is not made here.

**Missing labels.** The crops were shuffled before labelling, so the labelled part of a group is still
a random part of it. A group is worked from the crops that are labelled, as if they were the sample:
its mean difference stands for N crops, and the output gives, beside each group, the crops in the
frame, the number drawn, and the number used. With every label present this is the weight of the key.
A group with one labelled crop (and more in the frame) still gives a total, but no range, and neither
does any total that holds it: the range reads "not enough labels", never a width of zero. A group with
no labelled crop gives no total either, and neither does any total that holds it.

## Commands

```bash
uv run errorbudget map initial                          # needs a trained model and the graphics card
uv run errorbudget plan --crops 60 --coatings top bottom --sections initial cycled stored
uv run errorbudget pick --plan results/plan.json --out results/blind    # draw, export, record
uv run errorbudget correct initial --k 1 --labels results/blind/crops --key results/blind/key.json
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
rule and written plan are tested on built populations (`tests/test_plan.py`); `plan` has not been run
on the real map files. The picking, the odds and weights, the estimate, the scoring of crops from windows, the export, the
reading of labels and the weighted totals are tested on built images and built populations with answers
worked by hand (`tests/test_crops.py`). With the images present, the frame of a real section has the
predicted number of crops and an exported real crop equals the same cut of the section. The `map`
command, which needs the model and the graphics card, has not been run. The correction (`tests/test_correct.py`) is tested on
built populations and built label folders, and has not been run on any real label.
