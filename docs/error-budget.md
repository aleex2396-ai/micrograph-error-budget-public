# The error budget

How wrong is a crack number measured from a section, and where does the error come from? The budget
puts the answer in one table for each measurement (crack count, crack length, crack area), with a
column for each crack class (`in_grain`, `hairline`, `open`) and a row, called a line, for each source
of error. The code is `src/errorbudget/budget.py` and the command is `errorbudget budget`.

**The code is written and tested on built pictures and stand-in readers, and it has been run on the
three sections: their budgets are under "The budgets of the three sections" below, each table printed from its
recorded file by `errorbudget budget-tables`.** The example in the last section is invented, to show the shape of
a table; none of its numbers is a result.

## What a line is

Every figure is a share of the measurement itself, so 5% means 0.05 of the total being measured. A line
is one of three kinds:

| Kind | What it is | How it is shown |
| --- | --- | --- |
| `random` | A spread: a relative standard error. How much the total would wander if the same thing were done again with a different draw of the part imaged, or a different trained model. | Without a sign: `5.0%`. |
| `bias` | A signed shift: (changed - reference) / reference. How far the total moves if one choice is made another way. There is one value for each setting of that choice. | With a sign: `-10.0%`, `+25.0%`. |
| `not measured` | A source that is named but has no figure, with the reason in words. A line that cannot be worked out (one block, one seed, a total of zero) is this kind too, and is never shown as 0. | `not measured`, and the reason listed under the table. |

A line also carries the number of samples behind it and where it came from (a function, or a results
file); both are in the results file.

## The lines, and what each is not

**Area imaged** (`random`). How much the total depends on which part of the section was imaged. The
labels of a section are put together as one picture, cut into blocks that do not overlap
(`blocks.py`), and the line is the standard deviation between the blocks, over the root of their
number, as a share of their mean. The number of blocks is in the line. With fewer than two blocks, or a
mean of zero, the line is `not measured` and says so.
It is not a model of how neighbouring blocks depend on each other: **neighbouring blocks may depend on
each other (a crack can run through both, and nearby regions of an electrode are alike), and no model
of that is made.** If they do, the line is too small. It is the spread of a sample of blocks taken as if
they were independent, and nothing more.

**Segmentation, model against labels** (`bias`). The total the model marks over the total the labels
carry, minus one, on the same pixels: both are sums over the same blocks, so they cover the same labelled
area. It is for one named seed, the first of those given, and the result file says which. A class with
no labelled crack gives `not measured` ("no labelled crack of this class"). It is not the error of the
model on a new section in general: it is its difference from the published labels on this section, with
this seed.

**Segmentation, between seeds** (`random`). The same section read by the model of each seed. The line is the
standard deviation (n - 1) of each seed's total over the blocks, as a share of their mean. The number of
seeds is in the line. One seed gives `not measured`, and so does a mean of zero. It is not the
difference from the labels (that is the line above), and three seeds are three samples of how training
varies, not a precise measure of it.

**Label edges** (`bias`, four settings). The change of the measurement when every edge of every label is
moved by -1, -0.5, +0.5 and +1 pixel, from `edges.edge_line` on the label picture, as the ratio to **the
same label re-drawn with no shift**, minus one. A label is a picture of whole pixels, so to move its edge
by less than a pixel the method traces its outline, smooths it and fills it again at half coverage; a
shifted label has therefore been re-drawn as well as moved. Comparing it with the label's own pixels
would put both into one number, and for length and count that number cannot be read as the effect of
moving an edge (a jagged outline is smoother once re-drawn, and the length of a smoother shape is
shorter, so the length can fall even where the edge moved out). Comparing it with the same re-drawing at
zero shift leaves the move alone. The line says how much the number depends on where whoever drew the
labels put the edge, not how far a particular edge is wrong. Three things belong to the edge line and
are repeated here because the line quotes it:

- Cracks that come to touch when the edges move out are counted as one, as `measure.py` counts: pixels
  that touch, side by side or at a corner, are one crack. Nothing keeps them apart.
- Each class is shifted on its own. A shift never joins two classes, though the class pictures of the
  published labels can overlap.
- The border of the picture is not an edge: a label that runs off the picture is taken to continue
  beyond it. The edge of the labelled area is another matter. Inside the picture, where no tile gave a
  label, there is no crack, so a label that stops where the labelled area stops is treated as a crack that
  ends there, and its end moves with the others. That may move count and length a little, and each such end
  adds or takes away a strip of area as wide as the crack and as long as the shift; how much this matters
  for a real section is not measured. The edge line is run on the whole label picture, not only on the
  kept blocks, so the unlabelled rows and the columns beyond the last whole block are in it.

The precision of the shift itself is stated in `edges.py` for each crack width: at 4 pixels wide, the
area after a shift is right to within 2%; against the width the label was drawn at, 23%. The length line
carries the error of the length measurement too (`measure.py`): on built straight strips 4 pixels wide the
length after a shift is within 2% of the re-drawn one for strips along the rows of 100 pixels or more and
for strips along the columns of 400, but a strip along the columns of 100 to 200 pixels can differ by up to
4.1%, and a band at 45 degrees can be read with half its length or none after a shift: for a 4-pixel band at
45 degrees the length ratio to the re-drawn label comes out as about a half, about double or nothing, and up to
28% off at 44 or 46 degrees, so the line cannot be read for cracks near 45 degrees. A length line that is
a few per cent from zero is therefore not a finding by itself.

**Label edges, re-drawing at zero shift** (`bias`). The label re-drawn with no shift over the
label's own pixels, minus one (`edges.edge_line`, `redrawing`): what the re-drawing alone does to the
measurement. It is the part that the four lines above leave out and that the ratio to the label's own pixels
would have contained, listed so that nothing is hidden. On a straight strip it is near zero; on a label with a
jagged outline it can be negative for length. Like every bias it has its sign and is never added in.

**Image quality, one step coarser** (`bias`). From the result of the coarsened reading
(`results/coarsen-read.json`, the way of making images coarser that scores that prediction, averaging),
the ratio of the total at the first coarser pixel size to the total at full sharpness, minus one, for the
same crack class and measurement. **That ratio is over the three sections together, not this section's own**;
the line says so in its text. If the file is absent the line is `not measured` ("no coarsening result").
Other image conditions (blur, noise and the rest of `conditions-read.json`) are not added here.

**Labelling, the dataset's own repeat** (`random` for the spread, `bias` for the ratio of totals; **combined**,
with the total also shown without it). How far two labellings of one area differ, from the places where the dataset itself drew the same
pixels twice: neighbouring tiles share half their pixels, and the 79 tiles of the cycled section's first hand
labels were drawn one by one, which gives 123 overlaps, each of 512 by 1,024 pixels (about 11 by 23 micrometres;
[`data.md`](data.md), "One area, labelled twice by hand"). The analysis plan ([`analysis-plan.md`](analysis-plan.md),
section 8, point 4) names it the dataset's own repeat. For each overlap and each of its two drawings (the left or
upper tile's is the first, its neighbour's the second) the three measurements are made exactly as a block is
measured (`blocks.measure_blocks` over a block that is the whole overlap: the same counting, the length named by
`--length`, the same area). Two figures come from them, for count, length and area of each class:

- *The spread* (`random`): the root of half the mean squared difference between the two totals of an overlap, over
  the mean of all the totals, both drawings alike. For area it is the `scatter` that `checks.double_labels` gives,
  and for count and length the same formula (`budget.repeat_figures`).
- *The ratio of the totals* (`bias`): the total of the first drawings over that of the second, minus one, with its
  sign. It is never added in.

The number of overlaps is the line's number of samples, and the text under each table says how many overlaps hold no
crack of the class in either drawing. A class with no crack in any overlap gives `not measured` ("no labelled crack of
this class"), not a 0; so does a ratio whose second drawings hold none of the measurement.

**It is combined into the total like every other random line**, as the analysis plan says ([`analysis-plan.md`](analysis-plan.md),
section 8, point 3: random lines are combined by the root of the sum of squares). **The total without it is shown
beside**, in a row under the combined row ("combined random lines, without the dataset's own repeat"), for two
reasons: it is measured on overlaps of about 11 by 23 micrometres, while the other random lines are per block (of about
46 micrometres in the layout fixed for the budgets), and the dataset does not say whether a second person drew the
second drawing, so it may be one person's repeat. A reader who doubts that the overlap figure stands for a block can
read the total without it. Combining the overlap figure as it is assumes that the errors in different overlaps and
blocks are independent, which nothing here tests. Where the line is `not measured` for a class (no crack of that class in
any overlap), the two totals are equal and both are shown. The paragraph under each table says all this in words.

**It is measured on the cycled section's first hand labels only**, whatever the section of the budget. Those are the
only labels drawn twice by hand before any model. In the budgets of the initial and the stored section the line is
shown with the words "measured on the cycled section's first hand labels", and is not presented as that section's own;
the cycled budget carries the same words, because its own labels are the corrected ones. No label of the budget's own
section is read for this line, and the stored section's labels are not read for it at all. `budget.run` asks
`checks.repeat_pairs` for the overlaps (the first hand labels of the cycled section), and the results file holds the
figures (`repeat`) and where they come from (`repeat_over`).

**What it is not.** It is not the error of a label against the truth, and not the difference between two experts: two
drawings of one area say how well a drawing repeats itself, whoever made it. The overlaps are small, and the drawings
were made by hand on tiles that were then corrected, so it may not be the repeat of the published labels the other
sections' budgets are made from. The recorded budgets were run again on 21 December with this line, and the tables below
hold its figures (see "The budgets of the three sections").

## Not measured, and why

Three sources are named in every table that the code now makes, and have no figure:

| Source | Why it has none |
| --- | --- |
| Labelling, a new reader against the published labels | No new labels were made; the labelling kit in this repository was not used for any result. |
| Settings (cut-off and smallest object) | A later piece of work. |
| Section to section and cell to cell | There is one section per condition, so no spread between them. |

The fourth, "labelling, person against person", is no longer in that list: the line "labelling, the dataset's own
repeat" (above) takes its place and has figures. The recorded budgets hold its figures (see "What the tables leave
out").

A source with no figure is not a small source. The table cannot say it is small, only that it was not
measured.

## How the random lines are combined, and why a bias is not

The combined row is the root of the sum of squares of the `random` lines of that measurement and class,
and the text under the table names the lines that went in. Only random lines go in, because they are
spreads, and spreads that do not depend on each other add in squares. **A bias is never added in.** A
bias is a signed shift for one choice, not a spread: how far the label edge should be moved is not
known, and adding "+25%" to a spread would claim that the true edge is half a pixel out. The biases are
shown beside the combined row, each with its sign and its setting, for the reader to judge against it.
The combination assumes the random lines are independent of each other; that is not shown here. The spread of
"labelling, the dataset's own repeat" is a `random` line and is among them, as the analysis plan says; `combine` also
gives the root of the sum of squares of the random lines **other than** it (`without_repeat`), which a table of a budget
that holds the line shows in a row under the combined row. The ratio of its totals is a bias: it is listed with its sign
beside the combined row like every other bias and is in neither total.

A measurement and class with no random line gives the words "no random line measured", never 0. A
random line that was measured and is zero is a zero.

Lines of count, length and area, and of one crack class and another, are never mixed: `combine` refuses
lines of more than one measurement or class.

## The command

```bash
uv run errorbudget budget <section> --width W --top T --bottom B --share S --seeds 0 1 2 [--length NAME]
```

Every flag but `--length` is required, and none has a default: the width of a block, the rows it spans,
the smallest share of its pixels that must be labelled for a block to be kept, and the seeds. The first
seed is the one the model-against-labels line is for. `--length` passes to `measure_blocks` and, when it
is not the default, is in the file's name (`budget-<section>-length-<NAME>.json`), as for the other
commands. It also passes to the label-edge line (`edges.edge_line(..., length=...)`), which measures every one of its lengths the way `--length` names, and is as before with the default. The command reads each seed's trained model where `paths.model_file` puts it, through the
loader the other readings use, and writes `results/budget-<section>.json` through the recorded run, with
the layout, the seeds, the models' hashes and the length in the file.

The section name is only a name: no section is treated differently by the code. The line "labelling, the dataset's
own repeat" is the one thing read from another section: the places the cycled section's first hand labels drew
twice, for whatever section the budget is of (see its paragraph above). The results file holds its figures
(`repeat`) and their source (`repeat_over`), and the length it was measured with is `--length`.

The tests run the command with stand-in readers and a temporary results folder. The recorded runs on the
three real sections are described in the next section; `errorbudget budget-tables <file> --section <section>
[--length <name>]` prints the table of one of them between markers, from the named file, and refuses a file of
another section or made with another length than asked for. It reads the file and writes nothing into the
results folder.

## The budgets of the three sections

**Where they come from.** Six recorded runs of `errorbudget budget <section> --width 2048 --top 320
--bottom 1536 --share 0.9 --seeds 0 1 2`, the layout fixed in [`analysis-plan.md`](analysis-plan.md), section 8,
three with the default length (`2026-12-18`) and three with `--length 2026-12-20`, all at commit `999b755`, after the
line of the dataset's own repeat was added, each with exit code 0 and a working tree clean at the start and at the
end, on 21 December 2026 (laptop time). Each budget has 8 blocks of 2,048 columns and 3 seeds. The runs with the
default length ran from 00:11:16 to 00:14:01 (initial), 00:14:03 to 00:16:28 (cycled) and 00:16:29 to 00:18:19
(stored), and wrote `results/budget-initial.json`, `results/budget-cycled.json` and `results/budget-stored.json`;
run records `results/runs/budget-<section>-repeat-20261221.run.json`. The runs with the length of 2026-12-20 ran from
00:18:20 to 00:22:09 (initial), 00:22:11 to 00:26:00 (cycled) and 00:26:01 to 00:29:13 (stored) and wrote
`results/budget-<section>-length-2026-12-20.json`; run records
`results/runs/budget-<section>-length-repeat-20261221.run.json`. The runs of 20 December, before the line existed
(with the default length at commit `9850874`, run records `results/runs/budget-<section>-redrawn-20261220.run.json`;
with the length of 2026-12-20 at commits `9850874` and `c6024e4`, run records
`results/runs/budget-<section>-length-20261220.run.json` and `budget-<section>-length-edge-20261220.run.json`), are
kept under time-stamped names, and nothing on this page is made from them. All are outside Git, like all results.

**A first run was set aside.** A first run of the three budgets on 20 December 2026 was read before the
label-edge line was corrected ([`analysis-plan.md`](analysis-plan.md), section 8, point 5, and section 9). The
runs of 20 December set its files aside under their time-stamped names (`budget-initial.20261220T103449+0800.json`,
`budget-cycled.20261220T103725+0800.json`, `budget-stored.20261220T105344+0800.json`); this page is made from the
files named above and reports nothing from those.

### The label-edge line, in words

*Area.* Source: the rows "label edges" of the area tables below. Over the three sections, half a pixel outward adds
21.9% to 25.5% to the area of in-grain and hairline cracks and 13.5% to 16.3% to that of open cracks; one pixel
outward adds 44.6% to 52.5% and 27.3% to 33.0%. Half a pixel inward takes away 21.4% to 24.4% (in-grain and
hairline) and 13.4% to 16.0% (open); one pixel inward 41.9% to 46.8% and 26.7% to 31.7%. The re-drawing alone, at
zero shift, changes the area by 0.0% to -0.5%.

*Length.* Source: the rows "label edges" of the length tables below. **The length line cannot be read as the
effect of moving an edge, and its cause is not established.** Against the label re-drawn at zero shift, the length
is lower at all four shifts, outward as well as inward, in every class and section (by 8.9% to 32.7%), which a shift
alone cannot do; and the re-drawing alone lowers the length by 1.2% to 2.5%. A suspected cause, **a guess and not
established**, was the default length measurement on diagonal runs. Since 20 December the line follows the length
named for the budget, and the three budgets were run once more with the length of 2026-12-20 to test that guess, read
by a rule fixed before the run: if the length rows at half a pixel outward and inward lay within 5% of the re-drawn
label in all three sections, the cause would be the default length measurement. They do not: with the length of
2026-12-20 they lie 10.7% to 20.3% below it, and the four shifts 8.9% to 32.8% below it, within 0.1 percentage points
of the default length's figures. **So the line stays not readable for length, cause not established**, both sets of
figures are on this page (the tables just below, and the tables beside them further down), and nothing more is tried.
This page therefore does not say that length barely moves with the label edge.

*Count.* Source: the rows "label edges" of the count tables below, as measured. One pixel inward changes the count
by +2.0% to +43.9% (a rise in all nine class and section cases); half a pixel inward by -5.1% to +12.0% (the sign
differs between cases); half a pixel outward by -3.3% to -0.2% and one pixel outward by -21.7% to -8.1% (a fall in
all nine). The re-drawing alone changes the count by 0.0% in all nine.

### Initial section

<!-- table: budget, initial -->
### Count

8 blocks, 3 seeds (0, 1, 2). Every figure is a share of the measurement itself; the model-against-labels line is for seed 0.

| Line | in_grain | hairline | open |
| --- | --- | --- | --- |
| area imaged (random) | 10.5% | 18.2% | 25.4% |
| segmentation, model against labels, seed 0 (bias) | -14.0% | -19.8% | -38.1% |
| segmentation, between seeds (random) | 25.6% | 2.3% | 18.2% |
| label edges, -1 px (bias) | +9.3% | +10.7% | +2.0% |
| label edges, -0.5 px (bias) | +0.6% | -2.7% | -5.1% |
| label edges, +0.5 px (bias) | -1.5% | -2.5% | -1.0% |
| label edges, +1 px (bias) | -9.6% | -21.7% | -8.1% |
| label edges, re-drawing at zero shift (bias) | 0.0% | 0.0% | 0.0% |
| image quality, one step coarser, to 32 nm pixels (average), three sections together (bias) | -18.4% | -24.8% | +17.6% |
| labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels (random) | 27.4% | 36.6% | 52.4% |
| labelling, the dataset's own repeat, first labelling's total over the second's, measured on the cycled section's first hand labels (bias) | +6.2% | -3.1% | -3.9% |
| labelling, a new reader against the published labels (not measured) | not measured | not measured | not measured |
| settings (cut-off and smallest object) (not measured) | not measured | not measured | not measured |
| section to section and cell to cell (not measured) | not measured | not measured | not measured |
| combined random lines | 38.9% | 41.0% | 61.0% |
| combined random lines, without the dataset's own repeat | 27.6% | 18.4% | 31.2% |

Combined: the root of the sum of squares of the random lines only. in_grain: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. hairline: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. open: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. A bias is shown with its sign and is never added in.

Label edges: each shifted line is the measurement of the label moved by that many pixels over the same label re-drawn with no shift, minus one, so it is the effect of the move alone. The re-drawing line is that re-drawn label over the label's own pixels, minus one: what the re-drawing alone does, a bias that is shown and never added in.

Labelling, the dataset's own repeat: measured on the cycled section's first hand labels, on 123 overlaps, the places where neighbouring tiles share half their pixels and the same pixels were drawn twice, each of 512 by 1,024 pixels (about 11 by 23 micrometres); no label of this section is read for it. The spread is the root of half the mean squared difference between the two drawings of an overlap, over their mean. It is combined into the combined row like every other random line, as the analysis plan says, and the total without it is also shown in the row below, because it is measured on overlaps of about 11 by 23 micrometres while the other random lines are per block, and because the dataset does not say whether a second person drew the second drawing. The other row is the total of the first drawings (the left or upper tile) over that of the second drawings, minus one: a bias, never added in. Overlaps with no crack of the class in either drawing: in_grain 1, hairline 7, open 23.

Not measured:
- labelling, a new reader against the published labels, in_grain, hairline and open: no new labels were made; the labelling kit in this repository was not used for any result
- settings (cut-off and smallest object), in_grain, hairline and open: a later piece of work
- section to section and cell to cell, in_grain, hairline and open: one section per condition, so no spread between them

### Length

8 blocks, 3 seeds (0, 1, 2). Every figure is a share of the measurement itself; the model-against-labels line is for seed 0.

| Line | in_grain | hairline | open |
| --- | --- | --- | --- |
| area imaged (random) | 11.4% | 9.0% | 31.9% |
| segmentation, model against labels, seed 0 (bias) | -37.7% | -19.1% | -35.6% |
| segmentation, between seeds (random) | 19.7% | 5.7% | 35.8% |
| label edges, -1 px (bias) | -32.0% | -32.1% | -14.2% |
| label edges, -0.5 px (bias) | -20.2% | -18.3% | -11.2% |
| label edges, +0.5 px (bias) | -18.2% | -14.0% | -11.7% |
| label edges, +1 px (bias) | -15.1% | -8.9% | -10.5% |
| label edges, re-drawing at zero shift (bias) | -2.5% | -1.7% | -1.5% |
| image quality, one step coarser, to 32 nm pixels (average), three sections together (bias) | -20.3% | -26.2% | +10.7% |
| labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels (random) | 32.6% | 28.3% | 53.1% |
| labelling, the dataset's own repeat, first labelling's total over the second's, measured on the cycled section's first hand labels (bias) | -2.7% | -4.3% | +19.2% |
| labelling, a new reader against the published labels (not measured) | not measured | not measured | not measured |
| settings (cut-off and smallest object) (not measured) | not measured | not measured | not measured |
| section to section and cell to cell (not measured) | not measured | not measured | not measured |
| combined random lines | 39.8% | 30.2% | 71.5% |
| combined random lines, without the dataset's own repeat | 22.8% | 10.6% | 47.9% |

Combined: the root of the sum of squares of the random lines only. in_grain: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. hairline: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. open: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. A bias is shown with its sign and is never added in.

Label edges: each shifted line is the measurement of the label moved by that many pixels over the same label re-drawn with no shift, minus one, so it is the effect of the move alone. The re-drawing line is that re-drawn label over the label's own pixels, minus one: what the re-drawing alone does, a bias that is shown and never added in.

Labelling, the dataset's own repeat: measured on the cycled section's first hand labels, on 123 overlaps, the places where neighbouring tiles share half their pixels and the same pixels were drawn twice, each of 512 by 1,024 pixels (about 11 by 23 micrometres); no label of this section is read for it. The spread is the root of half the mean squared difference between the two drawings of an overlap, over their mean. It is combined into the combined row like every other random line, as the analysis plan says, and the total without it is also shown in the row below, because it is measured on overlaps of about 11 by 23 micrometres while the other random lines are per block, and because the dataset does not say whether a second person drew the second drawing. The other row is the total of the first drawings (the left or upper tile) over that of the second drawings, minus one: a bias, never added in. Overlaps with no crack of the class in either drawing: in_grain 1, hairline 7, open 23.

Not measured:
- labelling, a new reader against the published labels, in_grain, hairline and open: no new labels were made; the labelling kit in this repository was not used for any result
- settings (cut-off and smallest object), in_grain, hairline and open: a later piece of work
- section to section and cell to cell, in_grain, hairline and open: one section per condition, so no spread between them

### Area

8 blocks, 3 seeds (0, 1, 2). Every figure is a share of the measurement itself; the model-against-labels line is for seed 0.

| Line | in_grain | hairline | open |
| --- | --- | --- | --- |
| area imaged (random) | 11.7% | 8.6% | 34.4% |
| segmentation, model against labels, seed 0 (bias) | -19.6% | -0.2% | -25.4% |
| segmentation, between seeds (random) | 19.5% | 6.5% | 36.4% |
| label edges, -1 px (bias) | -42.8% | -46.8% | -31.7% |
| label edges, -0.5 px (bias) | -22.3% | -24.4% | -16.0% |
| label edges, +0.5 px (bias) | +23.3% | +25.5% | +16.3% |
| label edges, +1 px (bias) | +48.4% | +52.5% | +33.0% |
| label edges, re-drawing at zero shift (bias) | -0.5% | -0.5% | -0.1% |
| image quality, one step coarser, to 32 nm pixels (average), three sections together (bias) | -12.0% | -21.0% | +12.9% |
| labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels (random) | 32.5% | 30.0% | 60.4% |
| labelling, the dataset's own repeat, first labelling's total over the second's, measured on the cycled section's first hand labels (bias) | -2.1% | -2.4% | +18.4% |
| labelling, a new reader against the published labels (not measured) | not measured | not measured | not measured |
| settings (cut-off and smallest object) (not measured) | not measured | not measured | not measured |
| section to section and cell to cell (not measured) | not measured | not measured | not measured |
| combined random lines | 39.7% | 31.9% | 78.4% |
| combined random lines, without the dataset's own repeat | 22.7% | 10.8% | 50.1% |

Combined: the root of the sum of squares of the random lines only. in_grain: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. hairline: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. open: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. A bias is shown with its sign and is never added in.

Label edges: each shifted line is the measurement of the label moved by that many pixels over the same label re-drawn with no shift, minus one, so it is the effect of the move alone. The re-drawing line is that re-drawn label over the label's own pixels, minus one: what the re-drawing alone does, a bias that is shown and never added in.

Labelling, the dataset's own repeat: measured on the cycled section's first hand labels, on 123 overlaps, the places where neighbouring tiles share half their pixels and the same pixels were drawn twice, each of 512 by 1,024 pixels (about 11 by 23 micrometres); no label of this section is read for it. The spread is the root of half the mean squared difference between the two drawings of an overlap, over their mean. It is combined into the combined row like every other random line, as the analysis plan says, and the total without it is also shown in the row below, because it is measured on overlaps of about 11 by 23 micrometres while the other random lines are per block, and because the dataset does not say whether a second person drew the second drawing. The other row is the total of the first drawings (the left or upper tile) over that of the second drawings, minus one: a bias, never added in. Overlaps with no crack of the class in either drawing: in_grain 1, hairline 7, open 23.

Not measured:
- labelling, a new reader against the published labels, in_grain, hairline and open: no new labels were made; the labelling kit in this repository was not used for any result
- settings (cut-off and smallest object), in_grain, hairline and open: a later piece of work
- section to section and cell to cell, in_grain, hairline and open: one section per condition, so no spread between them

<!-- end table -->

### Cycled section

<!-- table: budget, cycled -->
### Count

8 blocks, 3 seeds (0, 1, 2). Every figure is a share of the measurement itself; the model-against-labels line is for seed 0.

| Line | in_grain | hairline | open |
| --- | --- | --- | --- |
| area imaged (random) | 6.8% | 11.8% | 16.6% |
| segmentation, model against labels, seed 0 (bias) | -14.8% | -9.1% | -32.0% |
| segmentation, between seeds (random) | 3.7% | 6.7% | 14.8% |
| label edges, -1 px (bias) | +5.8% | +43.9% | +42.5% |
| label edges, -0.5 px (bias) | +2.2% | +12.0% | +6.2% |
| label edges, +0.5 px (bias) | -1.6% | -1.6% | -1.8% |
| label edges, +1 px (bias) | -10.2% | -11.8% | -10.3% |
| label edges, re-drawing at zero shift (bias) | 0.0% | 0.0% | 0.0% |
| image quality, one step coarser, to 32 nm pixels (average), three sections together (bias) | -18.4% | -24.8% | +17.6% |
| labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels (random) | 27.4% | 36.6% | 52.4% |
| labelling, the dataset's own repeat, first labelling's total over the second's, measured on the cycled section's first hand labels (bias) | +6.2% | -3.1% | -3.9% |
| labelling, a new reader against the published labels (not measured) | not measured | not measured | not measured |
| settings (cut-off and smallest object) (not measured) | not measured | not measured | not measured |
| section to section and cell to cell (not measured) | not measured | not measured | not measured |
| combined random lines | 28.5% | 39.0% | 56.9% |
| combined random lines, without the dataset's own repeat | 7.8% | 13.5% | 22.2% |

Combined: the root of the sum of squares of the random lines only. in_grain: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. hairline: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. open: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. A bias is shown with its sign and is never added in.

Label edges: each shifted line is the measurement of the label moved by that many pixels over the same label re-drawn with no shift, minus one, so it is the effect of the move alone. The re-drawing line is that re-drawn label over the label's own pixels, minus one: what the re-drawing alone does, a bias that is shown and never added in.

Labelling, the dataset's own repeat: measured on the cycled section's first hand labels, on 123 overlaps, the places where neighbouring tiles share half their pixels and the same pixels were drawn twice, each of 512 by 1,024 pixels (about 11 by 23 micrometres); no label of this section is read for it. The spread is the root of half the mean squared difference between the two drawings of an overlap, over their mean. It is combined into the combined row like every other random line, as the analysis plan says, and the total without it is also shown in the row below, because it is measured on overlaps of about 11 by 23 micrometres while the other random lines are per block, and because the dataset does not say whether a second person drew the second drawing. The other row is the total of the first drawings (the left or upper tile) over that of the second drawings, minus one: a bias, never added in. Overlaps with no crack of the class in either drawing: in_grain 1, hairline 7, open 23.

Not measured:
- labelling, a new reader against the published labels, in_grain, hairline and open: no new labels were made; the labelling kit in this repository was not used for any result
- settings (cut-off and smallest object), in_grain, hairline and open: a later piece of work
- section to section and cell to cell, in_grain, hairline and open: one section per condition, so no spread between them

### Length

8 blocks, 3 seeds (0, 1, 2). Every figure is a share of the measurement itself; the model-against-labels line is for seed 0.

| Line | in_grain | hairline | open |
| --- | --- | --- | --- |
| area imaged (random) | 8.7% | 14.4% | 17.7% |
| segmentation, model against labels, seed 0 (bias) | -46.5% | -45.2% | -47.8% |
| segmentation, between seeds (random) | 5.4% | 4.4% | 12.1% |
| label edges, -1 px (bias) | -31.0% | -21.5% | -14.0% |
| label edges, -0.5 px (bias) | -18.5% | -12.2% | -10.8% |
| label edges, +0.5 px (bias) | -16.2% | -10.7% | -12.1% |
| label edges, +1 px (bias) | -13.3% | -8.9% | -11.3% |
| label edges, re-drawing at zero shift (bias) | -2.5% | -1.7% | -1.2% |
| image quality, one step coarser, to 32 nm pixels (average), three sections together (bias) | -20.3% | -26.2% | +10.7% |
| labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels (random) | 32.6% | 28.3% | 53.1% |
| labelling, the dataset's own repeat, first labelling's total over the second's, measured on the cycled section's first hand labels (bias) | -2.7% | -4.3% | +19.2% |
| labelling, a new reader against the published labels (not measured) | not measured | not measured | not measured |
| settings (cut-off and smallest object) (not measured) | not measured | not measured | not measured |
| section to section and cell to cell (not measured) | not measured | not measured | not measured |
| combined random lines | 34.2% | 32.0% | 57.2% |
| combined random lines, without the dataset's own repeat | 10.2% | 15.0% | 21.5% |

Combined: the root of the sum of squares of the random lines only. in_grain: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. hairline: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. open: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. A bias is shown with its sign and is never added in.

Label edges: each shifted line is the measurement of the label moved by that many pixels over the same label re-drawn with no shift, minus one, so it is the effect of the move alone. The re-drawing line is that re-drawn label over the label's own pixels, minus one: what the re-drawing alone does, a bias that is shown and never added in.

Labelling, the dataset's own repeat: measured on the cycled section's first hand labels, on 123 overlaps, the places where neighbouring tiles share half their pixels and the same pixels were drawn twice, each of 512 by 1,024 pixels (about 11 by 23 micrometres); no label of this section is read for it. The spread is the root of half the mean squared difference between the two drawings of an overlap, over their mean. It is combined into the combined row like every other random line, as the analysis plan says, and the total without it is also shown in the row below, because it is measured on overlaps of about 11 by 23 micrometres while the other random lines are per block, and because the dataset does not say whether a second person drew the second drawing. The other row is the total of the first drawings (the left or upper tile) over that of the second drawings, minus one: a bias, never added in. Overlaps with no crack of the class in either drawing: in_grain 1, hairline 7, open 23.

Not measured:
- labelling, a new reader against the published labels, in_grain, hairline and open: no new labels were made; the labelling kit in this repository was not used for any result
- settings (cut-off and smallest object), in_grain, hairline and open: a later piece of work
- section to section and cell to cell, in_grain, hairline and open: one section per condition, so no spread between them

### Area

8 blocks, 3 seeds (0, 1, 2). Every figure is a share of the measurement itself; the model-against-labels line is for seed 0.

| Line | in_grain | hairline | open |
| --- | --- | --- | --- |
| area imaged (random) | 9.8% | 14.9% | 18.3% |
| segmentation, model against labels, seed 0 (bias) | -39.4% | -45.1% | -50.2% |
| segmentation, between seeds (random) | 8.0% | 3.2% | 11.7% |
| label edges, -1 px (bias) | -42.2% | -41.9% | -26.7% |
| label edges, -0.5 px (bias) | -21.9% | -21.4% | -13.4% |
| label edges, +0.5 px (bias) | +22.9% | +21.9% | +13.5% |
| label edges, +1 px (bias) | +47.2% | +44.6% | +27.3% |
| label edges, re-drawing at zero shift (bias) | -0.5% | -0.2% | 0.0% |
| image quality, one step coarser, to 32 nm pixels (average), three sections together (bias) | -12.0% | -21.0% | +12.9% |
| labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels (random) | 32.5% | 30.0% | 60.4% |
| labelling, the dataset's own repeat, first labelling's total over the second's, measured on the cycled section's first hand labels (bias) | -2.1% | -2.4% | +18.4% |
| labelling, a new reader against the published labels (not measured) | not measured | not measured | not measured |
| settings (cut-off and smallest object) (not measured) | not measured | not measured | not measured |
| section to section and cell to cell (not measured) | not measured | not measured | not measured |
| combined random lines | 34.9% | 33.6% | 64.2% |
| combined random lines, without the dataset's own repeat | 12.7% | 15.3% | 21.7% |

Combined: the root of the sum of squares of the random lines only. in_grain: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. hairline: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. open: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. A bias is shown with its sign and is never added in.

Label edges: each shifted line is the measurement of the label moved by that many pixels over the same label re-drawn with no shift, minus one, so it is the effect of the move alone. The re-drawing line is that re-drawn label over the label's own pixels, minus one: what the re-drawing alone does, a bias that is shown and never added in.

Labelling, the dataset's own repeat: measured on the cycled section's first hand labels, on 123 overlaps, the places where neighbouring tiles share half their pixels and the same pixels were drawn twice, each of 512 by 1,024 pixels (about 11 by 23 micrometres); no label of this section is read for it. The spread is the root of half the mean squared difference between the two drawings of an overlap, over their mean. It is combined into the combined row like every other random line, as the analysis plan says, and the total without it is also shown in the row below, because it is measured on overlaps of about 11 by 23 micrometres while the other random lines are per block, and because the dataset does not say whether a second person drew the second drawing. The other row is the total of the first drawings (the left or upper tile) over that of the second drawings, minus one: a bias, never added in. Overlaps with no crack of the class in either drawing: in_grain 1, hairline 7, open 23.

Not measured:
- labelling, a new reader against the published labels, in_grain, hairline and open: no new labels were made; the labelling kit in this repository was not used for any result
- settings (cut-off and smallest object), in_grain, hairline and open: a later piece of work
- section to section and cell to cell, in_grain, hairline and open: one section per condition, so no spread between them

<!-- end table -->

### Stored section

<!-- table: budget, stored -->
### Count

8 blocks, 3 seeds (0, 1, 2). Every figure is a share of the measurement itself; the model-against-labels line is for seed 0.

| Line | in_grain | hairline | open |
| --- | --- | --- | --- |
| area imaged (random) | 9.1% | 8.6% | 28.0% |
| segmentation, model against labels, seed 0 (bias) | +7.9% | -6.9% | -19.2% |
| segmentation, between seeds (random) | 3.0% | 5.6% | 16.6% |
| label edges, -1 px (bias) | +2.6% | +35.4% | +16.7% |
| label edges, -0.5 px (bias) | +5.4% | +10.2% | +6.7% |
| label edges, +0.5 px (bias) | -2.1% | -0.2% | -3.3% |
| label edges, +1 px (bias) | -12.7% | -11.2% | -8.3% |
| label edges, re-drawing at zero shift (bias) | 0.0% | 0.0% | 0.0% |
| image quality, one step coarser, to 32 nm pixels (average), three sections together (bias) | -18.4% | -24.8% | +17.6% |
| labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels (random) | 27.4% | 36.6% | 52.4% |
| labelling, the dataset's own repeat, first labelling's total over the second's, measured on the cycled section's first hand labels (bias) | +6.2% | -3.1% | -3.9% |
| labelling, a new reader against the published labels (not measured) | not measured | not measured | not measured |
| settings (cut-off and smallest object) (not measured) | not measured | not measured | not measured |
| section to section and cell to cell (not measured) | not measured | not measured | not measured |
| combined random lines | 29.0% | 38.0% | 61.7% |
| combined random lines, without the dataset's own repeat | 9.6% | 10.3% | 32.6% |

Combined: the root of the sum of squares of the random lines only. in_grain: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. hairline: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. open: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. A bias is shown with its sign and is never added in.

Label edges: each shifted line is the measurement of the label moved by that many pixels over the same label re-drawn with no shift, minus one, so it is the effect of the move alone. The re-drawing line is that re-drawn label over the label's own pixels, minus one: what the re-drawing alone does, a bias that is shown and never added in.

Labelling, the dataset's own repeat: measured on the cycled section's first hand labels, on 123 overlaps, the places where neighbouring tiles share half their pixels and the same pixels were drawn twice, each of 512 by 1,024 pixels (about 11 by 23 micrometres); no label of this section is read for it. The spread is the root of half the mean squared difference between the two drawings of an overlap, over their mean. It is combined into the combined row like every other random line, as the analysis plan says, and the total without it is also shown in the row below, because it is measured on overlaps of about 11 by 23 micrometres while the other random lines are per block, and because the dataset does not say whether a second person drew the second drawing. The other row is the total of the first drawings (the left or upper tile) over that of the second drawings, minus one: a bias, never added in. Overlaps with no crack of the class in either drawing: in_grain 1, hairline 7, open 23.

Not measured:
- labelling, a new reader against the published labels, in_grain, hairline and open: no new labels were made; the labelling kit in this repository was not used for any result
- settings (cut-off and smallest object), in_grain, hairline and open: a later piece of work
- section to section and cell to cell, in_grain, hairline and open: one section per condition, so no spread between them

### Length

8 blocks, 3 seeds (0, 1, 2). Every figure is a share of the measurement itself; the model-against-labels line is for seed 0.

| Line | in_grain | hairline | open |
| --- | --- | --- | --- |
| area imaged (random) | 9.8% | 8.1% | 25.5% |
| segmentation, model against labels, seed 0 (bias) | -16.9% | -9.9% | -35.5% |
| segmentation, between seeds (random) | 3.9% | 1.1% | 17.3% |
| label edges, -1 px (bias) | -32.7% | -28.3% | -17.1% |
| label edges, -0.5 px (bias) | -18.8% | -15.1% | -12.7% |
| label edges, +0.5 px (bias) | -15.2% | -13.4% | -13.3% |
| label edges, +1 px (bias) | -12.1% | -10.1% | -11.9% |
| label edges, re-drawing at zero shift (bias) | -1.8% | -1.8% | -1.4% |
| image quality, one step coarser, to 32 nm pixels (average), three sections together (bias) | -20.3% | -26.2% | +10.7% |
| labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels (random) | 32.6% | 28.3% | 53.1% |
| labelling, the dataset's own repeat, first labelling's total over the second's, measured on the cycled section's first hand labels (bias) | -2.7% | -4.3% | +19.2% |
| labelling, a new reader against the published labels (not measured) | not measured | not measured | not measured |
| settings (cut-off and smallest object) (not measured) | not measured | not measured | not measured |
| section to section and cell to cell (not measured) | not measured | not measured | not measured |
| combined random lines | 34.2% | 29.4% | 61.4% |
| combined random lines, without the dataset's own repeat | 10.5% | 8.1% | 30.8% |

Combined: the root of the sum of squares of the random lines only. in_grain: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. hairline: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. open: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. A bias is shown with its sign and is never added in.

Label edges: each shifted line is the measurement of the label moved by that many pixels over the same label re-drawn with no shift, minus one, so it is the effect of the move alone. The re-drawing line is that re-drawn label over the label's own pixels, minus one: what the re-drawing alone does, a bias that is shown and never added in.

Labelling, the dataset's own repeat: measured on the cycled section's first hand labels, on 123 overlaps, the places where neighbouring tiles share half their pixels and the same pixels were drawn twice, each of 512 by 1,024 pixels (about 11 by 23 micrometres); no label of this section is read for it. The spread is the root of half the mean squared difference between the two drawings of an overlap, over their mean. It is combined into the combined row like every other random line, as the analysis plan says, and the total without it is also shown in the row below, because it is measured on overlaps of about 11 by 23 micrometres while the other random lines are per block, and because the dataset does not say whether a second person drew the second drawing. The other row is the total of the first drawings (the left or upper tile) over that of the second drawings, minus one: a bias, never added in. Overlaps with no crack of the class in either drawing: in_grain 1, hairline 7, open 23.

Not measured:
- labelling, a new reader against the published labels, in_grain, hairline and open: no new labels were made; the labelling kit in this repository was not used for any result
- settings (cut-off and smallest object), in_grain, hairline and open: a later piece of work
- section to section and cell to cell, in_grain, hairline and open: one section per condition, so no spread between them

### Area

8 blocks, 3 seeds (0, 1, 2). Every figure is a share of the measurement itself; the model-against-labels line is for seed 0.

| Line | in_grain | hairline | open |
| --- | --- | --- | --- |
| area imaged (random) | 10.6% | 8.2% | 23.6% |
| segmentation, model against labels, seed 0 (bias) | +5.7% | -1.2% | -25.0% |
| segmentation, between seeds (random) | 5.0% | 1.8% | 17.3% |
| label edges, -1 px (bias) | -42.8% | -45.0% | -30.0% |
| label edges, -0.5 px (bias) | -22.3% | -23.2% | -15.2% |
| label edges, +0.5 px (bias) | +23.3% | +24.0% | +15.4% |
| label edges, +1 px (bias) | +48.3% | +49.2% | +31.2% |
| label edges, re-drawing at zero shift (bias) | -0.5% | -0.4% | -0.1% |
| image quality, one step coarser, to 32 nm pixels (average), three sections together (bias) | -12.0% | -21.0% | +12.9% |
| labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels (random) | 32.5% | 30.0% | 60.4% |
| labelling, the dataset's own repeat, first labelling's total over the second's, measured on the cycled section's first hand labels (bias) | -2.1% | -2.4% | +18.4% |
| labelling, a new reader against the published labels (not measured) | not measured | not measured | not measured |
| settings (cut-off and smallest object) (not measured) | not measured | not measured | not measured |
| section to section and cell to cell (not measured) | not measured | not measured | not measured |
| combined random lines | 34.6% | 31.1% | 67.1% |
| combined random lines, without the dataset's own repeat | 11.7% | 8.4% | 29.2% |

Combined: the root of the sum of squares of the random lines only. in_grain: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. hairline: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. open: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. A bias is shown with its sign and is never added in.

Label edges: each shifted line is the measurement of the label moved by that many pixels over the same label re-drawn with no shift, minus one, so it is the effect of the move alone. The re-drawing line is that re-drawn label over the label's own pixels, minus one: what the re-drawing alone does, a bias that is shown and never added in.

Labelling, the dataset's own repeat: measured on the cycled section's first hand labels, on 123 overlaps, the places where neighbouring tiles share half their pixels and the same pixels were drawn twice, each of 512 by 1,024 pixels (about 11 by 23 micrometres); no label of this section is read for it. The spread is the root of half the mean squared difference between the two drawings of an overlap, over their mean. It is combined into the combined row like every other random line, as the analysis plan says, and the total without it is also shown in the row below, because it is measured on overlaps of about 11 by 23 micrometres while the other random lines are per block, and because the dataset does not say whether a second person drew the second drawing. The other row is the total of the first drawings (the left or upper tile) over that of the second drawings, minus one: a bias, never added in. Overlaps with no crack of the class in either drawing: in_grain 1, hairline 7, open 23.

Not measured:
- labelling, a new reader against the published labels, in_grain, hairline and open: no new labels were made; the labelling kit in this repository was not used for any result
- settings (cut-off and smallest object), in_grain, hairline and open: a later piece of work
- section to section and cell to cell, in_grain, hairline and open: one section per condition, so no spread between them

<!-- end table -->

### The same three with the length of 2026-12-20, beside

In each pair of files the count and area tables are the same. In the length tables the lines of area imaged,
segmentation (model against labels and between seeds), image quality and the two combined lines differ, each by 0.2
percentage points or less, and the label-edge lines, which follow the named length since 20 December, and the two lines
of the dataset's own repeat, by 0.1 percentage points or less. The three tables below were made by `errorbudget budget
<section> --width 2048 --top 320 --bottom 1536 --share 0.9 --seeds 0 1 2 --length 2026-12-20`, recorded on 21 December
from commit `999b755` with the six runs named above; the files of the earlier runs with that length are kept under
time-stamped names.

<!-- table: budget, initial, length 2026-12-20 -->
### Count

8 blocks, 3 seeds (0, 1, 2). Every figure is a share of the measurement itself; the model-against-labels line is for seed 0.

| Line | in_grain | hairline | open |
| --- | --- | --- | --- |
| area imaged (random) | 10.5% | 18.2% | 25.4% |
| segmentation, model against labels, seed 0 (bias) | -14.0% | -19.8% | -38.1% |
| segmentation, between seeds (random) | 25.6% | 2.3% | 18.2% |
| label edges, -1 px (bias) | +9.3% | +10.7% | +2.0% |
| label edges, -0.5 px (bias) | +0.6% | -2.7% | -5.1% |
| label edges, +0.5 px (bias) | -1.5% | -2.5% | -1.0% |
| label edges, +1 px (bias) | -9.6% | -21.7% | -8.1% |
| label edges, re-drawing at zero shift (bias) | 0.0% | 0.0% | 0.0% |
| image quality, one step coarser, to 32 nm pixels (average), three sections together (bias) | -18.4% | -24.8% | +17.6% |
| labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels (random) | 27.4% | 36.6% | 52.4% |
| labelling, the dataset's own repeat, first labelling's total over the second's, measured on the cycled section's first hand labels (bias) | +6.2% | -3.1% | -3.9% |
| labelling, a new reader against the published labels (not measured) | not measured | not measured | not measured |
| settings (cut-off and smallest object) (not measured) | not measured | not measured | not measured |
| section to section and cell to cell (not measured) | not measured | not measured | not measured |
| combined random lines | 38.9% | 41.0% | 61.0% |
| combined random lines, without the dataset's own repeat | 27.6% | 18.4% | 31.2% |

Combined: the root of the sum of squares of the random lines only. in_grain: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. hairline: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. open: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. A bias is shown with its sign and is never added in.

Label edges: each shifted line is the measurement of the label moved by that many pixels over the same label re-drawn with no shift, minus one, so it is the effect of the move alone. The re-drawing line is that re-drawn label over the label's own pixels, minus one: what the re-drawing alone does, a bias that is shown and never added in.

Labelling, the dataset's own repeat: measured on the cycled section's first hand labels, on 123 overlaps, the places where neighbouring tiles share half their pixels and the same pixels were drawn twice, each of 512 by 1,024 pixels (about 11 by 23 micrometres); no label of this section is read for it. The spread is the root of half the mean squared difference between the two drawings of an overlap, over their mean. It is combined into the combined row like every other random line, as the analysis plan says, and the total without it is also shown in the row below, because it is measured on overlaps of about 11 by 23 micrometres while the other random lines are per block, and because the dataset does not say whether a second person drew the second drawing. The other row is the total of the first drawings (the left or upper tile) over that of the second drawings, minus one: a bias, never added in. Overlaps with no crack of the class in either drawing: in_grain 1, hairline 7, open 23.

Not measured:
- labelling, a new reader against the published labels, in_grain, hairline and open: no new labels were made; the labelling kit in this repository was not used for any result
- settings (cut-off and smallest object), in_grain, hairline and open: a later piece of work
- section to section and cell to cell, in_grain, hairline and open: one section per condition, so no spread between them

### Length

8 blocks, 3 seeds (0, 1, 2). Every figure is a share of the measurement itself; the model-against-labels line is for seed 0.

| Line | in_grain | hairline | open |
| --- | --- | --- | --- |
| area imaged (random) | 11.4% | 9.0% | 31.9% |
| segmentation, model against labels, seed 0 (bias) | -37.5% | -18.9% | -35.6% |
| segmentation, between seeds (random) | 19.6% | 5.7% | 35.8% |
| label edges, -1 px (bias) | -32.0% | -32.1% | -14.2% |
| label edges, -0.5 px (bias) | -20.3% | -18.4% | -11.2% |
| label edges, +0.5 px (bias) | -18.2% | -14.0% | -11.6% |
| label edges, +1 px (bias) | -15.1% | -8.9% | -10.5% |
| label edges, re-drawing at zero shift (bias) | -2.5% | -1.6% | -1.5% |
| image quality, one step coarser, to 32 nm pixels (average), three sections together (bias) | -20.4% | -26.3% | +10.8% |
| labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels (random) | 32.5% | 28.3% | 53.1% |
| labelling, the dataset's own repeat, first labelling's total over the second's, measured on the cycled section's first hand labels (bias) | -2.7% | -4.2% | +19.1% |
| labelling, a new reader against the published labels (not measured) | not measured | not measured | not measured |
| settings (cut-off and smallest object) (not measured) | not measured | not measured | not measured |
| section to section and cell to cell (not measured) | not measured | not measured | not measured |
| combined random lines | 39.6% | 30.2% | 71.5% |
| combined random lines, without the dataset's own repeat | 22.7% | 10.7% | 47.9% |

Combined: the root of the sum of squares of the random lines only. in_grain: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. hairline: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. open: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. A bias is shown with its sign and is never added in.

Label edges: each shifted line is the measurement of the label moved by that many pixels over the same label re-drawn with no shift, minus one, so it is the effect of the move alone. The re-drawing line is that re-drawn label over the label's own pixels, minus one: what the re-drawing alone does, a bias that is shown and never added in.

Labelling, the dataset's own repeat: measured on the cycled section's first hand labels, on 123 overlaps, the places where neighbouring tiles share half their pixels and the same pixels were drawn twice, each of 512 by 1,024 pixels (about 11 by 23 micrometres); no label of this section is read for it. The spread is the root of half the mean squared difference between the two drawings of an overlap, over their mean. It is combined into the combined row like every other random line, as the analysis plan says, and the total without it is also shown in the row below, because it is measured on overlaps of about 11 by 23 micrometres while the other random lines are per block, and because the dataset does not say whether a second person drew the second drawing. The other row is the total of the first drawings (the left or upper tile) over that of the second drawings, minus one: a bias, never added in. Overlaps with no crack of the class in either drawing: in_grain 1, hairline 7, open 23.

Not measured:
- labelling, a new reader against the published labels, in_grain, hairline and open: no new labels were made; the labelling kit in this repository was not used for any result
- settings (cut-off and smallest object), in_grain, hairline and open: a later piece of work
- section to section and cell to cell, in_grain, hairline and open: one section per condition, so no spread between them

### Area

8 blocks, 3 seeds (0, 1, 2). Every figure is a share of the measurement itself; the model-against-labels line is for seed 0.

| Line | in_grain | hairline | open |
| --- | --- | --- | --- |
| area imaged (random) | 11.7% | 8.6% | 34.4% |
| segmentation, model against labels, seed 0 (bias) | -19.6% | -0.2% | -25.4% |
| segmentation, between seeds (random) | 19.5% | 6.5% | 36.4% |
| label edges, -1 px (bias) | -42.8% | -46.8% | -31.7% |
| label edges, -0.5 px (bias) | -22.3% | -24.4% | -16.0% |
| label edges, +0.5 px (bias) | +23.3% | +25.5% | +16.3% |
| label edges, +1 px (bias) | +48.4% | +52.5% | +33.0% |
| label edges, re-drawing at zero shift (bias) | -0.5% | -0.5% | -0.1% |
| image quality, one step coarser, to 32 nm pixels (average), three sections together (bias) | -12.0% | -21.0% | +12.9% |
| labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels (random) | 32.5% | 30.0% | 60.4% |
| labelling, the dataset's own repeat, first labelling's total over the second's, measured on the cycled section's first hand labels (bias) | -2.1% | -2.4% | +18.4% |
| labelling, a new reader against the published labels (not measured) | not measured | not measured | not measured |
| settings (cut-off and smallest object) (not measured) | not measured | not measured | not measured |
| section to section and cell to cell (not measured) | not measured | not measured | not measured |
| combined random lines | 39.7% | 31.9% | 78.4% |
| combined random lines, without the dataset's own repeat | 22.7% | 10.8% | 50.1% |

Combined: the root of the sum of squares of the random lines only. in_grain: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. hairline: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. open: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. A bias is shown with its sign and is never added in.

Label edges: each shifted line is the measurement of the label moved by that many pixels over the same label re-drawn with no shift, minus one, so it is the effect of the move alone. The re-drawing line is that re-drawn label over the label's own pixels, minus one: what the re-drawing alone does, a bias that is shown and never added in.

Labelling, the dataset's own repeat: measured on the cycled section's first hand labels, on 123 overlaps, the places where neighbouring tiles share half their pixels and the same pixels were drawn twice, each of 512 by 1,024 pixels (about 11 by 23 micrometres); no label of this section is read for it. The spread is the root of half the mean squared difference between the two drawings of an overlap, over their mean. It is combined into the combined row like every other random line, as the analysis plan says, and the total without it is also shown in the row below, because it is measured on overlaps of about 11 by 23 micrometres while the other random lines are per block, and because the dataset does not say whether a second person drew the second drawing. The other row is the total of the first drawings (the left or upper tile) over that of the second drawings, minus one: a bias, never added in. Overlaps with no crack of the class in either drawing: in_grain 1, hairline 7, open 23.

Not measured:
- labelling, a new reader against the published labels, in_grain, hairline and open: no new labels were made; the labelling kit in this repository was not used for any result
- settings (cut-off and smallest object), in_grain, hairline and open: a later piece of work
- section to section and cell to cell, in_grain, hairline and open: one section per condition, so no spread between them

<!-- end table -->

<!-- table: budget, cycled, length 2026-12-20 -->
### Count

8 blocks, 3 seeds (0, 1, 2). Every figure is a share of the measurement itself; the model-against-labels line is for seed 0.

| Line | in_grain | hairline | open |
| --- | --- | --- | --- |
| area imaged (random) | 6.8% | 11.8% | 16.6% |
| segmentation, model against labels, seed 0 (bias) | -14.8% | -9.1% | -32.0% |
| segmentation, between seeds (random) | 3.7% | 6.7% | 14.8% |
| label edges, -1 px (bias) | +5.8% | +43.9% | +42.5% |
| label edges, -0.5 px (bias) | +2.2% | +12.0% | +6.2% |
| label edges, +0.5 px (bias) | -1.6% | -1.6% | -1.8% |
| label edges, +1 px (bias) | -10.2% | -11.8% | -10.3% |
| label edges, re-drawing at zero shift (bias) | 0.0% | 0.0% | 0.0% |
| image quality, one step coarser, to 32 nm pixels (average), three sections together (bias) | -18.4% | -24.8% | +17.6% |
| labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels (random) | 27.4% | 36.6% | 52.4% |
| labelling, the dataset's own repeat, first labelling's total over the second's, measured on the cycled section's first hand labels (bias) | +6.2% | -3.1% | -3.9% |
| labelling, a new reader against the published labels (not measured) | not measured | not measured | not measured |
| settings (cut-off and smallest object) (not measured) | not measured | not measured | not measured |
| section to section and cell to cell (not measured) | not measured | not measured | not measured |
| combined random lines | 28.5% | 39.0% | 56.9% |
| combined random lines, without the dataset's own repeat | 7.8% | 13.5% | 22.2% |

Combined: the root of the sum of squares of the random lines only. in_grain: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. hairline: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. open: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. A bias is shown with its sign and is never added in.

Label edges: each shifted line is the measurement of the label moved by that many pixels over the same label re-drawn with no shift, minus one, so it is the effect of the move alone. The re-drawing line is that re-drawn label over the label's own pixels, minus one: what the re-drawing alone does, a bias that is shown and never added in.

Labelling, the dataset's own repeat: measured on the cycled section's first hand labels, on 123 overlaps, the places where neighbouring tiles share half their pixels and the same pixels were drawn twice, each of 512 by 1,024 pixels (about 11 by 23 micrometres); no label of this section is read for it. The spread is the root of half the mean squared difference between the two drawings of an overlap, over their mean. It is combined into the combined row like every other random line, as the analysis plan says, and the total without it is also shown in the row below, because it is measured on overlaps of about 11 by 23 micrometres while the other random lines are per block, and because the dataset does not say whether a second person drew the second drawing. The other row is the total of the first drawings (the left or upper tile) over that of the second drawings, minus one: a bias, never added in. Overlaps with no crack of the class in either drawing: in_grain 1, hairline 7, open 23.

Not measured:
- labelling, a new reader against the published labels, in_grain, hairline and open: no new labels were made; the labelling kit in this repository was not used for any result
- settings (cut-off and smallest object), in_grain, hairline and open: a later piece of work
- section to section and cell to cell, in_grain, hairline and open: one section per condition, so no spread between them

### Length

8 blocks, 3 seeds (0, 1, 2). Every figure is a share of the measurement itself; the model-against-labels line is for seed 0.

| Line | in_grain | hairline | open |
| --- | --- | --- | --- |
| area imaged (random) | 8.6% | 14.4% | 17.7% |
| segmentation, model against labels, seed 0 (bias) | -46.3% | -45.1% | -47.8% |
| segmentation, between seeds (random) | 5.5% | 4.4% | 12.1% |
| label edges, -1 px (bias) | -31.1% | -21.5% | -14.0% |
| label edges, -0.5 px (bias) | -18.6% | -12.3% | -10.8% |
| label edges, +0.5 px (bias) | -16.2% | -10.7% | -12.0% |
| label edges, +1 px (bias) | -13.4% | -9.0% | -11.3% |
| label edges, re-drawing at zero shift (bias) | -2.4% | -1.7% | -1.1% |
| image quality, one step coarser, to 32 nm pixels (average), three sections together (bias) | -20.4% | -26.3% | +10.8% |
| labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels (random) | 32.5% | 28.3% | 53.1% |
| labelling, the dataset's own repeat, first labelling's total over the second's, measured on the cycled section's first hand labels (bias) | -2.7% | -4.2% | +19.1% |
| labelling, a new reader against the published labels (not measured) | not measured | not measured | not measured |
| settings (cut-off and smallest object) (not measured) | not measured | not measured | not measured |
| section to section and cell to cell (not measured) | not measured | not measured | not measured |
| combined random lines | 34.1% | 32.0% | 57.2% |
| combined random lines, without the dataset's own repeat | 10.2% | 15.0% | 21.5% |

Combined: the root of the sum of squares of the random lines only. in_grain: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. hairline: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. open: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. A bias is shown with its sign and is never added in.

Label edges: each shifted line is the measurement of the label moved by that many pixels over the same label re-drawn with no shift, minus one, so it is the effect of the move alone. The re-drawing line is that re-drawn label over the label's own pixels, minus one: what the re-drawing alone does, a bias that is shown and never added in.

Labelling, the dataset's own repeat: measured on the cycled section's first hand labels, on 123 overlaps, the places where neighbouring tiles share half their pixels and the same pixels were drawn twice, each of 512 by 1,024 pixels (about 11 by 23 micrometres); no label of this section is read for it. The spread is the root of half the mean squared difference between the two drawings of an overlap, over their mean. It is combined into the combined row like every other random line, as the analysis plan says, and the total without it is also shown in the row below, because it is measured on overlaps of about 11 by 23 micrometres while the other random lines are per block, and because the dataset does not say whether a second person drew the second drawing. The other row is the total of the first drawings (the left or upper tile) over that of the second drawings, minus one: a bias, never added in. Overlaps with no crack of the class in either drawing: in_grain 1, hairline 7, open 23.

Not measured:
- labelling, a new reader against the published labels, in_grain, hairline and open: no new labels were made; the labelling kit in this repository was not used for any result
- settings (cut-off and smallest object), in_grain, hairline and open: a later piece of work
- section to section and cell to cell, in_grain, hairline and open: one section per condition, so no spread between them

### Area

8 blocks, 3 seeds (0, 1, 2). Every figure is a share of the measurement itself; the model-against-labels line is for seed 0.

| Line | in_grain | hairline | open |
| --- | --- | --- | --- |
| area imaged (random) | 9.8% | 14.9% | 18.3% |
| segmentation, model against labels, seed 0 (bias) | -39.4% | -45.1% | -50.2% |
| segmentation, between seeds (random) | 8.0% | 3.2% | 11.7% |
| label edges, -1 px (bias) | -42.2% | -41.9% | -26.7% |
| label edges, -0.5 px (bias) | -21.9% | -21.4% | -13.4% |
| label edges, +0.5 px (bias) | +22.9% | +21.9% | +13.5% |
| label edges, +1 px (bias) | +47.2% | +44.6% | +27.3% |
| label edges, re-drawing at zero shift (bias) | -0.5% | -0.2% | 0.0% |
| image quality, one step coarser, to 32 nm pixels (average), three sections together (bias) | -12.0% | -21.0% | +12.9% |
| labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels (random) | 32.5% | 30.0% | 60.4% |
| labelling, the dataset's own repeat, first labelling's total over the second's, measured on the cycled section's first hand labels (bias) | -2.1% | -2.4% | +18.4% |
| labelling, a new reader against the published labels (not measured) | not measured | not measured | not measured |
| settings (cut-off and smallest object) (not measured) | not measured | not measured | not measured |
| section to section and cell to cell (not measured) | not measured | not measured | not measured |
| combined random lines | 34.9% | 33.6% | 64.2% |
| combined random lines, without the dataset's own repeat | 12.7% | 15.3% | 21.7% |

Combined: the root of the sum of squares of the random lines only. in_grain: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. hairline: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. open: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. A bias is shown with its sign and is never added in.

Label edges: each shifted line is the measurement of the label moved by that many pixels over the same label re-drawn with no shift, minus one, so it is the effect of the move alone. The re-drawing line is that re-drawn label over the label's own pixels, minus one: what the re-drawing alone does, a bias that is shown and never added in.

Labelling, the dataset's own repeat: measured on the cycled section's first hand labels, on 123 overlaps, the places where neighbouring tiles share half their pixels and the same pixels were drawn twice, each of 512 by 1,024 pixels (about 11 by 23 micrometres); no label of this section is read for it. The spread is the root of half the mean squared difference between the two drawings of an overlap, over their mean. It is combined into the combined row like every other random line, as the analysis plan says, and the total without it is also shown in the row below, because it is measured on overlaps of about 11 by 23 micrometres while the other random lines are per block, and because the dataset does not say whether a second person drew the second drawing. The other row is the total of the first drawings (the left or upper tile) over that of the second drawings, minus one: a bias, never added in. Overlaps with no crack of the class in either drawing: in_grain 1, hairline 7, open 23.

Not measured:
- labelling, a new reader against the published labels, in_grain, hairline and open: no new labels were made; the labelling kit in this repository was not used for any result
- settings (cut-off and smallest object), in_grain, hairline and open: a later piece of work
- section to section and cell to cell, in_grain, hairline and open: one section per condition, so no spread between them

<!-- end table -->

<!-- table: budget, stored, length 2026-12-20 -->
### Count

8 blocks, 3 seeds (0, 1, 2). Every figure is a share of the measurement itself; the model-against-labels line is for seed 0.

| Line | in_grain | hairline | open |
| --- | --- | --- | --- |
| area imaged (random) | 9.1% | 8.6% | 28.0% |
| segmentation, model against labels, seed 0 (bias) | +7.9% | -6.9% | -19.2% |
| segmentation, between seeds (random) | 3.0% | 5.6% | 16.6% |
| label edges, -1 px (bias) | +2.6% | +35.4% | +16.7% |
| label edges, -0.5 px (bias) | +5.4% | +10.2% | +6.7% |
| label edges, +0.5 px (bias) | -2.1% | -0.2% | -3.3% |
| label edges, +1 px (bias) | -12.7% | -11.2% | -8.3% |
| label edges, re-drawing at zero shift (bias) | 0.0% | 0.0% | 0.0% |
| image quality, one step coarser, to 32 nm pixels (average), three sections together (bias) | -18.4% | -24.8% | +17.6% |
| labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels (random) | 27.4% | 36.6% | 52.4% |
| labelling, the dataset's own repeat, first labelling's total over the second's, measured on the cycled section's first hand labels (bias) | +6.2% | -3.1% | -3.9% |
| labelling, a new reader against the published labels (not measured) | not measured | not measured | not measured |
| settings (cut-off and smallest object) (not measured) | not measured | not measured | not measured |
| section to section and cell to cell (not measured) | not measured | not measured | not measured |
| combined random lines | 29.0% | 38.0% | 61.7% |
| combined random lines, without the dataset's own repeat | 9.6% | 10.3% | 32.6% |

Combined: the root of the sum of squares of the random lines only. in_grain: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. hairline: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. open: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. A bias is shown with its sign and is never added in.

Label edges: each shifted line is the measurement of the label moved by that many pixels over the same label re-drawn with no shift, minus one, so it is the effect of the move alone. The re-drawing line is that re-drawn label over the label's own pixels, minus one: what the re-drawing alone does, a bias that is shown and never added in.

Labelling, the dataset's own repeat: measured on the cycled section's first hand labels, on 123 overlaps, the places where neighbouring tiles share half their pixels and the same pixels were drawn twice, each of 512 by 1,024 pixels (about 11 by 23 micrometres); no label of this section is read for it. The spread is the root of half the mean squared difference between the two drawings of an overlap, over their mean. It is combined into the combined row like every other random line, as the analysis plan says, and the total without it is also shown in the row below, because it is measured on overlaps of about 11 by 23 micrometres while the other random lines are per block, and because the dataset does not say whether a second person drew the second drawing. The other row is the total of the first drawings (the left or upper tile) over that of the second drawings, minus one: a bias, never added in. Overlaps with no crack of the class in either drawing: in_grain 1, hairline 7, open 23.

Not measured:
- labelling, a new reader against the published labels, in_grain, hairline and open: no new labels were made; the labelling kit in this repository was not used for any result
- settings (cut-off and smallest object), in_grain, hairline and open: a later piece of work
- section to section and cell to cell, in_grain, hairline and open: one section per condition, so no spread between them

### Length

8 blocks, 3 seeds (0, 1, 2). Every figure is a share of the measurement itself; the model-against-labels line is for seed 0.

| Line | in_grain | hairline | open |
| --- | --- | --- | --- |
| area imaged (random) | 9.7% | 8.1% | 25.5% |
| segmentation, model against labels, seed 0 (bias) | -16.8% | -9.9% | -35.5% |
| segmentation, between seeds (random) | 3.9% | 1.2% | 17.3% |
| label edges, -1 px (bias) | -32.8% | -28.3% | -17.1% |
| label edges, -0.5 px (bias) | -18.9% | -15.2% | -12.7% |
| label edges, +0.5 px (bias) | -15.2% | -13.4% | -13.3% |
| label edges, +1 px (bias) | -12.1% | -10.2% | -11.9% |
| label edges, re-drawing at zero shift (bias) | -1.8% | -1.7% | -1.3% |
| image quality, one step coarser, to 32 nm pixels (average), three sections together (bias) | -20.4% | -26.3% | +10.8% |
| labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels (random) | 32.5% | 28.3% | 53.1% |
| labelling, the dataset's own repeat, first labelling's total over the second's, measured on the cycled section's first hand labels (bias) | -2.7% | -4.2% | +19.1% |
| labelling, a new reader against the published labels (not measured) | not measured | not measured | not measured |
| settings (cut-off and smallest object) (not measured) | not measured | not measured | not measured |
| section to section and cell to cell (not measured) | not measured | not measured | not measured |
| combined random lines | 34.1% | 29.4% | 61.4% |
| combined random lines, without the dataset's own repeat | 10.5% | 8.1% | 30.8% |

Combined: the root of the sum of squares of the random lines only. in_grain: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. hairline: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. open: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. A bias is shown with its sign and is never added in.

Label edges: each shifted line is the measurement of the label moved by that many pixels over the same label re-drawn with no shift, minus one, so it is the effect of the move alone. The re-drawing line is that re-drawn label over the label's own pixels, minus one: what the re-drawing alone does, a bias that is shown and never added in.

Labelling, the dataset's own repeat: measured on the cycled section's first hand labels, on 123 overlaps, the places where neighbouring tiles share half their pixels and the same pixels were drawn twice, each of 512 by 1,024 pixels (about 11 by 23 micrometres); no label of this section is read for it. The spread is the root of half the mean squared difference between the two drawings of an overlap, over their mean. It is combined into the combined row like every other random line, as the analysis plan says, and the total without it is also shown in the row below, because it is measured on overlaps of about 11 by 23 micrometres while the other random lines are per block, and because the dataset does not say whether a second person drew the second drawing. The other row is the total of the first drawings (the left or upper tile) over that of the second drawings, minus one: a bias, never added in. Overlaps with no crack of the class in either drawing: in_grain 1, hairline 7, open 23.

Not measured:
- labelling, a new reader against the published labels, in_grain, hairline and open: no new labels were made; the labelling kit in this repository was not used for any result
- settings (cut-off and smallest object), in_grain, hairline and open: a later piece of work
- section to section and cell to cell, in_grain, hairline and open: one section per condition, so no spread between them

### Area

8 blocks, 3 seeds (0, 1, 2). Every figure is a share of the measurement itself; the model-against-labels line is for seed 0.

| Line | in_grain | hairline | open |
| --- | --- | --- | --- |
| area imaged (random) | 10.6% | 8.2% | 23.6% |
| segmentation, model against labels, seed 0 (bias) | +5.7% | -1.2% | -25.0% |
| segmentation, between seeds (random) | 5.0% | 1.8% | 17.3% |
| label edges, -1 px (bias) | -42.8% | -45.0% | -30.0% |
| label edges, -0.5 px (bias) | -22.3% | -23.2% | -15.2% |
| label edges, +0.5 px (bias) | +23.3% | +24.0% | +15.4% |
| label edges, +1 px (bias) | +48.3% | +49.2% | +31.2% |
| label edges, re-drawing at zero shift (bias) | -0.5% | -0.4% | -0.1% |
| image quality, one step coarser, to 32 nm pixels (average), three sections together (bias) | -12.0% | -21.0% | +12.9% |
| labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels (random) | 32.5% | 30.0% | 60.4% |
| labelling, the dataset's own repeat, first labelling's total over the second's, measured on the cycled section's first hand labels (bias) | -2.1% | -2.4% | +18.4% |
| labelling, a new reader against the published labels (not measured) | not measured | not measured | not measured |
| settings (cut-off and smallest object) (not measured) | not measured | not measured | not measured |
| section to section and cell to cell (not measured) | not measured | not measured | not measured |
| combined random lines | 34.6% | 31.1% | 67.1% |
| combined random lines, without the dataset's own repeat | 11.7% | 8.4% | 29.2% |

Combined: the root of the sum of squares of the random lines only. in_grain: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. hairline: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. open: area imaged; segmentation, between seeds; labelling, the dataset's own repeat, spread of two labellings of one area, measured on the cycled section's first hand labels. A bias is shown with its sign and is never added in.

Label edges: each shifted line is the measurement of the label moved by that many pixels over the same label re-drawn with no shift, minus one, so it is the effect of the move alone. The re-drawing line is that re-drawn label over the label's own pixels, minus one: what the re-drawing alone does, a bias that is shown and never added in.

Labelling, the dataset's own repeat: measured on the cycled section's first hand labels, on 123 overlaps, the places where neighbouring tiles share half their pixels and the same pixels were drawn twice, each of 512 by 1,024 pixels (about 11 by 23 micrometres); no label of this section is read for it. The spread is the root of half the mean squared difference between the two drawings of an overlap, over their mean. It is combined into the combined row like every other random line, as the analysis plan says, and the total without it is also shown in the row below, because it is measured on overlaps of about 11 by 23 micrometres while the other random lines are per block, and because the dataset does not say whether a second person drew the second drawing. The other row is the total of the first drawings (the left or upper tile) over that of the second drawings, minus one: a bias, never added in. Overlaps with no crack of the class in either drawing: in_grain 1, hairline 7, open 23.

Not measured:
- labelling, a new reader against the published labels, in_grain, hairline and open: no new labels were made; the labelling kit in this repository was not used for any result
- settings (cut-off and smallest object), in_grain, hairline and open: a later piece of work
- section to section and cell to cell, in_grain, hairline and open: one section per condition, so no spread between them

<!-- end table -->

### What the tables leave out

The six recorded budgets were run again on 21 December, after the line "labelling, the dataset's own repeat" was
added, and the tables above are those files' own text. They hold the line's spread and its ratio of totals, measured on
the cycled section's first hand labels, the combined row with it and the row without it, and "labelling, a new reader
against the published labels" as `not measured` ("no new labels were made; the labelling kit in this repository was not
used for any result"). What the line's figures show is not yet written here.

## Does the verdict change when label edges move?

**Run on 21 December 2026.** One recorded run, from a clean copy of `main` at commit `9a54423`, step
`shifted-verdicts-20261221`, from 01:23:18 to 01:25:36 (laptop time), exit code 0: `uv run errorbudget shifted-verdicts
initial cycled --k 0 --method log-t --repeats 2000 --seed 1` (no model and no graphics card; the time had been put
beforehand at an estimate of about 16 minutes, from made-up tiles). It wrote `shifted-verdicts-initial-cycled.json`, and
its rows with the published labels as they are reproduce the recorded verdicts. `uv run errorbudget shifted-verdicts
initial cycled --layout-only` prints only the number of tiles to move, the number of crops in each set, the number of
crops drawn and that estimate; it reads no label and no map value. The tables at the end of this section are `uv run
errorbudget shifted-tables <file>` on that file, held equal to its output byte for byte; what they show is not yet
written here.

**What the scope promises, and what this adds.** The scope says, under the second study, that labels are shifted by half
a pixel and one pixel each way and that the report shows whether the verdict changes. The label-edge line of the budgets
above shows what moving every edge does to one section's **total**. This reading shows what it does to the **verdict**
between the initial and the cycled section: the same corrected totals, the same ratio with its range and the same three
answers at the same four tolerances (10%, 20%, 30% and 50%) as the recorded verdicts, with only the labels' edges moved.
It re-scores nothing: Prediction 3's file and the recorded verdicts
(`section-verdicts-k0-log-t-initial-cycled-stored.json`, the step `p3-verdicts-k0`) stay as they are. A verdict that
changes with the label edge is a result and is written as one; so is one that does not.

**What is read.**

- The initial and the cycled section only. The analysis plan ([`analysis-plan.md`](analysis-plan.md),
  docs/analysis-plan.md, section 2) lets the stored section's published labels be read for its error budget, Prediction
  3 and the corrected totals, "and for nothing else new". A verdict on moved labels is a new use, so the stored section
  is refused, by the functions and by the command, with a sentence.
- The shifts of the label-edge line: -1, -0.5, +0.5 and +1 pixel, each class moved on its own, each whole tile moved and
  then cut into crops, so that a crack that crosses a crop's border is moved as the crack it is.
- **The base is the label re-drawn at zero shift**, as for the label-edge line, because every shifted picture is a
  re-drawn label moved. The re-drawing's own effect is a row of its own: the labels re-drawn, against the published
  labels as they are.
- The estimate the plan scores: `--k 0` (the labelled crops alone, the model choosing only where to look), range
  `log-t`, 2,000 repeats, seed 1, the guided choice of crops, 10 crops for the initial section and 11 for the cycled, as
  `label-draws` ran them. No example costs: the cost table is not part of this reading.
- **Area only.** The corrected totals are crack areas. Length is not computed here (proposed, the project's own choice):
  the label-edge line can be read for area but not for length, because against the re-drawn label the length comes out
  lower at every shift, outward as well as inward, which moving an edge cannot do, and the cause is not established
  (issue 77). The alternative is corrected totals of length on shifted labels, shown with that caution; it was not taken
  because no corrected total of length exists in the project and the result could not be read.
- For the class "all classes", the union of the three class pictures is moved as one label, as `coarsen` treats it
  (proposed, the project's own choice). The alternative is the sum of the three moved classes, which counts an overlap
  twice.
- Besides the rows with both sections moved alike, four rows per class move one section and leave the other re-drawn:
  the initial section at +0.5 against the cycled re-drawn, the cycled at +0.5 against the initial re-drawn, and the same
  at -0.5 (proposed, the project's own choice). They are the case of a labeller who draws wider on one sample than on
  the other; a shift applied to both sections partly cancels in the ratio, and one applied to a single section does not.
  They cost no new draws: repeat `i` of one version is paired with repeat `i` of the other. The alternative is no such
  rows, which leaves out the case where moving edges most plausibly changes a ratio.

**How it is held that only the labels change.** The crops drawn in each repeat do not depend on the labels: the guided
choice cuts its groups and shares out its crops on the model's marked share of each crop, and each repeat is drawn with
the seed of its number. So with the same crops, the same map, the same seed and the same numbers of crops, every repeat
draws the same crops under every shift, and only each crop's label value changes. The population of each version is the
section's published set with only its `label` replaced; a test holds the crops drawn in every repeat equal under every
version. The run also computes the reading with the published labels as they are, and compares it, field for field (the
ratio, its lower and upper ends, the answers at each tolerance, the tolerances where the answer flips and the shares of
the repeats giving each answer), with the initial-and-cycled entries at the scored level of the recorded file. Equal:
the result says "reproduces the recorded verdicts". Not equal: the command ends with exit code 2, the result lists each
difference, and nothing of the shifted reading is put on this page until the cause is found. The recorded file is never
written.

**What each row says.** Each row also says whether its answer at any tolerance differs from the base's answer at that
tolerance (both sections re-drawn, no shift), and which tolerances. The same comparison with the published labels as
they are is in the results file (`differs_from_published`), not in the tables. Every corrected total is corrected towards the dataset's published labels, not towards the truth.

<!-- table: shifted verdicts, in-grain -->
| Labels | Initial: corrected total, share of the set's area (95% range) | Cycled: corrected total, share of the set's area (95% range) | Ratio cycled over initial (95% range) | Answer at 10% | Answer at 20% | Answer at 30% | Answer at 50% | Repeats giving the base's answer at 20% | Differs from zero shift |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| both as published | 0.085% (0.024% to 0.308%) | 0.408% (0.213% to 0.781%) | 4.78 (1.35 to 16.96) | real (B higher) | real (B higher) | real (B higher) | cannot tell | 5.6% | no |
| both re-drawn, zero shift | 0.085% (0.023% to 0.307%) | 0.406% (0.210% to 0.784%) | 4.80 (1.35 to 17.08) | real (B higher) | real (B higher) | real (B higher) | cannot tell | 5.6% | no |
| both -1 | 0.039% (0.010% to 0.151%) | 0.230% (0.105% to 0.505%) | 5.87 (1.60 to 21.56) | real (B higher) | real (B higher) | real (B higher) | real (B higher) | 7.0% | yes, at 50% |
| both -0.5 | 0.060% (0.017% to 0.210%) | 0.315% (0.155% to 0.642%) | 5.30 (1.52 to 18.48) | real (B higher) | real (B higher) | real (B higher) | real (B higher) | 6.4% | yes, at 50% |
| both +0.5 | 0.110% (0.030% to 0.412%) | 0.502% (0.271% to 0.930%) | 4.55 (1.25 to 16.55) | real (B higher) | real (B higher) | cannot tell | cannot tell | 5.5% | yes, at 30% |
| both +1 | 0.137% (0.037% to 0.511%) | 0.604% (0.339% to 1.074%) | 4.40 (1.21 to 15.90) | real (B higher) | real (B higher) | cannot tell | cannot tell | 5.3% | yes, at 30% |
| initial -0.5, cycled re-drawn | 0.060% (0.017% to 0.210%) | 0.406% (0.210% to 0.784%) | 6.82 (1.97 to 23.69) | real (B higher) | real (B higher) | real (B higher) | real (B higher) | 10.1% | yes, at 50% |
| cycled -0.5, initial re-drawn | 0.085% (0.023% to 0.307%) | 0.315% (0.155% to 0.642%) | 3.72 (1.04 to 13.31) | cannot tell | cannot tell | cannot tell | cannot tell | 3.3% | yes, at 10%, 20%, 30% |
| initial +0.5, cycled re-drawn | 0.110% (0.030% to 0.412%) | 0.406% (0.210% to 0.784%) | 3.68 (1.01 to 13.41) | cannot tell | cannot tell | cannot tell | cannot tell | 3.4% | yes, at 10%, 20%, 30% |
| cycled +0.5, initial re-drawn | 0.085% (0.023% to 0.307%) | 0.502% (0.271% to 0.930%) | 5.93 (1.67 to 21.07) | real (B higher) | real (B higher) | real (B higher) | real (B higher) | 9.1% | yes, at 50% |

Every corrected total is corrected towards the dataset's published labels, not towards the truth. k = 0, range log-t, 2000 repeats, seed 1; area only. The base is both sections' label re-drawn at zero shift; the re-drawing's own effect is the row of the re-drawn labels against the published labels as they are.
<!-- end table -->

<!-- table: shifted verdicts, hairline -->
| Labels | Initial: corrected total, share of the set's area (95% range) | Cycled: corrected total, share of the set's area (95% range) | Ratio cycled over initial (95% range) | Answer at 10% | Answer at 20% | Answer at 30% | Answer at 50% | Repeats giving the base's answer at 20% | Differs from zero shift |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| both as published | 0.454% (0.366% to 0.562%) | 0.444% (0.267% to 0.739%) | 0.98 (0.59 to 1.64) | cannot tell | cannot tell | cannot tell | cannot tell | 97.7% | no |
| both re-drawn, zero shift | 0.450% (0.363% to 0.558%) | 0.443% (0.266% to 0.737%) | 0.98 (0.59 to 1.65) | cannot tell | cannot tell | cannot tell | cannot tell | 97.7% | no |
| both -1 | 0.228% (0.186% to 0.279%) | 0.257% (0.147% to 0.450%) | 1.13 (0.65 to 1.97) | cannot tell | cannot tell | cannot tell | cannot tell | 98.1% | no |
| both -0.5 | 0.334% (0.270% to 0.414%) | 0.348% (0.205% to 0.591%) | 1.04 (0.61 to 1.77) | cannot tell | cannot tell | cannot tell | cannot tell | 98.1% | no |
| both +0.5 | 0.572% (0.461% to 0.710%) | 0.541% (0.330% to 0.886%) | 0.95 (0.57 to 1.56) | cannot tell | cannot tell | cannot tell | cannot tell | 97.5% | no |
| both +1 | 0.701% (0.565% to 0.869%) | 0.642% (0.397% to 1.039%) | 0.92 (0.56 to 1.49) | cannot tell | cannot tell | cannot tell | cannot tell | 97.3% | no |
| initial -0.5, cycled re-drawn | 0.334% (0.270% to 0.414%) | 0.443% (0.266% to 0.737%) | 1.33 (0.79 to 2.22) | cannot tell | cannot tell | cannot tell | cannot tell | 97.9% | no |
| cycled -0.5, initial re-drawn | 0.450% (0.363% to 0.558%) | 0.348% (0.205% to 0.591%) | 0.77 (0.45 to 1.32) | cannot tell | cannot tell | cannot tell | cannot tell | 95.0% | no |
| initial +0.5, cycled re-drawn | 0.572% (0.461% to 0.710%) | 0.443% (0.266% to 0.737%) | 0.77 (0.46 to 1.30) | cannot tell | cannot tell | cannot tell | cannot tell | 94.9% | no |
| cycled +0.5, initial re-drawn | 0.450% (0.363% to 0.558%) | 0.541% (0.330% to 0.886%) | 1.20 (0.73 to 1.98) | cannot tell | cannot tell | cannot tell | cannot tell | 98.0% | no |

Every corrected total is corrected towards the dataset's published labels, not towards the truth. k = 0, range log-t, 2000 repeats, seed 1; area only. The base is both sections' label re-drawn at zero shift; the re-drawing's own effect is the row of the re-drawn labels against the published labels as they are.
<!-- end table -->

<!-- table: shifted verdicts, open -->
| Labels | Initial: corrected total, share of the set's area (95% range) | Cycled: corrected total, share of the set's area (95% range) | Ratio cycled over initial (95% range) | Answer at 10% | Answer at 20% | Answer at 30% | Answer at 50% | Repeats giving the base's answer at 20% | Differs from zero shift |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| both as published | 0.000% (no range) | 0.334% (0.115% to 0.976%) | no range | cannot tell | cannot tell | cannot tell | cannot tell | 95.1% | no |
| both re-drawn, zero shift | 0.000% (no range) | 0.334% (0.115% to 0.974%) | no range | cannot tell | cannot tell | cannot tell | cannot tell | 95.1% | no |
| both -1 | 0.000% (no range) | 0.234% (0.082% to 0.669%) | no range | cannot tell | cannot tell | cannot tell | cannot tell | 95.0% | no |
| both -0.5 | 0.000% (no range) | 0.284% (0.098% to 0.818%) | no range | cannot tell | cannot tell | cannot tell | cannot tell | 94.5% | no |
| both +0.5 | 0.000% (no range) | 0.387% (0.133% to 1.132%) | no range | cannot tell | cannot tell | cannot tell | cannot tell | 92.0% | no |
| both +1 | 0.000% (no range) | 0.443% (0.151% to 1.294%) | no range | cannot tell | cannot tell | cannot tell | cannot tell | 92.8% | no |
| initial -0.5, cycled re-drawn | 0.000% (no range) | 0.334% (0.115% to 0.974%) | no range | cannot tell | cannot tell | cannot tell | cannot tell | 94.0% | no |
| cycled -0.5, initial re-drawn | 0.000% (no range) | 0.284% (0.098% to 0.818%) | no range | cannot tell | cannot tell | cannot tell | cannot tell | 95.3% | no |
| initial +0.5, cycled re-drawn | 0.000% (no range) | 0.334% (0.115% to 0.974%) | no range | cannot tell | cannot tell | cannot tell | cannot tell | 92.3% | no |
| cycled +0.5, initial re-drawn | 0.000% (no range) | 0.387% (0.133% to 1.132%) | no range | cannot tell | cannot tell | cannot tell | cannot tell | 94.5% | no |

Every corrected total is corrected towards the dataset's published labels, not towards the truth. k = 0, range log-t, 2000 repeats, seed 1; area only. The base is both sections' label re-drawn at zero shift; the re-drawing's own effect is the row of the re-drawn labels against the published labels as they are.
<!-- end table -->

<!-- table: shifted verdicts, all classes -->
| Labels | Initial: corrected total, share of the set's area (95% range) | Cycled: corrected total, share of the set's area (95% range) | Ratio cycled over initial (95% range) | Answer at 10% | Answer at 20% | Answer at 30% | Answer at 50% | Repeats giving the base's answer at 20% | Differs from zero shift |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| both as published | 0.536% (0.443% to 0.650%) | 1.182% (0.848% to 1.648%) | 2.20 (1.58 to 3.08) | real (B higher) | real (B higher) | real (B higher) | real (B higher) | 4.3% | no |
| both re-drawn, zero shift | 0.533% (0.439% to 0.646%) | 1.179% (0.844% to 1.648%) | 2.21 (1.58 to 3.10) | real (B higher) | real (B higher) | real (B higher) | real (B higher) | 4.4% | no |
| both -1 | 0.268% (0.209% to 0.343%) | 0.724% (0.500% to 1.048%) | 2.70 (1.86 to 3.94) | real (B higher) | real (B higher) | real (B higher) | real (B higher) | 8.1% | no |
| both -0.5 | 0.393% (0.318% to 0.486%) | 0.947% (0.667% to 1.346%) | 2.41 (1.69 to 3.43) | real (B higher) | real (B higher) | real (B higher) | real (B higher) | 6.2% | no |
| both +0.5 | 0.678% (0.564% to 0.815%) | 1.421% (1.028% to 1.962%) | 2.10 (1.52 to 2.89) | real (B higher) | real (B higher) | real (B higher) | real (B higher) | 3.5% | no |
| both +1 | 0.831% (0.695% to 0.994%) | 1.671% (1.224% to 2.283%) | 2.01 (1.47 to 2.74) | real (B higher) | real (B higher) | real (B higher) | cannot tell | 2.9% | yes, at 50% |
| initial -0.5, cycled re-drawn | 0.393% (0.318% to 0.486%) | 1.179% (0.844% to 1.648%) | 3.00 (2.14 to 4.19) | real (B higher) | real (B higher) | real (B higher) | real (B higher) | 15.0% | no |
| cycled -0.5, initial re-drawn | 0.533% (0.439% to 0.646%) | 0.947% (0.667% to 1.346%) | 1.78 (1.25 to 2.53) | real (B higher) | real (B higher) | cannot tell | cannot tell | 1.5% | yes, at 30%, 50% |
| initial +0.5, cycled re-drawn | 0.678% (0.564% to 0.815%) | 1.179% (0.844% to 1.648%) | 1.74 (1.25 to 2.43) | real (B higher) | real (B higher) | cannot tell | cannot tell | 1.4% | yes, at 30%, 50% |
| cycled +0.5, initial re-drawn | 0.533% (0.439% to 0.646%) | 1.421% (1.028% to 1.962%) | 2.67 (1.93 to 3.68) | real (B higher) | real (B higher) | real (B higher) | real (B higher) | 11.0% | no |

Every corrected total is corrected towards the dataset's published labels, not towards the truth. k = 0, range log-t, 2000 repeats, seed 1; area only. The base is both sections' label re-drawn at zero shift; the re-drawing's own effect is the row of the re-drawn labels against the published labels as they are.
<!-- end table -->

## An invented example

The numbers below are invented to show the shape of the table.

| Line | in_grain | hairline | open |
| --- | --- | --- | --- |
| area imaged (random) | 4.0% | 3.0% | 12.0% |
| segmentation, model against labels, seed 0 (bias) | -10.0% | +5.0% | -40.0% |
| segmentation, between seeds (random) | 3.0% | 4.0% | 5.0% |
| label edges, +0.5 px (bias) | +25.0% | +25.0% | +24.0% |
| label edges, re-drawing at zero shift (bias) | -0.2% | -0.3% | -0.1% |
| combined random lines | 5.0% | 5.0% | 13.0% |

Under each table the text lists which random lines went into each combined figure, and every line that
is `not measured`, with its reason.
