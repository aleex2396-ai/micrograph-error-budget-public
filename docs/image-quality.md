# Image quality: pixels that are too coarse

Study 1 asks when an image is too coarse to measure cracks. This page says how coarser pixels are
made here, which choices were fixed before any result, and what the first piece can and cannot show.
**No result is reported on this page yet.** Every number will come from a recorded run, with its commit,
command, times, exit code and output hash, and none is copied here by hand.

## What is done, and what is not

The published images and labels are taken as they are and made coarser by software. That is **not** the same
as a picture taken with a coarser microscope: a real coarse image would also have its own noise, its own
blur and its own scan time. This is the cleanest test of pixel size alone, and nothing more.

## The two ways to make a pixel larger

Both work for any real factor of 1 or more, and give `floor(n / factor)` pixels along each side. The edge
that does not fill a whole larger pixel is dropped. At factor 1 both return the input unchanged.

- **Averaging** stands for a detector that collects everything falling on the larger pixel. Each new pixel
  covers a square of the old grid and takes the mean of the old pixels under it, a part-covered old pixel
  counting by the fraction covered. Example: the row `0, 6, 12` at factor 1.5 gives `2, 10`.
- **Sampling** stands for a scanning beam that visits one point per pixel. Each new pixel takes the value of
  the old pixel under its centre. Example: `0, 1, 2, 3` at factor 2 gives `1, 3`.

A **label** (cracks marked yes or no) is coarsened the same way and then marked where the result is at
least one half: with averaging, a new pixel is marked when at least half of it is covered by the crack; with
sampling, when its centre pixel is marked. A line one pixel wide therefore vanishes under averaging at factor
4, and under sampling survives only if it happens to pass through the centre row.

## Choices fixed in advance

These were written in the issue for this piece before any result and are not tuned afterwards.

- Pixel sizes: 32, 45, 64, 90, 128 and 180 nm. The sections are 22.3 to 22.4 nm per pixel.
- The two ways above, both reported for every size.
- A coarse label pixel is marked when at least half covered (averaging) or when its centre is marked (sampling).
- Only tiles that do not overlap are counted: those whose row and column numbers are both even, the rule the
  training score already uses.
- Crack classes: the three published ones, and the union of the three ("any"), which is coarsened as one label.
- Count, length and area are measured with `measure.py` (see [`checks.md`](checks.md)), converted to nanometres
  (length times the pixel size, area times its square), summed over tiles and reported against the same sums
  at full sharpness. The spread of the per-tile ratios (lower quartile, median, upper quartile) is reported
  too, over the tiles that have any of that quantity at full sharpness.
- Crack width is reported in pixels: the mean width at full sharpness (area over length, in nanometres)
  divided by the pixel size. It says how many coarse pixels lie across a typical crack.
- Enlarging, for the model reading: the coarsened image is enlarged back to exactly the tile's shape by
  bilinear interpolation. Output pixel `i` sits at coarse coordinate `(i + 0.5) / factor - 0.5`, clamped to the coarse image, so the
  edge that coarsening dropped is filled by the nearest coarse values. Every output value is a weighted mean of
  coarse values, so none lies outside the range of the coarse image. The enlarged image is not rounded to whole
  grey levels. At factor 1 (full sharpness) the model is handed the tile unchanged, so that row is the model's
  ordinary reading.

## How Prediction 2 is scored

Prediction 2 (see [`checks.md`](checks.md)): crack length holds within 25% at pixels at least 1.5 times
coarser than crack area does, for at least 2 of 3 crack types. That pass mark does not say what is measured
or how. The rule below was fixed on 19 December 2026, before any coarsening result on a real section was read.

1. **A model's reading is scored, not the labels.** Each section is read by the model trained with that
   section held out (seed 0), on the section's non-overlapping labelled tiles, at full sharpness and at 32,
   45, 64, 90, 128 and 180 nm. The coarsened image is enlarged back to the full-sharpness grid before the
   model reads it.
2. **Averaging scores it.** Sampling is shown beside it.
3. **What holds.** For each of the three crack types (in-grain, hairline, open; "any" is not a type) and for
   each of length and area: the total over the three sections, as a ratio to the same total at full
   sharpness. The quantity holds while that ratio stays between 0.75 and 1.25. Its limit is the coarsest
   pixel size before the first failure: full sharpness if it already fails at 32 nm, 180 nm if it never fails.
   Failure is looked for from 32 nm upward; a ratio that comes back inside the band at a coarser size
   does not move the limit. A ratio of exactly 0.75 or 1.25 holds. If a type's total for a quantity is
   zero at full sharpness, that type does not pass. Ratios are compared as computed, without rounding.
4. **When a type passes.** When the limit for length is at least two grid steps coarser than the limit for
   area. One step is 1.41 to 1.44 times, so two steps (about 2 times) is the first that
   meets "at least 1.5 times". If area never fails by 180 nm, the type does not pass.
5. **Shown beside it, not scoring:** the labels coarsened with no model (what pixel size alone does, the
   first piece below), models retrained at coarser pixels, and drawn cracks.

How the coarsened image is enlarged is not part of this rule; it is fixed below, under
"Choices fixed in advance", before that piece's first run.

## The model reading

Written with the code and before the reading was run on any real section; not tuned afterwards.

- **The model.** Each section is read by `results/models/<section>-seed0.pt`, the model trained with that
  section held out, and by no other file. The file's SHA-256 is written into the output.
- **Marking and measuring.** A class is marked where the model's probability is above 0.5, the same threshold the
  training score and `errorbudget map` use. Count, length and area of each of the three crack classes are
  measured with `measure.py` on the enlarged image's marks, so on the full-sharpness grid: lengths are in
  nanometres of the section's own pixel size, areas in its square. Totals are summed over the tiles that do not
  overlap, then over the three sections.
- **Scoring.** By the rule above, on those totals; the score function is a pure function of a table of totals
  (`errorbudget.coarse_reading.score`). Averaging scores; sampling is scored the same way and printed beside it.

## How to run the model reading

`uv run errorbudget coarsen-read initial cycled stored` reads all three sections (all three are needed: the
score is over their totals), with the trained models in `results/models/`. It writes `results/coarsen-read.json`
through the results-file writer (commit, command, times, exit code, hash of the output) and prints, per crack
type, the ratios of length and area to full sharpness at each pixel size, each quantity's limit, and whether
Prediction 2 is met. It is run once, from a clean commit, after the models are trained; a run cut short is not a
result. No number from it is written on this page by hand.

## What the first piece can show

`uv run errorbudget coarsen initial` (or `cycled`, `stored`) measures the published labels against
themselves. It shows how much of what is counted, how long and how large the labelled cracks survive as
pixels grow, per crack class. No model, no graphics card and no held-out section tuning is involved.

It cannot show whether a model still finds cracks in a coarser image, and it does not score Prediction 2.
That is the model reading above, which reads coarsened images with a segmentation model.

## How it is checked

`tests/test_degrade.py` has the known answers: block means, the two worked examples above, the shape rule,
strips of known size, and the units of the measurements on a built tile. With the data present it also
checks that every ratio at full sharpness is exactly 1 and that averaging a real tile keeps its mean grey
level. `tests/test_coarse_reading.py` checks the scoring on small built tables (a type that passes by exactly two
grid steps and one that misses by one, area never failing, length failing at 32 nm, a ratio exactly on 0.75
and on 1.25, a ratio that leaves the band and returns, a zero total, two of three and one of three), and the
reading with a stand-in model: the enlarged image has the tile's shape and no value outside the coarse range,
factor 1 hands over the original array, totals in nanometres match a hand calculation, and each section is read
only by its own model file. No trained weights are used in the tests. `tests/test_record.py` checks the results
file. See [`checks.md`](checks.md).
