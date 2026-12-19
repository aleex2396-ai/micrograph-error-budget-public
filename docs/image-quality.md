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
   area. One step is 1.41 times, so two steps (2 times) is the first that meets "at least 1.5 times". If
   area never fails by 180 nm, the type does not pass.
5. **Shown beside it, not scoring:** the labels coarsened with no model (what pixel size alone does, the
   first piece below), models retrained at coarser pixels, and drawn cracks.

How the coarsened image is enlarged is not settled by this rule. It is fixed in the issue for the
model-reading piece, before that piece's first run.

## What the first piece can show

`uv run errorbudget coarsen initial` (or `cycled`, `stored`) measures the published labels against
themselves. It shows how much of what is counted, how long and how large the labelled cracks survive as
pixels grow, per crack class. No model, no graphics card and no held-out section tuning is involved.

It cannot show whether a model still finds cracks in a coarser image, and it does not score Prediction 2.
That is the next piece, which reads coarsened images with a segmentation model.

## How it is checked

`tests/test_degrade.py` has the known answers: block means, the two worked examples above, the shape rule,
strips of known size, and the units of the measurements on a built tile. With the data present it also
checks that every ratio at full sharpness is exactly 1 and that averaging a real tile keeps its mean grey
level. `tests/test_record.py` checks the results file. See [`checks.md`](checks.md).
