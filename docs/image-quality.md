# Image quality: pixels that are too coarse

Study 1 asks when an image is too coarse to measure cracks. This page says how coarser pixels are
made here, which choices were fixed before any result, and what the first piece can and cannot show.
**One result is reported on this page: Prediction 2 is not met, see "Result of Prediction 2" below.** Every number will come from a recorded run, with its commit,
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

## Result of Prediction 2

**Prediction 2 is not met: no crack type passes, and two of the three were needed.** Scored on averaging, on
a model's reading of coarsened images, over the three sections, by the rule fixed above (0 of 3 types pass).

**Where it comes from.** One run: `errorbudget coarsen-read initial cycled stored`, at commit `fa45171`, exit
code 0, working tree clean at the start and at the end, started 19 December 2026 at 22:41 and ended at 22:48
(laptop time). Its output is `results/coarsen-read.json`; its run record is `results/runs/coarsen-read-all.run.json`.
The run was made once and has not been repeated. Each section was read by one model, the one trained with that
section held out (seed 0), so no spread between models or between runs is known. Both files are outside Git, like
all results. The tiles read were the ones that do not overlap: 48 for the initial section, 48 for the cycled
and 25 for the stored.

**What the tables show.** In the table of the scored run, length's limit is one grid step finer than area's for
in-grain cracks (length holds to 32 nm, area to 45 nm) and for hairline cracks (length already fails at the
first step, so its limit is full sharpness; area holds to 32 nm). Open cracks hold equally: both limits are
64 nm, a difference of 0 steps. No type has length holding longer than area, and the rule asks for two steps
the other way. Sampling, shown beside it and not scoring, gives one step for in-grain cracks (area longer) and
equal limits for hairline (32 nm both) and open (45 nm both); it passes no type either. This page gives no
cause for any of it: no run established one.

How to read the tables. A cell is the total of that quantity over the three sections at that pixel size,
divided by the same total at full sharpness, rounded to two decimals (half away from zero). The rule compares
the ratios as computed, not as rounded. "Limit" is the coarsest size before the first ratio outside 0.75 to
1.25, looked for from 32 nm upward; "full sharpness" means the ratio already fails at 32 nm. A ratio back inside
the band at a coarser size does not move the limit: open cracks under averaging show an area ratio of 1.02 at
128 nm, and their area limit stays at 64 nm. The limit and the steps are the file's own (`result.score`), and a
script run over the ratios in the file gave the same limits.

### Scored: a model reads images made coarser by averaging

Pixel size in nm across. Source: `result.score.average.types` in `results/coarsen-read.json`. **Scoring.**

| Crack type | Quantity | 32 | 45 | 64 | 90 | 128 | 180 | Limit (nm) | Length's limit beyond area's, in steps | Passes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| in-grain | length | 0.80 | 0.66 | 0.44 | 0.17 | 0.04 | 0.01 | 32 |  |  |
| in-grain | area | 0.88 | 0.77 | 0.55 | 0.24 | 0.07 | 0.02 | 45 | -1 | no |
| hairline | length | 0.74 | 0.45 | 0.16 | 0.05 | 0.02 | 0.01 | full sharpness |  |  |
| hairline | area | 0.79 | 0.50 | 0.18 | 0.06 | 0.02 | 0.01 | 32 | -1 | no |
| open | length | 1.11 | 1.16 | 0.88 | 0.52 | 0.71 | 0.45 | 64 |  |  |
| open | area | 1.13 | 1.21 | 0.95 | 0.65 | 1.02 | 0.63 | 64 | 0 | no |

### Beside it, not scoring: the same reading with images made coarser by sampling

Source: `result.score.sample.types` in the same file. **Not scoring.**

| Crack type | Quantity | 32 | 45 | 64 | 90 | 128 | 180 | Limit (nm) | Length's limit beyond area's, in steps | Passes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| in-grain | length | 0.72 | 0.68 | 0.40 | 0.17 | 0.03 | 0.01 | full sharpness |  |  |
| in-grain | area | 0.77 | 0.74 | 0.45 | 0.22 | 0.05 | 0.01 | 32 | -1 | no |
| hairline | length | 0.85 | 0.64 | 0.31 | 0.11 | 0.02 | 0.01 | 32 |  |  |
| hairline | area | 0.89 | 0.69 | 0.34 | 0.13 | 0.03 | 0.02 | 32 | 0 | no |
| open | length | 0.78 | 0.84 | 0.60 | 0.42 | 0.59 | 0.99 | 45 |  |  |
| open | area | 0.79 | 0.86 | 0.63 | 0.50 | 0.85 | 1.51 | 45 | 0 | no |

### Beside both, not scoring: the labels coarsened against themselves, with no model

This is what pixel size alone does to the published labels (the first piece above). It does not say what a
model finds, and it is not part of the score. The figures come from `results/coarsen-initial.json`,
`results/coarsen-cycled.json` and `results/coarsen-stored.json`, each run once at commit `92699d9` with exit
code 0 and a clean tree, on 19 December 2026 (the fields `commit`, `uncommitted_changes`, `exit_code`, `start` and `end` of each file).

**This sum is computed from the three files; it is not itself in a results file.** The rule sums totals over
the sections and then divides, so the same is done here. For crack type `c`, quantity `q` (length in nm, or area in nm²),
way `w` (averaging or sampling) and pixel size `p`:

    ratio(c, q, w, p) = sum over s in {initial, cycled, stored} of coarsened(s, c, q, w, p)
                        / sum over s in {initial, cycled, stored} of sharp(s, c, q)

where `coarsened(s, c, q, w, p)` is `classes.<c>.<w>.<p>.length_nm` (or `.area_nm2`) and `sharp(s, c, q)` is
`full_sharpness.<c>.length_nm` (or `.area_nm2`), both in `result` of the file for section `s`. It is a ratio of
sums, not an average of the three sections' ratios. The limit column applies the same band and the same rule to
these ratios; it is also computed here and is not in a file. Rounding is as above.
One ratio, hairline length under sampling at 64 nm, is 0.7483 as computed and shows as 0.75; it is outside the
band, which is why that limit is 45 nm.

Averaging:

| Crack type | Quantity | 32 | 45 | 64 | 90 | 128 | 180 | Limit (nm) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| in-grain | length | 0.88 | 0.77 | 0.66 | 0.54 | 0.40 | 0.23 | 45 |
| in-grain | area | 0.99 | 0.99 | 0.97 | 0.93 | 0.86 | 0.74 | 128 |
| hairline | length | 0.91 | 0.81 | 0.73 | 0.62 | 0.47 | 0.25 | 45 |
| hairline | area | 0.99 | 0.99 | 0.97 | 0.94 | 0.88 | 0.74 | 128 |
| open | length | 0.91 | 0.86 | 0.83 | 0.78 | 0.71 | 0.55 | 90 |
| open | area | 1.00 | 1.00 | 1.00 | 0.99 | 0.98 | 0.95 | 180 |

Sampling:

| Crack type | Quantity | 32 | 45 | 64 | 90 | 128 | 180 | Limit (nm) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| in-grain | length | 0.91 | 0.80 | 0.70 | 0.61 | 0.47 | 0.31 | 45 |
| in-grain | area | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.99 | 180 |
| hairline | length | 0.93 | 0.84 | 0.75 | 0.67 | 0.53 | 0.34 | 45 |
| hairline | area | 1.00 | 1.00 | 1.00 | 1.00 | 0.99 | 0.99 | 180 |
| open | length | 0.94 | 0.87 | 0.84 | 0.80 | 0.73 | 0.60 | 90 |
| open | area | 1.00 | 1.00 | 1.00 | 1.00 | 0.99 | 1.00 | 180 |

With the labels alone, area holds longer than length for all three crack types: by 3 grid steps for in-grain
and hairline and 2 for open under averaging, and by 4, 4 and 2 under sampling. This too is given without a cause.

### What the tests do not cover

The tests read a stand-in model, not trained weights. Two things in the scored run were therefore never
checked by a test: the 0.5 cut-off at which a class is marked, and the loading of the trained weights from
`results/models/` (`load_reader`). The scoring itself, the enlarging and the totals are tested as described below.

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
