# The report, first half

This is the first of two halves of the report. It says what was asked, what was done, what came out, what did not work and what was not done, for the data, the second image, the first study (when an image is too coarse) and the second study (how wrong the number is). The second half holds the third study (correct it with a few labels, then decide) and Part B (why a cell that looks fine has failed). It is read after the front page ([`README.md`](../README.md)), the readout ([`readout.md`](readout.md)) and the imaging request ([`imaging-request.md`](imaging-request.md)), and each section links to the page that holds the detail.

**No figure on this page was typed by a person.** Every sentence that holds a figure sits in a marked `text` block (a comment that names the block opens it, another closes it), written by `uv run errorbudget report-text` from the recorded results files, and names the file and the field it reads. Every table sits in a marked `table` block in the same way, written by the table command of its page (`result-tables`, `budget-tables`). A test holds each block equal, byte for byte, to its command's output wherever the results files are present, and finds any digit typed outside a block. A file that does not exist gives the words "not yet read" in place of the sentence. Every other sentence holds no figure: it names a table or a page.

## The question and the answer

**When is a number measured from electrode images good enough to decide on?**

Battery teams photograph a cut electrode, let a model mark the cracks, and decide from the total. This project measures how wrong that total can be. The answer is one of three: a real difference, no difference that matters, or cannot tell.

<!-- text: answer -->
Two sections of one published dataset, the initial and the cycled, with 10 and 11 labelled crops and a tolerance of 20%: open cracks, cannot tell (no range: total A is at or below zero); hairline cracks, cannot tell. Each answer is from the first of the 2000 repeated draws, as the plan fixes it; 95.1% and 97.7% of the draws give the same answer. All 4 predictions were scored once and 0 were met; a prediction not met is a result. (Files: `results/coarsen-read.json`, `results/prediction-1.json`, `results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `results/cell-score.json`.)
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
- The second image, checked against limits made for crack measurement on another laboratory's images, was returned: pixel size not given (`results/nmc811.json`, `accept.statement, accept.headline`).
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
- Leaving out the dataset's own repeat, the largest random line is: area imaged in 22, segmentation, between seeds in 5 (`results/budget-initial.json`, `results/budget-cycled.json`, `results/budget-stored.json`, `result.lines`).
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
- The re-drawing of the label alone, at zero shift, changes the area by -0.5% to +0.0% (`results/budget-initial.json`, `results/budget-cycled.json`, `results/budget-stored.json`, `result.lines (label edges, re-drawing at zero shift)`).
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
- At 20%, the most common answer over the repeats is the zero-shift row's answer in 40 of 40 rows (each class, as published, re-drawn, and every shift) (`results/shifted-verdicts-initial-cycled.json`, `result.verdicts`).
- In-grain: the first draw gives a different answer from the zero-shift row, at at least one tolerance, in 8 of 8 rows with moved edges; over the 2000 repeats, "cannot tell" is the answer at 20% in 94.4% of the repeats of the zero-shift row, and in 89.9% to 96.7% of the repeats across all 10 rows (`results/shifted-verdicts-initial-cycled.json`, `result.verdicts`).
- Hairline: the first draw gives a different answer from the zero-shift row, at at least one tolerance, in 0 of 8 rows with moved edges; over the 2000 repeats, "cannot tell" is the answer at 20% in 97.7% of the repeats of the zero-shift row, and in 94.9% to 98.1% of the repeats across all 10 rows (`results/shifted-verdicts-initial-cycled.json`, `result.verdicts`).
- Open: the first draw gives a different answer from the zero-shift row, at at least one tolerance, in 0 of 8 rows with moved edges; over the 2000 repeats, "cannot tell" is the answer at 20% in 95.1% of the repeats of the zero-shift row, and in 92.0% to 95.3% of the repeats across all 10 rows (`results/shifted-verdicts-initial-cycled.json`, `result.verdicts`).
- All classes: the first draw gives a different answer from the zero-shift row, at at least one tolerance, in 3 of 8 rows with moved edges; over the 2000 repeats, "cannot tell" is the answer at 20% in 95.6% of the repeats of the zero-shift row, and in 85.0% to 98.7% of the repeats across all 10 rows (`results/shifted-verdicts-initial-cycled.json`, `result.verdicts`).
<!-- end text -->

### What was not measured

<!-- text: not measured -->
Not measured: labelling, a new reader against the published labels (no new labels were made; the labelling kit in this repository was not used for any result); settings (cut-off and smallest object) (a later piece of work); section to section and cell to cell (one section per condition, so no spread between them) (`results/budget-initial.json`, `result.lines (not measured)`).
<!-- end text -->

## What is not in this half

The third study and Part B are in the second half. Nothing of the first half was scored again for this page: every figure is read from a file that was recorded before it.
