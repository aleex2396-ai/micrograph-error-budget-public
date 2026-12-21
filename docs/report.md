# The report

This is the report of the project: what was asked, what was done, what came out, what did not work and what was not done. It covers the data, the second image, the first study (when an image is too coarse), the second study (how wrong the number is), the third study (correct it with a few labels, then decide) and Part B (why a cell that looks fine has failed). It is read after the front page ([`README.md`](../README.md)), the readout ([`readout.md`](readout.md)) and the imaging request ([`imaging-request.md`](imaging-request.md)), and each section links to the page that holds the detail.

**No figure on this page was typed by a person.** Every sentence that holds a figure sits in a marked `text` block (a comment that names the block opens it, another closes it), written by `uv run errorbudget report-text` from the recorded results files, and names the file and the field it reads. Every table sits in a marked `table` block in the same way, written by the table command of its page (`result-tables`, `budget-tables`, `prediction-1-tables`, `label-tables`, `cell-tables`, `surface`, `front-page-text`). A test holds each block equal, byte for byte, to its command's output wherever the results files are present, and finds any digit typed outside a block. A file that does not exist gives the words "not yet read" in place of the sentence. Every other sentence holds no figure: it names a table or a page.

## The question and the answer

**When is a number measured from electrode images good enough to decide on?**

Battery teams photograph a cut electrode, let a model mark the cracks, and decide from the total. This project measures how wrong that total can be. The answer is one of three: a real difference, no difference that matters, or cannot tell.

<!-- text: answer -->
Two sections of one published dataset, the initial and the cycled, with 10 and 11 labelled crops and a tolerance of 20%: open cracks, cannot tell (no range: total A is at or below zero); hairline cracks, cannot tell. Each answer is from the first of the 2000 repeated draws, as the plan fixes it; 95.1% and 97.7% of the draws give the same answer (corrected towards the dataset's published labels, not towards the truth). All 4 predictions were scored once and 0 were met; a prediction not met is a result. (Files: `results/coarsen-read.json`, `results/prediction-1.json`, `results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `results/cell-score.json`.)
<!-- end text -->

Each answer at the sections' own numbers of crops is from the first of the repeated draws; for the initial and the cycled section, all classes together, that draw is unusually narrow, so the shares over the repeats are the answer to expect ([`verdict.md`](verdict.md)).

## What the images are, and what is claimed from them

The images are of a battery electrode, cut open and photographed under a microscope, from one published dataset. It has three sections, the initial, the cycled and the stored one, and one section stands for one condition. The stored section is the one held back: it is read for its error budget, for Prediction 3 and for the corrected totals, and nothing is tuned on it; the limits for imaging come from the initial and the cycled section only ([`analysis-plan.md`](analysis-plan.md), section 2).

What is claimed is claimed only for the labelled part of the top coating, in the rows labelled in all three sections. Nothing is claimed about the bottom coating. Because there is one section for each condition, nothing is claimed about a kind of cell: two sections are compared as two sections. The figures about the images, and the checks that were made on them, are on [`data.md`](data.md).

## Where each label came from

The blind hand labelling that was planned was not done. The labelling tool, protocol and sampling plan are in the repository, tested by program, and used for no result. Every result on real images rests on the dataset's published labels, which are model drafts corrected by a person, and hand-drawn for some tiles; they are the reference, not the truth, and every corrected number says "corrected towards the dataset's published labels, not towards the truth". Who made each label, and what they had already seen, is on [`label-record.md`](label-record.md).

## Study 1: when an image is not good enough

Every fault except pixel size is simulated in software, and pixel size is made coarser in software from the real images. A worse image from a real microscope has not been tested. The detail is on [`image-quality.md`](image-quality.md).

### Prediction 2

<!-- text: prediction 2 -->
Prediction 2 was not met: 0 of 3 crack types passed. A type passes when the limit for length lies at least 2 steps of the pixel grid beyond the limit for area; the prediction needed 2 of 3 types, scored on the average reading (`results/coarsen-read.json`, `score`).
<!-- end text -->

### The limits for imaging

These are the limits written into the imaging request ([`imaging-request.md`](imaging-request.md)).

<!-- text: limits for imaging -->
The limits for imaging are, for each fault, the stricter of the initial and the cycled section read alone; the rule is: the strongest strength before the first ratio outside the band, from the weakest strength read upward; below the weakest strength read if it already fails; at least the strongest strength read if none fails (`results/limits.json`, `asked_from, rule`).
- Pixel size (nm): below 32 (`results/limits.json`, `kinds.pixel size.asked`).
- Blur (pixels of extra blur): 0.5 (`results/limits.json`, `kinds.blur.asked`).
- Noise (grey levels): below 5 (`results/limits.json`, `kinds.noise.asked`).
- Low contrast (share): 0.25 (`results/limits.json`, `kinds.low_contrast.asked`).
- Streaks (grey levels): at least 40 (`results/limits.json`, `kinds.streaks.asked`).
- Stripes (grey levels): at least 20 (`results/limits.json`, `kinds.stripes.asked`).
<!-- end text -->

The same limits, as pixels across a crack, are in the one table of this study; the other tables are on [`image-quality.md`](image-quality.md).

<!-- table: limits in pixels across the crack -->
| Crack type | Measure | Pixel-size limit (nm) | Typical width by labels (nm) | Typical width by model (nm) | Pixels across at the limit, by labels | Pixels across at the limit, by model | Blur limit (pixels of extra blur) | Blur at the limit, share of the width by labels | Blur at the limit, share of the width by model |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| in-grain | count | 32 | 112.6 | 133.8 | 3.5 | 4.2 | 1 | 0.20 | 0.17 |
| in-grain | length | 32 | 112.6 | 133.8 | 3.5 | 4.2 | 0.5 | 0.10 | 0.08 |
| in-grain | area | 45 | 112.6 | 133.8 | 2.5 | 3.0 | 1 | 0.20 | 0.17 |
| hairline | count | 32 | 104.5 | 121.3 | 3.3 | 3.8 | 0.5 | 0.11 | 0.09 |
| hairline | length | 32 | 104.5 | 121.3 | 3.3 | 3.8 | 0.5 | 0.11 | 0.09 |
| hairline | area | 32 | 104.5 | 121.3 | 3.3 | 3.8 | 0.5 | 0.11 | 0.09 |
| open | count | 90 | 156.5 | 168.5 | 1.7 | 1.9 | 0.5 | 0.07 | 0.07 |
| open | length | 45 | 156.5 | 168.5 | 3.5 | 3.7 | 1 | 0.14 | 0.13 |
| open | area | 64 | 156.5 | 168.5 | 2.4 | 2.6 | 1 | 0.14 | 0.13 |
<!-- end table -->

### How crack types turn into each other, and the look-alikes

<!-- text: crack types -->
- In-grain: the largest move into another type is to hairline, 4.1% of the pixels marked in-grain at full sharpness, under `noise-20` (`results/transitions.json`, `over_sections.readings`).
- Hairline: the largest move into another type is to in-grain, 12.1% of the pixels marked hairline at full sharpness, under `low-contrast-0.5` (`results/transitions.json`, `over_sections.readings`).
- Open: the largest move into another type is to hairline, 22.8% of the pixels marked open at full sharpness, under `noise-20` (`results/transitions.json`, `over_sections.readings`).
<!-- end text -->

<!-- text: look-alikes -->
The dark features that are not labelled cracks, sorted by a rule, not checked by a person, number 12356 (gap between particles); 4376 (enclosed: pore or pulled-out grain, not told apart); 49889 (dead end); 4032 (wide enclosed dark region), over the initial and cycled sections together (`results/look-alikes.json`, `rule, over_sections.kinds`).
<!-- end text -->

### Real cracks against drawn cracks, under the same conditions

<!-- text: real and drawn cracks -->
- At full sharpness, in the initial and cycled sections together, the model found 82.5% of the real cracks, 72.7% of the drawn cracks of new paths, 88.0% of the drawn cracks copied from real ones, from the 400 cracks read of the 812 that stand alone (`results/detect-conditions.json`, `over_sections.found.<line>.0 to 99 px.full_sharpness`).
- The number of conditions at which the share found stayed within 0.75 to 1.25 of its full-sharpness value was 14 of 18 for the real cracks, 13 of 18 for the drawn cracks of new paths, 14 of 18 for the drawn cracks copied from real ones (`results/detect-conditions.json`, `over_sections.found.<line>.0 to 99 px.conditions`).
<!-- end text -->

### A second image, from another laboratory

<!-- text: second image -->
- Checked against limits made for crack measurement on this dataset's images, the second image (from another laboratory) was returned: pixel size not given (`results/nmc811.json`, `accept.statement, accept.headline`).
- Its pore share by a threshold was 0.211 against 0.060 by the published segmentation, with a Dice score of 0.44 (`results/nmc811.json`, `agreement`).
- The pore share stayed within 0.75 to 1.25 of its untouched value in 18 of 18 conditions (`results/nmc811.json`, `under_conditions.conditions`).
<!-- end text -->

### Accepting or returning an image

The check that accepts or returns an incoming image is `errorbudget accept`; it measures properties of the image alone, with no label and no model, against the limits above.

<!-- text: accept or return -->
- The accept-or-return check measured 48 tiles of the initial section and 48 tiles of the cycled section (images only) for its baseline (`results/accept-baseline.json`, `sections`).
- It returns an image for: pixel size above 22.28 nm; sharpness (blur of the edges) above 1.20 pixels; noise above 5.23 grey levels; contrast below 141.75 grey levels; stripes above 20.00 grey levels; grey levels used below 72.00 levels; share of pixels at 0 above 0.29 of the pixels; share of pixels at 255 above 0.00 of the pixels (`results/nmc811.json`, `accept.limits`).
<!-- end text -->

## Study 2: how wrong the number is

An error budget lists, for each crack class and for count, length and area, the lines that make up the error: the area imaged, the model against the labels, the model between seeds, the label edges, one step of coarser pixels, and the dataset's own repeat. Random lines are combined by the root of the sum of squares; a bias is shown with its sign and never added in. The page that explains each line is [`error-budget.md`](error-budget.md); the three budgets made with the other length measurement, `2026-12-20`, are on that page beside these.

A first run of the three budgets was made on 20 December 2026 and read before the label-edge line was corrected. The analysis plan ([`analysis-plan.md`](analysis-plan.md), section 8, point 5) says that its files are kept and named in the report: `budget-initial.20261220T103449+0800.json`, `budget-cycled.20261220T103725+0800.json` and `budget-stored.20261220T105344+0800.json`, in the results folder. Nothing on this page is made from them; the page that sets them aside is [`error-budget.md`](error-budget.md#the-budgets-of-the-three-sections).

### The three budgets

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

### Which line is largest, and how many blocks stand behind each spread

<!-- text: largest lines -->
- In each of the 27 cases (each crack class and measure, in each section), the largest random line is: labelling, the dataset's own repeat in 27; that line is measured once, on the cycled section's first hand labels, and is the same figure in every section (`results/budget-initial.json`, `results/budget-cycled.json`, `results/budget-stored.json`, `result.lines`).
- Leaving out the dataset's own repeat, the largest random line is: area imaged in 22, segmentation, between seeds in 5 (the 5: initial section, count, in-grain; initial section, length, in-grain; initial section, length, open; initial section, area, in-grain; initial section, area, open) (`results/budget-initial.json`, `results/budget-cycled.json`, `results/budget-stored.json`, `result.lines`).
- The combined random lines run from 28.5% to 78.4%, and, without the dataset's own repeat, from 7.8% to 50.1% (`results/budget-initial.json`, `results/budget-cycled.json`, `results/budget-stored.json`, `result.combined`).
<!-- end text -->

<!-- text: blocks behind each spread -->
- The initial section's spreads rest on 8 blocks of 2048 columns and 3 seeds (`results/budget-initial.json`, `result.blocks, result.layout.width, result.seeds`).
- The cycled section's spreads rest on 8 blocks of 2048 columns and 3 seeds (`results/budget-cycled.json`, `result.blocks, result.layout.width, result.seeds`).
- The stored section's spreads rest on 8 blocks of 2048 columns and 3 seeds (`results/budget-stored.json`, `result.blocks, result.layout.width, result.seeds`).
<!-- end text -->

### The label-edge line

<!-- text: label edges, area -->
- Moving every label edge changes the area, over the nine cases of the three sections and three classes, by (shift: change) -1 px: -46.8% to -26.7%; -0.5 px: -24.4% to -13.4%; +0.5 px: +13.5% to +25.5%; +1 px: +27.3% to +52.5% (`results/budget-initial.json`, `results/budget-cycled.json`, `results/budget-stored.json`, `result.lines (label edges)`).
- The re-drawing of the label alone, at zero shift, changes the area by -0.5% to 0.0% (`results/budget-initial.json`, `results/budget-cycled.json`, `results/budget-stored.json`, `result.lines (label edges, re-drawing at zero shift)`).
<!-- end text -->

<!-- text: label edges, length -->
- With the default length measurement, the length line at the four shifts is -32.7% to -8.9% against the label re-drawn at zero shift, and is below it in 36 of 36 cases; the re-drawing alone changes the length by -2.5% to -1.2% (`results/budget-initial.json`, `results/budget-cycled.json`, `results/budget-stored.json`, `result.lines (label edges, length)`).
- With the length of 2026-12-20, the length line at half a pixel outward and inward is -20.3% to -10.7% against the label re-drawn, over 18 cases (`results/budget-initial-length-2026-12-20.json`, `results/budget-cycled-length-2026-12-20.json`, `results/budget-stored-length-2026-12-20.json`, `result.lines (label edges, length)`).
- The rule fixed before that run asked whether these lay within 5% in all three sections: it was not met, so the line is not readable, cause not established (`results/budget-initial.json`, `results/budget-cycled.json`, `results/budget-stored.json`, `results/budget-initial-length-2026-12-20.json`, `results/budget-cycled-length-2026-12-20.json`, `results/budget-stored-length-2026-12-20.json`, `result.lines`).
- The expectation of the scope, that length and count barely move with the label edge, is not shown for length: the length line cannot be read as the effect of moving an edge (`results/budget-initial.json`, `result.lines`).
- The count line at the four shifts runs from -21.7% to +43.9% (`results/budget-initial.json`, `results/budget-cycled.json`, `results/budget-stored.json`, `result.lines (label edges, count)`).
<!-- end text -->

<!-- text: length of 2026-12-20, beside -->
With the length of 2026-12-20, the combined random lines differ from those of the default length by at most 0.1 percentage points over 27 cases (`results/budget-initial-length-2026-12-20.json`, `results/budget-cycled-length-2026-12-20.json`, `results/budget-stored-length-2026-12-20.json`, `result.combined`).
<!-- end text -->

### Does the verdict change when every label edge is moved?

This reads the verdict between the initial and the cycled section with every label edge moved, from the one recorded run of `shifted-verdicts`; it re-scores nothing. A verdict that changes is a result and is written as one; so is one that does not. A first-draw answer is the first of the repeated draws; for the initial and the cycled section, all classes together, that draw is unusually narrow, so the shares over the repeats are the answer to expect ([`verdict.md`](verdict.md)). The tables are on [`error-budget.md`](error-budget.md).

<!-- text: label edges moved, verdicts -->
- At 20%, the most common answer over the repeats is the zero-shift row's answer in 40 of 40 rows (each class, as published, re-drawn, and every shift) (corrected towards the dataset's published labels, not towards the truth) (`results/shifted-verdicts-initial-cycled.json`, `result.verdicts`).
- In-grain: the first draw gives a different answer from the zero-shift row, at at least one tolerance, in 8 of 8 rows with moved edges; over the 2000 repeats, "cannot tell" is the answer at 20% in 94.4% of the repeats of the zero-shift row, and in 89.9% to 96.7% of the repeats across all 10 rows (corrected towards the dataset's published labels, not towards the truth) (`results/shifted-verdicts-initial-cycled.json`, `result.verdicts`).
- Hairline: the first draw gives a different answer from the zero-shift row, at at least one tolerance, in 0 of 8 rows with moved edges; over the 2000 repeats, "cannot tell" is the answer at 20% in 97.7% of the repeats of the zero-shift row, and in 94.9% to 98.1% of the repeats across all 10 rows (corrected towards the dataset's published labels, not towards the truth) (`results/shifted-verdicts-initial-cycled.json`, `result.verdicts`).
- Open: the first draw gives a different answer from the zero-shift row, at at least one tolerance, in 0 of 8 rows with moved edges; over the 2000 repeats, "cannot tell" is the answer at 20% in 95.1% of the repeats of the zero-shift row, and in 92.0% to 95.3% of the repeats across all 10 rows (corrected towards the dataset's published labels, not towards the truth) (`results/shifted-verdicts-initial-cycled.json`, `result.verdicts`).
- All classes: the first draw gives a different answer from the zero-shift row, at at least one tolerance, in 3 of 8 rows with moved edges; over the 2000 repeats, "cannot tell" is the answer at 20% in 95.6% of the repeats of the zero-shift row, and in 85.0% to 98.7% of the repeats across all 10 rows (corrected towards the dataset's published labels, not towards the truth) (`results/shifted-verdicts-initial-cycled.json`, `result.verdicts`).
<!-- end text -->

### What was not measured

<!-- text: not measured -->
Not measured: labelling, a new reader against the published labels (no new labels were made; the labelling kit in this repository was not used for any result); settings (cut-off and smallest object) (a later piece of work); section to section and cell to cell (one section per condition, so no spread between them) (`results/budget-initial.json`, `result.lines (not measured)`).
<!-- end text -->

## Study 3: correct it with a few labels, then decide

A model reads the whole of a section. A few crops of it are labelled, and they correct the section's total ([`analysis-plan.md`](analysis-plan.md), section 2; [`analysis-plan.md`](analysis-plan.md), section 7). Everything here rests on the dataset's published labels, so every corrected number on this page is **corrected towards the dataset's published labels, not towards the truth**: each sentence and table that holds one says so. The detail is on [`blind-labels.md`](blind-labels.md), [`verdict.md`](verdict.md) and [`readout.md`](readout.md).

**A rule that decides many labels.** The page that holds the corrected totals says: "Where two labelled tiles hold the same crop, the first tile in the dataset's order is read." It adds that "so this rule decides labels; no figure of that check is given here because none is recorded" ([`blind-labels.md`](blind-labels.md#result-of-prediction-3-and-the-corrected-totals)). The corrected numbers below are read with that rule in mind.

### Prediction 1: is the corrected range honest?

Prediction 1 asks whether, on drawn cracks whose total is known, the corrected range holds the true total about as often as its name says and the uncorrected range does not. The cracks are drawn, so these populations are simulated. It was scored once. A prediction not met is a result.

<!-- text: prediction 1 -->
- Prediction 1 was not met: 2 of 3 shares passed. A share passes when the corrected range holds the true total in 92% to 98% of the pooled repeats and the uncorrected range in below 80%; the prediction needed all 3. Each repeat drew 10 crops, with the log-t range and k 0 (`results/prediction-1.json`, `scored.pass_marks, scored.settings, scored.shares`).
- At the share 0.0005 of the area, the corrected range held the true total in 95.1% of 8000 repeats and the uncorrected range in 88.8%, so the share fails on the uncorrected range; the median width of the range over the true total, in each of the 4 files, was 7.43 to 16.45 for the corrected range and 19.69 to 37.97 for the uncorrected one (`results/prediction-1.json`, `scored.shares`).
- At the share 0.0025 of the area, the corrected range held the true total in 96.4% of 8000 repeats and the uncorrected range in 68.9%, so the share passes; the median width of the range over the true total, in each of the 4 files, was 1.66 to 2.95 for the corrected range and 3.76 to 6.03 for the uncorrected one (`results/prediction-1.json`, `scored.shares`).
- At the share 0.01 of the area, the corrected range held the true total in 96.3% of 8000 repeats and the uncorrected range in 23.1%, so the share passes; the median width of the range over the true total, in each of the 4 files, was 0.76 to 0.82 for the corrected range and 1.59 to 1.88 for the uncorrected one (`results/prediction-1.json`, `scored.shares`).
- A repeat with no range counts as not holding the true total. The corrected range gave none in 179, 0, 0 and the uncorrected range in 381, 1, 0 of 8000 repeats, at the shares 0.0005, 0.0025, 0.01 (`results/prediction-1.json`, `scored.shares[].pooled`).
<!-- end text -->

<!-- table: prediction 1, scored, pooled at each share -->
| Share | Repeats | Corrected holds | Corrected share | Corrected no range | Corrected unbounded | Uncorrected holds | Uncorrected share | Uncorrected no range | Uncorrected unbounded | Passes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0.0005 | 8000 | 7604 | 95.1% | 179 | 0 | 7101 | 88.8% | 381 | 1 | no (uncorrected) |
| 0.0025 | 8000 | 7710 | 96.4% | 0 | 0 | 5512 | 68.9% | 1 | 0 | yes |
| 0.01 | 8000 | 7703 | 96.3% | 0 | 0 | 1845 | 23.1% | 0 | 0 | yes |
| Prediction 1 |  |  |  |  |  |  |  |  |  | not met |
<!-- end table -->

The widths of the ranges, file by file, are beside the shares:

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

### Prediction 3: does choosing where the model sees cracks narrow the range?

Prediction 3 asks whether, for open cracks and the same number of labelled crops, choosing crops where the model sees cracks gives a narrower range than choosing at random, in at least two of the three sections. It is scored on the median width over the repeated draws, not on the first draw ([`analysis-plan.md`](analysis-plan.md), section 5, point 5).

<!-- text: prediction 3 -->
- Prediction 3 was not met: the guided choice had the narrower range for open cracks in 1 of 3 sections (cycled); 2 were needed. Narrower means a smaller median width of the 95% range over the 2000 repeats, for the same number of crops (corrected towards the dataset's published labels, not towards the truth) (`results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `prediction_3`).
- Initial section, 10 crops: the median width was 640,672,127 pixels for the guided choice and 259,679 for the random one, so the guided range was not narrower; the guided range held the published total in 75.3% of the repeats and the random one in 54.6% (corrected towards the dataset's published labels, not towards the truth) (`results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `prediction_3.per_section`).
- Cycled section, 11 crops: the median width was 366,497 pixels for the guided choice and 406,392 for the random one, so the guided range was narrower; the guided range held the published total in 93.7% of the repeats and the random one in 83.0% (corrected towards the dataset's published labels, not towards the truth) (`results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `prediction_3.per_section`).
- Stored section, 10 crops: the median width was 812,228 pixels for the guided choice and 598,151 for the random one, so the guided range was not narrower; the guided range held the published total in 83.2% of the repeats and the random one in 47.3% (corrected towards the dataset's published labels, not towards the truth) (`results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `prediction_3.per_section`).
<!-- end text -->

<!-- table: prediction 3, open cracks -->
| Section | Crops | Guided median width (pixels) | Random median width (pixels) | Guided narrower | Guided range holds the published total | Random range holds the published total |
| --- | --- | --- | --- | --- | --- | --- |
| initial | 10 | 640,672,127 | 259,679 | no | 75.3% | 54.6% |
| cycled | 11 | 366,497 | 406,392 | yes | 93.7% | 83.0% |
| stored | 10 | 812,228 | 598,151 | no | 83.2% | 47.3% |

Prediction 3 is not met: the guided choice has the narrower range for open cracks in 1 of 3 sections (cycled); 2 are needed (corrected towards the dataset's published labels, not towards the truth).
<!-- end table -->

### The corrected totals

The corrected total of each section, by crack class and for all classes together, at the section's own number of crops and at more. The total and range are from the first repeated draw; how often the range held the published total, and its width as a multiple of that total, are over all the draws.

<!-- text: corrected totals -->
- The corrected totals are made from the labelled crops alone, weighted back by their odds (k 0), with the log-t range, from 2000 repeated draws of seed 1; the first of the draws gives the total and range shown first (`results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `k, method, repeats, seed`).
- Initial section, 10 crops, all classes together: the corrected total from the first draw was 92,799 pixels, a 95% range of 76,571 to 112,466, against the published total of 158,812 pixels; the range held the published total in 97.0% of the 2000 repeats, with a median width of 1.37 times the published total (corrected towards the dataset's published labels, not towards the truth) (`results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `corrected_totals.<section>.runs.<crops>.any`).
- Cycled section, 11 crops, all classes together: the corrected total from the first draw was 204,545 pixels, a 95% range of 146,703 to 285,191, against the published total of 243,263 pixels; the range held the published total in 91.9% of the 2000 repeats, with a median width of 1.63 times the published total (corrected towards the dataset's published labels, not towards the truth) (`results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `corrected_totals.<section>.runs.<crops>.any`).
- Stored section, 10 crops, all classes together: the corrected total from the first draw was 164,088 pixels, a 95% range of 94,925 to 283,644, against the published total of 152,904 pixels; the range held the published total in 96.4% of the 2000 repeats, with a median width of 1.38 times the published total (corrected towards the dataset's published labels, not towards the truth) (`results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `corrected_totals.<section>.runs.<crops>.any`).
- Over the 48 combinations of section, number of crops and crack class, the range held the published total in 74.4% to 97.5% of the repeats; the lowest was open cracks in the stored section at 40 crops; the first draw gave no range in 1 of them (corrected towards the dataset's published labels, not towards the truth) (`results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `corrected_totals`).
<!-- end text -->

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

### The verdicts between sections

A pair of sections is compared as two sections, never as two kinds of cell. The verdict is a real difference, no difference that matters, or cannot tell, and "cannot tell" is a result. It is read against four tolerances. Each answer at the sections' own numbers of crops is from the first repeated draw; for the initial and the cycled section, all classes together, that draw is unusually narrow, so the shares over the repeats are the answer to expect ([`verdict.md`](verdict.md)).

<!-- text: verdicts between sections -->
- At the sections' own numbers of crops there are 12 cases (a pair of sections and a crack class). The answers of the first draw, counted over the cases, were at 10%: "real difference" in 2, "no difference that matters" in 0, "cannot tell" in 10; at 20%: "real difference" in 2, "no difference that matters" in 0, "cannot tell" in 10; at 30%: "real difference" in 2, "no difference that matters" in 0, "cannot tell" in 10; at 50%: "real difference" in 1, "no difference that matters" in 0, "cannot tell" in 11 (each case is one draw) (corrected towards the dataset's published labels, not towards the truth) (`results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `verdicts[].first_repeat.answers`).
- Over the 2000 repeated draws, the most common answer at 20% was "cannot tell" in 12 of 12 cases, and the share of the repeats that gave it ran from 92.7% to 98.9% (corrected towards the dataset's published labels, not towards the truth) (`results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `verdicts[].over_repeats.shares`).
- Initial and cycled, in-grain: the first draw gave a ratio of 4.78 with a range of 1.35 to 16.96, a real difference with the cycled section higher at 20%, flipping at the ratios 1.35 and 16.96; over the repeats the answer was "cannot tell" in 94.4% of them (corrected towards the dataset's published labels, not towards the truth) (`results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `verdicts[].first_repeat, verdicts[].over_repeats`).
- Initial and cycled, all classes: the first draw gave a ratio of 2.20 with a range of 1.58 to 3.08, a real difference with the cycled section higher at 20%, flipping at the ratios 1.58 and 3.08; over the repeats the answer was "cannot tell" in 95.7% of them (corrected towards the dataset's published labels, not towards the truth) (`results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `verdicts[].first_repeat, verdicts[].over_repeats`).
<!-- end text -->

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

### How many crops would settle it

The same draws were made at larger numbers of crops; the table gives the share of draws that gave each answer.

<!-- text: crops that would settle it -->
- A case is settled when one decided answer (a real difference with one section higher, or no difference that matters) is given in at least 80% of the 2000 repeats, as on the readout; "cannot tell" settles nothing. The numbers of crops tried are 10, 11, 20, 40, 80 (corrected towards the dataset's published labels, not towards the truth) (`results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `verdicts[].crops, verdicts[].over_repeats.shares`).
- At 10%, 3 of 12 cases were settled within 80 crops: initial and cycled, open, at 40 crops of each section (real difference, the cycled section higher, in 82.0% of the repeats); cycled and stored, open, at 80 crops of each section (real difference, the cycled section higher, in 95.0% of the repeats); cycled and stored, all classes, at 80 crops of each section (real difference, the cycled section higher, in 91.3% of the repeats) (corrected towards the dataset's published labels, not towards the truth) (`results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `verdicts[].over_repeats.shares`).
- At 20%, 2 of 12 cases were settled within 80 crops: initial and cycled, open, at 80 crops of each section (real difference, the cycled section higher, in 95.0% of the repeats); cycled and stored, open, at 80 crops of each section (real difference, the cycled section higher, in 91.8% of the repeats) (corrected towards the dataset's published labels, not towards the truth) (`results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `verdicts[].over_repeats.shares`).
- At 30%, 2 of 12 cases were settled within 80 crops: initial and cycled, open, at 80 crops of each section (real difference, the cycled section higher, in 94.8% of the repeats); cycled and stored, open, at 80 crops of each section (real difference, the cycled section higher, in 87.8% of the repeats) (corrected towards the dataset's published labels, not towards the truth) (`results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `verdicts[].over_repeats.shares`).
- At 50%, 2 of 12 cases were settled within 80 crops: initial and cycled, open, at 80 crops of each section (real difference, the cycled section higher, in 94.3% of the repeats); initial and stored, all classes, at 80 crops of each section (no difference that matters, in 85.7% of the repeats) (corrected towards the dataset's published labels, not towards the truth) (`results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `verdicts[].over_repeats.shares`).
<!-- end text -->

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

### The cost of acting on the verdict now

The cost table weighs a wrong accept, a wrong reject and more imaging. The costs are examples, marked as assumptions, and are the reader's to set. The table is from the first draw; for the initial and the cycled section, all classes together, that draw is unusually narrow ([`verdict.md`](verdict.md)).

<!-- text: cost of acting now -->
- The example costs are assumptions, not measurements: a wrong accept costs 20, a wrong reject 5 and one more day of imaging 1, in units of one more day of imaging (the file says: "example costs given on the command line: assumptions, not measured; they have no default") (`results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `costs`).
- At 10%, from the first draw, more imaging was worth considering in 1 of the 10 cases that had a range (initial and cycled, hairline); the other 2 cases had no range and no cost was computed (corrected towards the dataset's published labels, not towards the truth, with example costs) (`results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `verdicts[].first_repeat.cost_table`).
- At 20%, from the first draw, more imaging was worth considering in 4 of the 10 cases that had a range (initial and cycled, hairline; initial and stored, hairline; cycled and stored, hairline; cycled and stored, all classes); the other 2 cases had no range and no cost was computed (corrected towards the dataset's published labels, not towards the truth, with example costs) (`results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `verdicts[].first_repeat.cost_table`).
- At 30%, from the first draw, more imaging was worth considering in 5 of the 10 cases that had a range (initial and cycled, hairline; initial and stored, hairline; cycled and stored, in-grain; cycled and stored, hairline; cycled and stored, all classes); the other 2 cases had no range and no cost was computed (corrected towards the dataset's published labels, not towards the truth, with example costs) (`results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `verdicts[].first_repeat.cost_table`).
- At 50%, from the first draw, more imaging was worth considering in 6 of the 10 cases that had a range (initial and cycled, hairline; initial and stored, hairline; initial and stored, all classes; cycled and stored, in-grain; cycled and stored, hairline; cycled and stored, all classes); the other 2 cases had no range and no cost was computed (corrected towards the dataset's published labels, not towards the truth, with example costs) (`results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `verdicts[].first_repeat.cost_table`).
<!-- end text -->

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

### Beside the score: the other form of correction

The plan orders the form that starts from the model's total to be shown beside every scored number ([`analysis-plan.md`](analysis-plan.md), section 2). It scores nothing.

<!-- text: the other correction, beside -->
- The file made with k 1 (shown beside, never scoring) gave, at 20%, the same first-draw answer as the file made with k 0 in 12 of 12 cases; the share of its repeats giving "cannot tell" ran from 83.0% to 99.9% (corrected towards the dataset's published labels, not towards the truth) (`results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `results/section-verdicts-k1-log-t-initial-cycled-stored.json`, `verdicts[].first_repeat.answers, verdicts[].over_repeats.shares`).
- Prediction 3 is not scored from the k 1 file, which is not the scored form (`results/section-verdicts-k1-log-t-initial-cycled-stored.json`, `prediction_3.scored`).
- For Prediction 1, with k 1 (beside, not scoring), the corrected range held the true total in 72.8%, 94.6%, 97.1% of the pooled repeats at the shares 0.0005, 0.0025, 0.01, inside the pass mark of 92% to 98% at 2 of 3 (`results/prediction-1.json`, `beside.variants`).
<!-- end text -->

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

## Part B: the cell that looked fine

A stored cell delivered almost nothing at a moderate rate while, by the dataset's paper, its section shows no robust difference in late grain-boundary cracking from the initial one. This part holds a simulation of one added resistance, the list of explanations and the order of tests, and the surface the cracks expose. **It states no cause of the stored cell's failure and ranks none of the explanations. It is one cell.** The page that holds the detail is [`failed-cell.md`](failed-cell.md).

### What is not known

How the cell was charged before the tests, the voltage limits and how long it was stored are not published, so those are assumptions in the model, listed on [`failed-cell.md`](failed-cell.md#what-is-not-known-about-the-real-cell). The model is of another cell's parameter set, not of the stored cell.

### Prediction 4: does one added resistance explain it, and does it depend on the charge?

Prediction 4 was fixed with two ways of charging, each with and without a hold, and scored by counting the cells for which some single resistance lands near both capacities without a hold and none lands with one.

<!-- text: prediction 4 -->
- Prediction 4 was not met: it holds for a cell when some resistance lands without a hold and none lands with one, and it needed 15 of 20 cells under each way of charging; it held for 0 of 20 under own-rate and 0 of 20 under fixed-c3 (`results/cell-score.json`, `score, rows`).
- Under own-rate, some resistance lands without a hold in 20 of 20 cells and some lands with a hold in 20 of 20, so the prediction holds in 0 of 20 cells (`results/cell-score.json`, `rows`).
- Under fixed-c3, some resistance lands without a hold in 0 of 20 cells and some lands with a hold in 20 of 20, so the prediction holds in 0 of 20 cells (`results/cell-score.json`, `rows`).
<!-- end text -->

<!-- table: prediction 4, cells by way of charging -->
| Way of charging | Cells | Prediction holds | Some resistance lands without a hold | Some resistance lands with a hold |
| --- | --- | --- | --- | --- |
| own-rate | 20 | 0 | 20 | 20 |
| fixed-c3 | 20 | 0 | 0 | 20 |
| Prediction 4 |  |  |  | not met |
<!-- end table -->

<!-- table: prediction 4, resistances that land -->
| Way of charging | Hold | Landings | Lowest resistance (ohm) | Highest resistance (ohm) |
| --- | --- | --- | --- | --- |
| own-rate | without | 80 | 0.721 | 1.030 |
| own-rate | with | 28 | 1.159 | 1.306 |
| fixed-c3 | without | 0 | none | none |
| fixed-c3 | with | 28 | 1.159 | 1.306 |
<!-- end table -->

<!-- table: prediction 4, rows by status -->
| Status | Rows | Without a hold | With a hold |
| --- | --- | --- | --- |
| complete | 6840 | 3300 | 3540 |
| charge ended on the voltage limit at once; discharge ended on the voltage limit at once | 700 | 420 | 280 |
| discharge ended on the voltage limit at once | 320 | 280 | 40 |
| charge ended on the voltage limit at once | 140 | 0 | 140 |
| Runs with no result (no percentage) | 0 | 0 | 0 |
<!-- end table -->

<!-- table: prediction 4, landings with nothing delivered at C/3 -->
| Way of charging | Hold | Landings | Landings whose discharge at C/3 delivered nothing |
| --- | --- | --- | --- |
| own-rate | without | 80 | 80 |
| own-rate | with | 28 | 20 |
| fixed-c3 | without | 0 | 0 |
| fixed-c3 | with | 28 | 20 |
<!-- end table -->

The plan asks for two things to be said whatever the score ([`analysis-plan.md`](analysis-plan.md), section 6, point 7):

<!-- text: prediction 4, said whatever the score -->
- The band for the discharge at C/3 runs from 0% to 9% of the same cell with no added resistance, so it reaches down to nothing, and a cell that delivers nothing at C/3 lands: 120 of the 136 resistances that landed, over both ways of charging and both holds, delivered nothing at C/3 (`results/cell-score.json`, `rows`).
- A resistance between 0.5 and 1 ohm is 8 to 17 times the 60 milliohm that the maker gives as an upper limit of the impedance at 1 kHz (as the paper quotes it, not checked against the paper), a different measure from a steady resistance; the resistances that landed in this run ran from 0.721 to 1.306 ohm, which is 12 to 22 times it (`results/cell-score.json`, `rows; the plan, section 6, point 7`).
<!-- end text -->

### The six explanations and the order of tests

The explanations that would fit such a cell. The list may be incomplete, and none is ranked.

- a fault in the tab, the weld or the test connection;
- gas from hot storage at full charge pushing the layers of the pouch apart;
- a resistive film or rock-salt layer on the cathode grains;
- lithium lost to the graphite's surface film;
- electrolyte used up or dried out;
- lost electrical contact between grains, or between coating and foil.

The order of tests, cheapest first: remake the connections and repeat; measure the pouch's thickness against a fresh cell; recharge slowly with a voltage hold and discharge again; measure impedance; differential voltage analysis; then open the cell and test each electrode alone. The last ends the cell's life as a whole cell. What each test would show under each explanation is in [`failed-cell.md`](failed-cell.md#the-six-explanations-and-what-each-would-show); expected results are not measurements.

**What to say to a customer.** Do not accept or reject a cell on crack area alone. Two tests are named to be sent with the images: the slow recharge with a voltage hold followed by discharges again at the two rates, and the impedance measured over a range of frequencies. The naming rule counts, from the second table, how many groups each test splits the explanations into, and the page's own words are "The rule is fragile": the tie between tests is broken only by their order, and rewording one cell can change which two are named ([`failed-cell.md`](failed-cell.md#what-to-say-to-a-customer)). A test named by this rule is not thereby better than another.

### How much surface the cracks expose, and where cracks fit

Nothing new is measured here and nothing is scored.

<!-- text: exposed surface -->
- The crack lengths already recorded are turned into the surface that the faces of the cracks expose, with 2 faces for each crack and a factor of 1.273, from the length measurement named 2026-12-18 (`results/surface.json`, `length, faces, factor`).
- The assumption: S_V = (4/pi) L_A holds for surfaces oriented at random in three dimensions (isotropic, uniform) cut by a plane section at random. Grain-boundary cracks in a coating rolled flat may not be random in orientation, and the section is cut in one direction across the coating; then the factor is wrong by an amount that is not known here (`results/surface.json`, `assumption`).
- Not computed: the outer surface of the particles, from the perimeter of the solid in a section, is not computed: it needs a pass over the images (`results/surface.json`, `not_computed`).
<!-- end text -->

<!-- table: crack surface -->
| Section | Lengths from | Tiles read | Area read (square micrometres) | Solid share | Crack length per area, all classes / open cracks only (micrometres per square micrometre) | Exposed surface per volume of coating, upper / lower bound (square micrometres per cubic micrometre) | Exposed surface per volume of solid, upper / lower bound (square micrometres per cubic micrometre) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| initial | the model's reading | 48 | 24984.55 | 66.9% | 0.0527 / 0.0030 | 0.1343 / 0.0078 | 0.2007 / 0.0116 |
| initial | the published labels | 48 | 24984.55 | 66.9% | 0.0720 / 0.0053 | 0.1833 / 0.0136 | 0.2740 / 0.0203 |
| cycled | the model's reading | 48 | 25006.98 | 65.8% | 0.0575 / 0.0233 | 0.1465 / 0.0594 | 0.2226 / 0.0903 |
| cycled | the published labels | 48 | 25006.98 | 65.8% | 0.0890 / 0.0363 | 0.2266 / 0.0923 | 0.3444 / 0.1403 |
| stored | the model's reading | 25 | 13129.86 | 68.6% | 0.0504 / 0.0044 | 0.1283 / 0.0112 | 0.1870 / 0.0164 |
| stored | the published labels | not read | not read | not read | not read | not read | not read |
<!-- end table -->

Where cracks fit: more cracked surface does not move a cell's capacity in one direction. Cracks can add surface for the reaction, and can also add side reactions and cut grains off. The images can judge how much crack length there is, of which class and where, but not whether a crack is wetted, how fast its surface reacts or whether a grain is still connected ([`failed-cell.md`](failed-cell.md#where-cracks-fit)). Crack length does not stand in for capacity.

## The four predictions

Each prediction was written with its pass mark before it was scored, and each was scored once. A prediction not met is a result.

<!-- table: four predictions -->
|  | Predicted | Pass mark | Result | The figure that says why | File, recorded step |
| --- | --- | --- | --- | --- | --- |
| Prediction 1 | On drawn cracks (cracks drawn into the images, so the true total is known), the corrected 95% range is honest and the uncorrected one is not | corrected range holds the truth in 92% to 98% of repeats, uncorrected below 80%, at each of three rarities (the share of the image that the drawn cracks cover) | not met | at the share 0.0005 the uncorrected range held the truth in 88.8% of repeats (7101 of 8000) and the corrected range in 95.0% (7604 of 8000) | `results/prediction-1.json`, `p1-score` |
| Prediction 2 | As pixels get coarser, crack length stays usable after crack area has failed | length's limit at least 2 steps of the pixel grid (the pixel sizes tried, each 1.41 to 1.42 times coarser than the one before) beyond area's, for at least 2 of 3 crack types | not met | 0 of 3 crack types passed | `results/coarsen-read.json`, `coarsen-read-all` |
| Prediction 3 | Choosing crops where the model sees cracks beats choosing at random | a narrower range for open cracks in at least 2 of 3 sections | not met | 1 of 3 sections narrower | `results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `p3-verdicts-k0` |
| Prediction 4 | Whether one added resistance (one extra resistance in series with the whole simulated cell) explains the stored cell depends on how it was charged | without a voltage hold at the end of charging, some single added resistance lands near both measured capacities, and with a hold none does; met only if that holds for at least 15 of 20 simulated cells (they differ in coating loading, an assumption: the paper gives none) under each way of charging (own-rate: each discharge follows a charge at its own current; fixed-c3: both discharges follow a charge at C/3) | not met | 0 of 20 cells under own-rate and 0 of 20 cells under fixed-c3 | `results/cell-score.json`, `p4-cell-score` |
<!-- end table -->

### What had been seen when each rule was fixed

- Prediction 1: the rule was written before any population of drawn cracks existed. The form of the estimate was chosen afterwards, with the development figures known, and those figures had forecast that it would not be met ([`analysis-plan.md`](analysis-plan.md), section 9).
- Prediction 2: the plan's list of what had been seen has no entry for it ([`analysis-plan.md`](analysis-plan.md), section 9).
- Prediction 3: the sampling plan's table, made with the model's own marks standing in for labels, favoured the guided choice by construction. What the plan scores, on the published labels, had not been computed ([`analysis-plan.md`](analysis-plan.md), section 9).
- Prediction 4: three figures under one way of charging had been seen before any rule existed, and they pointed to "met"; the rule therefore asks for the same result under a second way of charging ([`analysis-plan.md`](analysis-plan.md), section 9).

## What was simulated, what was measured, what was not done

**Simulated.**

- The faults of the images: blur, noise, low contrast, charging streaks and stripes, and pixels made coarser in software from the real images.
- Drawn cracks, and the populations of Prediction 1 made from them. An image classifier can still tell drawn cracks from real ones ([`drawn-cracks.md`](drawn-cracks.md)).
- The cell model and its twenty cells, whose loadings are assumed.

**Measured on the real images.**

- The published labels at coarser pixels.
- The models' readings at coarser pixels and under the conditions.
- The error budgets of the three sections.
- The corrected totals and the verdicts between sections, on the published labels.
- The exposed surface, from the recorded crack lengths.

**Not done.**

- New blind labels: the labelling tool, protocol and sampling plan are in the repository and were used for no result.
- A second reader, and a new reader against the published labels.
- Real low- and high-resolution image pairs of electrodes, so a worse image from a real microscope was not tested.
- The spread from section to section and from cell to cell: there is one section for each condition.
- The settings line of the error budget (cut-off and smallest object), and how much more image area would settle a case: the planner counts crops, not area.
- Anything about the bottom coating.
- Any claim about a supplier, a kind of cell or a population of cells.
- The cause of the stored cell's failure.

## Limits of this work

- The published labels are the reference and not the truth; every corrected number says so.
- The default length measurement loses the length of some diagonal cracks ([`checks.md`](checks.md)).
- The stored section was used once to judge the drawn cracks, and nothing was tuned on it.
- The limits for imaging are provisional: they come from simulated faults, from the initial and the cycled section only, and not from a worse microscope.
- One section for each condition, one failed cell, and the labelled part of the top coating only.
