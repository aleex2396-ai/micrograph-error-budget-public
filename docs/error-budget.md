# The error budget

How wrong is a crack number measured from a section, and where does the error come from? The budget
puts the answer in one table for each measurement (crack count, crack length, crack area), with a
column for each crack class (`in_grain`, `hairline`, `open`) and a row, called a line, for each source
of error. The code is `src/errorbudget/budget.py` and the command is `errorbudget budget`.

**The code is written and tested on built pictures and stand-in readers only. No budget of a real
section has been computed, and this page holds no figure of one.** The example below is invented, to
show the shape of a table; none of its numbers is a result.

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
4%, and a band at 45 degrees can be read with half its length or none after a shift. A length line that is
a few per cent from zero is therefore not a finding by itself.

**Label edges, re-drawing at zero shift** (`bias`, one setting). The label re-drawn with no shift over the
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

## Not measured, and why

Four sources are named in every table and have no figure:

| Source | Why it has none |
| --- | --- |
| Labelling, person against person | There is no second reader of the labels. |
| Labelling, a new reader against the published labels | It waits for the blind labels, which a second reader makes. |
| Settings (cut-off and smallest object) | A later piece of work. |
| Section to section and cell to cell | There is one section per condition, so no spread between them. |

A source with no figure is not a small source. The table cannot say it is small, only that it was not
measured.

## How the random lines are combined, and why a bias is not

The combined row is the root of the sum of squares of the `random` lines of that measurement and class,
and the text under the table names the lines that went in. Only random lines go in, because they are
spreads, and spreads that do not depend on each other add in squares. **A bias is never added in.** A
bias is a signed shift for one choice, not a spread: how far the label edge should be moved is not
known, and adding "+25%" to a spread would claim that the true edge is half a pixel out. The biases are
shown beside the combined row, each with its sign and its setting, for the reader to judge against it.
The combination assumes the random lines are independent of each other; that is not shown here.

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
commands. The command reads each seed's trained model where `paths.model_file` puts it, through the
loader the other readings use, and writes `results/budget-<section>.json` through the recorded run, with
the layout, the seeds, the models' hashes and the length in the file.

The section name is only a name: no section is treated differently by the code.

The command has been run only inside tests, with stand-in readers and a temporary results folder. Running
it on a real section is a separate, recorded step that has not been taken, so there is no budget of a
real section yet.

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
